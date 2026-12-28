"""
scripts/nightly_refresh.py — Nightly DB Refresh
=================================================
Berechnet Market Calendar + KI Scores + Scanner Results + TDoM Stats
und speichert alles in Supabase.

Aufruf: py -m scripts.nightly_refresh
Oder:   py scripts/nightly_refresh.py
"""

import sys
import os
import pathlib
import time
from datetime import date, timedelta

if __name__ != "__main__":   # Produktionssperre auch beim Import (shared/produktionssperre.py)
    from shared.produktionssperre import modul_sperre
    modul_sperre("nightly_refresh")

# Projekt-Root in sys.path
_project_dir = str(pathlib.Path(__file__).resolve().parent.parent)
if _project_dir not in sys.path:
    sys.path.insert(0, _project_dir)

import pandas as pd
from shared.logger import app_logger

# Umgebung der Kind-Skripte (Phasen F-I), festgehalten VOR der ersten Phase.
# Grund (2026-09-29): ein Zugriff auf `st.secrets` (shared/cpi_data.py, Phase A2)
# kopierte die Eintraege einer veralteten .streamlit/secrets.toml in os.environ,
# darunter eine alte SUPABASE_URL. Der Hauptprozess arbeitete mit seinem schon
# gebauten Client weiter, jedes Kind erbte die alte Adresse und scheiterte an DNS —
# Weekly Newsletter und Polymarket-Snapshot liefen deshalb nie (20/20 Sonntage).
_KIND_UMGEBUNG = dict(os.environ)

# Phasen, deren Kind-Skript gescheitert ist. Nicht leer -> Exit 1, damit der
# Ausfall im systemd-Journal/`systemctl --failed` sichtbar wird statt als
# gruener Lauf durchzugehen.
_FEHLGESCHLAGEN: list[str] = []


def refresh_calendar():
    """Phase A: Market Calendar sync."""
    from shared.market_calendar import sync_calendar

    current_year = date.today().year
    count = sync_calendar(current_year, current_year + 2)
    app_logger.info(f"nightly_refresh: Calendar synced — {count} events")
    return count


