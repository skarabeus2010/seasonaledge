#!/usr/bin/env python3
"""Wächter: Renditen an Lücken. Fehlende Yahoo-Sitzung zählt nicht doppelt, nachgetragene Sitzung auch nicht;
Health-Check zählt NYSE-Sitzungen und lehnt unmögliche Kursdaten ab.

Anlass 2026-12-28: ^STOXX50E 24.12. fehlte plötzlich im Download, stand aber in `prices` → der 28.12. rechnete gegen
den 23.12. Und „SPY 1 Werktag hinterher“ am 26.–28.12., weil der 25.12. als Handelstag zählte.
Codex-Review vom selben Tag (docs/review_prompts/2026-12-28_*_antwort.md): Gegenbeispiele A1, A9, B1, B3, B6, B7.

Aufbau: Kern mit Handfällen · die ECHTEN Schreiber (intraday_refresh.refresh_tickers, nightly_refresh.
refresh_ticker_data mit dem echten preprocess, backfill_new_ticker, backfill_log_return, fuelle_null_renditen) gegen
EINE Tabelle im Speicher, auch mehrere Läufe nacheinander · Health-Bewertung mit fester Uhr · Mutationen am Quelltext.
"""
import ast
import copy
import math
import pathlib
import sys
import types
from datetime import date, datetime, timedelta, timezone

WURZEL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "scripts"))

if "streamlit" not in sys.modules:     # fehlt im Gate, wird nur als Dekorator gebraucht
    _st = types.ModuleType("streamlit")
    _st.cache_data = lambda *a, **k: (lambda f: f)
    sys.modules["streamlit"] = _st

import contextlib  # noqa: E402
import io  # noqa: E402
import pandas as pd  # noqa: E402
from shared import sitzungsluecke as sl  # noqa: E402

fehler = []
ln = math.log


def pruefe(name, ok):
    print(("  OK   " if ok else "  FEHLER ") + name)
    if not ok:
        fehler.append(name)


def nah(a, b, tol=1e-7):
    return a is not None and b is not None and abs(a - b) < tol


C = {"2026-12-22": 6173.0298, "2026-12-23": 6241.5, "2026-12-28": 6247.5298}
LR24 = 0.00251066
SOLL = ln(C["2026-12-28"] / C["2026-12-23"]) - LR24      # = gegen den 24.12. (6257,1899)
T = "^STOXX50E"


def rahmen(kurse):
    df = pd.DataFrame({k: list(kurse.values()) for k in ("Open", "High", "Low", "Close")},
                      index=pd.to_datetime([f"{d} 08:00" for d in kurse]))
    df["Volume"] = 0
    return df


def z(tag, kurs, rendite):
    return {"date": tag, "close": kurs, "log_return": rendite}


# ── Kern: Handfälle, auch gegen mutierten Quelltext ──────────────────────────────────────────────────────────────────
def _verboten(*_a):
    raise AssertionError("Abfrage ohne Lücke")


