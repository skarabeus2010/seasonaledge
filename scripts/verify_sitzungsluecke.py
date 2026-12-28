#!/usr/bin/env python3
"""Wächter: fehlende Yahoo-Sitzung zählt nicht doppelt; Health-Check zählt NYSE-Sitzungen statt Mo–Fr.

Anlass 2026-12-28: ^STOXX50E 24.12. fehlte plötzlich im Download, stand aber in `prices` → der 28.12. rechnete gegen
den 23.12. Und „SPY 1 Werktag hinterher“ am 26.–28.12., weil der 25.12. als Handelstag zählte.

Prüft den Kern mit Handfällen, die ECHTEN Schreiber (intraday_refresh.refresh_tickers, nightly_refresh.
refresh_ticker_data) mit Attrappen für Yahoo und Supabase, die Zählung im Health-Check und je eine Mutation.
"""
import math
import pathlib
import sys
import types
from datetime import date, timedelta

WURZEL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

import pandas as pd  # noqa: E402
from shared import sitzungsluecke as sl  # noqa: E402

fehler = []


def pruefe(name, ok):
    print(("  OK   " if ok else "  FEHLER ") + name)
    if not ok:
        fehler.append(name)


def nah(a, b, tol=1e-7):
    return a is not None and abs(a - b) < tol


C = {"2026-12-22": 6173.0298, "2026-12-23": 6241.5, "2026-12-28": 6247.5298}
LR24 = 0.00251066
SOLL = math.log(C["2026-12-28"] / C["2026-12-23"]) - LR24      # = gegen den 24.12. (6257,1899)


def rahmen(kurse):
    df = pd.DataFrame({k: list(kurse.values()) for k in ("Open", "High", "Low", "Close")},
                      index=pd.to_datetime([f"{d} 08:00" for d in kurse]))
    df["Volume"] = 0
    return df


print("[Kern]")
T = "^STOXX50E"
pruefe("Lücke 24.12. erkannt, Feiertag 25.12. nicht", sl.fehlende_sitzungen(T, C) == {"2026-12-28": ["2026-12-24"]})
pruefe("^GDAXI: 24.12. ist keine Sitzung", sl.fehlende_sitzungen("^GDAXI", C) == {})
pruefe("SPY: Wochenende/Feiertag keine Lücke", sl.fehlende_sitzungen("SPY", ["2026-12-24", "2026-12-28"]) == {})
pruefe("Abzug = gespeicherte Rendite", sl.abzuege(T, C, lambda t, d: {"2026-12-24": LR24}) == {"2026-12-28": LR24})
pruefe("Sitzung auch in der DB unbekannt: kein Abzug", sl.abzuege(T, C, lambda t, d: {}) == {})
pruefe("Sollwert entspricht Schluss 24.12.", nah(SOLL, math.log(6247.5298 / 6257.1899), 1e-6))
zwei = sl.abzuege("SPY", ["2026-12-21", "2026-12-24"], lambda t, d: {"2026-12-22": 0.01, "2026-12-23": -0.003})
pruefe("zwei fehlende Sitzungen: Summe", nah(zwei["2026-12-24"], 0.007, 1e-12))


def _verboten(*_a):
    raise AssertionError("Abfrage ohne Lücke")


pruefe("ohne Lücke keine Abfrage", sl.abzuege("SPY", ["2026-12-23", "2026-12-24"], _verboten) == {})
try:
    sl.abzuege(T, C, lambda t, d: {"2026-12-24": None})
    pruefe("Rendite NULL in der DB → ValueError", False)
except ValueError:
    pruefe("Rendite NULL in der DB → ValueError", True)

print("[Schreiber]")
geschrieben, antwort = [], {"fn": lambda t, d: {"2026-12-24": LR24}}
sb = types.ModuleType("shared.supabase_client")
sb.upsert_prices = lambda r: geschrieben.extend(r)
sb.get_client = lambda *a, **k: None
yd = types.ModuleType("shared.yahoo_downloader")
yd.download_data = lambda *a, **k: rahmen(C)
yd.clear_cache = lambda: None
sys.modules["shared.supabase_client"], sys.modules["shared.yahoo_downloader"] = sb, yd
sl.lade_renditen = lambda t, d: antwort["fn"](t, d)


def werte():
    return {r["date"]: r.get("log_return") for r in geschrieben}


import scripts.intraday_refresh as ir  # noqa: E402
ir.download_data = yd.download_data


def intraday():
    geschrieben.clear()
    ok, err = ir.refresh_tickers([T], "eu")
    return ok, err, werte()