def refresh_ticker_data(tickers: list[str], years_back: int = 20, quick_mode: bool = True):
    """Phase B: Ticker-Daten berechnen und cachen."""
    from shared.yahoo_downloader import download_data, preprocess
    from shared.calculations import build_year_data, calculate_seasonal_average
    from shared.cache_manager import (
        get_or_compute_monthly_stats,
        get_or_compute_tdom_stats,
        get_or_compute_tdoy_stats,
    )
    from shared import saison_score_betrieb as _saison
    from shared.supabase_client import get_client as _get_client

    current_year = date.today().year
    start_year = current_year - years_back
    scanner_results = []
    saison_fehler: list[str] = []
    ticker_fehler: list[str] = []     # alles im Tickerpfad, was den Lauf rot machen muss (Codex D3/D4 R1 Befund 4)
    today_str = date.today().strftime("%Y-%m-%d")

    for i, ticker in enumerate(tickers):
        try:
            t0 = time.time()

            # Download + Preprocess
            raw_df = download_data(ticker, period="max")
            if raw_df is None or raw_df.empty:
                ticker_fehler.append(f"{ticker}: keine Kursdaten geladen")
                app_logger.error(f"nightly_refresh: {ticker} — keine Daten")
                continue

            # Geschlossene NYSE-Tage VOR preprocess (also vor log_return) verwerfen: Yahoo führt für ^VIX an
            # US-Feiertagen eine Tagesbar, die sonst als Zeile geschrieben wird (2026-12-01, wie Intraday).
            from shared.exchange_holidays import schliessungstage_im_download
            _zu = set(schliessungstage_im_download(ticker, [_i.strftime("%Y-%m-%d") for _i in raw_df.index]))
            if _zu:
                raw_df = raw_df[[_i.strftime("%Y-%m-%d") not in _zu for _i in raw_df.index]]

            df = preprocess(raw_df)
            if df is None or df.empty:
                ticker_fehler.append(f"{ticker}: Vorverarbeitung leer")
                continue

            # Preise in Supabase schreiben (letzte 7 Tage — historische Daten bleiben unverändert)
            # 7 statt 5 Tage: Feiertags-Konstellationen (z.B. 1. Mai + Wochenende) abfangen
            try:
                from shared.supabase_client import upsert_prices
                from shared.exchange_holidays import tdom_tdoy_fuer_ticker
                _cutoff = (date.today() - __import__('datetime').timedelta(days=7)).strftime("%Y-%m-%d")
                # Sitzung fehlt bei Yahoo, steht aber in `prices` (^STOXX50E 24.12.2026): Rendite der nächsten Zeile
                # bereinigen. 15 Zeilen, damit auch die Lücke vor der ersten geschriebenen Zeile sichtbar ist.
                # Bewertet werden nur Lücken vor Zeilen, die unten geschrieben werden (Codex B7).
                from shared.sitzungsluecke import bereinige
                _recent = df.tail(15).copy()
                _ab = bereinige(ticker, _recent, relevant=lambda _t: _t >= _cutoff)
                if _ab:
                    app_logger.warning(f"nightly_refresh: {ticker} — Sitzung fehlt im Download, Rendite bereinigt: {sorted(_ab)}")
                _recent = _recent[_recent.index >= _cutoff]
                # TDOM/TDOY nach Börsenkalender für GENAU diese Zeilen (P2). Früher kamen sie aus preprocess():
                # ein Yahoo-Download hat keine Spalte → cumcount → jede Nacht neue Drift (SAP.DE 2026-09-07/08
                # beide (5,174)). Kann der Kalender nicht rechnen, gehen die Kurse ohne Nummern raus, und der
                # Ticker zählt als Fehler (Lauf rot).
                _iso = [_i.strftime("%Y-%m-%d") for _i in _recent.index]
                try:
                    _nummern = dict(zip(_iso, tdom_tdoy_fuer_ticker(ticker, _iso)))
                except ValueError as _ne:
                    _nummern = {}
                    ticker_fehler.append(f"{ticker}: TDOM/TDOY {str(_ne)[:100]}")
                _price_records = []
                for _idx, _row in _recent.iterrows():
                    _rec = {
                        "ticker": ticker,
                        "date": _idx.strftime("%Y-%m-%d") if hasattr(_idx, 'strftime') else str(_idx),
                        "close": round(float(_row["Close"]), 4),
                        "source": "yahoo",
                    }
                    for _col in ["Open", "High", "Low"]:
                        if _col in _row and pd.notna(_row[_col]):
                            _rec[_col.lower()] = round(float(_row[_col]), 4)
                    if "Volume" in _row and pd.notna(_row["Volume"]):
                        _rec["volume"] = int(_row["Volume"])
                    if "log_return" in _row and pd.notna(_row["log_return"]):
                        _rec["log_return"] = round(float(_row["log_return"]), 8)
                    if _rec["date"] in _nummern:
                        _rec["tdom"], _rec["tdoy"] = _nummern[_rec["date"]]
                    _price_records.append(_rec)
                if _price_records:
                    upsert_prices(_price_records)
            except Exception as _pe:
                # Ohne frische Kurse würde der Saison-Score aus alten Supabase-Kursen einen heutigen Eintrag schreiben
                # → Ticker als Fehler zählen und überspringen (Codex D3/D4 R1 Befund 4)
                ticker_fehler.append(f"{ticker}: Kurs-Upsert {str(_pe)[:100]}")
                app_logger.error(f"nightly_refresh: {ticker} price upsert failed: {_pe}")
                continue

            # Monthly Stats — ein Schreibfehler zählt als Fehler, die übrigen Schritte des Tickers laufen weiter
            # (bis 2026-10-11 still verschluckt: NaN in std_dev, CRWV/SNDK ohne monthly_stats, DB-Audit rot)
            try:
                get_or_compute_monthly_stats(ticker, df, years_back, schreibfehler_werfen=True)
            except Exception as _me:  # noqa: BLE001
                ticker_fehler.append(f"{ticker}: monthly_stats {str(_me)[:100]}")

            # Saison-Score (shared/saison_score.py, Nachfolger des KI-Score): aus den Supabase-Kursen — dieselbe Quelle
            # wie die Seiten, nachdem oben die letzten 7 Tage geschrieben wurden. Lade-/Schreibfehler werden gezählt
            # und machen den Nightly rot; ein nicht berechenbarer Ticker ist KEIN Fehler, sondern eine Zeile mit Grund.
            try:
                _e = _saison.fuer_ticker(ticker, client_factory=_get_client)
                for _ab in _saison.schreibe(_get_client(), [_saison.scanner_zeile(_e, ticker, today_str)],
                                            [_saison.protokoll_zeile(_e, ticker)]):
                    app_logger.warning(f"nightly_refresh: Saison-Protokoll weicht ab (erster Eintrag bleibt): {_ab}")
                if _e["status"] == "ok":
                    scanner_results.append(ticker)
            except Exception as _se:  # noqa: BLE001
                saison_fehler.append(f"{ticker}: {str(_se)[:120]}")
                app_logger.error(f"nightly_refresh: Saison-Score {ticker}: {_se}")

            # TDoM/TDoY Stats (alle 4 Strategien, forward) — Daily-Newsletter Multi-Window-Score. Ein Schreibfehler
            # zählt wie bei monthly_stats (bis 2026-11-15 verschluckt: Statistik still alt, Lauf grün)
            for strategy in ["open_to_close", "open_to_next_open", "open_to_next_close", "close_to_next_close"]:
                for _art, _fn in (("tdom_stats", get_or_compute_tdom_stats), ("tdoy_stats", get_or_compute_tdoy_stats)):
                    try:
                        _fn(ticker, df, strategy=strategy, direction="forward", schreibfehler_werfen=True)
                    except Exception as _te:  # noqa: BLE001
                        ticker_fehler.append(f"{ticker}: {_art} {strategy} {str(_te)[:80]}")

            elapsed = time.time() - t0
            app_logger.info(
                f"nightly_refresh: [{i+1}/{len(tickers)}] {ticker} — {elapsed:.1f}s"
            )

        except Exception as e:
            ticker_fehler.append(f"{ticker}: {str(e)[:120]}")
            app_logger.error(f"nightly_refresh: {ticker} — Fehler: {e}")
            continue

    app_logger.info(f"nightly_refresh: Saison-Score — {len(scanner_results)} berechnet, {len(saison_fehler)} Fehler")
    if saison_fehler:
        _FEHLGESCHLAGEN.append(f"Saison-Score ({len(saison_fehler)} Lade-/Schreibfehler, z. B. {saison_fehler[0]})")
    if ticker_fehler:
        _FEHLGESCHLAGEN.append(f"Ticker-Refresh ({len(ticker_fehler)} Fehler, z. B. {ticker_fehler[0]})")
    return len(scanner_results)


