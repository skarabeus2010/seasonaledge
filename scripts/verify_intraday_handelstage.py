#!/usr/bin/env python3
"""Wächter: Intraday und Nightly schreiben keine Zeile für einen geschlossenen NYSE-Tag (ab 1971).

Anlass 2026-12-01 (Health-Check „Kursbasis“ NG=F ×0,9083): an den fünf NYSE-Feiertagen 2026 standen je
zehn Zeilen (^VIX + neun Futures) aus Yahoos Teilbalken in `prices`. Yahoo legt die Sitzung danach in den
Folgetag; die Feiertagszeile blieb, und ihre Bewegung zählte doppelt.

Prüft:
  1. `schliessungstage_im_download` findet Thanksgiving 2026 für NG=F, CL=F, ^VIX, SPY.
  2. Nicht-NYSE-Kalender bleiben unberührt (SAP.DE am 26.11., BTC-USD am Wochenende, NEL.OL am 06.06.).
  3. Normale Sitzungen werden nie verworfen.
  4. `intraday_refresh.py` filtert VOR der log_return-Rechnung (Textprüfung der Reihenfolge).
  5. Mutation: ohne Filter wäre die Feiertagszeile da (der Fall greift).
Exit 1 bei Fehler.
"""
import pathlib
import sys

WURZEL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

from shared.exchange_holidays import schliessungstage_im_download  # noqa: E402

fehler = []


def pruefe(name, ok):
    print(("  OK   " if ok else "  FEHLER ") + name)
    if not ok:
        fehler.append(name)


woche = ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"]
for t in ["NG=F", "CL=F", "^VIX", "SPY"]:
    pruefe(f"{t}: Thanksgiving 26.11. verworfen", schliessungstage_im_download(t, woche) == ["2026-11-26"])

feiertage_2026 = ["2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26"]
pruefe("NG=F: alle fünf NYSE-Feiertage 2026 verworfen",
       schliessungstage_im_download("NG=F", feiertage_2026) == feiertage_2026)

pruefe("SAP.DE: 26.11. bleibt (XETRA handelt)", schliessungstage_im_download("SAP.DE", woche) == [])
pruefe("BTC-USD: Wochenende bleibt", schliessungstage_im_download("BTC-USD", ["2026-11-28", "2026-11-29"]) == [])
pruefe("NEL.OL: 06.06.2025 bleibt (Stellvertreter-Kalender wird nicht gefiltert)",
       schliessungstage_im_download("NEL.OL", ["2025-06-06"]) == [])
pruefe("NG=F: normale Sitzungen bleiben",
       schliessungstage_im_download("NG=F", ["2026-11-25", "2026-11-27", "2026-12-01"]) == [])

pruefe("^GSPC: vor 1971 wird nichts verworfen (Kalender ungeprüft)",
       schliessungstage_im_download("^GSPC", ["1960-02-22", "1968-11-05"]) == [])

nightly = (WURZEL / "scripts" / "nightly_refresh.py").read_text(encoding="utf-8")
n_filter = nightly.find("schliessungstage_im_download(ticker, [_i.strftime")
n_pre = nightly.find("df = preprocess(raw_df)")
pruefe("nightly_refresh: Filter steht vor preprocess (log_return)", 0 <= n_filter < n_pre)

quelle = (WURZEL / "scripts" / "intraday_refresh.py").read_text(encoding="utf-8")
i_filter = quelle.find("schliessungstage_im_download(ticker")
i_lr = quelle.find('df["log_return"] = np.log')
pruefe("intraday_refresh: Filter steht vor der log_return-Rechnung", 0 <= i_filter < i_lr)
pruefe("intraday_refresh: verworfene Zeilen werden aus df entfernt", "not in _zu for _i in df.index" in quelle)

# Mutation: Filter abgeschaltet (keine Börse verwirft) — der Thanksgiving-Fall muss dann rot werden.
import shared.exchange_holidays as _eh  # noqa: E402
_alt = _eh.GESCHLOSSENE_TAGE_VERWERFEN
_eh.GESCHLOSSENE_TAGE_VERWERFEN = frozenset()
try:
    pruefe("Mutation (Filter abgeschaltet) wird vom Thanksgiving-Fall erkannt",
           schliessungstage_im_download("NG=F", woche) != ["2026-11-26"])
finally:
    _eh.GESCHLOSSENE_TAGE_VERWERFEN = _alt

print(f"\n{'FEHLER' if fehler else 'OK'}: {len(fehler)} Fehler")
sys.exit(1 if fehler else 0)