ok, err, w = intraday()
pruefe("intraday: 28.12. gegen den 24.12.", ok == 1 and not err and nah(w.get("2026-12-28"), SOLL))
pruefe("intraday: 23.12. unverändert", nah(w.get("2026-12-23"), math.log(C["2026-12-23"] / C["2026-12-22"])))


def _kaputt(*_a):
    raise RuntimeError("DB weg")


antwort["fn"] = _kaputt
ok, err, w = intraday()
pruefe("intraday: Ladefehler → Ticker rot, nichts geschrieben", ok == 0 and err == [T] and not w)
antwort["fn"] = lambda t, d: {"2026-12-24": LR24}

import scripts.nightly_refresh as nr  # noqa: E402


class _Tag(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 28)


def _pre(d):
    import numpy as np
    d = d.copy()
    d["log_return"] = np.log(d["Close"] / d["Close"].shift(1))
    return d


def nightly():
    geschrieben.clear()
    nr._FEHLGESCHLAGEN.clear()
    calc = types.ModuleType("shared.calculations")
    yd.preprocess = _pre
    calc.build_year_data = calc.calculate_seasonal_average = lambda *a, **k: None
    cm = types.ModuleType("shared.cache_manager")
    for n in ("get_or_compute_monthly_stats", "get_or_compute_tdom_stats", "get_or_compute_tdoy_stats"):
        setattr(cm, n, lambda *a, **k: None)
    sb_betrieb = types.ModuleType("shared.saison_score_betrieb")
    sb_betrieb.fuer_ticker = lambda *a, **k: {"status": "nicht_berechenbar"}
    sb_betrieb.scanner_zeile = sb_betrieb.protokoll_zeile = lambda *a, **k: {}
    sb_betrieb.schreibe = lambda *a, **k: []
    import shared
    alt = {k: sys.modules.get(k) for k in ("shared.calculations", "shared.cache_manager", "shared.saison_score_betrieb")}
    sys.modules.update({"shared.calculations": calc, "shared.cache_manager": cm, "shared.saison_score_betrieb": sb_betrieb})
    shared.saison_score_betrieb = sb_betrieb
    altd, nr.date = nr.date, _Tag
    try:
        nr.refresh_ticker_data([T])
    finally:
        nr.date = altd
        for k, v in alt.items():
            sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v)
    return werte()


w = nightly()
pruefe("nightly: 28.12. gegen den 24.12.", nah(w.get("2026-12-28"), SOLL) and not nr._FEHLGESCHLAGEN)
antwort["fn"] = _kaputt
w = nightly()
pruefe("nightly: Ladefehler → Lauf rot, nichts geschrieben", not w and bool(nr._FEHLGESCHLAGEN))
antwort["fn"] = lambda t, d: {"2026-12-24": LR24}

print("[Health]")
import scripts.daily_health_check as hc  # noqa: E402
z = hc._sitzungen_hinterher
for bis in (25, 26, 27):
    pruefe(f"Stand 24.12., bis {bis}.12.: 0", z(date(2026, 12, 24), date(2026, 12, bis)) == 0)
pruefe("Stand 23.12., bis 27.12.: 1 (24.12. ist verkürzt, aber offen)", z(date(2026, 12, 23), date(2026, 12, 27)) == 1)
pruefe("Stand 24.12., bis 29.12.: 2 (Ausfall wird weiter gemeldet)", z(date(2026, 12, 24), date(2026, 12, 29)) == 2)
pruefe("Neujahr: Stand 31.12., bis 03.01.: 0", z(date(2026, 12, 31), date(2027, 1, 3)) == 0)
pruefe("Stand heute (Intraday-Zeile): 0", z(date(2026, 12, 28), date(2026, 12, 27)) == 0)
q = (WURZEL / "scripts" / "daily_health_check.py").read_text(encoding="utf-8")
pruefe("SPY und Stress-Score nutzen die Sitzungszählung", q.count("_sitzungen_hinterher(last_d, yesterday_utc)") == 2)

print("[Mutation]")
echt = sl.bereinige
sl.bereinige = lambda *a, **k: {}
try:
    _, _, w = intraday()
    pruefe("Bereinigung aus: Intraday-Fall wird rot", not nah(w.get("2026-12-28"), SOLL))
    pruefe("Bereinigung aus: Nightly-Fall wird rot", not nah(nightly().get("2026-12-28"), SOLL))
finally:
    sl.bereinige = echt

print(f"\n{'FEHLER' if fehler else 'OK'}: {len(fehler)} Fehler")
sys.exit(1 if fehler else 0)