def heartbeat():
    """Phase Z: Supabase Heartbeat — verhindert Free-Tier Pausing."""
    from shared.supabase_client import get_client
    from datetime import datetime, timezone

    client = get_client()

    # 1) Einfacher DB-Ping via RPC oder direkten SELECT
    try:
        client.table("market_events").select("id").limit(1).execute()
    except Exception:
        pass  # Tabelle existiert evtl. nicht — egal, der Request zählt

    # 2) Heartbeat-Eintrag in app_logs schreiben (echte Write-Aktivität)
    try:
        _now_utc = datetime.now(timezone.utc).isoformat()
        client.table("app_logs").insert({
            "level": "info",
            "message": f"nightly_heartbeat: alive — {_now_utc}",
            "created_at": _now_utc,
        }).execute()
        app_logger.info("nightly_refresh: Supabase heartbeat OK")
        print("Heartbeat: Supabase pinged")
    except Exception as e:
        # Fallback: Mindestens der SELECT oben war ein API-Call
        app_logger.info(f"nightly_refresh: Heartbeat write failed ({e}), SELECT sent")
        print(f"Heartbeat: SELECT sent (write failed: {e})")


def fuelle_fehlende_renditen(tickers: list[str]) -> dict:
    """Phase D: fehlende log_return der letzten 14 Tage füllen, je Ticker (kein Scan über die ganze Tabelle).

    Eine Regel für alle Nachträge (shared.sitzungsluecke.nachtrag): trägt die Folgezeile noch die Mehrtagesrendite
    (Phase C hat den Tag eben erst eingefügt), wird sie aufgeteilt. Früher bekam nur der neue Tag seine Rendite,
    seine Bewegung zählte doppelt (Codex B1). Gerechnet wird mit den Schlüssen EINES frischen Downloads.
    Rückgabe {"null": n, "gefuellt": n, "fehler": [...], "ungeklaert": [...]}.
    """
    from shared.sitzungsluecke import fuelle_null_renditen, lade_frisch
    from shared.supabase_client import get_client

    client = get_client()
    cutoff = (date.today() - timedelta(days=14)).strftime("%Y-%m-%d")
    erg = {"null": 0, "gefuellt": 0, "fehler": [], "ungeklaert": []}
    for ticker in tickers:
        try:
            null_rows = (client.table("prices").select("date").eq("ticker", ticker).gte("date", cutoff)
                         .is_("log_return", "null").order("date").execute().data) or []
            erg["null"] += len(null_rows)
            if null_rows:
                e = fuelle_null_renditen(ticker, lambda t=ticker: lade_frisch(t, "1mo"), null_rows[0]["date"], client)
                erg["gefuellt"] += e["gefuellt"]
                if e["aufgeteilt"]:
                    print(f"Backfill log_return: {ticker} Folgerendite aufgeteilt {e['aufgeteilt']}")
                erg["ungeklaert"] += [f"{ticker} {t}" for t in e["ungeklaert"]]
        except Exception as qe:  # noqa: BLE001
            erg["fehler"].append(f"{ticker}: {str(qe)[:80]}")  # einzelner Ticker → weiter, aber gezählt
    return erg