def kern(m) -> list[str]:
    """Namen der gescheiterten Fälle. `m` = Modul sitzungsluecke (echt oder mutiert)."""
    f = []

    def soll(name, bedingung):
        try:
            ok = bedingung()
        except Exception as e:  # noqa: BLE001 — ein Absturz ist ein gescheiterter Fall, kein Nachweis
            ok, name = False, f"{name} [Absturz {type(e).__name__}]"
        if not ok:
            f.append(name)

    soll("Lücke 24.12. erkannt, Feiertag 25.12. nicht", lambda: m.fehlende_sitzungen(T, C) == {"2026-12-28": ["2026-12-24"]})
    soll("^GDAXI: 24.12. ist keine Sitzung", lambda: m.fehlende_sitzungen("^GDAXI", C) == {})
    soll("SPY: Wochenende/Feiertag keine Lücke", lambda: m.fehlende_sitzungen("SPY", ["2026-12-24", "2026-12-28"]) == {})
    soll("Abzug = gespeicherte Rendite", lambda: m.abzuege(T, C, lambda t, d: {"2026-12-24": LR24}) == {"2026-12-28": LR24})
    soll("Sitzung auch in der DB unbekannt: kein Abzug", lambda: m.abzuege(T, C, lambda t, d: {}) == {})
    soll("zwei fehlende Sitzungen: Summe", lambda: nah(m.abzuege(
        "SPY", ["2026-12-21", "2026-12-24"], lambda t, d: {"2026-12-22": 0.01, "2026-12-23": -0.003})["2026-12-24"], 0.007, 1e-12))
    soll("ohne Lücke keine Abfrage", lambda: m.abzuege("SPY", ["2026-12-23", "2026-12-24"], _verboten) == {})

    def null_wirft():
        try:
            m.abzuege(T, C, lambda t, d: {"2026-12-24": None})
        except ValueError:
            return True
        return False
    soll("Rendite NULL in der DB → ValueError", null_wirft)
    # B7: die Zeile nach der Lücke wird nicht geschrieben → weder Fehler noch Abfrage
    def b7():
        gefragt = []
        try:
            ab = m.abzuege(T, C, lambda t, d: gefragt.append(d) or {"2026-12-24": None}, relevant=lambda t: t > "2026-12-28")
        except ValueError:
            return False
        return ab == {} and not gefragt
    soll("NULL vor nicht geschriebener Zeile blockiert nicht", b7)
    soll("relevante Lücke wird weiter bewertet",
         lambda: m.abzuege(T, C, lambda t, d: {"2026-12-24": LR24}, relevant=lambda t: t >= "2026-12-28") == {"2026-12-28": LR24})

    # Nachtrag (B1): 100 → 110 (neu, ohne Rendite) → 121; die Folgezeile trägt +21 %.
    # nt(zeilen) rechnet mit einem Download auf der Basis der Zeilen; nt(zeilen, frisch) mit einem anderen.
    def nt(zeilen, frisch=None):
        return m.nachtrag([{"date": x["date"], "log_return": x["log_return"]} for x in zeilen],
                          {x["date"]: x["close"] for x in zeilen} if frisch is None else frisch)

    def b1():
        neu, unklar = nt([z("2026-12-21", 100, 0.001), z("2026-12-22", 110, None), z("2026-12-23", 121, ln(1.21))])
        return (not unklar and nah(neu.get("2026-12-22"), ln(1.1), 1e-12) and nah(neu.get("2026-12-23"), ln(1.1), 1e-12)
                and set(neu) == {"2026-12-22", "2026-12-23"})
    soll("Nachtrag: Folgezeile mit Mehrtagesrendite wird aufgeteilt", b1)
    soll("Nachtrag: Folgezeile rechnet schon gegen den neuen Tag → bleibt", lambda: nt(
        [z("a", 100, 0.001), z("b", 110, None), z("c", 121, ln(1.1))]) == ({"b": ln(1.1)}, []))
    soll("Nachtrag: letzter Tag ohne Folgezeile", lambda: nt([z("a", 100, 0.001), z("b", 110, None)]) == ({"b": ln(1.1)}, []))

    def zwei():
        neu, unklar = nt([z("a", 100, 0.0), z("b", 110, None), z("c", 99, None), z("d", 121, ln(1.21)), z("e", 121, 0.0)])
        return (not unklar and nah(neu.get("b"), ln(1.1), 1e-12) and nah(neu.get("c"), ln(99 / 110), 1e-12)
                and nah(sum(neu.get(k, 9) for k in "bcd"), ln(1.21), 1e-12) and "e" not in neu)
    soll("Nachtrag: zwei Tage, Summe bleibt ln(121/100)", zwei)

    # R2-1: gespeicherter Anker auf alter Kursbasis (100), Download nach 1 % Dividende (99). Gerechnet wird nur
    # mit dem Download: Summe = ln(99,6/99) = +0,606 %, nicht −0,098 %.
    def dividende():
        neu, unklar = nt([z("a", 100, 0.0), z("b", 99.3, None), z("c", 99.6, ln(99.6 / 99))], {"a": 99, "b": 99.3, "c": 99.6})
        return (not unklar and nah(neu.get("b"), ln(99.3 / 99), 1e-12) and nah(neu.get("c"), ln(99.6 / 99.3), 1e-12))
    soll("Nachtrag: Anker auf alter Kursbasis (Dividende) → Rendite aus dem Download, Summe +0,606 %", dividende)
    # Split 2:1 vor dem neuen Tag: gespeichert 100 → 50 (neu) → 55 mit ln(1,1); der Download kennt 50 → 50 → 55
    soll("Nachtrag: Anker vor einem Split → neuer Tag 0 %, nicht −50 %", lambda: nt(
        [z("a", 100, 0.0), z("b", 50, None), z("c", 55, ln(1.1))], {"a": 50, "b": 50, "c": 55}) == ({"b": 0.0}, []))
    soll("Nachtrag: gespeicherte Schlüsse spielen keine Rolle", lambda: m.nachtrag(
        [{"date": "a", "log_return": 0.0, "close": 7}, {"date": "b", "log_return": None, "close": 7}],
        {"a": 100, "b": 110}) == ({"b": ln(1.1)}, []))
    for fehlt in "abc":
        soll(f"Nachtrag: Tag {fehlt} fehlt im Download → ungeklärt", lambda fehlt=fehlt: nt(
            [z("a", 100, 0.0), z("b", 110, None), z("c", 121, ln(1.21))],
            {k: v for k, v in {"a": 100, "b": 110, "c": 121}.items() if k != fehlt}) == ({}, ["b"]))
    soll("Nachtrag: keine Lesart passt → ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 121, 0.3)]) == ({}, ["b"]))
    soll("Nachtrag: 0,5 Bp neben der Mehrtagesrendite wird noch aufgeteilt", lambda: set(nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 121, ln(1.21) + 0.00005)])[0]) == {"b", "c"})
    soll("Nachtrag: 3 Bp neben der Mehrtagesrendite ist ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 121, ln(1.21) + 0.0003)]) == ({}, ["b"]))
    soll("Nachtrag: 3 Bp neben der Einzelrendite ist ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 121, ln(1.1) + 0.0003)]) == ({}, ["b"]))
    soll("Nachtrag: 1,2 Bp neben der Mehrtagesrendite ist ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 121, ln(1.21) + 0.00012)]) == ({}, ["b"]))
    # R3-1: beide Lesarten passen (der neue Tag bewegt 1 Bp) → nicht raten
    soll("Nachtrag: beide Lesarten passen → ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", 100.01, None), z("c", 100.02, ln(100.02 / 100))]) == ({}, ["b"]))
    soll("Nachtrag: neuer Tag ohne Bewegung, Lesarten gleich → füllen mit 0", lambda: nt(
        [z("a", 100, 0.0), z("b", 100, None), z("c", 101, ln(1.01))]) == ({"b": 0.0}, []))
    # Codex R3-1: 100 → 110,88 (zwei neue Tage) → 121,968, gespeicherte Folgerendite 45 Bp neben der Mehrtagesrendite
    soll("Nachtrag: Folgerendite 45 Bp daneben → ungeklärt statt Aufteilung", lambda: nt(
        [z("a", 100, 0.0), z("b", 110, None), z("c", 110.88, None), z("d", 121.968, ln(1.21968) + 0.0045)]) == ({}, ["b", "c"]))
    soll("Nachtrag: vorhandene Renditen bleiben (gemischte Basis)", lambda: nt(
        [z("a", 50, 0.01), z("b", 110, 0.09531018), z("c", 60.5, 0.09531018)]) == ({}, []))
    soll("Nachtrag: erste Zeile ohne Vorgänger bleibt leer", lambda: nt(
        [z("a", 100, None), z("b", 110, ln(1.1))]) == ({}, []))
    soll("Nachtrag: Kurs unbrauchbar → ungeklärt", lambda: nt(
        [z("a", 100, 0.0), z("b", None, None), z("c", 121, ln(1.21))]) == ({}, ["b"]))

    # R2-2 … R5-1: ein Schreibvorgang für alles. Scheitert er, ist nichts geschrieben; der nächste Lauf rechnet neu.
    def ein_vorgang():
        tab = {"a": 0.0, "b": None, "c": None, "d": ln(1.21968), "e": 0.0}
        fr = {"a": 100, "b": 110, "c": 110.88, "d": 121.968, "e": 121.968}
        lade = lambda _t, _ab: [{"date": k, "log_return": v} for k, v in sorted(tab.items())]  # noqa: E731
        rufe = []

        def schreibe(_t, werte):
            rufe.append(dict(werte))
            if len(rufe) == 1:
                raise RuntimeError("Verbindung weg")
            tab.update(werte)
        try:
            m.fuelle_null_renditen("X", fr, None, lade=lade, schreibe=schreibe)
        except RuntimeError:
            pass
        else:
            return False
        unberuehrt = tab["b"] is None and tab["c"] is None and tab["d"] == ln(1.21968)
        erg = m.fuelle_null_renditen("X", fr, None, lade=lade, schreibe=schreibe)
        return (unberuehrt and len(rufe) == 2 and set(rufe[0]) == set(rufe[1]) == {"b", "c", "d"}
                and erg == {"gefuellt": 2, "aufgeteilt": ["d"], "ungeklaert": []}
                and nah(tab["b"] + tab["c"] + tab["d"], ln(1.21968)) and nah(tab["d"], ln(1.1)))
    soll("ein Schreibvorgang für Kürzung und neue Tage; nach einem Fehler ist nichts geschrieben", ein_vorgang)

    # Codex R5-1: der erste Lauf scheitert beim Schreiben, der zweite sieht einen um 0,9 Bp korrigierten Schluss der
    # Folgezeile. Früher kürzte er ein zweites Mal; jetzt ist nach dem ersten Lauf nichts verändert.
    def zwei_downloads():
        tab = {"a": 0.0, "b": None, "c": None, "d": 0.09540927}
        c_ = 101 * math.exp(0.000275)
        lade = lambda _t, _ab: [{"date": k, "log_return": v} for k, v in sorted(tab.items())]  # noqa: E731

        def kaputt(_t, _w):
            raise RuntimeError("Verbindung weg")
        try:
            m.fuelle_null_renditen("X", {"a": 100, "b": 101, "c": c_, "d": 110.001}, None, lade=lade, schreibe=kaputt)
        except RuntimeError:
            pass
        else:
            return False
        erg = m.fuelle_null_renditen("X", {"a": 100, "b": 101, "c": c_, "d": 110.001 * math.exp(-0.00009)}, None,
                                     lade=lade, schreibe=lambda _t, w: tab.update(w))
        summe = sum(v for k, v in tab.items() if k != "a" and v is not None)
        # zulässig: unverändert und gemeldet, oder vollständig mit der ursprünglichen Summe; nie eine zweite Kürzung
        return ((erg["ungeklaert"] == ["b", "c"] and tab == {"a": 0.0, "b": None, "c": None, "d": 0.09540927})
                or (not erg["ungeklaert"] and nah(summe, 0.09540927, 2e-8)))
    soll("Schreibfehler, dann korrigierter Download: keine zweite Kürzung", zwei_downloads)

    # Der echte Schreibweg: lesen, prüfen, EIN Upsert mit vollständigen Zeilen
    def echter_weg(fehlt=None):
        import types as _t
        zeilen = {"b": {"date": "b", "open": 1.0, "high": 2.0, "low": 0.5, "close": 110.0, "volume": 7},
                  "c": {"date": "c", "open": None, "high": 3.0, "low": 1.5, "close": 121.0, "volume": 9}}
        prot = []

        class A:
            def __init__(self):
                self.art, self.tage, self.rows = "select", None, None

            def select(self, spalten):
                prot.append(("select", spalten))
                self.sp = spalten.split(",")
                return self

            def eq(self, *_a):
                return self

            def in_(self, _k, v):
                self.tage = list(v)
                return self

            def upsert(self, rows, on_conflict=None):
                self.art, self.rows = "upsert", rows
                prot.append(("upsert", on_conflict, [dict(r) for r in rows]))
                return self

            def update(self, *_a):
                prot.append(("update",))
                return self

            def execute(self):
                if self.art == "select":
                    # wie die Datenbank: nur die angefragten Spalten
                    return _t.SimpleNamespace(data=[{s: zeilen[k].get(s) for s in self.sp}
                                                    for k in self.tage if k in zeilen and k != fehlt])
                return _t.SimpleNamespace(data=[])
        try:
            m.schreibe_renditen(_t.SimpleNamespace(table=lambda _n: A()), "X", {"b": 0.1, "c": 0.2})
        except RuntimeError:
            return "RuntimeError", prot
        return "ok", prot

    def weg_ok():
        ausgang, prot = echter_weg()
        ups = [p for p in prot if p[0] == "upsert"]
        return (ausgang == "ok" and len(ups) == 1 and ups[0][1] == "ticker,date" and not [p for p in prot if p[0] == "update"]
                and ups[0][2] == [
                    {"ticker": "X", "date": "b", "open": 1.0, "high": 2.0, "low": 0.5, "close": 110.0, "volume": 7, "log_return": 0.1},
                    {"ticker": "X", "date": "c", "open": None, "high": 3.0, "low": 1.5, "close": 121.0, "volume": 9, "log_return": 0.2}])
    soll("Schreibweg: genau ein Upsert mit vollständigen Zeilen, kein Einzel-Update", weg_ok)

    def weg_viele():
        import types as _t
        tage = [f"t{i:04d}" for i in range(501)]
        ups, gelesen = [], []

        class A:
            def __init__(self):
                self.tage, self.rows = None, None

            def select(self, _s):
                return self

            def eq(self, *_a):
                return self

            def in_(self, _k, v):
                self.tage = list(v)
                gelesen.append(len(self.tage))
                return self

            def upsert(self, rows, on_conflict=None):
                self.rows = list(rows)
                return self

            def execute(self):
                if self.rows is not None:
                    ups.append(len(self.rows))
                    return _t.SimpleNamespace(data=[])
                return _t.SimpleNamespace(data=[{"date": k, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 0}
                                                for k in self.tage])
        m.schreibe_renditen(_t.SimpleNamespace(table=lambda _n: A()), "X", {k: 0.001 for k in tage})
        return ups == [501] and sum(gelesen) == 501
    soll("Schreibweg: auch 501 Zeilen gehen in genau einem Upsert (kein Aufteilen in Pakete)", weg_viele)

    def weg_fehlt():
        ausgang, prot = echter_weg(fehlt="c")
        return ausgang == "RuntimeError" and not [p for p in prot if p[0] in ("upsert", "update")]
    soll("Schreibweg: eine Zeile ist verschwunden → Fehler, nichts geschrieben", weg_fehlt)

    def seiten():
        zeilen = [{"date": f"9{i:05d}", "log_return": 0.0} for i in range(1002)]
        zeilen[-1]["log_return"] = None

        class A:
            def __init__(self):
                self.ab, self.n = "", None

            def select(self, *_a):
                return self

            def eq(self, *_a):
                return self

            def gte(self, _k, v):
                self.ab = v
                return self

            def order(self, *_a, **_k):
                return self

            def limit(self, n):
                self.n = n
                return self

            def execute(self):
                import types as _t
                return _t.SimpleNamespace(data=[dict(x) for x in zeilen if x["date"] >= self.ab][:self.n])
        import types as _t
        geschr = []
        erg = m.fuelle_null_renditen("X", {"901000": 100, "901001": 110}, None, _t.SimpleNamespace(table=lambda _n: A()),
                                     schreibe=lambda _tk, w: geschr.extend(w.items()))
        return erg["gefuellt"] == 1 and len(geschr) == 1 and geschr[0][0] == "901001" and nah(geschr[0][1], ln(1.1))
    soll("fehlende Rendite hinter der ersten Ladeseite (1 002 Zeilen) wird gefüllt", seiten)

    def faul():
        lade = lambda _t, _ab: [{"date": "a", "log_return": None}, {"date": "b", "log_return": 0.01}]  # noqa: E731
        geladen = []
        erg = m.fuelle_null_renditen("X", lambda: geladen.append(1) or {}, None, lade=lade, schreibe=_verboten)
        return erg == {"gefuellt": 0, "aufgeteilt": [], "ungeklaert": []} and not geladen
    soll("ohne fehlende Rendite kein Download und kein Schreiben", faul)
    return f


print("[Kern]")
kf = kern(sl)
pruefe(f"Handfälle zu Abzug und Nachtrag{': ' + '; '.join(kf) if kf else ''}", not kf)
pruefe("Sollwert entspricht Schluss 24.12.", nah(SOLL, ln(6247.5298 / 6257.1899), 1e-6))


# ── Eine Tabelle im Speicher für alle Schreiber ──────────────────────────────────────────────────────────────────────
TAB: dict[tuple, dict] = {}
stand = {"kaputt": False, "updates": 0, "upserts": 0, "upsert_kaputt": False}
geschrieben: list[dict] = []


