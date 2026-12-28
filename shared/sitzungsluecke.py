"""Rendite über eine Sitzung, die im Download fehlt, aber in `prices` steht.

Anlass (2026-12-28, ^STOXX50E): Yahoo lieferte den 24.12. bis zum Morgen des 28.12. und führte ihn danach nicht mehr.
Der Lauf rechnete den 28.12. gegen den 23.12., während die Zeile vom 24.12. mit eigener Rendite in der Datenbank
blieb: ihre Bewegung zählte doppelt.

Regel: Fehlt zwischen zwei Zeilen des Downloads eine offene Sitzung (Börsenkalender), wird von der Rendite der
späteren Zeile die Summe der gespeicherten Renditen dieser Sitzungen abgezogen. Damit ergibt die Summe aller
gespeicherten Renditen wieder genau ln(Schluss_später / Schluss_früher). Es werden Renditen verrechnet, keine Kurse:
ein Wechsel der Kursbasis (Split, Dividende) zwischen Datenbank und Download verfälscht nichts.
Steht die Sitzung auch in der Datenbank nicht, bleibt die Mehrtagesrendite: dann ist sie richtig.
"""
from __future__ import annotations

import math
from datetime import timedelta


def fehlende_sitzungen(ticker: str, daten) -> dict[str, list[str]]:
    """{spätere Zeile: [offene Sitzungen davor, die im Download fehlen]}, ISO-Daten. `daten` = Daten des Downloads."""
    from shared.exchange_holidays import _als_datum, is_trading_day
    from shared.symbols import get_exchange_for_holidays
    tage = sorted({_als_datum(x) for x in daten})
    boerse = get_exchange_for_holidays(ticker)
    raus: dict[str, list[str]] = {}
    for a, b in zip(tage, tage[1:]):
        luecke = [a + timedelta(days=i) for i in range(1, (b - a).days)]
        offen = [d.isoformat() for d in luecke if is_trading_day(d, boerse)]
        if offen:
            raus[b.isoformat()] = offen
    return raus


def lade_renditen(ticker: str, tage: list[str]) -> dict[str, float | None]:
    """{ISO-Datum: log_return} der vorhandenen Zeilen aus `prices`. Ladefehler gehen an den Aufrufer."""
    from shared.supabase_client import get_client
    zeilen = (get_client().table("prices").select("date,log_return").eq("ticker", ticker)
              .in_("date", tage).execute().data) or []
    return {z["date"]: z["log_return"] for z in zeilen}


def abzuege(ticker: str, daten, lade=None) -> dict[str, float]:
    """{ISO-Datum: Abzug von log_return}. Leer ohne Lücke, dann auch ohne Datenbankabfrage.

    ValueError, wenn eine gespeicherte Zeile der Lücke keine Rendite trägt: der Abzug ist dann unbekannt, und der
    Aufrufer darf keine falsche Rendite schreiben.
    """
    luecken = fehlende_sitzungen(ticker, daten)
    if not luecken:
        return {}
    alle = sorted({t for tage in luecken.values() for t in tage})
    bestand = (lade or lade_renditen)(ticker, alle)
    raus: dict[str, float] = {}
    for spaeter, tage in luecken.items():
        da = [t for t in tage if t in bestand]
        for t in da:
            if bestand[t] is None or not math.isfinite(float(bestand[t])):
                raise ValueError(f"{ticker}: Sitzung {t} fehlt im Download, gespeicherte Rendite unbekannt")
        if da:
            raus[spaeter] = sum(float(bestand[t]) for t in da)
    return raus


def bereinige(ticker: str, df, lade=None) -> dict[str, float]:
    """Zieht die Abzüge in `df['log_return']` ab (DatetimeIndex, eigene Kopie des Aufrufers) und gibt sie zurück."""
    iso = [i.strftime("%Y-%m-%d") for i in df.index]
    ab = abzuege(ticker, iso, lade)
    if ab:
        df["log_return"] = [r - ab.get(t, 0.0) for r, t in zip(df["log_return"], iso)]
    return ab
