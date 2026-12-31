#!/usr/bin/env python3
"""
SeasonAlpha — Intraday Price Refresh

Lightweight-Script fuer unterta¨gige Kurs-Updates.
Laedt nur Preise herunter (keine KI-Scores, TDOM, Monthly Stats).
Laeuft stuendlich um :17 UTC per systemd-Timer auf dem VPS
(deploy/systemd/sa-intraday.timer) und entscheidet
anhand der aktuellen UTC-Zeit, welche Ticker-Gruppen aktualisiert werden.

Nutzung:
    python scripts/intraday_refresh.py              # Normaler Lauf
    python scripts/intraday_refresh.py --dry-run    # Nur anzeigen, nichts laden
    python scripts/intraday_refresh.py --group eu   # Nur eine Gruppe

Exit-Code: 0 ok, 1 gescheitert (refresh_log nicht geschrieben oder zu viele
Ticker ausgefallen, siehe fehlschlag()), 2 unbekannte Gruppe.
"""

import sys
import os
import pathlib
import time
from datetime import datetime, timedelta, timezone

# ── Projekt-Setup ────────────────────────────────────────────────────────────

if __name__ != "__main__":   # Produktionssperre auch beim Import (shared/produktionssperre.py)
    from shared.produktionssperre import modul_sperre
    modul_sperre("intraday_refresh")

try:
    _project_dir = str(pathlib.Path(__file__).resolve().parent.parent)
except NameError:
    _project_dir = os.getcwd()
if _project_dir not in sys.path:
    sys.path.insert(0, _project_dir)

import numpy as np
from shared.yahoo_downloader import download_data
from shared.symbols import SYMBOLS

# ── Ticker-Gruppen ───────────────────────────────────────────────────────────

EU_CATEGORIES = {"EU-Index", "EU-Aktie"}
US_CATEGORIES = {"US-Index", "US-ETF", "US-Aktie", "Rohstoff", "Futures",
                 "Anleihen", "Emerging Markets", "Volatility"}
ASIA_CATEGORIES = {"Asien-Index"}
FX_CATEGORIES = {"FX"}
CRYPTO_CATEGORIES = {"Krypto"}

TICKERS_EU = [t for t, v in SYMBOLS.items() if v["kategorie"] in EU_CATEGORIES]
TICKERS_US = [t for t, v in SYMBOLS.items() if v["kategorie"] in US_CATEGORIES]
TICKERS_ASIA = [t for t, v in SYMBOLS.items() if v["kategorie"] in ASIA_CATEGORIES]
TICKERS_FX = [t for t, v in SYMBOLS.items() if v["kategorie"] in FX_CATEGORIES]
TICKERS_CRYPTO = [t for t, v in SYMBOLS.items() if v["kategorie"] in CRYPTO_CATEGORIES]

# ── Handelszeiten als Zeitfenster (UTC) ──────────────────────────────────────
# Statt fester Slots: Wenn die Boerse OFFEN ist, wird geladen.
# Jeder Cron-Run der ins Fenster faellt, aktualisiert die Gruppe.
# MESZ = UTC + 2 (Sommerzeit), MEZ = UTC + 1 (Winterzeit)

def _hm(h, m=0):
    """Stunde:Minute → Minuten seit Mitternacht."""
    return h * 60 + m

# Zeitfenster: (start_utc, end_utc) — waehrend dieser Zeit wird geladen
GROUPS = {
    "eu":     {"tickers": TICKERS_EU,     "open": _hm(7, 0),  "close": _hm(16, 0),  "weekdays_only": True},
    "us":     {"tickers": TICKERS_US,     "open": _hm(13, 30), "close": _hm(21, 0),  "weekdays_only": True},
    "asia":   {"tickers": TICKERS_ASIA,   "open": _hm(0, 0),  "close": _hm(8, 0),   "weekdays_only": True},
    "fx":     {"tickers": TICKERS_FX,     "open": _hm(6, 0),  "close": _hm(20, 0),  "weekdays_only": True},
    "crypto": {"tickers": TICKERS_CRYPTO, "open": _hm(0, 0),  "close": _hm(23, 59), "weekdays_only": False},
}