class Anfrage:
    def __init__(self, name="prices"):
        self.name, self.art, self.filter, self.n, self.ab, self.werte = name, "select", [], None, False, None

    def select(self, *_a, **_k):
        return self

    def update(self, werte):
        self.art, self.werte = "update", werte
        return self

    def upsert(self, zeilen=None, *_a, **_k):
        # tickers-Metadaten im Voll-Backfill: ohne Belang. prices: eine Anfrage, ganz oder gar nicht
        self.art, self.werte = ("upsert", list(zeilen)) if self.name == "prices" else ("nichts", None)
        return self

    def eq(self, k, v):
        self.filter.append(lambda r: r.get(k) == v)
        return self

    def lt(self, k, v):
        self.filter.append(lambda r: r[k] < v)
        return self

    def gt(self, k, v):
        self.filter.append(lambda r: r[k] > v)
        return self

    def gte(self, k, v):
        self.filter.append(lambda r: r[k] >= v)
        return self

    def lte(self, k, v):
        self.filter.append(lambda r: r[k] <= v)
        return self

    def in_(self, k, v):
        self.filter.append(lambda r: r[k] in v)
        return self

    def is_(self, k, _null):
        self.filter.append(lambda r: r.get(k) is None)
        return self

    def order(self, _k, desc=False):
        self.ab = desc
        return self

    def limit(self, n):
        self.n = n
        return self

    def range(self, a, b):
        self.bereich = (a, b)
        return self

    def execute(self):
        if stand["kaputt"]:
            raise RuntimeError("DB weg")
        if self.art == "nichts":
            return types.SimpleNamespace(data=[])
        if self.art == "upsert":
            stand["upserts"] += 1
            if stand["upsert_kaputt"]:
                raise RuntimeError("Verbindung weg")
            for r in self.werte:
                TAB.setdefault((r["ticker"], r["date"]), {}).update(r)
            return types.SimpleNamespace(data=[])
        treffer = [k for k in sorted(TAB, key=lambda k: k[1], reverse=self.ab) if all(p(TAB[k]) for p in self.filter)]
        if hasattr(self, "bereich"):
            treffer = treffer[self.bereich[0]:self.bereich[1] + 1]
        if self.n is not None:
            treffer = treffer[:self.n]
        if self.art == "update":
            stand["updates"] += 1
            for k in treffer:
                TAB[k].update(self.werte)
        return types.SimpleNamespace(data=[copy.deepcopy(TAB[k]) for k in treffer])


def _upsert(zeilen):
    """Wie upsert_prices: nur gesendete Spalten ändern sich."""
    if stand["kaputt"]:
        raise RuntimeError("DB weg")
    for r in zeilen:
        geschrieben.append(dict(r))
        TAB.setdefault((r["ticker"], r["date"]), {}).update(r)


def tabelle(ticker, zeilen):
    """TAB neu: [(Datum, Schluss, Rendite[, Quelle])]."""
    TAB.clear()
    geschrieben.clear()
    for d, c, r, *q in zeilen:
        TAB[(ticker, d)] = {"ticker": ticker, "date": d, "close": c, "log_return": r, "tdom": 1, "tdoy": 1,
                            "source": q[0] if q else "yahoo"}


def renditen(ticker):
    return {k[1]: v.get("log_return") for k, v in sorted(TAB.items()) if k[0] == ticker}


sb = types.ModuleType("shared.supabase_client")
sb.get_client = lambda *a, **k: types.SimpleNamespace(table=lambda _t: Anfrage(_t))
sb.upsert_prices = _upsert
sb.upsert_tickers = lambda *a, **k: None
sb.fetch_prices = lambda *a, **k: _verboten()
sys.modules["shared.supabase_client"] = sb

import shared.yahoo_downloader as yd  # noqa: E402 — der ECHTE Parser und das echte preprocess
download = {"df": None}
ECHTER_DOWNLOAD = yd.download_data
yd.download_data = lambda *a, **k: download["df"].copy()
yd.clear_cache = lambda: None


def werte():
    return {r["date"]: r.get("log_return") for r in geschrieben}


print("[Schreiber: fehlende Sitzung]")
import scripts.intraday_refresh as ir  # noqa: E402
ir.download_data = yd.download_data
ir._heute = lambda: date(2026, 12, 28)      # feste Uhr: das Schreibfenster hängt am Lauftag
BESTAND_STOXX = [("2026-12-22", C["2026-12-22"], 0.001), ("2026-12-23", C["2026-12-23"], 0.011), ("2026-12-24", 6257.1899, LR24)]


def intraday(ticker=T, gruppe="eu"):
    geschrieben.clear()
    ok, err = ir.refresh_tickers([ticker], gruppe)
    return ok, err, werte()


tabelle(T, BESTAND_STOXX)
download["df"] = rahmen(C)
ok, err, w = intraday()
pruefe("intraday: 28.12. gegen den 24.12.", ok == 1 and not err and nah(w.get("2026-12-28"), SOLL))
pruefe("intraday: 23.12. unverändert", nah(w.get("2026-12-23"), ln(C["2026-12-23"] / C["2026-12-22"])))
pruefe("intraday: Rendite 24.12. in der Tabelle unberührt", renditen(T)["2026-12-24"] == LR24)
ok, err, w2 = intraday()
pruefe("intraday: zweiter Lauf auf demselben Bestand schreibt dasselbe", w2 == w)
tabelle(T, BESTAND_STOXX)
stand["kaputt"] = True
ok, err, w = intraday()
stand["kaputt"] = False
pruefe("intraday: Ladefehler → Ticker rot, nichts geschrieben", ok == 0 and err == [T] and not w)

import scripts.nightly_refresh as nr  # noqa: E402


class _Tag(date):
    heute = (2026, 12, 28)

    @classmethod
    def today(cls):
        return cls(*cls.heute)


def nightly(heute=(2026, 12, 28)):
    geschrieben.clear()
    nr._FEHLGESCHLAGEN.clear()
    _Tag.heute = heute
    calc = types.ModuleType("shared.calculations")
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


# Echtes preprocess verwirft die erste Zeile: der Download beginnt deshalb einen Tag früher
tabelle(T, BESTAND_STOXX)
download["df"] = rahmen({"2026-12-21": 6150.0, **C})
w = nightly()
pruefe("nightly (echtes preprocess): 28.12. gegen den 24.12.", nah(w.get("2026-12-28"), SOLL) and not nr._FEHLGESCHLAGEN)
stand["kaputt"] = True
w = nightly()
stand["kaputt"] = False
pruefe("nightly: Ladefehler → Lauf rot, nichts geschrieben", not w and bool(nr._FEHLGESCHLAGEN))

# B7: 22.12. fehlt bei Yahoo, steht ohne Rendite in der DB; am 08.01. liegt die Folgezeile (23.12.) außerhalb des
# Schreibfensters, die Lücke aber noch in den letzten 15 Zeilen des Downloads
_sitz = [d for d in (date(2026, 12, 14) + timedelta(days=i) for i in range(26))
         if d.weekday() < 5 and d not in (date(2026, 12, 25), date(2027, 1, 1), date(2026, 12, 22))]
download["df"] = rahmen({d.isoformat(): 6000.0 + i for i, d in enumerate(_sitz)})
tabelle(T, [("2026-12-21", 6004.0, 0.001), ("2026-12-22", 6004.5, None), ("2026-12-23", 6005.0, 0.0001)])
w = nightly((2027, 1, 8))
pruefe("nightly: NULL-Rendite außerhalb des Schreibfensters blockiert nicht (B7)",
       not nr._FEHLGESCHLAGEN and "2027-01-08" in w and min(w) >= "2027-01-01")
tabelle(T, [("2026-12-30", 6009.0, 0.001), ("2026-12-31", 6009.5, None)])
download["df"] = rahmen({d.isoformat(): 6000.0 + i for i, d in enumerate(_sitz) if d != date(2026, 12, 31)})
w = nightly((2027, 1, 5))
pruefe("nightly: NULL-Rendite vor einer geschriebenen Zeile bleibt ein Fehler", not w and bool(nr._FEHLGESCHLAGEN))

print("[Schreiber: Devisen über den echten Parser (A1)]")
from verify_devisen_datum import antwort, u  # noqa: E402
FX = "EURUSD=X"
fr, mo, di, mi, do = (u(2026, 12, t) for t in (4, 7, 8, 9, 10))
ir._heute = lambda: date(2026, 12, 10)
BESTAND_FX = [("2026-12-04", 1.00, 0.0), ("2026-12-07", 1.01, ln(1.01 / 1.00)), ("2026-12-08", 1.03, ln(1.03 / 1.01))]
SOLL_FX = {"2026-12-07": ln(1.01 / 1.00), "2026-12-08": ln(1.03 / 1.01), "2026-12-09": ln(1.05 / 1.03)}
for name, kerzen in (("Dienstag ohne Schluss", [(fr, .99), (mo, 1.0), (di, 1.01, None), (mi, 1.03), (do, 1.05)]),
                     ("Dienstag fehlt ganz", [(fr, .99), (mo, 1.0), (mi, 1.03), (do, 1.05)]),
                     ("Dienstag ohne Eröffnung", [(fr, .99), (mo, 1.0), (di, None, 1.02), (mi, 1.03), (do, 1.05)])):
    tabelle(FX, BESTAND_FX)
    download["df"] = yd._parse_yahoo_response(antwort(kerzen, symbol=FX))
    for lauf in (1, 2):
        ok, err, _ = intraday(FX)
        r = renditen(FX)
        pruefe(f"{name}, Lauf {lauf}: jede Tagesrendite stimmt, Schlüsse 1,01 / 1,03 / 1,05",
               ok == 1 and all(nah(r.get(d), s, 2e-8) for d, s in SOLL_FX.items())
               and [TAB[(FX, d)]["close"] for d in SOLL_FX] == [1.01, 1.03, 1.05])

print("[Stundenlauf: zehn Tage laden, fünf schreiben (2026-12-31)]")
# Yahoo nach Weihnachten 2026: „5d“ beginnt bei Devisen am 28.12. und ist bei Futures leer, „10d“ reicht weiter zurück.
# Die Eröffnung vom 29.12. (= Schluss vom 28.12.) hat Yahoo nach dem letzten Nightly von 1,030 auf 1,031 geändert.
KERZEN_FX = [(u(2026, 12, t), k) for t, k in ((17, 1.00), (18, 1.005), (21, 1.01), (22, 1.012), (23, 1.015), (24, 1.02),
                                              (28, 1.025), (29, 1.031), (30, 1.04), (31, 1.05))]
# (Eröffnung, Schluss) verschieden: über den Devisenweg käme als Schluss die Eröffnung des Folgetags heraus
KERZEN_GC = [(u(2026, 12, t, 5), o, c) for t, o, c in ((21, 90.0, 101.0), (22, 91.0, 104.0), (23, 92.0, 105.0),
                                                       (24, 93.0, 107.0), (28, 94.0, 106.0), (29, 95.0, 108.0), (30, 96.0, 110.0))]