def health_check(tickers: list[str]) -> dict:
    """Phase C: fehlende Handelstage der letzten 7 Tage finden und nachladen.

    Eigene Funktion seit 2026-10-10, damit der Wächter sie offline mit Stubs ausführen kann
    (scripts/verify_kalender_fehlerweitergabe.py). Ein Ticker, der nicht geprüft werden
    konnte, zählt nie als vollständig: er landet in `ungeprueft` und in `gescheitert`.
    """
    missing_total = 0
    auto_fixed = 0
    missing_details = {}
    health_errors = []
    health_ungeprueft: set[str] = set()
    gescheitert: list[str] = []
    try:
        from shared.supabase_client import get_client, upsert_prices
        from shared.exchange_holidays import is_trading_day, tdom_tdoy_fuer_ticker
        from shared.symbols import get_exchange_for_holidays
        from shared.yahoo_downloader import download_data as yahoo_download

        client = get_client()
        check_start = date.today() - __import__('datetime').timedelta(days=7)
        # check_end = gestern, nicht heute — "heute" hat vor Börsenschluss
        # noch keine Daten und würde fälschlich als "missing" gezählt
        check_end = date.today() - __import__('datetime').timedelta(days=1)

        for ticker in tickers:
            try:
                exchange = get_exchange_for_holidays(ticker)

                # DB-Dates der letzten 7 Tage
                result = (client.table("prices")
                          .select("date")
                          .eq("ticker", ticker)
                          .gte("date", check_start.strftime("%Y-%m-%d"))
                          .lte("date", check_end.strftime("%Y-%m-%d"))
                          .execute())
                db_dates = set(r["date"] for r in result.data)

                # Erwartete Handelstage
                d = check_start
                missing_days = []
                while d <= check_end:
                    if is_trading_day(d, exchange) and d.strftime("%Y-%m-%d") not in db_dates:
                        missing_days.append(d)
                    d += __import__('datetime').timedelta(days=1)

                if missing_days:
                    # Auto-Fix: fehlende Handelstage bei Yahoo nachladen. Drei Ausgänge je Tag (P2/K5, Codex R7):
                    #   nachgeladen  Yahoo hat einen Kurs → Zeile MIT Nummern nach Börsenkalender schreiben
                    #   ungeklärt    Yahoo hat keinen Kurs → bleibt fehlend, wird gemeldet; das ist KEIN
                    #                Schließungsbeleg (früher: „Börse war zu“ → still als vollständig gezählt)
                    #   Fehler       Download/Upsert scheitert → Fehler, Ticker nicht erfolgreich
                    try:
                        fresh = yahoo_download(ticker, period="1mo")
                    except Exception as de:
                        health_errors.append(f"{ticker}: Yahoo-Nachladen {str(de)[:100]}")
                        health_ungeprueft.add(ticker)
                        continue
                    if fresh is not None and not fresh.empty:
                        fresh.index = fresh.index.normalize()
                    records, ungeklaert_tage = [], []
                    for md in missing_days:
                        ts = pd.Timestamp(md)
                        if fresh is not None and not fresh.empty and ts in fresh.index \
                                and pd.notna(fresh.loc[ts, "Close"]):
                            rec = {
                                "ticker": ticker,
                                "date": md.strftime("%Y-%m-%d"),
                                "close": round(float(fresh.loc[ts, "Close"]), 4),
                                "source": "yahoo",
                            }
                            for col in ["Open", "High", "Low"]:
                                if col in fresh.columns and pd.notna(fresh.loc[ts, col]):
                                    rec[col.lower()] = round(float(fresh.loc[ts, col]), 4)
                            records.append(rec)
                        else:
                            ungeklaert_tage.append(md.strftime("%Y-%m-%d"))
                    if records:
                        try:
                            for rec, (tdom, tdoy) in zip(records, tdom_tdoy_fuer_ticker(
                                    ticker, [r["date"] for r in records])):
                                rec["tdom"], rec["tdoy"] = tdom, tdoy
                        except ValueError as ne:
                            health_errors.append(f"{ticker}: TDOM/TDOY {str(ne)[:100]}")
                            health_ungeprueft.add(ticker)
                        try:
                            upsert_prices(records)
                            auto_fixed += len(records)
                        except Exception as ue:
                            health_errors.append(f"{ticker}: Nachlade-Upsert {str(ue)[:100]}")
                            health_ungeprueft.add(ticker)
                            continue
                    if ungeklaert_tage:
                        missing_total += len(ungeklaert_tage)
                        missing_details[ticker] = ungeklaert_tage
                        health_errors.append(f"UNGEKLÄRT {ticker}: kein Kurs bei Yahoo für {', '.join(ungeklaert_tage)}")

            except Exception as te:
                health_errors.append(f"{ticker}: {te}")
                health_ungeprueft.add(ticker)

        if missing_total > 0:
            print(f"Health-Check: {len(missing_details)} Ticker mit {missing_total} ungeklärten Tagen "
                  f"(kein Kurs bei Yahoo), {auto_fixed} nachgeladen")
        elif not health_ungeprueft:
            print("Health-Check: Alle Ticker vollständig ✓")
        if health_ungeprueft:
            # Ein nicht prüfbarer Ticker ist kein vollständiger (Codex Paket 3, Befund 2): vorher
            # meldete der Lauf „Alle Ticker vollständig“, zählte ihn als Erfolg und endete mit 0.
            print(f"Health-Check: {len(health_ungeprueft)} Ticker nicht prüfbar — {health_errors[0]}")
            gescheitert.append(f"Health-Check ({len(health_ungeprueft)} Ticker nicht prüfbar)")

    except Exception as e:
        app_logger.error(f"nightly_refresh: Health-Check fehlgeschlagen: {e}")
        print(f"Health-Check failed: {e}")
        gescheitert.append("Health-Check")
        # Bricht die Phase vor oder in der Schleife ab, ist kein Ticker geprüft — sonst stand
        # im refresh_log „alle erfolgreich“ mit leerer Fehlerliste (Codex Paket 3, R2).
        health_errors.append(f"Health-Check abgebrochen: {type(e).__name__}: {str(e)[:120]}")
        health_ungeprueft.update(tickers)

    return {"missing_total": missing_total, "auto_fixed": auto_fixed,
            "missing_details": missing_details, "errors": health_errors,
            "ungeprueft": health_ungeprueft, "gescheitert": gescheitert}