# Laden und Schreiben sind getrennt (2026-12-31, Codex P1).
# Geladen werden zehn Tage: auf "5d" antwortete Yahoo bei allen zwölf Futures leer, und nach Feiertagen war die
# Devisenzeile, deren Schluss sich noch änderte, die erste des Downloads (keine Vorzeile, also keine neue Rendite).
# Geschrieben werden nur Zeilen der letzten SCHREIB_TAGE Kalendertage vor der jüngsten Kerze UND nur mit Rendite:
# und nie vor dem 7-Tage-Fenster des Nightly, sonst bliebe ein Fehler dort stehen; eine Zeile ohne
# Vorzeile bekäme einen neuen Schluss neben der alten Rendite. Fünf Tage reichen über Ostern (Do → Di).
# Grenze: die älteste geschriebene Rendite rechnet gegen Yahoos Vortagsschluss, nicht gegen den gespeicherten.
# Weil der Nightly alle diese Zeilen beim nächsten Lauf neu rechnet, kommt durch den Stundenlauf kein bleibender Fehler hinzu.
ZEITRAUM = "10d"
SCHREIB_TAGE = 5
NIGHTLY_TAGE = 7     # wie nightly_refresh.refresh_ticker_data


def _heute():
    return datetime.now(timezone.utc).date()


def schreibbeginn(juengste) -> str:
    """Erster Tag (ISO), den der Lauf schreiben darf. `juengste`: Datum der letzten Kerze."""
    # Ein Tag weniger als der Nightly: Krypto läuft auch nach ihm, und der nächste Nightly reicht einen Tag weniger zurück.
    return max(juengste - timedelta(days=SCHREIB_TAGE), _heute() - timedelta(days=NIGHTLY_TAGE - 1)).isoformat()

# ── Logik ────────────────────────────────────────────────────────────────────


