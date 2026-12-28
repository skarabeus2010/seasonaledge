"""Rendite über eine Sitzung, die im Download fehlt, aber in `prices` steht.

Anlass (2026-12-28, ^STOXX50E): Yahoo lieferte den 24.12. bis zum Morgen des 28.12. und führte ihn danach nicht mehr.
Der Lauf rechnete den 28.12. gegen den 23.12., während die Zeile vom 24.12. mit eigener Rendite in der Datenbank
blieb: ihre Bewegung zählte doppelt.

Regel: Fehlt zwischen zwei Zeilen des Downloads eine offene Sitzung (Börsenkalender), wird von der Rendite der
späteren Zeile die Summe der gespeicherten Renditen dieser Sitzungen abgezogen. Damit ergibt die Summe aller
gespeicherten Renditen wieder genau ln(Schluss_später / Schluss_früher). Es werden Renditen verrechnet, keine Kurse:
ein Wechsel der Kursbasis (Split, Dividende) zwischen Datenbank und Download verfälscht nichts.
Steht die Sitzung auch in der Datenbank nicht, bleibt die Mehrtagesrendite: dann ist sie richtig.

Gegenrichtung (`nachtrag`, Codex B1/B3 2026-12-28): Wird eine Sitzung später nachgetragen, trägt die Folgezeile noch
die Mehrtagesrendite. Wer dann nur die Rendite des neuen Tages ergänzt, zählt dessen Bewegung doppelt. Die Regel
teilt die Rendite der Folgezeile auf; die Summe bleibt, wie sie war. Gerechnet wird mit den Schlüssen EINES frischen
Downloads, nicht mit den gespeicherten (gemischte Kursbasis, Codex R2-1).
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


def abzuege(ticker: str, daten, lade=None, relevant=None) -> dict[str, float]:
    """{ISO-Datum: Abzug von log_return}. Leer ohne Lücke, dann auch ohne Datenbankabfrage.

    ValueError, wenn eine gespeicherte Zeile der Lücke keine Rendite trägt: der Abzug ist dann unbekannt, und der
    Aufrufer darf keine falsche Rendite schreiben.
    `relevant(ISO-Datum)`: nur Lücken vor Zeilen bewerten, die der Aufrufer auch schreibt. Ohne das blockierte eine
    NULL-Rendite vor einer Zeile außerhalb des Schreibfensters den ganzen Ticker (Codex B7).
    """
    luecken = fehlende_sitzungen(ticker, daten)
    if relevant is not None:
        luecken = {spaeter: tage for spaeter, tage in luecken.items() if relevant(spaeter)}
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


def bereinige(ticker: str, df, lade=None, relevant=None) -> dict[str, float]:
    """Zieht die Abzüge in `df['log_return']` ab (DatetimeIndex, eigene Kopie des Aufrufers) und gibt sie zurück."""
    iso = [i.strftime("%Y-%m-%d") for i in df.index]
    ab = abzuege(ticker, iso, lade, relevant)
    if ab:
        df["log_return"] = [r - ab.get(t, 0.0) for r, t in zip(df["log_return"], iso)]
    return ab


# ── Nachgetragene Sitzungen ──────────────────────────────────────────────────────────────────────────────────────────
# Abstand, bis zu dem eine gespeicherte Rendite als „gegen diesen Schluss gerechnet“ gilt: 1 Basispunkt. Alle Kurse
# der Regel stammen aus EINEM Download (eine Kursbasis); der Abstand deckt nur Rundung und einen um Bruchteile
# korrigierten Schluss. Eine Lesart gilt nur, wenn sie ALLEIN passt: passen beide (die neuen Tage bewegen zusammen
# weniger als 2 Bp), bleibt die Folge ungeklärt (Codex R3-1).
NACHTRAG_TOLERANZ = 0.0001


def _endlich(x) -> bool:
    return x is not None and math.isfinite(float(x))


def _ln(a, b):
    return math.log(float(b) / float(a)) if _endlich(a) and _endlich(b) and float(a) > 0 and float(b) > 0 else None


def schluesse(df) -> dict[str, float]:
    """{ISO-Datum: Schluss} eines Downloads (DatetimeIndex, Spalte Close); leer ohne Daten."""
    if df is None or len(df) == 0:
        return {}
    return {i.strftime("%Y-%m-%d"): float(c) for i, c in zip(df.index, df["Close"]) if _endlich(c) and float(c) > 0}


def lade_frisch(ticker: str, period: str = "max") -> dict[str, float]:
    """Schlüsse aus einem frischen Download. Ladefehler gehen an den Aufrufer."""
    from shared.yahoo_downloader import download_data
    return schluesse(download_data(ticker, period=period))


def nachtrag(zeilen: list[dict], frisch: dict[str, float]) -> tuple[dict[str, float], list[str]]:
    """Renditen für Zeilen ohne `log_return`. `zeilen` = [{date, log_return}] aufsteigend; die erste ist nur
    Anker (eine erste Zeile ohne Vorgänger hat zu Recht keine Rendite).

    `frisch` = {ISO-Datum: Schluss} aus EINEM Download. Gerechnet wird nur damit, nie mit den gespeicherten
    Schlüssen: die stammen aus verschiedenen Downloads und können auf verschiedener Kursbasis stehen (Dividende,
    Split). Ein Anker auf alter Basis neben einem neuen Tag auf neuer Basis ergab eine falsche Rendite ohne
    Fehlermeldung (Codex R2-1). Fehlt dem Download ein benötigter Tag, bleibt die Folge ungeklärt.

    Rückgabe ({ISO-Datum: neue log_return}, [ungeklärte Tage]). Je Folge von Zeilen ohne Rendite:
      Folgezeile fehlt oder rechnet schon gegen den letzten neuen Tag  → nur die neuen Tage füllen
      Folgezeile trägt die Mehrtagesrendite über die Folge hinweg     → füllen UND die Folgezeile um die Summe kürzen
      keine oder beide Lesarten passen, oder ein Kurs fehlt im Download → ungeklärt, nichts ändern
    Folge: ist die Folgezeile die laufende Zeile von heute (Kurs bewegt sich noch), bleibt der Tag bis zum
    nächsten Lauf ungeklärt.
    """
    neu: dict[str, float] = {}
    unklar: list[str] = []

    def k(z):
        return frisch.get(z["date"])
    i, n = 1, len(zeilen)
    while i < n:
        if _endlich(zeilen[i].get("log_return")):
            i += 1
            continue
        j = i
        while j + 1 < n and not _endlich(zeilen[j + 1].get("log_return")):
            j += 1
        tage = [z["date"] for z in zeilen[i:j + 1]]
        r = [_ln(k(zeilen[m - 1]), k(zeilen[m])) for m in range(i, j + 1)]
        nach = zeilen[j + 1] if j + 1 < n else None
        if any(x is None for x in r):
            unklar += tage
        elif nach is None:
            neu.update(zip(tage, r))
        else:
            einzeln = _ln(k(zeilen[j]), k(nach))
            mehrtag = _ln(k(zeilen[i - 1]), k(nach))
            alt = float(nach["log_return"])
            if einzeln is None or mehrtag is None:
                unklar += tage
                i = j + 1
                continue
            passt_einzeln = abs(alt - einzeln) <= NACHTRAG_TOLERANZ
            passt_mehrtag = abs(alt - mehrtag) <= NACHTRAG_TOLERANZ
            if passt_einzeln and passt_mehrtag and abs(einzeln - mehrtag) > 1e-9:
                unklar += tage
            elif passt_einzeln:
                neu.update(zip(tage, r))
            elif passt_mehrtag:
                neu.update(zip(tage, r))
                neu[nach["date"]] = alt - sum(r)
            else:
                unklar += tage
        i = j + 1
    return neu, unklar


def lade_umfeld(ticker: str, ab: str | None, client=None) -> list[dict]:
    """[{date, log_return}] aufsteigend: die letzte Zeile vor `ab` (Anker) und alles danach."""
    if client is None:
        from shared.supabase_client import get_client
        client = get_client()
    start = "1800-01-01"
    if ab:
        vor = (client.table("prices").select("date").eq("ticker", ticker).lt("date", ab)
               .order("date", desc=True).limit(1).execute().data) or []
        start = vor[0]["date"] if vor else ab
    raus: list[dict] = []
    while True:
        teil = (client.table("prices").select("date,log_return").eq("ticker", ticker).gte("date", start)
                .order("date").limit(1000).execute().data) or []
        raus += teil if not raus else [z for z in teil if z["date"] > raus[-1]["date"]]
        if len(teil) < 1000:
            return raus
        start = teil[-1]["date"]


def schreibe_renditen(client, ticker: str, werte: dict[str, float]) -> None:
    """Alle Renditen in EINER Anfrage schreiben: entweder stehen danach alle oder keine.

    Einzelne Updates ließen nach einem Abbruch einen Zwischenstand zurück (Folgezeile gekürzt, Tag noch offen), den
    ein späterer Lauf mit leicht anderem Download falsch las und ein zweites Mal kürzte (Codex R2-2, R3-1, R4-1,
    R5-1). Der Upsert braucht vollständige Zeilen (NOT-NULL-Spalten des INSERT-Teils); Kurse und Volumen werden
    dafür unmittelbar vorher gelesen und unverändert zurückgeschrieben, wie in scripts/repair_kopierte_zeilen.py.
    """
    tage = sorted(werte)
    bestand: list[dict] = []
    for a in range(0, len(tage), 200):
        bestand += (client.table("prices").select("date,open,high,low,close,volume").eq("ticker", ticker)
                    .in_("date", tage[a:a + 200]).execute().data) or []
    if sorted(z["date"] for z in bestand) != tage:
        raise RuntimeError(f"{ticker}: Zeilen für die Renditen nicht mehr vollständig vorhanden, nichts geschrieben")
    client.table("prices").upsert([{"ticker": ticker, **z, "log_return": werte[z["date"]]} for z in bestand],
                                  on_conflict="ticker,date").execute()


def fuelle_null_renditen(ticker: str, frisch, ab: str | None = None, client=None, lade=None, schreibe=None) -> dict:
    """NULL-Renditen ab `ab` (None = ganze Historie) nach `nachtrag` füllen. Vorhandene Renditen bleiben, außer der
    Folgezeile einer Lücke, die aufgeteilt wird. Rückgabe {"gefuellt": n, "aufgeteilt": [Tage], "ungeklaert": [Tage]}.
    Lade- und Schreibfehler gehen an den Aufrufer.

    `frisch`: {ISO-Datum: Schluss} EINES Downloads oder eine Funktion, die das liefert (wird nur aufgerufen, wenn
    es etwas zu füllen gibt).
    Geschrieben wird alles zusammen in einem Vorgang (`schreibe_renditen`): gekürzte Folgezeilen und neue Tage.
    `schreibe(ticker, {Tag: Rendite})` ersetzt das im Test.
    """
    if client is None and (lade is None or schreibe is None):
        from shared.supabase_client import get_client
        client = get_client()
    zeilen = lade(ticker, ab) if lade else lade_umfeld(ticker, ab, client)
    ohne = {z["date"] for z in zeilen[1:] if not _endlich(z.get("log_return"))}
    if not ohne:
        return {"gefuellt": 0, "aufgeteilt": [], "ungeklaert": []}
    neu, unklar = nachtrag(zeilen, frisch() if callable(frisch) else frisch)
    if neu:
        werte = {tag: round(wert, 8) for tag, wert in neu.items()}
        if schreibe:
            schreibe(ticker, werte)
        else:
            schreibe_renditen(client, ticker, werte)
    return {"gefuellt": len(ohne & set(neu)), "aufgeteilt": sorted(set(neu) - ohne), "ungeklaert": unklar}
