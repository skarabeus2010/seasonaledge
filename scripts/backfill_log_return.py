"""
SeasonAlpha — Backfill: log_return Spalte in prices-Tabelle
==============================================================
Fuellt fehlende `log_return` (NULL) aus den gespeicherten Schlusskursen.
Vorhandene Renditen bleiben unveraendert (seit 2026-12-28).

Voraussetzung: ALTER TABLE prices ADD COLUMN log_return DOUBLE PRECISION;

Einmalig ausfuehren: py scripts/backfill_log_return.py
"""

import sys, os, pathlib

if __name__ != "__main__":   # Produktionssperre auch beim Import (shared/produktionssperre.py)
    from shared.produktionssperre import modul_sperre
    modul_sperre("backfill_log_return")

_project_dir = str(pathlib.Path(__file__).resolve().parent.parent)
if _project_dir not in sys.path:
    sys.path.insert(0, _project_dir)

from shared.symbols import get_all_tickers


def backfill_ticker(ticker: str) -> int:
    """Füllt FEHLENDE log_return eines Tickers (shared.sitzungsluecke.fuelle_null_renditen).

    Vorhandene Renditen bleiben. Bis 2026-12 rechnete das Skript jede Rendite aus den gespeicherten Schlüssen neu:
    das überschrieb bereinigte Renditen (fehlende Yahoo-Sitzung) und rechnete bei gemischter Kursbasis falsch,
    z. B. nach einem Split, dessen Altkurse noch nicht umgestellt sind (Codex B3, 2026-12-28).

    Returns:
        Anzahl gefüllter Zeilen. RuntimeError, wenn eine Rendite ungeklärt bleibt.
    """
    from shared.sitzungsluecke import fuelle_null_renditen, lade_frisch
    # Der Download läuft nur, wenn dem Ticker eine Rendite fehlt; gerechnet wird auf seiner einen Kursbasis
    erg = fuelle_null_renditen(ticker, lambda: lade_frisch(ticker, "max"))
    if erg["aufgeteilt"]:
        print(f"      Folgerendite aufgeteilt: {erg['aufgeteilt'][:10]}")
    if erg["ungeklaert"]:
        raise RuntimeError(f"{erg['gefuellt']} gefüllt, ungeklärt: {erg['ungeklaert'][:10]}")
    return erg["gefuellt"]


def main():
    print("=" * 60)
    print("SeasonAlpha — Backfill log_return")
    print("=" * 60)

    # Ticker aus symbols.py (robust gegen fehlende/leere tickers-Tabelle)
    all_tickers = get_all_tickers()

    print(f"Gefunden: {len(all_tickers)} Ticker\n")

    total_updated = 0
    fehler = 0
    for i, ticker in enumerate(all_tickers, 1):
        try:
            count = backfill_ticker(ticker)
            total_updated += count
            print(f"  [{i:3d}/{len(all_tickers)}] {ticker:12s} — {count:6d} Zeilen gefüllt")
        except Exception as e:
            fehler += 1
            print(f"  [{i:3d}/{len(all_tickers)}] {ticker:12s} — FEHLER: {e}")

    print(f"\nFertig: {total_updated} Zeilen gefüllt, {fehler} Ticker mit Fehler.")
    return 1 if fehler else 0


if __name__ == "__main__":
    # Produktionssperre (shared/produktionssperre.py): während einer Kalender-Aktivierung Exit 75
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
    from shared.produktionssperre import produktion
    with produktion("backfill_log_return"):
        sys.exit(main())
