#!/usr/bin/env python3
"""
scripts/daily_health_check.py — SeasonAlpha System-Health Morning Report

Pruft taeglich 07:00 UTC ob die wichtigsten Cron-Jobs + DB-Schreibzugriffe
der letzten 24h gesund waren. Sendet eine farbkodierte Status-Mail an
ADMIN_EMAIL (Grun/Gelb/Rot mit Detail-Tabelle).

Usage:
    py scripts/daily_health_check.py            # Live an ADMIN_EMAIL
    py scripts/daily_health_check.py --dry-run  # HTML auf Disk, kein Versand
    py scripts/daily_health_check.py --to x@y   # Einzelner Empfanger

Environment:
    BREVO_API_KEY   — zwingend fuer Versand
    ADMIN_EMAIL     — Default-Empfanger (Fallback: heiko.seibel@gmail.com)
    SUPABASE_URL    — Supabase REST Endpoint
    SUPABASE_KEY    — Service-Role-Key
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
from datetime import datetime, date, timedelta, timezone

_project_dir = str(pathlib.Path(__file__).resolve().parent.parent)
if _project_dir not in sys.path:
    sys.path.insert(0, _project_dir)


TEMPLATE_DIR = pathlib.Path(_project_dir) / "scripts" / "templates"
TEMPLATE_NAME = "health_report.html.j2"
DRY_RUN_OUTPUT_FILE = pathlib.Path(_project_dir) / "health_report_preview.html"

# Schwelle in NYSE-Sitzungen (Feiertage zählen nicht). Crypto ist 24/7 aber wir pruefen gegen UTC-Datum.
PRICES_MAX_AGE_SITZUNGEN = 1      # SPY darf hoechstens 1 Sitzung zurueckliegen
CRYPTO_MAX_AGE_DAYS = 1           # BTC darf hoechstens 1 Tag alt sein
WEEKLY_SCANNER_MAX_AGE_DAYS = 8   # Scanner laeuft Sonntags, 8 Tage Puffer
POLYMARKET_MAX_AGE_DAYS = 2       # Phase G taeglich
EVENT_DATA_MAX_AGE_DAYS = 2       # event_data_daily.yml taeglich 22:15 UTC
DAILY_NL_MAX_AGE_WORKDAYS = 2     # sa-daily-briefing.timer Mo-Fr 07:30 Europe/Berlin
# Stuendliche systemd-Timer auf dem VPS (deploy/systemd/). Die Krypto-Gruppe ist
# rund um die Uhr aktiv, also schreibt JEDER Intraday-Lauf eine Zeile — an jedem
# Wochentag 24. Ein verlorener Slot (Deploy ersetzt den Container) ist normal.
INTRADAY_GRUEN_AB = 20
INTRADAY_GELB_AB = 12
STUENDLICH_MAX_ALTER_H = 2.5      # letzter Lauf eines stuendlichen Timers
INTRADAY_FEHLLAEUFE_GELB = 3      # Laeufe mit ausgefallenen Tickern in 24h
WEEKLY_NL_MAX_ALTER_TAGE = 8      # Weekly Newsletter sonntags (nightly Phase F)



def _newsletter_modus(zeile: dict) -> str:
    """Modus eines daily_newsletter-Eintrags aus missing_details (seit 2026-10-12); Altzeilen ohne Modus = live."""
    import json as _json
    try:
        return (_json.loads(zeile.get("missing_details") or "{}") or {}).get("modus", "live")
    except (ValueError, TypeError, AttributeError):
        return "live"


def _newsletter_frist_verpasst(live_zeilen: list, now_utc) -> bool:
    """Werktags ab 10:00 Berliner Zeit muss ein Live-Lauf mit dem heutigen Berliner Datum vorliegen."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo
    berlin = now_utc.astimezone(ZoneInfo("Europe/Berlin"))
    if berlin.weekday() >= 5 or berlin.hour < 10:
        return False
    for z in live_zeilen:
        ts = z.get("created_at")
        try:
            t = _dt.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
        except (ValueError, TypeError):
            continue
        if t.date() == berlin.date():
            return False
    return True

def _last_workday(ref: date) -> date:
    """Letzter Werktag (Mo-Fr) bis einschl. ref."""
    d = ref
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _sitzungen_hinterher(letzte: date, bis: date) -> int:
    """Zahl der NYSE-Sitzungen nach `letzte` bis einschließlich `bis`. Feiertage zählen nicht: am 26.–28.12.2026
    meldete die Mo–Fr-Zählung „1 Werktag hinterher“, obwohl der 24.12. die letzte Sitzung war."""
    from shared.exchange_holidays import is_trading_day
    return sum(is_trading_day(letzte + timedelta(days=i), "NYSE") for i in range(1, (bis - letzte).days + 1))


def bewerte_kursstand(letzte: date, now_utc: datetime, laufende_sitzung: bool, gelb_bis: int = 1) -> tuple[str, str]:
    """(Status, Text) für den Stand `letzte` einer täglichen NYSE-Reihe (SPY-Kurse, Stress-Score).

    Ein Datum an einem geschlossenen Tag oder nach der letzten möglichen Sitzung ist ein kaputter Stempel und rot.
    Früher galt jedes Datum ≥ gestern als aktuell: ein Stand in der Zukunft oder an einem Feiertag verdeckte einen
    Ausfall (Codex B6, 2026-12-28). `laufende_sitzung`: die Reihe trägt tagsüber schon die Zeile von heute
    (Intraday-Kurse, frühester Lauf 13:30 UTC = 08:30 New York im Winter); der Stress-Score nicht.
    Nach einem belegten Halbtag (13:00 New York) ist der Stand von heute ab dessen Schluss zulässig (Codex R2-4).
    """
    from datetime import time as _zeit
    from zoneinfo import ZoneInfo
    from shared.exchange_holidays import is_trading_day, letzte_session
    iso = letzte.isoformat()
    if not is_trading_day(letzte, "NYSE"):
        return "red", f"{iso} ist kein NYSE-Handelstag — Datumsstempel prüfen"
    grenze = letzte_session("NYSE", now_utc, puffer_min=0)
    ny = now_utc.astimezone(ZoneInfo("America/New_York"))
    if is_trading_day(ny.date(), "NYSE"):
        from shared.sitzungen import sitzung_info
        info = sitzung_info(ny.date(), "NYSE")
        frueh = _zeit(8, 30) if laufende_sitzung else None
        if info.get("halbtag") and info.get("schlusszeit"):
            schluss = _zeit.fromisoformat(info["schlusszeit"])
            frueh = min(frueh, schluss) if frueh else schluss
        if frueh is not None and ny.time() >= frueh:
            grenze = max(grenze, ny.date())
    if letzte > grenze:
        return "red", f"{iso} liegt nach der letzten möglichen Sitzung {grenze} — Datumsstempel prüfen"
    alter = _sitzungen_hinterher(letzte, now_utc.date() - timedelta(days=1))
    if alter == 0:
        return "green", f"Aktuell bis {iso}"
    if alter <= gelb_bis:
        return "yellow", f"{iso} ({alter} Sitzung{'en' if alter > 1 else ''} hinterher)"
    return "red", f"{iso} ({alter} Sitzungen hinterher)"