SOLL_28 = ln(1.031 / 1.025)     # Schluss 28.12. gegen Schluss 24.12.
ALT_28 = ln(1.030 / 1.025)
ir._heute = lambda: date(2026, 12, 31)
BESTAND_28 = [("2026-12-24", 1.025, ln(1.025 / 1.02)), ("2026-12-28", 1.030, ALT_28)]
abrufe: list[dict] = []


def yahoo(ticker, params, _timeout):
    abrufe.append(dict(params))
    futures, kurz = ticker.endswith("=F"), params.get("range") == "5d"
    if futures and kurz:
        return {"chart": {"result": [{"meta": {"symbol": ticker}, "indicators": {"quote": [{}]}}]}}
    if futures:
        return antwort(KERZEN_GC, art="FUTURE", zone="America/New_York", symbol=ticker)
    return antwort(KERZEN_FX[-4:] if kurz else KERZEN_FX, symbol=ticker)


def stundenlauf(ticker, gruppe):
    """Der echte refresh_tickers über den echten download_data; nur die HTTP-Antwort ist gestellt."""
    abrufe.clear()
    if hasattr(ECHTER_DOWNLOAD, "clear"):
        ECHTER_DOWNLOAD.clear()
    alt_dl, alt_f = ir.download_data, yd._fetch_yahoo
    ir.download_data, yd._fetch_yahoo = ECHTER_DOWNLOAD, yahoo
    try:
        return intraday(ticker, gruppe)
    finally:
        ir.download_data, yd._fetch_yahoo = alt_dl, alt_f


def zeile_28():
    tabelle(FX, BESTAND_28)
    ok, err, _ = stundenlauf(FX, "fx")
    z = TAB[(FX, "2026-12-28")]
    return ok, err, z["close"], z["log_return"], [a.get("range") for a in abrufe]


def gold():
    tabelle("GC=F", [])
    ok, err, w = stundenlauf("GC=F", "us")
    return ok, err, w, [a.get("range") for a in abrufe]


ok, err, close, lr, bereich = zeile_28()
pruefe("Devisen nach Feiertag: geänderter Schluss vom 28.12. bekommt seine neue Rendite",
       ok == 1 and not err and close == 1.031 and nah(lr, SOLL_28, 2e-8) and bereich == ["10d"])
ok, err, w, bereich = gold()
pruefe("Futures: Schluss und Rendite aus der 10-Tage-Antwort, geschrieben ab 28.12.",
       ok == 1 and not err and bereich == ["10d"] and sorted(w) == ["2026-12-28", "2026-12-29", "2026-12-30"]
       and TAB[("GC=F", "2026-12-30")]["close"] == 110.0 and nah(w["2026-12-30"], ln(110 / 108), 2e-8)
       and nah(w["2026-12-28"], ln(106 / 107), 2e-8))
_z = ir.ZEITRAUM
ir.ZEITRAUM = "5d"
try:
    ok, err, close, lr, bereich = zeile_28()
    pruefe("Mutation 5d, Devisen: Abruf läuft, der geänderte Schluss vom 28.12. bleibt aber liegen",
           ok == 1 and not err and close == 1.030 and nah(lr, ALT_28) and bereich == ["5d"])
    ok, err, w, bereich = gold()
    pruefe("Mutation 5d, Futures: leere Antwort, nichts geschrieben",
           ok == 0 and err == ["GC=F"] and not w and bereich == ["5d"])
finally:
    ir.ZEITRAUM = _z

# Schreibfenster an einer Aktie: Yahoo hat den Schluss vom 21.12. (alt 102) auf 103 geändert, der 22.12. fehlt im Download.
SPY_NEU = {"2026-12-18": 100.0, "2026-12-21": 103.0, "2026-12-23": 105.0, "2026-12-24": 106.0, "2026-12-28": 107.0,
           "2026-12-29": 108.0, "2026-12-30": 109.0}
SPY_ALT = [("2026-12-18", 100.0, 0.001), ("2026-12-21", 102.0, ln(1.02)), ("2026-12-22", 104.0, None),
           ("2026-12-23", 105.0, ln(105 / 104)), ("2026-12-24", 106.0, ln(106 / 105))]


def spy(bestand, kurse):
    """(ok, Fehler, geschriebene Tage, Grund „gespeicherte Rendite unbekannt“ im Log)"""
    tabelle("SPY", bestand)
    download["df"] = rahmen(kurse)
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        ok, err, w = intraday("SPY", "us")
    return ok, err, sorted(t[5:] for t in w), "gespeicherte Rendite unbekannt" in log.getvalue()


def altbestand():
    """Zeilen vor dem Schreibfenster bleiben, eine NULL-Rendite dort blockiert den Ticker nicht."""
    raus = spy(SPY_ALT, SPY_NEU)
    return raus + (TAB[("SPY", "2026-12-21")]["close"], TAB[("SPY", "2026-12-28")].get("log_return") if raus[0] else None)


def kurze_antwort():
    """Yahoo liefert erst ab 28.12.: dessen Schluss bleibt, weil seine Rendite nicht berechenbar ist."""
    raus = spy([("2026-12-24", 106.0, 0.01), ("2026-12-28", 106.5, 0.004)], {t: k for t, k in SPY_NEU.items() if t >= "2026-12-28"})
    z = TAB[("SPY", "2026-12-28")]
    return raus + (z["close"], z["log_return"])


def luecke_im_fenster():
    """28.12. fehlt im Download und trägt in der DB keine Rendite: der 29.12. ist unbestimmt, nichts wird geschrieben."""
    return spy([("2026-12-24", 106.0, 0.01), ("2026-12-28", 107.0, None)], {t: k for t, k in SPY_NEU.items() if t != "2026-12-28"})


def eine_zeile():
    return spy([("2026-12-30", 108.5, 0.004)], {"2026-12-30": 109.0})


def alter_download():
    """Jüngste Kerze 23.12., Lauf am 31.12.: alles liegt vor der Grenze am Lauftag (25.12.)."""
    return spy([("2026-12-18", 100.0, 0.001)], {t: k for t, k in SPY_NEU.items() if t <= "2026-12-23"})


NEU3, R28 = ["12-28", "12-29", "12-30"], round(ln(107 / 106), 8)
ROT = (0, ["SPY"], [], False)
pruefe("Altbestand vor dem Schreibfenster unberührt, alte NULL-Lücke blockiert nicht", altbestand() == (1, [], NEU3, False, 102.0, R28))
pruefe("kurze Antwort: Zeile ohne Vortag wird nicht überschrieben", kurze_antwort() == (1, [], NEU3[1:], False, 106.5, 0.004))
pruefe("NULL-Lücke im Schreibfenster: Ticker rot, nichts geschrieben", luecke_im_fenster() == (0, ["SPY"], [], True))
pruefe("nur eine Kerze: Ticker rot, nichts geschrieben", eine_zeile() == ROT)
pruefe("veralteter Download: Ticker rot, nichts vor dem Nightly-Fenster geschrieben", alter_download() == ROT)
pruefe("Lauf nach dem Nightly (31.12., Kerze vom 29.12.): Beginn 25.12. = Fenster des nächsten Nightly am 1.1.",
       ir.schreibbeginn(date(2026, 12, 29)) == "2026-12-25" == (date(2027, 1, 1) - timedelta(days=7)).isoformat()
       and ir.schreibbeginn(date(2026, 12, 31)) == "2026-12-26")
NR_TEXT = (WURZEL / "scripts" / "nightly_refresh.py").read_text(encoding="utf-8")
pruefe("Nightly schreibt dieselben sieben Tage, auf die der Stundenlauf begrenzt ist",
       ir.NIGHTLY_TAGE == 7 and NR_TEXT.count("_cutoff = (date.today() - __import__('datetime').timedelta(days=7))") == 1)
IR_ECHT, IR_QUELLE = ir, (WURZEL / "scripts" / "intraday_refresh.py").read_text(encoding="utf-8")
# Je Mutation das erwartete Fehlerbild: eine abgefangene Ausnahme gilt nicht als erkannt.
for name, alt, neu, fall, bild in (
        ("Schreibfenster entfernt", '(df.index.strftime("%Y-%m-%d") >= _start) & df["log_return"]', 'df["log_return"]', altbestand,
         (1, [], ["12-21", "12-23", "12-24"] + NEU3, False, 103.0, R28)),
        ("Lückenprüfung ohne Fenster", "bereinige(ticker, df, relevant=lambda _t: _t >= _start)", "bereinige(ticker, df)", altbestand,
         (0, ["SPY"], [], True, 102.0, None)),
        ("Zeile ohne Rendite wird geschrieben", ' & df["log_return"].notna()]', "]", kurze_antwort, (1, [], NEU3, False, 107.0, 0.004)),
        ("Lückenprüfung prüft nichts", "relevant=lambda _t: _t >= _start)", "relevant=lambda _t: False)", luecke_im_fenster,
         (1, [], NEU3[1:], False)),
        ("leeres Schreibfenster gilt als Erfolg", "            if df.empty:\n", "            if False:\n", eine_zeile, (1, [], [], False)),
        ("Grenze am Lauftag entfernt", ", _heute() - timedelta(days=NIGHTLY_TAGE - 1))", ", juengste - timedelta(days=SCHREIB_TAGE))",
         alter_download, (1, [], ["12-21", "12-23"], False))):
    if IR_QUELLE.count(alt) != 1:
        pruefe(f"Mutation {name}: Anker {IR_QUELLE.count(alt)}× gefunden", False)
        continue
    ir = types.ModuleType("ir_probe")
    ir.__file__ = IR_ECHT.__file__
    exec(compile(IR_QUELLE.replace(alt, neu), "intraday_refresh.py", "exec"), ir.__dict__)
    ir.download_data, ir._heute = yd.download_data, IR_ECHT._heute
    ist = fall()
    pruefe(f"Mutation zeigt ihr Fehlerbild: {name}" + ("" if ist == bild else f" — {ist}"), ist == bild)
ir = IR_ECHT
abrufe.clear()
_alt_f, yd._fetch_yahoo = yd._fetch_yahoo, yahoo
try:
    ECHTER_DOWNLOAD("SPY", period="11d")
    _meldung = "keine"
except ValueError as e:
    _meldung = str(e)
finally:
    yd._fetch_yahoo = _alt_f
pruefe(f"unbekannter Zeitraum: Fehler statt „max“, kein Abruf ({_meldung[:40]})", "11d" in _meldung and not abrufe)

print("[Nachtrag: Nightly Phase C + D gegen die Tabelle (B1, R2-1, R2-2)]")