def tickers_erfolgreich(tickers, missing_details, ungeprueft) -> int:
    """Ticker ohne Lücke UND geprüft — ein nicht prüfbarer Ticker ist kein Erfolg."""
    return len(set(tickers) - set(missing_details) - set(ungeprueft))


def refresh_log_eintrag(tickers, missing_details, health_errors, ungeprueft, auto_fixed, regime_status,
                        dauer_s, gescheitert) -> dict:
    """Zeile für refresh_log. Gescheiterte Phasen stehen VORN als „PHASE: …“ (nie von den 20 Kurslücken verdrängt)."""
    import json
    errs = [f"PHASE: {p}"[:200] for p in gescheitert] + list(health_errors[:20])
    if not regime_status["ok"]:
        errs.append(f"STRESS: {regime_status.get('error') or 'kein Lauf veröffentlicht'}")
    return {
        "run_date": date.today().strftime("%Y-%m-%d"),
        "run_type": "nightly",
        "tickers_total": len(tickers),
        "tickers_success": tickers_erfolgreich(tickers, missing_details, ungeprueft),
        "tickers_missing": len(missing_details),
        "missing_details": json.dumps(missing_details),
        "auto_fixed": auto_fixed,
        "duration_seconds": round(dauer_s, 1),
        "errors": json.dumps(errs),
    }


def _schreibe_refresh_log(tickers, missing_details, health_errors, ungeprueft, auto_fixed, regime_status,
                          t_start) -> bool:
    try:
        from shared.supabase_client import get_client
        eintrag = refresh_log_eintrag(tickers, missing_details, health_errors, ungeprueft, auto_fixed,
                                      regime_status, time.time() - t_start, list(_FEHLGESCHLAGEN))
        get_client().table("refresh_log").insert(eintrag).execute()
        print("Refresh-Log: geschrieben ✓")
        return True
    except Exception as e:  # noqa: BLE001
        app_logger.error(f"nightly_refresh: refresh_log fehlgeschlagen: {e}")
        print(f"Refresh-Log failed: {e}")
        return False