def kursstand_spy(letzte: date, now_utc: datetime) -> tuple[str, str]:
    """SPY-Kurse: tagsüber trägt die Reihe schon die Zeile von heute."""
    return bewerte_kursstand(letzte, now_utc, True, PRICES_MAX_AGE_SITZUNGEN)


def kursstand_stress(letzte: date, now_utc: datetime) -> tuple[str, str]:
    """Stress-Score: ein Wert je abgeschlossener Sitzung."""
    return bewerte_kursstand(letzte, now_utc, False, 1)


def kursstand_devisen(letzte: date, now_utc: datetime) -> tuple[str, str]:
    """(Status, Text) für den Stand einer Devisenreihe (EURUSD=X als Stellvertreter der elf Paare).

    Erwartet wird, was die Läufe geschrieben haben können: der stündliche Lauf lädt Devisen Mo–Fr 06:17–19:17 UTC,
    der Nightly schreibt abends die Zeile des Tages. Ab 07:00 UTC muss an einem Wochentag die Zeile von heute
    stehen, davor (Health-Lauf 05:00 UTC) die des letzten Wochentags. 25.12. und 1.1. zählen nicht (kein Handel;
    25.12.2026 ohne Yahoo-Kurse gemessen). Ein Tag Rückstand ist gelb, mehr rot. Bis 2026-12-29 prüfte niemand
    Devisen: der laufende Tag fehlte unbemerkt.
    """
    from zoneinfo import ZoneInfo
    iso = letzte.isoformat()
    if letzte.weekday() >= 5:
        return "red", f"{iso} ist ein Wochenendtag — Datumsstempel prüfen"
    if letzte > now_utc.astimezone(ZoneInfo("Europe/London")).date():      # Zeilen tragen das Londoner Datum
        return "red", f"{iso} liegt in der Zukunft — Datumsstempel prüfen"
    erwartet = now_utc.date() if now_utc.hour >= 7 else now_utc.date() - timedelta(days=1)
    fehlt = [d for d in (letzte + timedelta(days=i) for i in range(1, (erwartet - letzte).days + 1))
             if d.weekday() < 5 and (d.month, d.day) not in ((12, 25), (1, 1))]
    if not fehlt:
        return "green", f"Aktuell bis {iso}"
    if len(fehlt) == 1:
        return "yellow", f"{iso} (Zeile vom {fehlt[0].isoformat()} fehlt)"
    return "red", f"{iso} ({len(fehlt)} Handelstage hinterher)"


def _status(ok: bool, warn: bool = False) -> str:
    if ok:
        return "green"
    if warn:
        return "yellow"
    return "red"


def _alter_h(created_at: str, now_utc: datetime) -> float:
    """Alter eines refresh_log-Zeitstempels in Stunden."""
    ts = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return (now_utc - ts).total_seconds() / 3600


def bewerte_intraday(rows: list[dict], now_utc: datetime) -> tuple[str, str]:
    """Status fuer die Intraday-Laeufe der letzten 24 h (rows neueste zuerst).

    Rot, wenn der letzte Lauf zu alt ist (Timer steht) oder zu wenige Laeufe
    ankamen; gelb bei Luecken oder gehaeuften Laeufen mit ausgefallenen Tickern.
    """
    n = len(rows)
    if n == 0:
        return "red", "Keine Intraday-Runs in 24h"
    alter = _alter_h(rows[0]["created_at"], now_utc)
    fehl = sum(1 for r in rows if (r.get("tickers_missing") or 0) > 0)
    zusatz = f", {fehl} mit Ausfällen" if fehl else ""
    if alter > STUENDLICH_MAX_ALTER_H:
        return "red", f"Letzter Lauf vor {alter:.1f} h — Timer steht? ({n} Runs in 24h)"
    if n < INTRADAY_GELB_AB:
        return "red", f"Nur {n} Runs in 24h (erwartet ≥{INTRADAY_GRUEN_AB}){zusatz}"
    if n < INTRADAY_GRUEN_AB:
        return "yellow", f"{n} Runs in 24h (erwartet ≥{INTRADAY_GRUEN_AB}){zusatz}"
    if fehl >= INTRADAY_FEHLLAEUFE_GELB:
        return "yellow", f"{n} Runs in 24h{zusatz}"
    return "green", f"{n} Runs in 24h{zusatz}"


def bewerte_weekly_newsletter(row: dict | None, now_utc: datetime, an: bool) -> tuple[str, str, str]:
    """Status des sonntaeglichen Weekly Newsletters (letzte Live-Versandzeile).

    Aus -> gelb (Erinnerung, dass die Freigabe aussteht). An -> rot, wenn der
    letzte Versand aelter als 8 Tage ist, nichts ankam oder Sends scheiterten.
    Ohne jede Zeile nach dem Einschalten gelb, bis der erste Sonntag gelaufen ist.
    """
    if not an:
        return "yellow", "Abgeschaltet — Freigabe ausstehend (WEEKLY_NEWSLETTER_AN)", "aus"
    if not row:
        return "yellow", "Noch kein Versand seit dem Einschalten", "—"
    alter_d = _alter_h(row["created_at"], now_utc) / 24
    sent, failed = row.get("tickers_success") or 0, row.get("tickers_missing") or 0
    total = row.get("tickers_total") or 0
    detail = f"Letzter Versand vor {alter_d:.1f} Tagen · {sent}/{total} gesendet"
    if alter_d > WEEKLY_NL_MAX_ALTER_TAGE:
        return "red", detail + " — Sonntagsversand ausgeblieben", f"{alter_d:.0f}d"
    if sent == 0 or failed > 0:
        return "red", detail + f" · {failed} fehlgeschlagen", f"{alter_d:.0f}d"
    return "green", detail, f"{alter_d:.0f}d"