def get_active_groups(now_utc=None, force_group=None):
    """Ermittelt welche Gruppen jetzt aktualisiert werden sollen.

    Einfache Logik: Liegt die aktuelle UTC-Zeit im Handelsfenster
    der Gruppe? Wenn ja → laden. Kein Slot-Matching, keine Toleranz.
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)

    if force_group:
        if force_group in GROUPS:
            return {force_group: GROUPS[force_group]}
        print(f"  [FEHLER] Unbekannte Gruppe: {force_group}")
        print(f"  Verfuegbar: {', '.join(GROUPS.keys())}")
        return {}

    now_minutes = now_utc.hour * 60 + now_utc.minute
    is_weekday = now_utc.weekday() < 5  # Mo=0, Fr=4

    active = {}
    for name, cfg in GROUPS.items():
        if cfg["weekdays_only"] and not is_weekday:
            continue
        if cfg["open"] <= now_minutes <= cfg["close"]:
            active[name] = cfg

    return active


def refresh_tickers(tickers, group_name, dry_run=False):
    """Laedt Kursdaten fuer eine Liste von Tickern und schreibt sie in Supabase."""
    import pandas as pd
    success = 0
    errors = []

    for i, ticker in enumerate(tickers, 1):
        if dry_run:
            print(f"    [{i:2d}/{len(tickers)}] {ticker} (dry-run)")
            success += 1
            continue

        try:
            t0 = time.time()
            df = download_data(ticker, period=ZEITRAUM)
            if df is None or df.empty:
                # Ein leerer Download ist kein Erfolg — frueher zaehlte er als solcher,
                # und ein Ausfall der Quelle sah im Monitoring wie ein gruener Lauf aus.
                errors.append(ticker)
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — FEHLER: leerer Download")
                continue
            # Geschlossene Börsentage VOR der Rendite verwerfen: an NYSE-Feiertagen liefert Yahoo tagsüber
            # einen Teilbalken (Futures, ^VIX), der später in den Folgetag wandert — als eigene Zeile zählte
            # seine Bewegung doppelt (NG=F 26.11.2026). Danach rechnet der Folgetag gegen die Vorsitzung.
            from shared.exchange_holidays import schliessungstage_im_download
            _zu = set(schliessungstage_im_download(ticker, [_i.strftime("%Y-%m-%d") for _i in df.index]))
            if _zu:
                df = df[[_i.strftime("%Y-%m-%d") not in _zu for _i in df.index]].copy()
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — Börse geschlossen, verworfen: {sorted(_zu)}")
            # log_return berechnen (ln(close_t / close_{t-1}))
            df["log_return"] = np.log(df["Close"] / df["Close"].shift(1))
            # Eine Sitzung, die Yahoo nicht mehr führt, die aber in `prices` steht, zählte sonst doppelt
            # (^STOXX50E 24.12.2026). Ladefehler → Ticker scheitert, es wird keine falsche Rendite geschrieben.
            from shared.sitzungsluecke import bereinige
            _start = schreibbeginn(df.index[-1].date())
            _ab = bereinige(ticker, df, relevant=lambda _t: _t >= _start)
            if _ab:
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — Sitzung fehlt im Download, Rendite bereinigt: {sorted(_ab)}")

            df = df[(df.index.strftime("%Y-%m-%d") >= _start) & df["log_return"].notna()].copy()
            if df.empty:
                errors.append(ticker)
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — FEHLER: keine aktuelle Zeile mit Vortag im Download")
                continue

            # TDOM/TDOY nach Börsenkalender für GENAU diese Zeilen (P2, Plan v7). Früher: letzte DB-Zeile
            # + Kalenderschritte über die heruntergeladenen Tage — eine Lücke zwischen DB-Stand und Download
            # verschob alles (SAP.DE 2026-09-07/08 beide (5,174)). Keine DB-Abfrage der Vorzeile mehr; alle
            # Nummern entstehen in einem Aufruf, also gibt es keine halb berechneten.
            try:
                from shared.exchange_holidays import tdom_tdoy_fuer_ticker
                _num = tdom_tdoy_fuer_ticker(ticker, [_i.strftime("%Y-%m-%d") for _i in df.index])
                df["tdom"] = [_t for _t, _ in _num]
                df["tdoy"] = [_y for _, _y in _num]
            except Exception as _e:
                # Früher still `pass`: die Zeile ging ohne Nummern raus und zählte als
                # Erfolg (Codex R4, A3). Kurse werden weiter geschrieben, der Lauf wird rot.
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — FEHLER TDOM/TDOY: {_e}")
                errors.append(ticker)
                KALENDER_FEHLER.append(ticker)

            # Preise in Supabase schreiben
            try:
                from shared.supabase_client import upsert_prices
                records = []
                for idx, row in df.iterrows():
                    rec = {
                        "ticker": ticker,
                        "date": idx.strftime("%Y-%m-%d") if hasattr(idx, 'strftime') else str(idx),
                        "close": round(float(row["Close"]), 4),
                        "source": "yahoo",
                    }
                    for col in ["Open", "High", "Low"]:
                        if col in row and pd.notna(row[col]):
                            rec[col.lower()] = round(float(row[col]), 4)
                    if "Volume" in row and pd.notna(row["Volume"]):
                        rec["volume"] = int(row["Volume"])
                    if "log_return" in row and pd.notna(row["log_return"]):
                        rec["log_return"] = round(float(row["log_return"]), 8)
                    if "tdoy" in row and pd.notna(row["tdoy"]):
                        rec["tdoy"] = int(row["tdoy"])
                    if "tdom" in row and pd.notna(row["tdom"]):
                        rec["tdom"] = int(row["tdom"])
                    records.append(rec)
                if records:
                    upsert_prices(records)
            except Exception as db_err:
                # Nicht geschrieben = nicht erfolgreich (frueher zaehlte das als Erfolg).
                errors.append(ticker)
                print(f"    [{i:2d}/{len(tickers)}] {ticker} — DB-Fehler: {db_err}")
                continue

            elapsed = time.time() - t0
            print(f"    [{i:2d}/{len(tickers)}] {ticker} — {elapsed:.1f}s ({len(df)} rows)")
            if ticker not in errors:   # ein TDOM/TDOY-Fehler oben ist kein Erfolg
                success += 1
        except Exception as e:
            errors.append(ticker)
            print(f"    [{i:2d}/{len(tickers)}] {ticker} — FEHLER: {e}")

    return success, errors


def main():
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    force_group = None

    for i, arg in enumerate(args):
        if arg == "--group" and i + 1 < len(args):
            force_group = args[i + 1]

    now_utc = datetime.now(timezone.utc)
    now_mesz = now_utc.hour + 2  # Vereinfacht (MESZ = UTC+2)

    print("=" * 60)
    print(f"  SeasonAlpha — Intraday Price Refresh")
    print(f"  {now_utc.strftime('%Y-%m-%d %H:%M UTC')} (ca. {now_mesz}:xx MESZ)")
    if dry_run:
        print("  ** DRY RUN — keine Downloads **")
    print("=" * 60)

    active = get_active_groups(now_utc, force_group)

    if not active and force_group:
        return 2  # unbekannte Gruppe, die Meldung kam aus get_active_groups
    if not active:
        print("\n  Keine Gruppe aktiv zu dieser Zeit.")
        print(f"  Wochentag: {'ja' if now_utc.weekday() < 5 else 'nein (Wochenende)'}")
        print(f"  UTC-Minute: {now_utc.hour * 60 + now_utc.minute}")
        return 0

    total_success = 0
    total_errors = []
    t_start = time.time()

    for name, cfg in active.items():
        tickers = cfg["tickers"]
        print(f"\n  [{name.upper()}] {len(tickers)} Ticker")
        s, e = refresh_tickers(tickers, name, dry_run)
        total_success += s
        total_errors.extend(e)

    elapsed = time.time() - t_start
    print(f"\n{'=' * 60}")
    print(f"  Fertig! {total_success} Ticker in {elapsed:.1f}s")
    if total_errors:
        print(f"  Fehler bei: {', '.join(total_errors)}")
    print("=" * 60)

    # Log-Eintrag fuer Health-Monitoring (refresh_log mit run_type='intraday')
    # Damit daily_health_check.py die Intraday-Coverage der letzten 24h zaehlen kann.
    if not dry_run:
        try:
            from shared.supabase_client import get_client
            import json as _json
            total_tickers = sum(len(cfg["tickers"]) for cfg in active.values())
            get_client().table("refresh_log").insert({
                "run_date": now_utc.strftime("%Y-%m-%d"),
                "run_type": "intraday",
                "tickers_total": total_tickers,
                "tickers_success": total_success,
                "tickers_missing": len(total_errors),
                "missing_details": "{}",
                "auto_fixed": 0,
                "duration_seconds": round(elapsed, 1),
                "errors": _json.dumps(total_errors[:20]),
            }).execute()
        except Exception as e:
            print(f"[intraday] refresh_log insert failed: {e}")
            # Ohne Log-Zeile sieht der Health-Check den Lauf nicht — das ist ein
            # Fehler, kein Erfolg. Exit != 0 macht ihn im systemd-Journal sichtbar.
            return 1

    total_tickers = sum(len(cfg["tickers"]) for cfg in active.values())
    if KALENDER_FEHLER:
        # Ein Kalender-/Zuordnungsfehler ist kein Yahoo-Aussetzer: er wiederholt sich jede
        # Stunde und fällt nie unter die Toleranz auf (Codex Paket 3, Befund 1).
        print(f"[intraday] TDOM/TDOY nicht berechenbar für {', '.join(KALENDER_FEHLER)} "
              f"— Lauf gilt als gescheitert")
        return 1
    if fehlschlag(total_tickers, len(total_errors)):
        print(f"[intraday] {len(total_errors)}/{total_tickers} Ticker fehlgeschlagen "
              f"— Lauf gilt als gescheitert")
        return 1
    return 0


# Ticker, deren TDOM/TDOY nicht berechnet werden konnte (Kalender-/Zuordnungsfehler).
# Unabhängig von der Ausfalltoleranz in fehlschlag(): jeder Eintrag macht den Lauf rot.
KALENDER_FEHLER: list[str] = []


def fehlschlag(total: int, fehler: int) -> bool:
    """Ab wann ein Lauf als gescheitert gilt.

    Einzelne Yahoo-Aussetzer sind Alltag und sollen nicht jede Stunde einen
    Fehlalarm ausloesen; faellt dagegen mehr als ein Zehntel (mindestens drei)
    aus, ist die Quelle oder die DB gestoert.
    """
    return fehler > max(2, total // 10)


if __name__ == "__main__":
    # Produktionssperre (shared/produktionssperre.py): während einer Kalender-Aktivierung Exit 75
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
    from shared.produktionssperre import produktion
    with produktion("intraday_refresh"):
        sys.exit(main())