def main():
    """Hauptfunktion: Calendar + Ticker Refresh + Heartbeat."""
    from shared.symbols import SYMBOLS

    app_logger.info("nightly_refresh: Start")
    t_start = time.time()

    # Phase A: Calendar
    try:
        n_events = refresh_calendar()
        print(f"Calendar: {n_events} events synced")
    except Exception as e:
        app_logger.error(f"nightly_refresh: Calendar-Sync fehlgeschlagen: {e}")
        print(f"Calendar sync failed: {e}")
        _FEHLGESCHLAGEN.append("Calendar-Sync")

    # Phase A2: CPI Update
    try:
        from shared.cpi_data import update_cpi_in_db
        update_cpi_in_db()
        print("CPI: updated")
    except Exception as e:
        app_logger.error(f"nightly_refresh: CPI-Update fehlgeschlagen: {e}")
        print(f"CPI update failed: {e}")
        _FEHLGESCHLAGEN.append("CPI-Update")

    # Phase B: Ticker Data
    tickers = list(SYMBOLS.keys())
    print(f"Ticker refresh: {len(tickers)} Ticker")

    n_results = refresh_ticker_data(tickers, years_back=20, quick_mode=True)

    # Phase C: Health-Check — fehlende Handelstage der letzten 7 Tage finden + nachladen
    _hc = health_check(tickers)
    missing_total, auto_fixed = _hc["missing_total"], _hc["auto_fixed"]
    missing_details, health_errors, health_ungeprueft = _hc["missing_details"], _hc["errors"], _hc["ungeprueft"]
    _FEHLGESCHLAGEN.extend(_hc["gescheitert"])

    # Phase D: Backfill NULL log_return (letzte 14 Tage)
    # Fängt Fälle ab, in denen Kurse vorhanden sind aber log_return fehlt
    # (z.B. nach Feiertags-Lücken oder Import ohne Vortags-Close)
    # Per-Ticker-Iteration statt Full-Table-Scan → vermeidet Supabase Statement-Timeout
    backfill_fixed = 0
    backfill_null_total = 0
    backfill_fehler: list[str] = []   # bis 2026-11-15 mit `pass` verschluckt → „keine NULL-Rows ✓“ ohne Prüfung
    backfill_ungeklaert: list[str] = []   # NULL-Rendite, deren Folgezeile zu keiner Lesart passt (Kursbasis)
    try:
        _bf = fuelle_fehlende_renditen(tickers)
        backfill_null_total, backfill_fixed = _bf["null"], _bf["gefuellt"]
        backfill_fehler, backfill_ungeklaert = _bf["fehler"], _bf["ungeklaert"]

        if backfill_fehler:
            print(f"Backfill log_return: {len(backfill_fehler)} Fehler, z. B. {backfill_fehler[0]}")
            _FEHLGESCHLAGEN.append(f"Backfill log_return ({len(backfill_fehler)} Fehler, z. B. {backfill_fehler[0]})")
        elif backfill_ungeklaert:
            print(f"Backfill log_return: {len(backfill_ungeklaert)} ungeklärt, z. B. {backfill_ungeklaert[0]}")
            _FEHLGESCHLAGEN.append(f"Backfill log_return ({len(backfill_ungeklaert)} NULL-Renditen ungeklärt, "
                                   f"z. B. {backfill_ungeklaert[0]})")
        elif backfill_fixed:
            print(f"Backfill log_return: {backfill_fixed}/{backfill_null_total} gefixt")
        elif backfill_null_total:
            print(f"Backfill log_return: {backfill_null_total} NULL-Rows ohne Vorgänger (erste Zeile eines Tickers)")
        else:
            print("Backfill log_return: keine NULL-Rows ✓")

    except Exception as e:
        app_logger.error(f"nightly_refresh: Backfill fehlgeschlagen: {e}")
        print(f"Backfill log_return failed: {e}")
        _FEHLGESCHLAGEN.append("Backfill log_return")

    # Phase E: Stress-Ampel (shared/stress_score.py) — jeder Lauf ist ein geprüfter Vollauf mit eigener Version;
    # sichtbar erst nach Rücklesevergleich und atomarer Veröffentlichung (Plan 2026-10-09 v5, Y1/Y2).
    regime_status = {"ok": False, "tickers": [], "scores": 0, "error": None}
    try:
        from shared import stress_score as _stress
        for _rt in ["SPY"]:
            _r = _stress.vollauf(_rt, protokoll=lambda m: print(m, flush=True))
            regime_status["tickers"].append(_rt)
            regime_status["scores"] += _r["n_scores"]
        regime_status["ok"] = regime_status["scores"] > 0
    except Exception as e:
        # Volltext (kann Score/Farbe enthalten, z. B. aus dem Rücklesevergleich) NUR ins App-Log; refresh_log und damit
        # die Health-Mail bekommen einen neutralen Befund — keine Ampel in Mails (Nutzerentscheidung 2026-10-09).
        regime_status["error"] = f"Stress-Lauf gescheitert ({type(e).__name__}), Details im App-Log"
        app_logger.error(f"nightly_refresh: Stress-Ampel fehlgeschlagen: {e}")
        print(f"Stress-Ampel failed: {e}")
        _FEHLGESCHLAGEN.append("Stress-Ampel")  # neutraler Name, kein Score (keine Ampel in Mails)

    # Phase E1b (Spot-Vol-Beta) entfernt 2026-10-19: die Tabelle spot_vol_beta las niemand, /spot-vol-beta
    # rechnet selbst aus prices (landing/js/spot-vol-compute.js).

    # Phase E2 (refresh_log) steht seit 2026-11-15 am Ende, nach Phase J: vorher sah der Eintrag weder gescheiterte
    # Ticker-/Saison-Score-Phasen noch Landing-Chart/Wahl-Studie, und die Health-Mail zeigte einen roten Lauf grün.

    # Phase F: Weekly Newsletter (nur Sonntags ab 17:00 UTC = 18:00 Berlin-Winter / 19:00 Berlin-Sommer)
    # WICHTIG: capture_output=False damit Newsletter-Output direkt in docker logs
    # erscheint (analog Phase G). Vorher war capture_output=True, dadurch war der
    # Output unsichtbar und Fehler nicht diagnostizierbar.
    try:
        from datetime import datetime as _dt, timezone as _tz
        _now = _dt.now(_tz.utc)
        from shared.constants import WEEKLY_NEWSLETTER_AN
        if not WEEKLY_NEWSLETTER_AN:
            print("Weekly Newsletter: abgeschaltet (shared/constants.py WEEKLY_NEWSLETTER_AN)", flush=True)
        elif _now.weekday() == 6 and _now.hour >= 17:  # 6 = Sonntag
            app_logger.info("[phase-f] Sonntag ≥17 UTC → starte Weekly Newsletter")
            print("=" * 60, flush=True)
            print("Weekly Newsletter: Sonntag erkannt, starte Versand...", flush=True)
            import subprocess as _sp
            _res = _sp.run(
                [sys.executable, "scripts/weekly_newsletter.py"],
                cwd=_project_dir, env=_KIND_UMGEBUNG,
                timeout=1800,  # 30 Min max
            )
            if _res.returncode == 0:
                print("Weekly Newsletter: versendet ✓", flush=True)
            else:
                app_logger.error(f"[phase-f] weekly_newsletter exit {_res.returncode}")
                print(f"Weekly Newsletter FAILED (exit {_res.returncode})", flush=True)
                _FEHLGESCHLAGEN.append("Weekly Newsletter")
            print("=" * 60, flush=True)
        else:
            print(f"Weekly Newsletter: skip (weekday={_now.weekday()}, hour={_now.hour} UTC, Sonntag ≥17 UTC gefordert)")
    except Exception as e:
        app_logger.error(f"nightly_refresh: Weekly Newsletter fehlgeschlagen: {e}")
        print(f"Weekly Newsletter: exception {e}")
        _FEHLGESCHLAGEN.append("Weekly Newsletter")

    # Phase G (Polymarket-Snapshot/-Backfill) und Phase H (Brier) sind entfernt
    # (2026-09-29). Sie scheiterten hier jeden Tag an der vererbten alten
    # SUPABASE_URL (siehe _KIND_UMGEBUNG) und waren laengst durch eigene Workflows
    # ersetzt: polymarket_daily.yml (taeglich, montags Backfill) und
    # brier_compute.yml (sonntags, mit vorherigem Scrape). Nach dem Umgebungs-Fix
    # liefen sie sonst doppelt. Genau EIN Ausloeser pro Aufgabe.

    # Phase I: Landing-Hero-Chart regenerieren (chart-data.json) — taeglich, sonst friert die
    # "aktuelles Jahr"-Kurve ein (stand bis 2026-06 still, weil kein Cron). Schreibt landing/data (rw-Mount).
    try:
        import subprocess as _sp3
        app_logger.info("[phase-i] starte generate_landing_chart")
        _resI = _sp3.run(
            [sys.executable, "scripts/generate_landing_chart.py"],
            cwd=_project_dir, env=_KIND_UMGEBUNG, timeout=300,
        )
        if _resI.returncode == 0:
            print("Landing-Chart: OK", flush=True)
            app_logger.info("[phase-i] generate_landing_chart OK")
        else:
            print(f"Landing-Chart FAILED (exit {_resI.returncode})", flush=True)
            _FEHLGESCHLAGEN.append("Landing-Chart")
            app_logger.error(f"[phase-i] generate_landing_chart exit {_resI.returncode}")
    except Exception as e:
        app_logger.error(f"nightly_refresh: Landing-Chart Phase I fehlgeschlagen: {e}")
        print(f"Landing-Chart Phase I: exception {e}", flush=True)
        _FEHLGESCHLAGEN.append("Landing-Chart Phase I")

    # Phase J: Wahl-Ereignisstudie (/wahlen) — Kurse um US-Wahltermine + Live-Linie der
    # nächsten Wahl. Läuft nach dem Kurs-Refresh, damit die letzte Session drin ist.
    # Exit != 0 (z. B. Wahl ab 1971 ohne Pfad, fehlende Live-Linie) → Nightly rot.
    try:
        import subprocess as _spJ
        app_logger.info("[phase-j] starte build_wahlen")
        _resJ = _spJ.run(
            [sys.executable, "scripts/build_wahlen.py"],
            cwd=_project_dir, env=_KIND_UMGEBUNG, timeout=600,
        )
        if _resJ.returncode == 0:
            print("Wahl-Studie: OK", flush=True)
        else:
            print(f"Wahl-Studie FAILED (exit {_resJ.returncode})", flush=True)
            _FEHLGESCHLAGEN.append("Wahl-Studie")
            app_logger.error(f"[phase-j] build_wahlen exit {_resJ.returncode}")
    except Exception as e:
        app_logger.error(f"nightly_refresh: Wahl-Studie Phase J fehlgeschlagen: {e}")
        print(f"Wahl-Studie Phase J: exception {e}", flush=True)
        _FEHLGESCHLAGEN.append("Wahl-Studie Phase J")

    # Phase K: Marktkalender (landing/data/market_calendar.json + .ics, Fenster ab dem laufenden Monat). Bis 2026-11-15
    # baute ihn nur der Deploy mit Host-python3 ohne pandas → still gescheitert, Datei 135 Tage alt.
    try:
        import subprocess as _spK
        _resK = _spK.run([sys.executable, "scripts/build_calendar_data.py"],
                         cwd=_project_dir, env=_KIND_UMGEBUNG, timeout=300)
        if _resK.returncode == 0:
            print("Marktkalender: OK", flush=True)
        else:
            print(f"Marktkalender FAILED (exit {_resK.returncode})", flush=True)
            _FEHLGESCHLAGEN.append("Marktkalender")
    except Exception as e:
        app_logger.error(f"nightly_refresh: Marktkalender Phase K fehlgeschlagen: {e}")
        print(f"Marktkalender Phase K: exception {e}", flush=True)
        _FEHLGESCHLAGEN.append("Marktkalender Phase K")

    # Phase E2: refresh_log schreiben — nach allen Phasen, mit jeder gescheiterten Phase als „PHASE: …“-Eintrag.
    # Der Health-Check wertet PHASE-Einträge rot (scripts/daily_health_check.py, Check 1).
    if not _schreibe_refresh_log(tickers, missing_details, health_errors, health_ungeprueft,
                                 auto_fixed + backfill_fixed, regime_status, t_start):
        _FEHLGESCHLAGEN.append("refresh_log")

    # Phase Z: Supabase Heartbeat (verhindert Free-Tier Pausing)
    try:
        heartbeat()
    except Exception as e:
        app_logger.error(f"nightly_refresh: Heartbeat fehlgeschlagen: {e}")
        print(f"Heartbeat failed: {e}")

    elapsed = time.time() - t_start
    app_logger.info(f"nightly_refresh: Fertig — {n_results} Scanner-Ergebnisse in {elapsed:.0f}s")
    print(f"Done: {n_results} scanner results in {elapsed:.0f}s")

    if _FEHLGESCHLAGEN:
        print(f"Gescheiterte Phasen: {', '.join(_FEHLGESCHLAGEN)}", flush=True)
        app_logger.error(f"nightly_refresh: gescheiterte Phasen {_FEHLGESCHLAGEN}")
        return 1
    return 0


if __name__ == "__main__":
    # Produktionssperre (shared/produktionssperre.py): während einer Kalender-Aktivierung Exit 75
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
    from shared.produktionssperre import produktion
    with produktion("nightly_refresh"):
        sys.exit(main())