def bewerte_polymarket_intraday(row: dict | None, now_utc: datetime) -> tuple[str, str, str]:
    """Status des stuendlichen Polymarket-Timers aus seiner letzten refresh_log-Zeile.

    Rot: keine Zeile, Zeile zu alt (Timer steht), oder ein echter Lauf (kein Skip)
    ohne einen einzigen Snapshot. Ein Skip ausserhalb des FOMC-Fensters ist gruen.
    """
    if not row:
        return "red", "Kein Lauf in refresh_log (Timer nie gelaufen?)", "—"
    alter_h = _alter_h(row["created_at"], now_utc)
    try:
        details = json.loads(row.get("missing_details") or "{}")
    except (TypeError, ValueError):
        details = {}
    skip = isinstance(details, dict) and bool(details.get("skip"))
    ok_n, total = row.get("tickers_success") or 0, row.get("tickers_total") or 0
    art = "Skip (kein FOMC-Fenster)" if skip else f"{ok_n}/{total} Snapshots"
    detail = f"Letzter Lauf vor {alter_h:.1f} h · {art}"
    if alter_h > STUENDLICH_MAX_ALTER_H:
        return "red", detail + " — Timer steht?", f"{alter_h:.1f}h"
    if not skip and ok_n == 0:
        return "red", detail + " — kein Snapshot geschrieben", f"{alter_h:.1f}h"
    return "green", detail, f"{alter_h:.1f}h"


NIGHTLY_START_NY = (16, 45)      # deploy/systemd/sa-nightly.timer: OnCalendar=*-*-* 16:45:00 America/New_York
NIGHTLY_PUFFER_H = 3             # so lange darf ein Lauf dauern, bevor seine Zeile fehlen darf