def phase_cd(heute=(2026, 12, 28)):
    """Die echten Funktionen des Nightly: Phase C trägt den Tag nach, Phase D füllt die Renditen."""
    _Tag.heute = heute
    altd, nr.date = nr.date, _Tag
    try:
        c = nr.health_check(["SPY"])
        return c, nr.fuelle_fehlende_renditen(["SPY"])
    finally:
        nr.date = altd


def kette_b1():
    tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-23", 121.0, ln(1.21)), ("2026-12-24", 133.1, ln(1.1))])
    download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0, "2026-12-24": 133.1})
    c, dd = phase_cd()
    r = renditen("SPY")
    return (c["auto_fixed"] == 1 and dd == {"null": 1, "gefuellt": 1, "fehler": [], "ungeklaert": []}
            and nah(r.get("2026-12-22"), ln(1.1)) and nah(r["2026-12-23"], ln(1.1)) and nah(r["2026-12-24"], ln(1.1)))


pruefe("Phase C + D: 22.12. nachgetragen → Folgerendite aufgeteilt, Summe bleibt +21 %", kette_b1())
r = renditen("SPY")
c, dd = phase_cd()
pruefe("zweiter Lauf ändert nichts", dd == {"null": 0, "gefuellt": 0, "fehler": [], "ungeklaert": []} and renditen("SPY") == r)

# R2-1: Anker in der DB auf alter Kursbasis (100), der Download führt ihn nach 1 % Dividende als 99
tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-23", 99.6, ln(99.6 / 99)), ("2026-12-24", 99.6, 0.0)])
download["df"] = rahmen({"2026-12-21": 99.0, "2026-12-22": 99.3, "2026-12-23": 99.6, "2026-12-24": 99.6})
c, dd = phase_cd()
r = renditen("SPY")
pruefe("Phase C + D, Dividende zwischen Anker und Nachtrag: Summe +0,606 %, nicht −0,098 %",
       dd["gefuellt"] == 1 and not dd["ungeklaert"] and nah(r["2026-12-22"] + r["2026-12-23"], ln(99.6 / 99))
       and nah(r["2026-12-22"], ln(99.3 / 99)))
tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-23", 55.0, ln(1.1)), ("2026-12-24", 55.0, 0.0)])
download["df"] = rahmen({"2026-12-21": 50.0, "2026-12-22": 50.0, "2026-12-23": 55.0, "2026-12-24": 55.0})
c, dd = phase_cd()
r = renditen("SPY")
pruefe("Phase C + D, Split vor dem Nachtrag: +10 %, nicht −45 %",
       dd["gefuellt"] == 1 and nah(r["2026-12-22"], 0.0) and nah(r["2026-12-23"], ln(1.1)))
tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-23", 121.0, 0.3), ("2026-12-24", 121.0, 0.0)])
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0, "2026-12-24": 121.0})
c, dd = phase_cd()
pruefe("Phase C + D, Folgerendite passt zu keiner Lesart: gemeldet, Rendite bleibt leer",
       dd["ungeklaert"] == ["SPY 2026-12-22"] and renditen("SPY")["2026-12-22"] is None and renditen("SPY")["2026-12-23"] == 0.3)

# R2-2 … R5-1: das Schreiben der Phase D scheitert; nichts ist verändert, der nächste Nightly rechnet neu
tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-23", 121.0, ln(1.21)), ("2026-12-24", 133.1, ln(1.1))])
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0, "2026-12-24": 133.1})
stand.update(updates=0, upserts=0, upsert_kaputt=True)
c, dd = phase_cd()
stand["upsert_kaputt"] = False
zw = renditen("SPY")
c2, dd2 = phase_cd()
r = renditen("SPY")
pruefe("Phase D scheitert beim Schreiben: Fehler gemeldet, Tag offen, Folgezeile unverändert",
       len(dd["fehler"]) == 1 and zw["2026-12-22"] is None and zw["2026-12-23"] == ln(1.21))
pruefe("nächster Lauf: Summe +21 %, keine doppelte Bewegung",
       dd2["gefuellt"] == 1 and not dd2["fehler"] and nah(r["2026-12-22"] + r["2026-12-23"], ln(1.21)))
pruefe("Phase D schreibt je Ticker in einem Vorgang, ohne Einzel-Updates", stand["upserts"] == 2 and stand["updates"] == 0)

# Rückbau: Phase D ruft die Regel nicht mehr auf → die Kette muss rot werden (Codex R2-5)
_echt = sl.fuelle_null_renditen
sl.fuelle_null_renditen = lambda *a, **k: {"gefuellt": 0, "aufgeteilt": [], "ungeklaert": []}
try:
    pruefe("Rückbau „Phase D füllt nichts“ fällt auf", not kette_b1())
finally:
    sl.fuelle_null_renditen = _echt
NR_QUELLE = (WURZEL / "scripts" / "nightly_refresh.py").read_text(encoding="utf-8")


def mutiert(modul, quelle, funktion, alt, neu, fall) -> str:
    """Tauscht `funktion` im Modul gegen eine mutierte Fassung, führt `fall` aus. Rückgabe '' wenn der Fall rot wird."""
    teil = next(ast.get_source_segment(quelle, k) for k in ast.parse(quelle).body
                if isinstance(k, ast.FunctionDef) and k.name == funktion)
    if teil.count(alt) != 1:
        return f"Anker {teil.count(alt)}× gefunden"
    echt_fn = getattr(modul, funktion)
    exec(compile(teil.replace(alt, neu), f"{funktion}_mutiert", "exec"), modul.__dict__)
    try:
        return "bleibt grün" if fall() else ""
    except Exception as e:  # noqa: BLE001 — ein Absturz ist kein Nachweis
        return f"Absturz {type(e).__name__}"
    finally:
        setattr(modul, funktion, echt_fn)


def zwei_ticker():
    tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-22", 110.0, ln(1.1))])
    for dd_, c_, r_ in [("2026-12-21", 100.0, 0.001), ("2026-12-22", 110.0, None), ("2026-12-23", 121.0, ln(1.1))]:
        TAB[("IWM", dd_)] = {"ticker": "IWM", "date": dd_, "close": c_, "log_return": r_, "tdom": 1, "tdoy": 1, "source": "yahoo"}
    download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0})
    _Tag.heute = (2026, 12, 28)
    altd, nr.date = nr.date, _Tag
    try:
        erg_ = nr.fuelle_fehlende_renditen(["SPY", "IWM"])
    finally:
        nr.date = altd
    return erg_ == {"null": 1, "gefuellt": 1, "fehler": [], "ungeklaert": []} and nah(renditen("IWM")["2026-12-22"], ln(1.1))


pruefe("Phase D mit zwei Tickern: die offene Rendite des zweiten wird gefüllt", zwei_ticker())
for _name, _alt, _neu in [("Phase D bearbeitet nur den ersten Ticker", "    for ticker in tickers:\n", "    for ticker in tickers[:1]:\n"),
                          ("Phase D verschluckt Ungeklärtes", '                erg["ungeklaert"] += ', '                _ = ')]:
    _fall = zwei_ticker if "ersten" in _name else (lambda: (
        tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-22", 110.0, None), ("2026-12-23", 121.0, 0.3)]),
        download.__setitem__("df", rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0})),
        phase_cd()[1]["ungeklaert"] == ["SPY 2026-12-22"])[-1])
    pruefe(f"Grundlinie für „{_name}“", _fall())
    _m = mutiert(nr, NR_QUELLE, "fuelle_fehlende_renditen", _alt, _neu, _fall)
    pruefe(f"Mutation fällt auf: {_name}{' — ' + _m if _m else ''}", not _m)
pruefe("der Nightly ruft Phase D über diese Funktion", NR_QUELLE.count("        _bf = fuelle_fehlende_renditen(tickers)\n") == 1)

tabelle("SPY", [(f"2026-12-{t}", 100.0 + i, ln((100.0 + i) / (99.0 + i))) for i, t in enumerate((21, 22, 23, 24))])
TAB[("SPY", "2026-12-21")]["log_return"] = None
TAB[("SPY", "2026-12-23")]["log_return"] = None
download["df"] = rahmen({f"2026-12-{t}": 100.0 + i for i, t in enumerate((21, 22, 23, 24))})
c, dd = phase_cd()
pruefe("erste Zeile des Tickers bleibt leer, spätere wird gefüllt",
       renditen("SPY")["2026-12-21"] is None and dd["gefuellt"] == 1 and not dd["ungeklaert"]
       and nah(renditen("SPY")["2026-12-23"], ln(102 / 101)))

print("[Nachtrag: fix_missing_days (R2-1)]")
import scripts.fix_missing_days as fmd  # noqa: E402
fmd.upsert_prices, fmd.get_client = _upsert, sb.get_client
tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-23", 99.6, ln(99.6 / 99))])
download["df"] = rahmen({"2026-12-21": 99.0, "2026-12-22": 99.3, "2026-12-23": 99.6})
fmd.FEHLER.clear()
n = fmd.download_and_fill("SPY", [date(2026, 12, 22)])
r = renditen("SPY")
pruefe("Lückenfüller, Dividende zwischen Anker und Nachtrag: Summe +0,606 %",
       n == 1 and not fmd.FEHLER and nah(r["2026-12-22"] + r["2026-12-23"], ln(99.6 / 99)))
tabelle("SPY", [("2026-12-18", 100.0, 0.0), ("2026-12-23", 121.0, ln(1.21))])
download["df"] = rahmen({"2026-12-22": 110.0, "2026-12-23": 121.0})
fmd.FEHLER.clear()
n = fmd.download_and_fill("SPY", [date(2026, 12, 22)])
pruefe("Lückenfüller, Anker fehlt im Download: Fehler gemeldet, Rendite bleibt leer",
       bool(fmd.FEHLER) and renditen("SPY")["2026-12-22"] is None and nah(renditen("SPY")["2026-12-23"], ln(1.21)))
fmd.FEHLER.clear()
# R3-2: der erste Lauf hat den 03.11. eingefügt, die Folgezeile gekürzt und ist vor dem Füllen abgebrochen
OFFEN = [("2026-10-28", 96.0, 0.0), ("2026-10-29", 97.0, ln(97 / 96)), ("2026-10-30", 98.0, ln(98 / 97)),
         ("2026-11-02", 100.0, ln(100 / 98)), ("2026-11-03", 110.0, None), ("2026-11-04", 121.0, ln(1.1))]
tabelle("SPY", OFFEN)
download["df"] = rahmen({d_: c_ for d_, c_, _ in OFFEN})
_Tag.heute = (2026, 12, 28)
_alt_argv, sys.argv, _alt_date, fmd.date = sys.argv, ["fix_missing_days.py", "--ticker", "SPY"], fmd.date, _Tag
try:
    rc = fmd.main()