def erwarteter_nightly_tag(now_utc):
    """UTC-Datum (= run_date) des jüngsten Nightly, der jetzt fertig sein müsste: letzter Start um 16:45 New York, der
    mindestens NIGHTLY_PUFFER_H Stunden zurückliegt. Codex 2026-11-15: ohne diese Erwartung fand der Check nach einem
    gescheiterten refresh_log-Insert (oder einem Abbruch vor dem Logpunkt) die grüne Vortageszeile."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    jetzt_ny = now_utc.astimezone(ny)
    start = jetzt_ny.replace(hour=NIGHTLY_START_NY[0], minute=NIGHTLY_START_NY[1], second=0, microsecond=0)
    if jetzt_ny < start + timedelta(hours=NIGHTLY_PUFFER_H):
        start = (start - timedelta(days=1)).replace(hour=NIGHTLY_START_NY[0], minute=NIGHTLY_START_NY[1])
    return start.astimezone(timezone.utc).date()


def bewerte_nightly(last: dict, today_utc, erwartet=None) -> tuple[str, str]:
    """Status + Text für die letzte refresh_log-Zeile des Nightly. Eigene Funktion, damit der Wächter sie prüfen kann
    (scripts/verify_nightly_phasen.py). „PHASE: …“-Einträge = gescheiterte Phase des Laufs → rot.
    `erwartet` (erwarteter_nightly_tag): eine ältere Zeile heißt, der erwartete Lauf hat keine geschrieben → rot."""
    run_date = last.get("run_date")
    errors_raw = last.get("errors") or "[]"
    try:
        errors = json.loads(errors_raw) if isinstance(errors_raw, str) else errors_raw
    except Exception:
        errors = []
    duration = last.get("duration_seconds")
    success = last.get("tickers_success", 0)
    total = last.get("tickers_total", 0)

    run_d = datetime.strptime(run_date, "%Y-%m-%d").date() if run_date else None
    age_days = (today_utc - run_d).days if run_d else 999

    phasen = [str(e) for e in (errors or []) if str(e).startswith("PHASE: ")]
    if age_days > 1:
        return "red", f"Letzter Run {age_days} Tage alt ({run_date})"
    if erwartet is not None and (run_d is None or run_d < erwartet):
        return "red", f"Nightly vom {erwartet.isoformat()} ohne refresh_log-Zeile (letzte: {run_date})"
    if phasen:
        # Der Nightly endete rot (gescheiterte Phase, scripts/nightly_refresh.py) — bis 2026-11-15 zeigte die
        # Mail einen solchen Lauf grün, weil refresh_log nur die Kurslücken kannte
        return "red", f"{run_date} · {len(phasen)} Phase(n) gescheitert: {phasen[0][7:][:100]}"
    if errors:
        return "yellow", f"{run_date} · {len(errors)} Fehler: {str(errors[0])[:80]}"
    if total and success < total * 0.95:
        return "yellow", f"{run_date} · {success}/{total} erfolgreich ({(success/total*100):.0f}%)"
    return "green", f"{run_date} · {duration}s · {success}/{total} Ticker"


NIGHTLY_AUSGABEN = ("market_calendar.json", "market_calendar.ics", "chart-data.json", "wahlen_study.json")


def bewerte_nightly_ausgaben(datenordner, jetzt_ts: float) -> tuple[str, str]:
    """Alter der täglich vom Nightly geschriebenen Dateien: > 2 Tage gelb (ein Nightly fehlt übers Wochenende nicht,
    er läuft täglich), > 4 Tage oder fehlend rot."""
    import os
    alt = []
    schlimmst = "green"
    for name in NIGHTLY_AUSGABEN:
        p = os.path.join(str(datenordner), name)
        if not os.path.exists(p):
            alt.append(f"{name} fehlt")
            schlimmst = "red"
            continue
        tage = (jetzt_ts - os.path.getmtime(p)) / 86400
        if tage > 4:
            alt.append(f"{name} {tage:.0f} T.")
            schlimmst = "red"
        elif tage > 2:
            alt.append(f"{name} {tage:.1f} T.")
            schlimmst = "yellow" if schlimmst == "green" else schlimmst
    # Inhalt des Kalenders: der Deploy setzt die getrackte Datei per `git checkout` zurück — das Änderungsdatum ist
    # dann frisch, der Inhalt alt. Das Fenster beginnt am Ersten des Baumonats → erstes Ereignis ≤ 40 Tage alt.
    p = os.path.join(str(datenordner), "market_calendar.json")
    if os.path.exists(p):
        try:
            ev = json.load(open(p, encoding="utf-8"))
            erstes = min(e["date"] for e in ev)
            grenze = datetime.fromtimestamp(jetzt_ts, timezone.utc).date() - timedelta(days=40)
            if erstes < grenze.isoformat():
                alt.append(f"market_calendar.json Inhalt ab {erstes} (alter Stand)")
                schlimmst = "red"
        except Exception as e:  # noqa: BLE001
            alt.append(f"market_calendar.json unlesbar: {str(e)[:60]}")
            schlimmst = "red"
    if not alt:
        return "green", f"{len(NIGHTLY_AUSGABEN)} Dateien ≤ 2 Tage alt"
    return schlimmst, "; ".join(alt)


def pruefe_nightly(client, now_utc) -> dict:
    """Check 1 (Nightly Refresh) als eigene Funktion — der Wächter führt sie mit einer Attrappe aus
    (scripts/verify_nightly_phasen.py), damit auch der Aufruf mit dem erwarteten Lauftag geprüft ist."""
    try:
        resp = (
            client.table("refresh_log")
            .select("run_date,run_type,duration_seconds,errors,tickers_success,tickers_total,created_at")
            .eq("run_type", "nightly")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            return {"name": "Nightly Refresh", "status": "red", "detail": "Kein Eintrag in refresh_log", "value": "—"}
        last = rows[0]
        status, detail = bewerte_nightly(last, now_utc.date(), erwarteter_nightly_tag(now_utc))
        return {"name": "Nightly Refresh", "status": status, "detail": detail, "value": last.get("run_date") or "—"}
    except Exception as e:
        return {"name": "Nightly Refresh", "status": "red", "detail": f"Query-Fehler: {str(e)[:100]}", "value": "ERR"}


def collect_health_data() -> dict:
    """Sammelt alle Health-Checks in ein Dict fuer Template-Rendering."""
    from shared.supabase_client import get_client

    now_utc = datetime.now(timezone.utc)
    today_utc = now_utc.date()
    yesterday_utc = today_utc - timedelta(days=1)
    last_workday = _last_workday(today_utc - timedelta(days=1))

    client = get_client()
    checks = []
    overall_status = "green"

    def downgrade(new_status: str):
        nonlocal overall_status
        priority = {"green": 0, "yellow": 1, "red": 2}
        if priority[new_status] > priority[overall_status]:
            overall_status = new_status

    # ── Check 1: Letzter Nightly-Run ──────────────────────────────────
    _c1 = pruefe_nightly(client, now_utc)
    checks.append(_c1)
    downgrade(_c1["status"])

    # ── Check 1b: Ausgaben des Nightly (Dateialter) ───────────────────
    # Audit 2026-11-15: market_calendar.json stand 135 Tage still auf dem committeten Stand; chart-data.json und
    # wahlen_study.json prüfte niemand. Alle drei schreibt der Nightly täglich (Phasen I, J, K).
    try:
        st, d = bewerte_nightly_ausgaben(pathlib.Path(_project_dir) / "landing" / "data", now_utc.timestamp())
    except Exception as e:  # noqa: BLE001
        st, d = "red", f"Prüfung gescheitert: {str(e)[:100]}"
    checks.append({"name": "Nightly-Ausgaben (Kalender, Chart, Wahlen)", "status": st, "detail": d, "value": st})
    downgrade(st)

    # ── Check 2: prices Frische SPY (als US-Proxy) ────────────────────
    try:
        resp = (
            client.table("prices")
            .select("date")
            .eq("ticker", "SPY")
            .order("date", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            checks.append({
                "name": "prices: SPY",
                "status": "red",
                "detail": "Keine Datenzeilen",
                "value": "—",
            })
            downgrade("red")
        else:
            last_date_str = rows[0]["date"]
            last_d = datetime.strptime(last_date_str, "%Y-%m-%d").date()
            status, detail = kursstand_spy(last_d, now_utc)
            checks.append({
                "name": "prices: SPY",
                "status": status,
                "detail": detail,
                "value": last_date_str,
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "prices: SPY",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 3: prices Frische BTC-USD (Crypto 24/7) ─────────────────
    try:
        resp = (
            client.table("prices")
            .select("date")
            .eq("ticker", "BTC-USD")
            .order("date", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            checks.append({
                "name": "prices: BTC-USD",
                "status": "red",
                "detail": "Keine Datenzeilen",
                "value": "—",
            })
            downgrade("red")
        else:
            last_date_str = rows[0]["date"]
            last_d = datetime.strptime(last_date_str, "%Y-%m-%d").date()
            age = (today_utc - last_d).days
            if age <= CRYPTO_MAX_AGE_DAYS:
                status, detail = "green", f"Aktuell bis {last_date_str}"
            elif age <= CRYPTO_MAX_AGE_DAYS + 1:
                status = "yellow"
                detail = f"{last_date_str} ({age} Tage alt)"
            else:
                status = "red"
                detail = f"{last_date_str} ({age} Tage alt)"
            checks.append({
                "name": "prices: BTC-USD",
                "status": status,
                "detail": detail,
                "value": last_date_str,
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "prices: BTC-USD",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 3b: prices Frische Devisen (EURUSD=X, Mo–Fr) ────────────
    try:
        rows = (client.table("prices").select("date").eq("ticker", "EURUSD=X")
                .order("date", desc=True).limit(1).execute()).data or []
        if not rows:
            status, detail, wert = "red", "Keine Datenzeilen", "—"
        else:
            wert = rows[0]["date"]
            status, detail = kursstand_devisen(datetime.strptime(wert, "%Y-%m-%d").date(), now_utc)
    except Exception as e:  # noqa: BLE001
        status, detail, wert = "red", f"Query-Fehler: {str(e)[:100]}", "ERR"
    checks.append({"name": "prices: EURUSD=X (Devisen)", "status": status, "detail": detail, "value": wert})
    downgrade(status)

    # ── Check 4: Weekly Scanner-Run ───────────────────────────────────
    try:
        resp = (
            client.table("scanner_results")
            .select("scan_date")
            .eq("methode", "saison_v1")       # alte KI-Score-Zeilen (methode NULL) zählen nicht
            .order("scan_date", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            checks.append({
                "name": "Weekly Scanner",
                "status": "red",
                "detail": "scanner_results leer",
                "value": "—",
            })
            downgrade("red")
        else:
            last_date_str = rows[0]["scan_date"]
            last_d = datetime.strptime(last_date_str, "%Y-%m-%d").date()
            age = (today_utc - last_d).days
            if age <= WEEKLY_SCANNER_MAX_AGE_DAYS:
                status, detail = "green", f"Letzter Run: {last_date_str} ({age}d)"
            else:
                status = "red"
                detail = f"{last_date_str} ({age} Tage alt, erwartet ≤{WEEKLY_SCANNER_MAX_AGE_DAYS}d)"
            checks.append({
                "name": "Weekly Scanner",
                "status": status,
                "detail": detail,
                "value": last_date_str,
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Weekly Scanner",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 4b: Options-Daten (Skew/IV + GEX-Ketten) ────────────────
    try:
        import json as _json
        _dd = pathlib.Path(__file__).resolve().parent.parent / "landing" / "data"
        sp = _dd / "options_skew.json"
        if not sp.exists():
            checks.append({"name": "Options: Skew/IV", "status": "red",
                           "detail": "options_skew.json fehlt (Cron nie gelaufen?)", "value": "—"})
            downgrade("red")
        else:
            od = _json.loads(sp.read_text(encoding="utf-8"))
            tk = od.get("tickers", [])
            wterm = sum(1 for t in tk if t.get("term") and t.get("iv_atm"))
            from shared.exchange_holidays import letzte_session as _ls
            a_txt = f"{len(tk)} Ticker, {wterm} mit voller Metrik"
            abd = ("red" if len(tk) < 50 else "yellow" if (len(tk) < 100 or wterm < 100) else "green", a_txt)
            status, detail = _options_bewertung(od, _ls("NYSE"), abd)
            checks.append({"name": "Options: Skew/IV", "status": status, "detail": detail,
                           "value": od.get("session") or od.get("generated") or "—"})
            downgrade(status)
        gp = _dd / "gex_summary.json"
        if not gp.exists():
            checks.append({"name": "Options: GEX-Ketten", "status": "red",
                           "detail": "gex_summary.json fehlt", "value": "—"})
            downgrade("red")
        else:
            gd = _json.loads(gp.read_text(encoding="utf-8"))
            gdate = gd.get("date")
            from shared.exchange_holidays import letzte_session as _ls
            status, detail = _gex_bewertung(gd, _ls("NYSE"))
            checks.append({"name": "Options: GEX-Ketten", "status": status, "detail": detail, "value": gdate or "—"})
            downgrade(status)
        # Weitere Options-Daten-Dateien: Key Levels, IV-Surface, Flow — Frische + nicht leer
        for nm, fn, dk in [
            ("Options: Key Levels", "key_levels.json", "generated"),
            ("Options: IV-Surface", "iv_surface.json", "generated"),
            ("Options: Flow/0DTE", "options_flow.json", "generated"),
        ]:
            fp = _dd / fn
            if not fp.exists():
                checks.append({"name": nm, "status": "yellow",
                               "detail": f"{fn} fehlt (Cron noch nicht gelaufen?)", "value": "—"})
                downgrade("yellow"); continue
            jd = _json.loads(fp.read_text(encoding="utf-8"))
            n = len(jd.get("tickers", []))
            from shared.exchange_holidays import letzte_session as _ls
            status, detail = _options_bewertung(jd, _ls("NYSE"), ("red" if n < 1 else "green", f"{n} Ticker"))
            checks.append({"name": nm, "status": status, "detail": detail,
                           "value": jd.get("session") or jd.get(dk) or "—"})
            downgrade(status)
    except Exception as e:
        checks.append({"name": "Options-Daten", "status": "red",
                       "detail": f"Fehler: {str(e)[:100]}", "value": "ERR"})
        downgrade("red")

    # Auslieferung über HTTP — eigener Block, damit ein Fehler in den Inhaltsprüfungen ihn nicht überspringt. Der Inhalt
    # kann stimmen und nginx trotzdem 403 liefern (2026-09-11: 0600 durch das atomare Schreiben, /skew und /flows leer,
    # alle Dateiprüfungen grün).
    try:
        status, detail = _http_auslieferung(OPTIONS_DATEIEN)
    except Exception as e:                          # noqa: BLE001
        status, detail = "yellow", f"ungeprüft: {str(e)[:100]}"
    checks.append({"name": "Options: Auslieferung (HTTP)", "status": status, "detail": detail, "value": "—"})
    downgrade(status)

    # ── Check 5: Polymarket Snapshot ──────────────────────────────────
    try:
        resp = (
            client.table("polymarket_prices")
            .select("ts")
            .order("ts", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            checks.append({
                "name": "Polymarket Phase G",
                "status": "red",
                "detail": "polymarket_prices leer",
                "value": "—",
            })
            downgrade("red")
        else:
            ts_str = rows[0]["ts"]
            # ts kommt als ISO; date-Anteil reicht
            last_d = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).date()
            age = (today_utc - last_d).days
            if age <= POLYMARKET_MAX_AGE_DAYS:
                status, detail = "green", f"Letzter Snapshot: {last_d}"
            else:
                status = "red"
                detail = f"{last_d} ({age} Tage alt)"
            checks.append({
                "name": "Polymarket Phase G",
                "status": status,
                "detail": detail,
                "value": last_d.isoformat(),
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Polymarket Phase G",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 5b: Event Data (Dividenden + Earnings) ──────────────────
    try:
        resp = (
            client.table("refresh_log")
            .select("run_date,duration_seconds,tickers_success,tickers_total,missing_details,created_at")
            .eq("run_type", "event_data")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        if not rows:
            checks.append({
                "name": "Event Data (Div+Earn)",
                "status": "red",
                "detail": "Kein Eintrag in refresh_log (Cron nie gelaufen?)",
                "value": "—",
            })
            downgrade("red")
        else:
            last = rows[0]
            run_date = last.get("run_date")
            run_d = datetime.strptime(run_date, "%Y-%m-%d").date() if run_date else None
            age_days = (today_utc - run_d).days if run_d else 999
            success = last.get("tickers_success", 0)
            total = last.get("tickers_total", 0)
            details_raw = last.get("missing_details") or "{}"
            try:
                details = json.loads(details_raw) if isinstance(details_raw, str) else details_raw
            except Exception:
                details = {}
            div_n = details.get("div_rows", 0)
            earn_n = details.get("earn_rows", 0)

            if age_days > EVENT_DATA_MAX_AGE_DAYS:
                status = "red"
                detail = f"Letzter Run {age_days}d alt ({run_date})"
            elif total and success < total * 0.80:
                status = "yellow"
                detail = f"{run_date} · {success}/{total} OK · {div_n}d/{earn_n}e"
            else:
                status = "green"
                detail = f"{run_date} · {success}/{total} Ticker · {div_n} div + {earn_n} earn"
            checks.append({
                "name": "Event Data (Div+Earn)",
                "status": status,
                "detail": detail,
                "value": run_date or "—",
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Event Data (Div+Earn)",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 6b: Intraday-Coverage (letzte 24h) ──────────────────────
    # Zaehlt die Laeufe UND prueft das Alter des letzten: ein ausgefallener Timer
    # waere sonst bis zu 14 h lang noch gruen (Zaehlung ueber 24 h).
    try:
        since_iso = (now_utc - timedelta(hours=24)).isoformat()
        resp = (
            client.table("refresh_log")
            .select("created_at,duration_seconds,errors,tickers_missing")
            .eq("run_type", "intraday")
            .gte("created_at", since_iso)
            .order("created_at", desc=True)
            .execute()
        )
        rows = resp.data or []
        status, detail = bewerte_intraday(rows, now_utc)
        checks.append({
            "name": "Intraday-Coverage (24h)",
            "status": status,
            "detail": detail,
            "value": str(len(rows)),
        })
        downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Intraday-Coverage (24h)",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 6c: Polymarket-Intraday-Timer ───────────────────────────
    # Der Timer schreibt auch ausserhalb des FOMC-Fensters eine Skip-Zeile;
    # fehlt sie, laeuft der Timer nicht. Check 5 sieht das nicht, weil der
    # taegliche Polymarket-Lauf weiter Snapshots schreibt.
    try:
        resp = (
            client.table("refresh_log")
            .select("created_at,tickers_success,tickers_total,missing_details")
            .eq("run_type", "polymarket_intraday")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        status, detail, value = bewerte_polymarket_intraday(rows[0] if rows else None, now_utc)
        checks.append({
            "name": "Polymarket-Intraday-Timer",
            "status": status,
            "detail": detail,
            "value": value,
        })
        downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Polymarket-Intraday-Timer",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 6d: Weekly Newsletter ───────────────────────────────────
    # Lief von Juni bis September 2026 an 20 Sonntagen nie, ohne dass es auffiel:
    # der Nightly meldete Exit 0, und kein Check sah hin.
    try:
        from shared.constants import WEEKLY_NEWSLETTER_AN
        resp = (
            client.table("refresh_log")
            .select("created_at,tickers_success,tickers_total,tickers_missing")
            .eq("run_type", "weekly_newsletter")
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = resp.data or []
        status, detail, value = bewerte_weekly_newsletter(
            rows[0] if rows else None, now_utc, WEEKLY_NEWSLETTER_AN)
        checks.append({"name": "Weekly Newsletter", "status": status,
                       "detail": detail, "value": value})
        downgrade(status)
    except Exception as e:
        checks.append({"name": "Weekly Newsletter", "status": "red",
                       "detail": f"Query-Fehler: {str(e)[:100]}", "value": "ERR"})
        downgrade("red")

    # ── Check 6c: Brier-Stats (Polymarket-Kalibrierung, seit 2026-10-18 nur manuell) ──
    # Kein Zeitplan mehr (brier_compute.yml) → Alter ist kein Fehler; nur eine
    # fehlende Datei ist rot (dann bleibt der Abschnitt auf /polymarket leer).
    try:
        import os as _os
        _brier_path = "/app/landing/data/brier_stats.json"
        if not _os.path.exists(_brier_path):
            checks.append({
                "name": "Brier-Stats",
                "status": "red",
                "detail": "brier_stats.json fehlt (compute nie gelaufen)",
                "value": "—",
            })
            downgrade("red")
        else:
            _mtime = datetime.fromtimestamp(_os.path.getmtime(_brier_path), tz=timezone.utc)
            _age_days = (now_utc - _mtime).days
            status = "green"
            detail = f"Zuletzt berechnet: {_mtime.date()} ({_age_days}d, Lauf nur manuell)"
            checks.append({
                "name": "Brier-Stats",
                "status": status,
                "detail": detail,
                "value": _mtime.date().isoformat(),
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Brier-Stats",
            "status": "red",
            "detail": f"Check-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 5c: Daily Newsletter ─────────────────────────────────
    # Mo-Fr 07:30 Europe/Berlin (sa-daily-briefing.timer). Am Wochenende gibt es keinen Run, daher Schwelle in
    # Werktagen (ähnlich SPY-Frische): erlaubt 2 Werktage Verzug. Gezählt werden NUR Live-Läufe (`modus` in
    # missing_details; Altzeilen ohne Modus gelten als live) — ein Test- oder Einzelversand darf einen
    # fehlenden Live-Versand nicht verdecken. Dazu die Frist: werktags ab 10:00 Berliner Zeit ohne Live-Lauf
    # von heute → rot.
    try:
        resp = (
            client.table("refresh_log")
            .select("run_date,duration_seconds,tickers_success,tickers_total,missing_details,created_at")
            .eq("run_type", "daily_newsletter")
            .order("created_at", desc=True)
            .limit(30)
            .execute()
        )
        rows = [r for r in (resp.data or []) if _newsletter_modus(r) == "live"][:1]
        frist_rot = _newsletter_frist_verpasst(rows, now_utc)
        is_weekend_today = now_utc.weekday() >= 5
        if not rows:
            # Kein Live-Lauf in den letzten 30 Einträgen: gelb — nach der Frist rot (Codex R2: die Frist galt
            # sonst gerade dann nicht, wenn gar kein Live-Lauf da ist).
            st = "red" if frist_rot else "yellow"
            checks.append({
                "name": "Daily Newsletter",
                "status": st,
                "detail": ("kein Live-Versand heute bis 10:00 Berlin (kein Live-Eintrag im refresh_log)" if frist_rot
                           else "Kein Live-Eintrag in refresh_log (noch nie gelaufen?)"),
                "value": "—",
            })
            downgrade(st)
        else:
            last = rows[0]
            run_date = last.get("run_date")
            run_d = datetime.strptime(run_date, "%Y-%m-%d").date() if run_date else None
            # Werktage zwischen run_d und last_workday zählen
            age_workdays = 0
            if run_d is not None:
                probe = last_workday
                while probe > run_d:
                    probe -= timedelta(days=1)
                    while probe.weekday() >= 5:
                        probe -= timedelta(days=1)
                    age_workdays += 1
            success = last.get("tickers_success", 0)
            total = last.get("tickers_total", 0)

            if is_weekend_today and age_workdays <= 1:
                # Wochenende: kein Send erwartet, gestern's Run ist OK
                status = "green"
                detail = f"{run_date} · {success}/{total} (kein Send am WE)"
            elif age_workdays == 0:
                status = "green"
                detail = f"{run_date} · {success}/{total} Empfänger"
            elif age_workdays <= DAILY_NL_MAX_AGE_WORKDAYS:
                status = "yellow"
                detail = f"{run_date} ({age_workdays} Werktag(e) hinterher)"
            else:
                status = "red"
                detail = f"{run_date} ({age_workdays} Werktage hinterher)"

            # Hohe Fehlerrate → mindestens yellow
            if total and success < total * 0.9 and status == "green":
                status = "yellow"
                detail = f"{run_date} · nur {success}/{total} (<90%) zugestellt"

            # Frist: werktags ab 10:00 Berliner Zeit muss der heutige Live-Lauf da sein (Timer 07:30)
            if frist_rot:
                status = "red"
                detail = f"kein Live-Versand heute bis 10:00 Berlin (letzter: {run_date})"

            checks.append({
                "name": "Daily Newsletter",
                "status": status,
                "detail": detail,
                "value": run_date or "—",
            })
            downgrade(status)
    except Exception as e:
        checks.append({
            "name": "Daily Newsletter",
            "status": "red",
            "detail": f"Query-Fehler: {str(e)[:100]}",
            "value": "ERR",
        })
        downgrade("red")

    # ── Check 6: Stress-Score-Lauf (SPY) — Aktualität UND Methodennachweis ──────────
    # Liest den jüngsten veröffentlichten Lauf aus stress_scores und rechnet den letzten Wert unabhängig aus den
    # Kursen nach (shared/stress_score.py). Eine Zeile einer anderen Methode fällt so auf, auch wenn Wertebereich
    # und Farbe zufällig passen (Plan 2026-10-09, W3/E5 aus Runde 2).
    # Die Mail nennt nur den Prüfbefund, NIE die Marktfarbe (Nutzerentscheidung 2026-10-09: keine Ampel in Mails).
    _name6 = "Stress-Score-Lauf (SPY)"
    try:
        from shared import stress_score
        lauf = stress_score.letzter_fertiger_lauf(client, "SPY")
        if not lauf:
            checks.append({"name": _name6, "status": "red", "detail": "kein veröffentlichter Lauf", "value": "—"})
            downgrade("red")
        else:
            letzte = (client.table("stress_scores").select("date,score,s,ampel").eq("lauf_id", lauf["lauf_id"])
                      .order("date", desc=True).limit(1).execute().data) or []
            daten, closes, _ = stress_score.lade_kurse("SPY", client)
            last_date_str = letzte[0]["date"] if letzte else "—"
            # Nachrechnung bis zum gespeicherten Datum: während der US-Handelszeit trägt `prices` schon eine
            # Intraday-Zeile von heute (der GitHub-Cron 05:00 UTC startete z. B. am 24.11. erst 15:29 UTC).
            # Ob der Lauf aktuell ist, entscheidet getrennt das Alter in NYSE-Sitzungen.
            neu = stress_score.stress_bis(daten, closes, last_date_str) if letzte else {}
            last_d = datetime.strptime(last_date_str, "%Y-%m-%d").date() if letzte else None
            if not letzte:
                status, detail = "red", "Lauf ohne Zeilen"
            elif (last_date_str != neu.get("date") or neu.get("score") is None
                  or abs(float(letzte[0]["score"]) - neu["score"]) > 1e-9
                  or abs(float(letzte[0]["s"]) - neu["s"]) > 1e-9 or letzte[0]["ampel"] != neu["ampel"]):
                status = "red"
                detail = (f"Gespeicherter Wert {last_date_str} weicht von der Nachrechnung ab "
                          f"(nachgerechnet für {neu.get('date')}) — Lauf prüfen")
            else:
                status, detail = kursstand_stress(last_d, now_utc)
                if status == "green":
                    detail += ", nachgerechnet gleich"
            checks.append({"name": _name6, "status": status, "detail": detail, "value": last_date_str})
            downgrade(status)
    except Exception as e:
        checks.append({"name": _name6, "status": "red", "detail": f"Fehler: {str(e)[:100]}", "value": "ERR"})
        downgrade("red")

    # ── Check 7: Basisabweichungen in prices (letzte 45 Tage, alle Ticker) ──────────────────────────────────────
    # Schlusskurs-Sprung passt nicht zum gespeicherten log_return → Kursbasis gewechselt (ETHA 2026-09-30, Faktor 3).
    # Nur Meldung, keine Reparatur (shared/basisabweichung.py). Nichts geprüft gilt als ungeprüft, nicht als grün.
    _name7 = "Kursbasis (Basisabweichungen)"
    try:
        from shared.basisabweichung import basisabweichungen
        ab = (today_utc - timedelta(days=45)).isoformat()
        zeilen7, off = [], 0
        while True:
            teil = (client.table("prices").select("ticker,date,close,log_return").gte("date", ab)
                    .order("ticker").order("date").range(off, off + 999).execute().data)
            if teil is None:      # keine Liste = keine Antwort; nicht als Seitenende werten (sonst Teilprüfung grün)
                raise RuntimeError(f"Seite ab {off} ohne Daten")
            zeilen7 += teil
            if len(teil) < 1000:
                break
            off += 1000
        erg7 = basisabweichungen(zeilen7)
        _ueber7 = erg7["ohne_return"] + erg7["ungueltiger_kurs"]
        _ueber7_txt = (f"{erg7['ohne_return']} ohne log_return, {erg7['ungueltiger_kurs']} mit ungültigem Kurs")
        if erg7["paare"] == 0:
            status, detail = "yellow", "ungeprüft — keine Kurszeilen gelesen"
        elif erg7["geprueft"] == 0:
            status, detail = "yellow", f"ungeprüft — kein Kurspaar vergleichbar ({_ueber7_txt})"
        elif erg7["treffer"]:
            status = "yellow"
            detail = "; ".join(f"{t['ticker']} {t['datum']} ×{t['basissprung']}" for t in erg7["treffer"][:5])
            detail += (f" (+{len(erg7['treffer']) - 5} weitere)" if len(erg7["treffer"]) > 5 else "")
            detail += " — Renditen aus Schlusskursen dort falsch; prices prüfen"
            if _ueber7:
                detail += f" · unvollständig: {_ueber7_txt}"
        elif _ueber7:
            status, detail = "yellow", (f"unvollständig — {erg7['geprueft']} von {erg7['paare']} Kurspaaren geprüft, "
                                        f"ohne Abweichung; übersprungen: {_ueber7_txt}")
        else:
            status, detail = "green", f"{erg7['geprueft']} Kurspaare geprüft, ohne Abweichung"
        checks.append({"name": _name7, "status": status, "detail": detail, "value": str(len(erg7["treffer"]))})
        downgrade(status)
    except Exception as e:
        checks.append({"name": _name7, "status": "yellow", "detail": f"ungeprüft — Fehler: {str(e)[:100]}",
                       "value": "ERR"})
        downgrade("yellow")

    return {
        "overall_status": overall_status,
        "checks": checks,
        "report_time": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "report_date": today_utc.strftime("%Y-%m-%d"),
    }


OPTIONS_DATEIEN = ("options_skew.json", "options_skew_history.json", "gex_summary.json", "key_levels.json",
                   "iv_surface.json", "options_flow.json")
DATEN_URL = "https://seasonalpha.ai/landing/data/"


def _http_status(url: str) -> int:
    import requests
    return requests.head(url, timeout=15, headers={"Accept-Encoding": "gzip"}, allow_redirects=False).status_code


def _http_auslieferung(dateien, abruf=_http_status, basis: str = DATEN_URL) -> tuple[str, str]:
    """Liefert nginx die Dateien aus? 200 je Datei = grün; ein anderer Status = rot (Datei da, aber nicht abrufbar);
    Netzfehler = gelb (ungeprüft ist nicht bestanden, aber kein Befund über die Datei)."""
    schlecht, ungeprueft = [], []
    for f in dateien:
        try:
            code = abruf(basis + f)
        except Exception as e:                      # noqa: BLE001 — jeder Netzfehler heißt „nicht geprüft“
            ungeprueft.append(f"{f} ({type(e).__name__})")
            continue
        if code != 200:
            schlecht.append(f"{f} HTTP {code}")
    if schlecht:
        return "red", "nicht auslieferbar: " + ", ".join(schlecht) + (f" · ungeprüft: {', '.join(ungeprueft)}" if ungeprueft else "")
    if ungeprueft:
        return "yellow", "ungeprüft: " + ", ".join(ungeprueft)
    return "green", f"{len(dateien)} Dateien HTTP 200"


def _session_frische(datum, erwartet: date) -> tuple[str, str]:
    """Frische einer Options-Ausgabe in SESSIONS gegen die erwartete Session (letzte abgeschlossene NYSE-Session):
    aktuelle Session grün, eine dahinter gelb (= am Morgen nach einem ausgefallenen Cron-Lauf), zwei und mehr rot.
    Ein Datum nach der erwarteten Session oder an einem Nicht-Handelstag ist ein kaputter Stempel → rot."""
    from shared.exchange_holidays import is_trading_day as _itd
    try:
        from shared.skew_rang import datum_gueltig as _dg   # genau YYYY-MM-DD (kein ISO-Wochendatum)
        d = date.fromisoformat(datum) if _dg(datum) else None
    except ValueError:
        d = None
    if d is None:
        return "red", "ohne Session"
    if d > erwartet:
        return "red", f"Datum nach der erwarteten Session {erwartet}"
    if not _itd(d, "NYSE"):
        return "red", "Datum ist kein Handelstag"
    rueck = (sum(1 for k in range(1, (erwartet - d).days + 1) if _itd(d + timedelta(days=k), "NYSE"))
             if erwartet > d else 0)
    if rueck == 0:
        return "green", "aktuelle Session"
    return ("yellow" if rueck == 1 else "red"), f"{rueck} Session(s) hinter {erwartet}"


def _options_bewertung(jd: dict, erwartet: date, abdeckung: tuple[str, str]) -> tuple[str, str]:
    """Options-Datei (Skew, Key Levels, IV-Surface, Flow): schlechter aus Abdeckung und Session-Frische. Ohne
    `session` (Altdatei) zählt der Laufstempel `generated`, mindestens gelb."""
    rang = {"green": 0, "yellow": 1, "red": 2}
    if jd.get("session"):
        s_status, s_txt = _session_frische(jd.get("session"), erwartet)
        stempel = jd.get("session")
    else:
        s_status, s_txt = _session_frische(jd.get("generated"), erwartet)
        s_status = max(s_status, "yellow", key=rang.get)
        s_txt += ", ohne Session-Stempel"
        stempel = jd.get("generated")
    a_status, a_txt = abdeckung
    return max(a_status, s_status, key=rang.get), f"{stempel} · {a_txt} · {s_txt}"


def _gex_bewertung(gd: dict, erwartet: date) -> tuple[str, str]:
    """Health-Bewertung von gex_summary.json (Plan v4 B2): Frische in SESSIONS gegen die erwartete Session, dazu die
    bisherige Abdeckung. Status = schlechter aus beiden — eine aktuelle Session hebt keine rote Abdeckung auf, ein alter
    Stempel (Lauftag) ist mindestens gelb und verbessert nie ein Rot."""
    rang = {"green": 0, "yellow": 1, "red": 2}
    gdate = gd.get("date"); gtk = gd.get("tickers", []) or []
    wflip = sum(1 for t in gtk if t.get("zero_gamma"))
    s_status, s_txt = _session_frische(gdate, erwartet)
    if s_txt == "ohne Session":
        s_txt = "ohne Datum"
    if gd.get("stempel_art") != "session":
        s_status = max(s_status, "yellow", key=rang.get)
        s_txt += ", alter Stempel (Lauftag)"
    if len(gtk) < 5:
        a_status, a_txt = "red", f"{len(gtk)} Ticker"
    elif wflip < len(gtk) * 0.6:
        a_status, a_txt = "yellow", f"{len(gtk)} Ticker, {wflip} mit Zero-Gamma-Flip"
    else:
        a_status, a_txt = "green", f"{len(gtk)} Ticker (Flip/Walls)"
    return max(a_status, s_status, key=rang.get), f"{gdate} · {a_txt} · {s_txt}"


def _load_template():
    try:
        from jinja2 import Environment, FileSystemLoader, select_autoescape
    except ImportError:
        raise RuntimeError("Jinja2 fehlt — py -m pip install jinja2")
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    return env.get_template(TEMPLATE_NAME)


def render_email(context: dict) -> tuple[str, str]:
    tpl = _load_template()
    html = tpl.render(**context)
    icon = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(context["overall_status"], "⚪")
    subject = f"{icon} SeasonAlpha Health — {context['report_date']}"
    return subject, html


def briefing_frist(client, now_utc, alarm) -> int:
    """Fristprüfung des Daily Briefings (sa-briefing-frist.timer, Mo–Fr 10:15 Berlin): werktags nach 10:00 ohne
    Live-Lauf von heute → `alarm(text)` und Exit 1. Sonst still Exit 0. Der tägliche Health-Lauf (05:00 UTC) liegt
    VOR der Frist und kann sie nicht prüfen (Codex R2)."""
    resp = (client.table("refresh_log").select("missing_details,created_at")
            .eq("run_type", "daily_newsletter").order("created_at", desc=True).limit(30).execute())
    live = [r for r in (resp.data or []) if _newsletter_modus(r) == "live"]
    if not _newsletter_frist_verpasst(live, now_utc):
        print("[health] Briefing-Frist: Live-Versand von heute vorhanden (oder keine Frist)")
        return 0
    letzter = live[0].get("created_at") if live else "—"
    alarm("Daily Morning Briefing: bis 10:00 Berliner Zeit kein Live-Versand von heute (letzter Live-Lauf: %s). "
          "Prüfen: journalctl -u sa-daily-briefing.service, logs/versand/." % letzter)
    print("[health] Briefing-Frist VERPASST — Alarm gesendet")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="SeasonAlpha Daily Health Check")
    parser.add_argument("--dry-run", action="store_true",
                        help="HTML auf Disk schreiben, kein Versand")
    parser.add_argument("--to", type=str, help="Einzelner Empfanger")
    parser.add_argument("--briefing-frist", action="store_true",
                        help="Nur die 10-Uhr-Frist des Daily Briefings prüfen, bei Verstoß Admin-Alarm")
    args = parser.parse_args()

    if args.briefing_frist:
        from shared.supabase_client import get_client
        from shared.email_brevo import send_admin_alert
        return briefing_frist(get_client(), datetime.now(timezone.utc), send_admin_alert)

    from shared.logger import app_logger

    app_logger.info("[health] Starting daily health check")
    t_start = time.time()

    context = collect_health_data()
    subject, html = render_email(context)

    print(f"[health] Overall status: {context['overall_status']}")
    for c in context["checks"]:
        print(f"  [{c['status'].upper():6s}] {c['name']:25s} {c['detail']}")

    if args.dry_run:
        with open(DRY_RUN_OUTPUT_FILE, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"[DRY-RUN] {subject}")
        print(f"[DRY-RUN] HTML: {DRY_RUN_OUTPUT_FILE}")
        return 0

    recipient = args.to or os.environ.get("ADMIN_EMAIL", "heiko.seibel@gmail.com")
    print(f"[health] Sending to: {recipient}")

    from shared.email_brevo import send_html
    ok = send_html(recipient, subject, html)

    elapsed = time.time() - t_start
    print(f"[health] Done in {elapsed:.1f}s: {'OK' if ok else 'FAILED'}")
    app_logger.info(f"[health] Done in {elapsed:.1f}s: sent={ok}")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