finally:
    sys.argv, fmd.date = _alt_argv, _alt_date
pruefe("Lückenfüller, Wiederholungslauf: offene Rendite einer vorhandenen Zeile wird gefüllt",
       rc == 0 and nah(renditen("SPY")["2026-11-03"], ln(1.1)) and nah(renditen("SPY")["2026-11-04"], ln(1.1)))
tabelle("SPY", OFFEN)
download["df"] = rahmen({d_: c_ for d_, c_, _ in OFFEN if d_ != "2026-11-02"})
_alt_argv, sys.argv, _alt_date, fmd.date = sys.argv, ["fix_missing_days.py", "--ticker", "SPY"], fmd.date, _Tag
try:
    rc = fmd.main()
finally:
    sys.argv, fmd.date = _alt_argv, _alt_date
pruefe("Lückenfüller, Wiederholungslauf: nicht klärbare offene Rendite → Exit 1",
       rc == 1 and renditen("SPY")["2026-11-03"] is None)
fmd.FEHLER.clear()


def offen_und_loch():
    """Offene Rendite am 03.11. UND fehlende Zeile am 05.11.: ein Lauf klärt beides."""
    tabelle("SPY", OFFEN + [("2026-11-06", 146.41, ln(1.21))])
    download["df"] = rahmen({**{d_: c_ for d_, c_, _ in OFFEN}, "2026-11-05": 133.1, "2026-11-06": 146.41})
    fmd.FEHLER.clear()
    _Tag.heute = (2026, 12, 28)
    alt_argv, sys.argv, alt_date, fmd.date = sys.argv, ["fix_missing_days.py", "--ticker", "SPY"], fmd.date, _Tag
    try:
        rc_ = fmd.main()
    finally:
        sys.argv, fmd.date = alt_argv, alt_date
        fmd.FEHLER.clear()
    r_ = renditen("SPY")
    return rc_ == 0 and all(nah(r_.get(t), ln(1.1)) for t in ("2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06"))


FMD_QUELLE = (WURZEL / "scripts" / "fix_missing_days.py").read_text(encoding="utf-8")
pruefe("Lückenfüller: offene Rendite und späteres Datumsloch in einem Lauf", offen_und_loch())
_m = mutiert(fmd, FMD_QUELLE, "main", "        if not dry_run:\n            fuelle_offene_renditen(",
             "        if False:\n            fuelle_offene_renditen(", offen_und_loch)
pruefe(f"Mutation fällt auf: Lückenfüller prüft offene Renditen nur ohne Datumsloch{' — ' + _m if _m else ''}", not _m)


def nur_offen():
    tabelle("SPY", OFFEN)
    download["df"] = rahmen({d_: c_ for d_, c_, _ in OFFEN})
    fmd.FEHLER.clear()
    _Tag.heute = (2026, 12, 28)
    alt_argv, sys.argv, alt_date, fmd.date = sys.argv, ["fix_missing_days.py", "--ticker", "SPY"], fmd.date, _Tag
    try:
        rc_ = fmd.main()
    finally:
        sys.argv, fmd.date = alt_argv, alt_date
        fmd.FEHLER.clear()
    return rc_ == 0 and nah(renditen("SPY")["2026-11-03"], ln(1.1))


_m = mutiert(fmd, FMD_QUELLE, "main", "            n_r = 0 if dry_run else fuelle_offene_renditen(client, ticker, range_start, range_end)\n",
             "            n_r = 0\n", nur_offen)
pruefe(f"Mutation fällt auf: Lückenfüller prüft offene Renditen nur mit Datumsloch{' — ' + _m if _m else ''}", not _m)

import scripts.backfill_log_return as blr  # noqa: E402
MISCH = [("2026-12-21", 50.0, 0.01), ("2026-12-22", 110.0, 0.09531018), ("2026-12-23", 60.5, 0.09531018)]
tabelle("SPY", MISCH)
download["df"] = None      # ohne fehlende Rendite darf kein Download laufen
n = blr.backfill_ticker("SPY")
pruefe("backfill_log_return: vorhandene Renditen bleiben, auch bei gemischter Kursbasis",
       n == 0 and renditen("SPY") == {d: x for d, _, x in MISCH})
tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-22", 110.0, None), ("2026-12-23", 121.0, ln(1.1))])
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0})
pruefe("backfill_log_return: füllt nur die fehlende Rendite",
       blr.backfill_ticker("SPY") == 1 and nah(renditen("SPY")["2026-12-22"], ln(1.1)) and nah(renditen("SPY")["2026-12-23"], ln(1.1)))



def blr_ungeklaert():
    tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-22", 110.0, None), ("2026-12-23", 121.0, 0.3)])
    download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0})
    alt_t, blr.get_all_tickers = blr.get_all_tickers, lambda: ["SPY"]
    try:
        with contextlib.redirect_stdout(io.StringIO()) as aus:
            rc_ = blr.main()
    finally:
        blr.get_all_tickers = alt_t
    return rc_ == 1 and renditen("SPY")["2026-12-22"] is None and "2026-12-22" in aus.getvalue()


BLR_QUELLE = (WURZEL / "scripts" / "backfill_log_return.py").read_text(encoding="utf-8")
pruefe("backfill_log_return.main(): ungeklärte Rendite → Exit 1, Tag genannt, Rendite bleibt leer", blr_ungeklaert())
_m = mutiert(blr, BLR_QUELLE, "backfill_ticker", '    if erg["ungeklaert"]:\n', "    if False:\n", blr_ungeklaert)
pruefe(f"Mutation fällt auf: backfill_log_return verschluckt Ungeklärtes{' — ' + _m if _m else ''}", not _m)



def blr_einstieg(quelle=BLR_QUELLE):
    """Führt den echten `if __name__ == "__main__"`-Block aus. Rückgabe: Exit-Code (None = regulär beendet)."""
    block = [ast.get_source_segment(quelle, k) for k in ast.parse(quelle).body
             if isinstance(k, ast.If) and "__main__" in ast.get_source_segment(quelle, k.test)][-1]   # der letzte: Einstieg
    tabelle("SPY", [("2026-12-21", 100.0, 0.0), ("2026-12-22", 110.0, None), ("2026-12-23", 121.0, 0.3)])
    download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0})
    ns = dict(blr.__dict__, __name__="__main__", get_all_tickers=lambda: ["SPY"])
    ns["main"] = types.FunctionType(blr.main.__code__, ns)
    ns["backfill_ticker"] = types.FunctionType(blr.backfill_ticker.__code__, ns)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(block, "backfill_log_return_einstieg", "exec"), ns)
    except SystemExit as e:
        return e.code
    return None


_ec = blr_einstieg()
pruefe(f"backfill_log_return als Skript: ungeklärte Rendite → Exit 1 (ist {_ec!r})", _ec == 1)
_anker = "        sys.exit(main())"
pruefe("Mutation fällt auf: Skripteinstieg verwirft den Exit-Code",
       BLR_QUELLE.count(_anker) == 1 and blr_einstieg(BLR_QUELLE.replace(_anker, "        main()")) != 1)

import scripts.backfill_new_ticker as bnt  # noqa: E402
bnt.download_data, bnt.upsert_prices, bnt.get_client = yd.download_data, _upsert, sb.get_client
bnt.upsert_tickers = lambda *a, **k: None
tabelle("SPY", OFFEN)
download["df"] = rahmen({d_: c_ for d_, c_, _ in OFFEN})
erg = bnt.backfill_ticker("SPY")
pruefe("Voll-Backfill, Wiederholungslauf: offene Rendite einer Bestandszeile wird gefüllt (R3-2)",
       erg.get("ok") is True and nah(renditen("SPY")["2026-11-03"], ln(1.1)) and nah(renditen("SPY")["2026-11-04"], ln(1.1)))
tabelle("SPY", OFFEN[:4] + [("2026-11-03", 110.0, None), ("2026-11-04", 121.0, 0.3)])
erg = bnt.backfill_ticker("SPY")
pruefe("Voll-Backfill, Wiederholungslauf: nicht klärbare offene Rendite → nicht ok",
       erg.get("ok") is False and renditen("SPY")["2026-11-03"] is None)
VOLL = [("2026-12-21", 100.0, 0.001), ("2026-12-22", 110.0, ln(1.1), "ezb"), ("2026-12-23", 121.0, ln(1.1))]
tabelle("SPY", VOLL)
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-23": 121.0})
erg = bnt.backfill_ticker("SPY")
pruefe("Voll-Backfill über bereinigten Bestand: Renditen und Quelle bleiben (B3/A8)",
       erg.get("ok") is True and renditen("SPY") == {d: x for d, _, x, *_ in VOLL} and TAB[("SPY", "2026-12-22")]["source"] == "ezb")
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-23": 121.0, "2026-12-24": 133.1})
tabelle("SPY", VOLL)
erg = bnt.backfill_ticker("SPY")
pruefe("Voll-Backfill: neue Zeile am Ende bekommt ihre Rendite", erg.get("ok") is True and nah(renditen("SPY")["2026-12-24"], ln(1.1)))
tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-22", 110.0, ln(1.1))])
erg = bnt.backfill_ticker("SPY")     # 23.12. fehlt bei Yahoo UND in der DB, 22.12. nur in der DB
r = renditen("SPY")
pruefe("Voll-Backfill: neue Zeile hinter einer Sitzung, die nur die DB kennt → Summe stimmt",
       erg.get("ok") is True and nah(r["2026-12-22"] + r["2026-12-23"] + r["2026-12-24"], ln(1.331)))
tabelle("SPY", [("2026-12-21", 100.0, 0.001), ("2026-12-24", 133.1, ln(1.331))])
download["df"] = rahmen({"2026-12-21": 100.0, "2026-12-22": 110.0, "2026-12-23": 121.0, "2026-12-24": 133.1})
erg = bnt.backfill_ticker("SPY")
r = renditen("SPY")
pruefe("Voll-Backfill: Tage vor einer Bestandszeile nachgetragen → Folgerendite aufgeteilt",
       erg.get("ok") is True and all(nah(r[d], ln(1.1)) for d in ("2026-12-22", "2026-12-23", "2026-12-24")))

print("[Health mit fester Uhr (B6)]")
import scripts.daily_health_check as hc  # noqa: E402
zs = hc._sitzungen_hinterher
for bis in (25, 26, 27):
    pruefe(f"Stand 24.12., bis {bis}.12.: 0", zs(date(2026, 12, 24), date(2026, 12, bis)) == 0)
pruefe("Stand 23.12., bis 27.12.: 1 (24.12. ist verkürzt, aber offen)", zs(date(2026, 12, 23), date(2026, 12, 27)) == 1)
pruefe("Stand 24.12., bis 29.12.: 2 (Ausfall wird weiter gemeldet)", zs(date(2026, 12, 24), date(2026, 12, 29)) == 2)
pruefe("Neujahr: Stand 31.12., bis 03.01.: 0", zs(date(2026, 12, 31), date(2027, 1, 3)) == 0)


def health(bewerte) -> list[str]:
    """Gescheiterte Fälle der Statusentscheidung. Uhr: Montag 28.12.2026."""
    f = []
    frueh = datetime(2026, 12, 28, 5, 0, tzinfo=timezone.utc)
    faelle = [
        ("24.12. letzte Sitzung", date(2026, 12, 24), frueh, True, "green"),
        ("24.12. Stress", date(2026, 12, 24), frueh, False, "green"),
        ("25.12. Feiertag", date(2026, 12, 25), frueh, True, "red"),
        ("26.12. Samstag", date(2026, 12, 26), frueh, False, "red"),
        ("25.12. Feiertag, Uhr Di 29.12.", date(2026, 12, 25), frueh + timedelta(days=1), True, "red"),
        ("26.12. Samstag, Uhr Di 29.12.", date(2026, 12, 26), frueh + timedelta(days=1), False, "red"),
        ("28.12. vor Handelsbeginn", date(2026, 12, 28), frueh, True, "red"),
        ("29.12. Zukunft", date(2026, 12, 29), frueh, True, "red"),
        ("01.02.2027 Zukunft", date(2027, 2, 1), frueh, False, "red"),
        ("28.12. Intraday-Zeile um 15 Uhr UTC", date(2026, 12, 28), frueh.replace(hour=15), True, "green"),
        ("28.12. Stress um 15 Uhr UTC (Sitzung läuft)", date(2026, 12, 28), frueh.replace(hour=15), False, "red"),
        ("28.12. Stress nach Börsenschluss", date(2026, 12, 28), frueh.replace(hour=21, minute=45), False, "green"),
        ("Di 29.12.: Stand 24.12. eine Sitzung hinterher", date(2026, 12, 24), frueh + timedelta(days=1), True, "yellow"),
        ("Mi 30.12.: Stand 24.12. zwei hinterher", date(2026, 12, 24), frueh + timedelta(days=2), True, "red"),
        ("Sa 02.01.: Stand 31.12.", date(2026, 12, 31), datetime(2027, 1, 2, 5, 0, tzinfo=timezone.utc), False, "green"),
        # R2-4: Halbtag 24.12., Schluss 13:00 New York = 18:00 UTC
        ("24.12. Halbtag: Stress 18:30 UTC", date(2026, 12, 24), datetime(2026, 12, 24, 18, 30, tzinfo=timezone.utc), False, "green"),
        ("24.12. Halbtag: Stress 17:30 UTC, Sitzung läuft", date(2026, 12, 24), datetime(2026, 12, 24, 17, 30, tzinfo=timezone.utc), False, "red"),
        ("24.12. Halbtag: Kurse 14:00 UTC", date(2026, 12, 24), datetime(2026, 12, 24, 14, 0, tzinfo=timezone.utc), True, "green"),
        ("23.12. voller Tag: Stress 18:30 UTC", date(2026, 12, 23), datetime(2026, 12, 23, 18, 30, tzinfo=timezone.utc), False, "red"),
    ]
    for name, letzte, jetzt, laufend, erwartet in faelle:
        try:
            ist = bewerte(letzte, jetzt, laufend, 1)[0]
        except Exception as e:  # noqa: BLE001
            ist = f"Absturz {type(e).__name__}"
        if ist != erwartet:
            f.append(f"{name}: {ist} statt {erwartet}")
    return f


hf = health(hc.bewerte_kursstand)
pruefe(f"19 Fälle der Statusentscheidung{': ' + '; '.join(hf) if hf else ''}", not hf)
HC_QUELLE = (WURZEL / "scripts" / "daily_health_check.py").read_text(encoding="utf-8")


def verbraucher(spy, stress) -> list[str]:
    """Gescheiterte Fälle der beiden Verbraucher: SPY trägt tagsüber die Zeile von heute, der Stress-Score nicht."""
    mo15 = datetime(2026, 12, 28, 15, 0, tzinfo=timezone.utc)
    mo05 = datetime(2026, 12, 28, 5, 0, tzinfo=timezone.utc)
    f = []
    for name, fn, letzte, jetzt, erwartet in [
        ("SPY: Zeile von heute um 15 Uhr UTC", spy, date(2026, 12, 28), mo15, "green"),
        ("Stress: Wert von heute um 15 Uhr UTC", stress, date(2026, 12, 28), mo15, "red"),
        ("SPY: Stand 24.12. am Montagmorgen", spy, date(2026, 12, 24), mo05, "green"),
        ("Stress: Stand 24.12. am Montagmorgen", stress, date(2026, 12, 24), mo05, "green"),
        ("SPY: eine Sitzung hinterher", spy, date(2026, 12, 23), mo05, "yellow"),
        ("Stress: eine Sitzung hinterher", stress, date(2026, 12, 23), mo05, "yellow"),
        ("SPY: zwei Sitzungen hinterher", spy, date(2026, 12, 22), mo05, "red"),
    ]:
        try:
            ist = fn(letzte, jetzt)[0]
        except Exception as e:  # noqa: BLE001
            ist = f"Absturz {type(e).__name__}"
        if ist != erwartet:
            f.append(f"{name}: {ist} statt {erwartet}")
    return f


vf = verbraucher(hc.kursstand_spy, hc.kursstand_stress)
pruefe(f"7 Fälle der beiden Verbraucher{': ' + '; '.join(vf) if vf else ''}", not vf)
pruefe("der SPY-Check ruft kursstand_spy", HC_QUELLE.count("status, detail = kursstand_spy(last_d, now_utc)\n") == 1)
pruefe("der Stress-Check ruft kursstand_stress", HC_QUELLE.count("status, detail = kursstand_stress(last_d, now_utc)\n") == 1)
pruefe("kein weiterer Aufruf der Entscheidung an den Verbrauchern vorbei", HC_QUELLE.count("bewerte_kursstand(") == 3)



def devisen(fn) -> list[str]:
    """Gescheiterte Fälle des Devisen-Checks (EURUSD=X): ab 07:00 UTC die Zeile von heute, davor die des letzten
    Wochentags; 25.12. und 1.1. zählen nicht. Dezember 2026: 17. = Do, 18. = Fr, 21. = Mo, 22. = Di."""
    z = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
    f = []
    for name, letzte, jetzt, erwartet in [
        ("Di 08 Uhr, Zeile von heute", date(2026, 12, 22), z(2026, 12, 22, 8), "green"),
        ("Di 08 Uhr, nur Montag", date(2026, 12, 21), z(2026, 12, 22, 8), "yellow"),
        ("Di 05 Uhr (Health-Lauf), Montag da", date(2026, 12, 21), z(2026, 12, 22, 5), "green"),
        ("Di 06:59 Uhr, Montag da", date(2026, 12, 21), z(2026, 12, 22, 6, 59), "green"),
        ("Di 07:00 Uhr, Montag da", date(2026, 12, 21), z(2026, 12, 22, 7), "yellow"),
        ("Di 05 Uhr, Montag fehlt (Fehler vom 29.12.)", date(2026, 12, 18), z(2026, 12, 22, 5), "yellow"),
        ("Di 05 Uhr, Freitag und Montag fehlen", date(2026, 12, 17), z(2026, 12, 22, 5), "red"),
        ("Samstag, Freitag da", date(2026, 12, 18), z(2026, 12, 19, 5), "green"),
        ("Samstag 08 Uhr, Freitag da", date(2026, 12, 18), z(2026, 12, 19, 8), "green"),
        ("Sonntag, Freitag fehlt", date(2026, 12, 17), z(2026, 12, 20, 5), "yellow"),
        ("Montag 05 Uhr, Freitag da", date(2026, 12, 18), z(2026, 12, 21, 5), "green"),
        ("Montag 08 Uhr, Montag fehlt", date(2026, 12, 18), z(2026, 12, 21, 8), "yellow"),
        ("25.12. zählt nicht", date(2026, 12, 24), z(2026, 12, 27, 5), "green"),
        ("Mo nach dem 25.12., Montag fehlt", date(2026, 12, 24), z(2026, 12, 28, 8), "yellow"),
        ("1.1. zählt nicht", date(2026, 12, 31), z(2027, 1, 3, 5), "green"),
        ("Wochenendstempel", date(2026, 12, 19), z(2026, 12, 21, 5), "red"),
        ("Zukunft", date(2026, 12, 23), z(2026, 12, 22, 8), "red"),
        ("Sommer: nach 23 Uhr UTC ist in London der Folgetag", date(2026, 7, 8), z(2026, 7, 7, 23, 30), "green"),
    ]:
        try:
            ist = fn(letzte, jetzt)[0]
        except Exception as e:  # noqa: BLE001
            ist = f"Absturz {type(e).__name__}"
        if ist != erwartet:
            f.append(f"{name}: {ist} statt {erwartet}")
    return f


df_ = devisen(hc.kursstand_devisen)
pruefe(f"18 Fälle des Devisen-Checks{': ' + '; '.join(df_) if df_ else ''}", not df_)


class _HcKette:
    """Client-Attrappe für collect_health_data: nur prices/EURUSD=X liefert eine Zeile, jede andere Abfrage ist leer."""

    def __init__(self, stand, filter_=None):
        self.stand, self.filter = stand, filter_ or {}

    def table(self, name):
        return _HcKette(self.stand, {"table": name})

    def eq(self, spalte, wert):
        self.filter[spalte] = wert
        return self

    def execute(self):
        treffer = self.filter.get("table") == "prices" and self.filter.get("ticker") == "EURUSD=X" and self.stand
        return types.SimpleNamespace(data=[{"date": self.stand}] if treffer else [], count=0)

    def __getattr__(self, _):
        return lambda *a, **k: self


def health_eintrag(modul_hc, stand, jetzt):
    """collect_health_data() echt ausführen (feste Uhr, kein Netz: die HTTP-Prüfung der Options-Dateien ist für den
    Lauf ersetzt) und den Devisen-Eintrag zurückgeben."""
    class _Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return jetzt.astimezone(tz) if tz else jetzt.replace(tzinfo=None)
    alt_dt, alt_mod, alt_http = modul_hc.datetime, sys.modules.get("shared.supabase_client"), modul_hc._http_auslieferung
    modul_hc._http_auslieferung = lambda *a, **k: ("green", "Attrappe")
    sys.modules["shared.supabase_client"] = types.SimpleNamespace(get_client=lambda *a, **k: _HcKette(stand))
    modul_hc.datetime = _Uhr
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ctx = modul_hc.collect_health_data()
    finally:
        modul_hc.datetime, modul_hc._http_auslieferung = alt_dt, alt_http
        if alt_mod is not None:
            sys.modules["shared.supabase_client"] = alt_mod
        else:
            sys.modules.pop("shared.supabase_client", None)
    return [c for c in ctx["checks"] if c["name"] == "prices: EURUSD=X (Devisen)"]


_di8 = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)
_ein = [(health_eintrag(hc, stand, _di8) or [{}]) for stand in ("2026-12-22", "2026-12-21", "2026-12-17", None)]
pruefe(f"collect_health_data führt den Devisen-Check einmal: {[len(e) for e in _ein]}", all(len(e) == 1 for e in _ein))
pruefe(f"… mit dem Status der Entscheidung: {[e[0].get('status') for e in _ein]}",
       [e[0].get("status") for e in _ein] == ["green", "yellow", "red", "red"])
pruefe("… und dem Stand als Wert", [e[0].get("value") for e in _ein] == ["2026-12-22", "2026-12-21", "2026-12-17", "—"])
pruefe("der Devisen-Status geht in den Gesamtstatus ein (downgrade direkt nach dem Eintrag)",
       HC_QUELLE.count('"name": "prices: EURUSD=X (Devisen)", "status": status, "detail": detail, "value": wert})\n'
                       '    downgrade(status)\n') == 1)

print("[Mutation]")
ir._heute = lambda: date(2026, 12, 28)
echt = sl.bereinige
sl.bereinige = lambda *a, **k: {}
try:
    tabelle(T, BESTAND_STOXX)
    download["df"] = rahmen(C)
    _, _, w = intraday()
    pruefe("Bereinigung aus: Intraday-Fall wird rot", not nah(w.get("2026-12-28"), SOLL))
    tabelle(T, BESTAND_STOXX)
    download["df"] = rahmen({"2026-12-21": 6150.0, **C})
    pruefe("Bereinigung aus: Nightly-Fall wird rot", not nah(nightly().get("2026-12-28"), SOLL))
finally:
    sl.bereinige = echt

SL_QUELLE = (WURZEL / "shared" / "sitzungsluecke.py").read_text(encoding="utf-8")


def modul(quelle):
    m = types.ModuleType("sl_probe")
    exec(compile(quelle, "sitzungsluecke.py", "exec"), m.__dict__)
    return m


for name, alt, neu in [
    ("Schreibfenster wird ignoriert", "    if relevant is not None:\n", "    if False:\n"),
    ("Folgezeile wird nicht gekürzt", '                neu[nach["date"]] = alt - sum(r)\n', ""),
    ("Kursbasis wird nicht geprüft", "            elif passt_mehrtag:\n", "            elif True:\n"),
    ("Folgezeile wird immer gekürzt", "            passt_einzeln = abs(alt - einzeln) <= NACHTRAG_TOLERANZ\n", "            passt_einzeln = False\n"),
    ("erste Zeile wird gefüllt", "    i, n = 1, len(zeilen)\n", "    i, n = 0, len(zeilen)\n"),
    ("gespeicherte Schlüsse statt Download", '        return frisch.get(z["date"])\n', '        return z.get("close", frisch.get(z["date"]))\n'),
    ("verschwundene Zeile wird hingenommen", '    if sorted(z["date"] for z in bestand) != tage:\n', "    if False:\n"),
    ("nur die erste Zeile wird geschrieben", "for z in bestand],\n", "for z in bestand[:1]],\n"),
    ("Schreiben ohne Kurse (unvollständige Zeilen)", '.select("date,open,high,low,close,volume")', '.select("date")'),
    ("nichts wird geschrieben", "            schreibe(ticker, werte)\n", "            pass\n"),
    ("Upsert in 500er-Paketen",
     '    client.table("prices").upsert([{"ticker": ticker, **z, "log_return": werte[z["date"]]} for z in bestand],\n'
     '                                  on_conflict="ticker,date").execute()\n',
     '    for a in range(0, len(bestand), 500):\n'
     '        client.table("prices").upsert([{"ticker": ticker, **z, "log_return": werte[z["date"]]} for z in bestand[a:a + 500]],\n'
     '                                      on_conflict="ticker,date").execute()\n'),
    ("Toleranz 0,5 %", "NACHTRAG_TOLERANZ = 0.0001\n", "NACHTRAG_TOLERANZ = 0.005\n"),
    ("zwei passende Lesarten: Einzelrendite gewinnt", "            if passt_einzeln and passt_mehrtag and abs(einzeln - mehrtag) > 1e-9:\n",
     "            if False:\n"),
    ("Umfeld nur die erste Seite", "        if len(teil) < 1000:\n", "        if True:\n"),
    ("Download läuft immer", "    if not ohne:\n", "    if False:\n"),
    ("Abzug mit falschem Vorzeichen fehlt", "raus[spaeter] = sum(float(bestand[t]) for t in da)", "raus[spaeter] = 0.0"),
]:
    if SL_QUELLE.count(alt) != 1:
        pruefe(f"Mutation {name}: Anker {SL_QUELLE.count(alt)}× gefunden", False)
        continue
    rot = kern(modul(SL_QUELLE.replace(alt, neu)))
    pruefe(f"Mutation fällt auf: {name}", bool(rot) and not all("[Absturz" in x for x in rot))

_baum = ast.parse(HC_QUELLE)
_teile = [ast.get_source_segment(HC_QUELLE, k) for k in _baum.body
          if isinstance(k, ast.FunctionDef)
          and k.name in ("_sitzungen_hinterher", "bewerte_kursstand", "kursstand_spy", "kursstand_stress", "kursstand_devisen")]
HC_TEIL = ("from datetime import date, datetime, timedelta\n\n"
           f"PRICES_MAX_AGE_SITZUNGEN = {hc.PRICES_MAX_AGE_SITZUNGEN}\n\n" + "\n\n".join(_teile))
for name, alt, neu in [
    ("geschlossener Tag gilt", '    if not is_trading_day(letzte, "NYSE"):\n', "    if False:\n"),
    ("Zukunft gilt", "    if letzte > grenze:\n", "    if False:\n"),
    ("heutige Zeile gilt vor Handelsbeginn", "        if frueh is not None and ny.time() >= frueh:\n", "        if frueh is not None:\n"),
    ("heutige Zeile gilt auch für den Stress-Score", "        frueh = _zeit(8, 30) if laufende_sitzung else None\n", "        frueh = _zeit(8, 30)\n"),
    ("Halbtag wird nicht beachtet", '        if info.get("halbtag") and info.get("schlusszeit"):\n', "        if False:\n"),
    ("jeder Tag gilt als Halbtag", '        if info.get("halbtag") and info.get("schlusszeit"):\n            schluss = _zeit.fromisoformat(info["schlusszeit"])\n',
     '        if True:\n            schluss = _zeit(13, 0)\n'),
    ("SPY ohne die Zeile von heute", "    return bewerte_kursstand(letzte, now_utc, True, PRICES_MAX_AGE_SITZUNGEN)\n",
     "    return bewerte_kursstand(letzte, now_utc, False, PRICES_MAX_AGE_SITZUNGEN)\n"),
    ("Stress-Score mit dem Wert von heute", "    return bewerte_kursstand(letzte, now_utc, False, 1)",
     "    return bewerte_kursstand(letzte, now_utc, True, 1)"),
    ("SPY mit zwei Sitzungen Verzug noch gelb", "    return bewerte_kursstand(letzte, now_utc, True, PRICES_MAX_AGE_SITZUNGEN)\n",
     "    return bewerte_kursstand(letzte, now_utc, True, 2)\n"),
    ("Alter wird nicht gezählt", "    if alter == 0:\n", "    if True:\n"),
    ("Devisen: Zeile von heute wird nie erwartet", "    erwartet = now_utc.date() if now_utc.hour >= 7 else now_utc.date() - timedelta(days=1)\n",
     "    erwartet = now_utc.date() - timedelta(days=1)\n"),
    ("Devisen: Zeile von heute schon ab 0 Uhr erwartet", "if now_utc.hour >= 7 else", "if now_utc.hour >= 0 else"),
    ("Devisen: Zeile von heute erst ab 8 Uhr erwartet", "if now_utc.hour >= 7 else", "if now_utc.hour >= 8 else"),
    ("Devisen: Zukunft nach UTC-Datum", '    if letzte > now_utc.astimezone(ZoneInfo("Europe/London")).date():', "    if letzte > now_utc.date():"),
    ("Devisen: Wochenendstempel gilt", "    if letzte.weekday() >= 5:\n", "    if False:\n"),
    ("Devisen: Zukunft gilt", '    if letzte > now_utc.astimezone(ZoneInfo("Europe/London")).date():', "    if False:"),
    ("Devisen: Wochenende zählt als Rückstand", "             if d.weekday() < 5 and (d.month, d.day)", "             if (d.month, d.day)"),
    ("Devisen: 25.12. zählt als Rückstand", "not in ((12, 25), (1, 1))]", "not in ((1, 1),)]"),
    ("Devisen: 1.1. zählt als Rückstand", "not in ((12, 25), (1, 1))]", "not in ((12, 25),)]"),
    ("Devisen: ein Tag Rückstand ist rot", "    if len(fehlt) == 1:\n", "    if False:\n"),
    ("Devisen: jeder Rückstand ist gelb", "    if len(fehlt) == 1:\n", "    if True:\n"),
    ("Devisen: Rückstand gilt als aktuell", "    if not fehlt:\n", "    if True:\n"),
]:
    if HC_TEIL.count(alt) != 1:
        pruefe(f"Mutation {name}: Anker {HC_TEIL.count(alt)}× gefunden", False)
        continue
    ns: dict = {}
    exec(compile(HC_TEIL.replace(alt, neu), "health_teil", "exec"), ns)
    rot = (health(ns["bewerte_kursstand"]) + verbraucher(ns["kursstand_spy"], ns["kursstand_stress"])
           + devisen(ns["kursstand_devisen"]))
    pruefe(f"Mutation fällt auf: {name}", bool(rot) and not all("Absturz" in x for x in rot))
ns = {}
exec(compile(HC_TEIL, "health_teil", "exec"), ns)
pruefe("herausgelöste Health-Funktionen = Original (Grundlinie der Mutationen)",
       not health(ns["bewerte_kursstand"]) and not verbraucher(ns["kursstand_spy"], ns["kursstand_stress"])
       and not devisen(ns["kursstand_devisen"]))

print(f"\n{'FEHLER' if fehler else 'OK'}: {len(fehler)} Fehler")
sys.exit(1 if fehler else 0)
