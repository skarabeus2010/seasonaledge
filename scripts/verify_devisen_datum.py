"""Wächter: Devisenkerzen mit Londoner Datum, nur Mo–Fr, echtem Schluss; andere Instrumente bleiben unverändert.

Prüft den echten Parser `shared.yahoo_downloader._parse_yahoo_response` an nachgebauten Yahoo-Antworten und den
Reparaturplan `scripts/devisen_datum_plan.plane`. Danach Mutationen des Parsers: jede muss auffallen.
Aufruf: python3 scripts/verify_devisen_datum.py
"""
import datetime as dt
import math
import pathlib
import sys
import types

WURZEL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "scripts"))
QUELLE = (WURZEL / "shared" / "yahoo_downloader.py").read_text(encoding="utf-8")   # Zeilenenden vereinheitlicht

UTC = dt.timezone.utc


def _parser(quelle: str):
    """Modul aus Quelltext laden; streamlit fehlt im Gate und wird nur als Dekorator gebraucht."""
    if "streamlit" not in sys.modules:
        st = types.ModuleType("streamlit")
        st.cache_data = lambda *a, **k: (lambda f: f)
        sys.modules["streamlit"] = st
    m = types.ModuleType("yd_probe")
    exec(compile(quelle, "yahoo_downloader.py", "exec"), m.__dict__)
    return m._parse_yahoo_response


def antwort(kerzen, art="CURRENCY", zone="Europe/London", koernung="1d", symbol="X", kurszeit=None, kurs="schluss",
            stellen=4):
    """kerzen: [(UTC-Zeitpunkt, Eröffnung[, Schluss[, Hoch, Tief]])]; ohne Schluss wie bei Yahoo: close = open.
    `None` steht für einen Wert, den Yahoo nicht liefert. `kurszeit`/`kurs`/`stellen`: Metadaten des letzten Kurses
    (`regularMarketTime`, `regularMarketPrice`, `priceHint`); ohne Angabe ist der Kurs der gerundete letzte Schluss."""
    o = [k[1] for k in kerzen]
    c = [k[2] if len(k) > 2 else k[1] for k in kerzen]
    grenze = lambda k, i, f: k[i] if len(k) > 4 else (f([x for x in k[1:3] if x is not None], default=None))  # noqa: E731
    meta = {"symbol": symbol, "instrumentType": art, "dataGranularity": koernung}
    if zone:
        meta["exchangeTimezoneName"] = zone
    if kurszeit is not None:
        meta["regularMarketTime"] = int(kurszeit.timestamp()) if isinstance(kurszeit, dt.datetime) else kurszeit
        if kurs == "schluss":
            kurs = round(c[-1], 4) if c[-1] is not None else 1.0
        if kurs is not None:
            meta["regularMarketPrice"] = kurs
        if stellen is not None:
            meta["priceHint"] = stellen
    return {"chart": {"result": [{"meta": meta, "timestamp": [int(k[0].timestamp()) for k in kerzen], "indicators": {
        "quote": [{"open": o, "high": [grenze(k, 3, max) for k in kerzen], "low": [grenze(k, 4, min) for k in kerzen], "close": c,
                   "volume": [0] * len(o)}]}}]}}


def u(*a):
    return dt.datetime(*a, tzinfo=UTC)


def pruefe(parse) -> list[str]:
    f = []

    def soll(name, kerzen, erwartet, **kw):
        try:
            df = parse(antwort(kerzen, **kw))
            ist = [(i.strftime("%Y-%m-%d"), float(c)) for i, c in zip(df.index, df["Close"])]
        except Exception as e:  # noqa: BLE001
            ist = f"[Ausnahme] {type(e).__name__}"
        if ist != erwartet:
            f.append(f"{name}: {ist} statt {erwartet}")

    # Sommer 2026: Mo 6.7. bis Fr 10.7. = 23 Uhr UTC am Vortag; Schluss = nächste Eröffnung, letzte Kerze läuft
    soll("Sommerwoche", [(u(2026, 7, 5 + i, 23), 1.0 + i) for i in range(4)] + [(u(2026, 7, 10, 20, 45), 5.0, 5.5)],
         [("2026-07-06", 2.0), ("2026-07-07", 3.0), ("2026-07-08", 4.0), ("2026-07-09", 5.0), ("2026-07-10", 5.5)])
    soll("Winterwoche", [(u(2026, 12, 7 + i), 1.0 + i) for i in range(4)] + [(u(2026, 12, 11, 21, 45), 5.0, 5.5)],
         [("2026-12-07", 2.0), ("2026-12-08", 3.0), ("2026-12-09", 4.0), ("2026-12-10", 5.0), ("2026-12-11", 5.5)])
    # Umstellung 29.3.2026 und 25.10.2026: Freitag davor, Montag danach
    soll("Beginn Sommerzeit", [(u(2026, 3, 27), 1.0), (u(2026, 3, 29, 23), 2.0), (u(2026, 3, 30, 23), 3.0)],
         [("2026-03-27", 2.0), ("2026-03-30", 3.0)])
    soll("Ende Sommerzeit", [(u(2026, 10, 22, 23), 1.0), (u(2026, 10, 26), 2.0), (u(2026, 10, 27), 3.0)],
         [("2026-10-23", 2.0), ("2026-10-26", 3.0)])
    soll("fertige letzte Kerze entfällt", [(u(2026, 12, 23), 1.0), (u(2026, 12, 24), 2.0)], [("2026-12-23", 2.0)])
    # Franken-Schock 15.01.2015: Yahoo-Schluss 1,2008 = Eröffnung; echter Schluss 0,9940
    soll("Franken-Schock", [(u(2015, 1, 14), 1.2008), (u(2015, 1, 15), 1.2008), (u(2015, 1, 16), 0.9940), (u(2015, 1, 19), 0.9926)],
         [("2015-01-14", 1.2008), ("2015-01-15", 0.9940), ("2015-01-16", 0.9926)])
    # 2004: Schluss war echt und gleich der nächsten Eröffnung
    soll("Altbestand", [(u(2004, 1, 5), 1.0, 1.5), (u(2004, 1, 6), 1.5, 1.7), (u(2004, 1, 7), 1.7, 1.8)],
         [("2004-01-05", 1.5), ("2004-01-06", 1.7)])
    # Falsche Kerze 08.12.2008: Schluss des 05.12. = EZB-Kurs; Yahoo nennt USDJPY `JPY=X`
    soll("EZB-Ersatz", [(u(2008, 12, 5), 1.2777, 1.2717), (u(2008, 12, 8), 1.4899, 1.4918), (u(2008, 12, 9), 1.2914, 1.2926)],
         [("2008-12-05", 1.2665), ("2008-12-08", 1.2914)], symbol="EURUSD=X")
    soll("EZB-Ersatz unter Yahoo-Kürzel", [(u(2008, 12, 5), 92.44), (u(2008, 12, 8), 110.09), (u(2008, 12, 9), 92.98)],
         [("2008-12-05", 92.3095), ("2008-12-08", 92.98)], symbol="JPY=X")
    soll("Sonntagabend verworfen", [(u(2026, 12, 25, 21), 1.0, 1.1), (u(2026, 12, 27, 22, 3), 2.0)], [("2026-12-25", 1.1)])
    soll("Samstag verworfen", [(u(2026, 12, 18, 21), 1.0, 1.1), (u(2026, 12, 19, 22), 2.0)], [("2026-12-18", 1.1)])
    soll("zwei Stände eines Tages", [(u(2026, 7, 5, 23), 1.0), (u(2026, 7, 6, 14), 1.0, 2.0)], [("2026-07-06", 2.0)])
    soll("ohne Zeitzone", [(u(2026, 7, 5, 23), 1.0)], "[Ausnahme] ValueError", zone=None)
    # Laufende Kerze mit 0-Uhr-Stempel (EURUSD=X, Rohdaten 29.12.2026 11:13 UTC): der Tag zählt, wenn der letzte Kurs
    # von diesem Tag stammt UND der Schluss der Kerze dieser Kurs ist. Die Kerze vom 25.12. trägt keine Kurse: sie
    # bekommt keine Zeile, und der 24.12. hat damit keinen bekannten Schluss. Der 28.12. schließt mit der Eröffnung
    # des 29.12.
    roh = [(u(2026, 12, 23), 1.07032, 1.07030, 1.07055, 1.06646), (u(2026, 12, 24), 1.06735, 1.06746, 1.07193, 1.06732),
           (u(2026, 12, 25), None, None, None, None), (u(2026, 12, 28), 1.06974, 1.06984, 1.07111, 1.06680),
           (u(2026, 12, 29), 1.06746, 1.06860, 1.06872, 1.06644)]
    lauf = [("2026-12-23", 1.06735), ("2026-12-28", 1.06746), ("2026-12-29", 1.06860)]
    heute = u(2026, 12, 29, 11, 12, 42)
    soll("laufender Tag mit 0-Uhr-Stempel", roh, lauf, kurszeit=heute, kurs=1.0686, symbol="EURUSD=X")
    soll("letzter Kurs vom Vortag: Kerze ist fertig", roh, lauf[:2], kurszeit=u(2026, 12, 28, 23, 59, 50), kurs=1.0686)
    soll("Kurszeit fehlt: Kerze ist fertig", roh, lauf[:2])
    for name, zeit in (("Text", "heute"), ("NaN", float("nan")), ("außerhalb des Bereichs", 10 ** 18), ("0", 0)):
        soll(f"Kurszeit {name}: Kerze ist fertig", roh, lauf[:2], kurszeit=zeit, kurs=1.0686)
    # Schluss ≠ letzter Kurs: die Kerze ist fertig (zurückgesetzter Schluss), auch wenn die Kurszeit den Tag nennt
    soll("Schluss ist nicht der letzte Kurs: Kerze ist fertig", roh, lauf[:2], kurszeit=heute, kurs=1.0652)
    soll("letzter Kurs fehlt: Kerze ist fertig", roh, lauf[:2], kurszeit=heute, kurs=None)
    soll("letzter Kurs unbrauchbar: Kerze ist fertig", roh, lauf[:2], kurszeit=heute, kurs="1,0686")
    soll("Rundungsstellen fehlen: Kerze ist fertig", roh, lauf[:2], kurszeit=heute, kurs=1.0686, stellen=None)
    soll("Rundung: 1,06860 ist auf 4 Stellen 1,0686", roh, lauf, kurszeit=heute, kurs=1.0686)
    soll("Rundung: 1,0687 ist nicht der Schluss 1,06860", roh, lauf[:2], kurszeit=heute, kurs=1.0687)
    soll("Rundung: auf 3 Stellen ist 1,069 der Schluss 1,06860", roh, lauf, kurszeit=heute, kurs=1.069, stellen=3)
    jpy = [(u(2026, 12, 28), 162.657), (u(2026, 12, 29), 162.657, 162.71800231933594)]
    soll("Yen: Kurs mit drei Nachkommastellen", jpy, [("2026-12-28", 162.657), ("2026-12-29", 162.71800231933594)],
         kurszeit=heute, kurs=162.718)
    # Sommer: 23:30 UTC ist in London schon der Folgetag; die Kerze vom 6.7. (Stempel 5.7. 23 Uhr UTC) läuft nicht mehr
    so = [(u(2026, 7, 2, 23), 1.0), (u(2026, 7, 5, 23), 2.0, 2.5)]
    soll("Sommer: Kurszeit in Londoner Zeit, gleicher Tag", so, [("2026-07-03", 2.0), ("2026-07-06", 2.5)],
         kurszeit=u(2026, 7, 6, 22, 59))
    soll("Sommer: Kurszeit in Londoner Zeit, Folgetag", so, [("2026-07-03", 2.0)], kurszeit=u(2026, 7, 6, 23, 30))
    # Wochenende: Kurszeit nennt den Freitag. Trägt die Freitagskerze den letzten Kurs, zählt sie; ist ihr Schluss
    # zurückgesetzt (≈ Eröffnung), wartet der Freitag auf die Montagseröffnung und die Zeile in prices bleibt
    wo = [(u(2026, 12, 17), 1.0), (u(2026, 12, 18), 2.0, 2.5), (u(2026, 12, 19), 2.6)]
    soll("Samstag, Freitagskerze trägt den letzten Kurs", wo, [("2026-12-17", 2.0), ("2026-12-18", 2.5)],
         kurszeit=u(2026, 12, 18, 21, 59), kurs=2.5)
    soll("Samstag, Freitagsschluss zurückgesetzt: Freitag wartet",
         [(u(2026, 12, 17), 1.0), (u(2026, 12, 18), 2.0, 2.0001), (u(2026, 12, 19), 2.6)], [("2026-12-17", 2.0)],
         kurszeit=u(2026, 12, 18, 21, 59), kurs=2.5)
    soll("Sonntagabend, neuer Kurs: Freitag wartet", wo, [("2026-12-17", 2.0)], kurszeit=u(2026, 12, 20, 22, 5), kurs=2.5)
    soll("laufende 0-Uhr-Kerze ohne Kurs entfällt", [(u(2026, 12, 7), 1.0), (u(2026, 12, 8), 1.01, None)],
         [("2026-12-07", 1.01)], kurszeit=u(2026, 12, 8, 9))
    # Kerze ganz ohne Kurse (Feiertag, Datenausfall) zählt wie eine fehlende; eine mit nur einem Kurs bleibt ein Tag
    soll("Kerze ohne jeden Kurs: keine Zeile, Vortag ohne Schluss",
         [(u(2026, 12, 30), 1.0), (u(2026, 12, 31), 1.1), (u(2027, 1, 1), None, None, None, None), (u(2027, 1, 4), 1.3),
          (u(2027, 1, 5), 1.4)], [("2026-12-30", 1.1), ("2027-01-04", 1.4)])
    soll("Kerze nur mit Hoch/Tief: keine Zeile",
         [(u(2026, 12, 31), 1.1), (u(2027, 1, 1), None, None, 1.2, 1.2), (u(2027, 1, 4), 1.3), (u(2027, 1, 5), 1.4)],
         [("2027-01-04", 1.4)])
    # Intraday-Stand von gestern, die Kerze von heute trägt keine Kurse: gestern läuft nicht mehr, sein Stand von
    # 14 Uhr ist kein Schluss (Codex R3) — auch wenn die Kurszeit zu dem Stand passt
    soll("Intraday-Stand vor einer leeren Kerze ist kein Schluss",
         [(u(2026, 12, 4), .99), (u(2026, 12, 7), 1.0), (u(2026, 12, 7, 14), 1.0, 1.04), (u(2026, 12, 8), None, None, None, None)],
         [("2026-12-04", 1.0)], kurszeit=u(2026, 12, 8, 9), kurs=1.04)
    soll("0-Uhr-Stand vor einer leeren Kerze ist kein Schluss",
         [(u(2026, 12, 4), .99), (u(2026, 12, 7), 1.0, 1.04), (u(2026, 12, 8), None, None, None, None)],
         [("2026-12-04", 1.0)], kurszeit=u(2026, 12, 8, 9), kurs=1.04)
    # Lücken (Codex A1, 2026-12-28): Schluss nur aus der Eröffnung des direkt folgenden Handelstags
    fr, mo, di, mi, do = (u(2026, 12, t) for t in (4, 7, 8, 9, 10))
    soll("Kerze ohne Schluss: Eröffnung zählt", [(fr, .99), (mo, 1.0), (di, 1.01, None), (mi, 1.03), (do, 1.05)],
         [("2026-12-04", 1.0), ("2026-12-07", 1.01), ("2026-12-08", 1.03), ("2026-12-09", 1.05)])
    soll("Kerze fehlt: Vortag ohne Schluss entfällt", [(fr, .99), (mo, 1.0), (mi, 1.03), (do, 1.05)],
         [("2026-12-04", 1.0), ("2026-12-09", 1.05)])
    soll("Eröffnung fehlt: Vortag entfällt", [(fr, .99), (mo, 1.0), (di, None, 1.02), (mi, 1.03), (do, 1.05)],
         [("2026-12-04", 1.0), ("2026-12-08", 1.03), ("2026-12-09", 1.05)])
    soll("Freitag vor fehlendem Montag entfällt", [(fr, .99), (di, 1.01), (mi, 1.03)], [("2026-12-08", 1.03)])
    soll("laufende Kerze ohne Kurs entfällt", [(mo, 1.0), (u(2026, 12, 8, 14), 1.01, None)], [("2026-12-07", 1.01)])
    # Zwei Stände eines Tages: die Eröffnung der 0-Uhr-Kerze bleibt der Schluss des Vortags
    soll("späterer Stand ohne Eröffnung", [(fr, .99), (mo, 1.02), (u(2026, 12, 7, 14), None, 1.04)],
         [("2026-12-04", 1.02), ("2026-12-07", 1.04)])
    soll("späterer Stand mit anderer Eröffnung", [(fr, .99), (mo, 1.02), (u(2026, 12, 7, 14), 1.03, 1.04)],
         [("2026-12-04", 1.02), ("2026-12-07", 1.04)])
    soll("späterer Stand mit niedrigerer Eröffnung", [(fr, .99), (mo, 1.03), (u(2026, 12, 7, 14), 1.02, 1.04)],
         [("2026-12-04", 1.03), ("2026-12-07", 1.04)])
    # Codex R2-3: ein letzter Stand ohne Kurs verdrängt den gültigen Intraday-Kurs nicht
    soll("letzter Stand ohne Kurs: der Stand davor gilt",
         [(fr, .99), (mo, 1.02), (u(2026, 12, 7, 12), 1.02, 1.04), (u(2026, 12, 7, 14), None, None)],
         [("2026-12-04", 1.02), ("2026-12-07", 1.04)])
    soll("letzter Stand mit Eröffnung, ohne Kurs: der Stand davor gilt",
         [(fr, .99), (mo, 1.02), (u(2026, 12, 7, 12), 1.02, 1.04), (u(2026, 12, 7, 14), 1.03, None)],
         [("2026-12-04", 1.02), ("2026-12-07", 1.04)])
    try:
        d = parse(antwort([(u(2015, 1, 15), 1.2), (u(2015, 1, 16), 0.9), (u(2015, 1, 19), 1.0)]))
        if list(d["Low"]) != [0.9, 0.9] or list(d["High"]) != [1.2, 1.0]:
            f.append("Hoch/Tief umschließen den Schluss nicht")
        d = parse(antwort([(u(2008, 12, 5), 1.2777), (u(2008, 12, 8), 1.4899), (u(2008, 12, 9), 1.2914)], symbol="EURUSD=X"))
        if list(d["High"]) != [1.2777, 1.2914] or list(d["Low"]) != [1.2665, 1.2665]:
            f.append("falsches Hoch/Tief der ersetzten Kerze bleibt")
        # Eröffnung liegt über dem Schluss, Hoch/Tief fehlen (Codex A9)
        d = parse(antwort([(u(2026, 12, 7), 1.02, 1.02, None, None), (u(2026, 12, 8), 1.01)]))
        if list(d["High"]) != [1.02] or list(d["Low"]) != [1.01]:
            f.append(f"Hoch/Tief ohne Yahoo-Werte: {list(d['High'])} / {list(d['Low'])}")
        # Ersetzte Eröffnung 1,2665 unter dem Yahoo-Tief 1,2750 (innerhalb der 2 %)
        d = parse(antwort([(u(2008, 12, 5), 1.27), (u(2008, 12, 8), 1.28, 1.28, 1.285, 1.275), (u(2008, 12, 9), 1.29)],
                          symbol="EURUSD=X"))
        z = d.loc["2008-12-08"]
        if not (z["Low"] <= min(z["Open"], z["Close"]) and z["High"] >= max(z["Open"], z["Close"])) or z["Low"] != 1.2665:
            f.append(f"ersetzte Eröffnung außerhalb von Hoch/Tief: {z.to_dict()}")
    except Exception as e:  # noqa: BLE001
        f.append(f"Hoch/Tief: {type(e).__name__}")
    # Unverändert: Krypto am Wochenende, Aktie, Wochenkerzen
    soll("Krypto Wochenende", [(u(2026, 7, 4), 1.0), (u(2026, 7, 5), 2.0)], [("2026-07-04", 1.0), ("2026-07-05", 2.0)],
         art="CRYPTOCURRENCY", zone="UTC")
    soll("Aktie", [(u(2026, 7, 6, 13, 30), 1.0)], [("2026-07-06", 1.0)], art="EQUITY", zone="America/New_York")
    soll("Aktie ohne Zeitzone", [(u(2026, 7, 6, 13, 30), 1.0)], [("2026-07-06", 1.0)], art="EQUITY", zone=None)
    soll("Devisen Wochenkerze", [(u(2026, 7, 5, 23), 1.0)], [("2026-07-05", 1.0)], koernung="1wk")
    return f


def pruefe_plan() -> list[str]:
    from devisen_datum_plan import plane
    f = []
    ln = math.log
    # DB im alten Zustand: Sommerwoche verschoben, Freitagsrest, Winter-Sonntag, ein Tag nur in der DB (25.12.)
    db = [{"date": d, "open": c, "high": c, "low": c, "close": c, "volume": 0, "log_return": r, "tdom": 1, "tdoy": 1}
          for d, c, r in [("2026-07-05", 1.0, None), ("2026-07-06", 1.1, 0), ("2026-07-07", 1.2, 0), ("2026-07-08", 1.3, 0),
                          ("2026-07-09", 1.4, 0), ("2026-07-10", 1.39, 0), ("2026-12-24", 1.5, 0), ("2026-12-25", 1.6, 0),
                          ("2026-12-27", 1.65, 0), ("2026-12-28", 1.7, 0)]]
    y = {f"2026-07-{6 + i:02d}": dict(open=c, high=c, low=c, close=c, volume=0) for i, c in enumerate([1.0, 1.1, 1.2, 1.3, 1.4])}
    for d, c in (("2026-12-24", 1.5), ("2026-12-28", 1.7)):
        y[d] = dict(open=c, high=c, low=c, close=c, volume=0)
    p = plane("EURUSD=X", db, y, bis="2026-12-28")
    ziel = {z["date"]: z for z in p["ziel"]}
    erw = ["2026-07-06", "2026-07-07", "2026-07-08", "2026-07-09", "2026-07-10", "2026-12-24", "2026-12-25", "2026-12-28"]
    if sorted(ziel) != erw:
        f.append(f"Plan: Tage {sorted(ziel)}")
    if p["loeschen"] != ["2026-07-05", "2026-12-27"]:
        f.append(f"Plan: löschen {p['loeschen']}")
    if ziel.get("2026-07-10", {}).get("close") != 1.4:
        f.append("Plan: Freitag nicht durch die echte Kerze ersetzt")
    if abs(sum(ziel[d]["log_return"] for d in erw[1:]) - ln(1.7 / 1.0)) > 1e-7:
        f.append("Plan: Renditen summieren nicht zum Kursverhältnis")
    if p["nur_db"] != ["2026-12-25"]:
        f.append(f"Plan: nur DB {p['nur_db']}")
    # Wochentag ohne Yahoo-Schluss (Lückenregel): die Zeile bleibt, auch wenn ihr Kurs der nächsten Eröffnung gleicht.
    # Bis 2026-12-29 galt sie dann als „verschoben“ und wurde gelöscht (211 Zeilen im Probelauf vom 28.12.).
    y2 = {"2026-07-06": y["2026-07-06"], "2026-07-08": dict(open=1.2, high=1.2, low=1.2, close=1.2, volume=0)}
    p2 = plane("EURUSD=X", db[:3], y2, bis="2026-07-08")
    z2 = {z["date"]: z for z in p2["ziel"]}
    if p2["loeschen"] != ["2026-07-05"] or p2["nur_db"] != ["2026-07-07"] or z2.get("2026-07-07", {}).get("close") != 1.2:
        f.append(f"Plan: Wochentag ohne Yahoo-Schluss nicht behalten {p2['loeschen']} {p2['nur_db']}")
    if p2.get("grund", {}).get("2026-07-05") != "Wochenende" or set(p2.get("grund", {})) != {"2026-07-05", "2026-07-08"}:
        f.append(f"Plan: Gründe für Löschen/Neu fehlen {p2.get('grund')}")
    # Wochentagszeile am Tag vor dem ersten Yahoo-Tag mit gleichem Kurs: bleibt außerhalb des Plans (Codex R3)
    db4 = [dict(db[0], date="2026-07-07", close=1.2), dict(db[0], date="2026-07-08", close=1.25, log_return=0)]
    p4 = plane("EURUSD=X", db4, {"2026-07-08": dict(open=1.2, high=1.3, low=1.2, close=1.3, volume=0)}, bis="2026-07-08")
    if p4["loeschen"] or [z["date"] for z in p4["alt"]] != ["2026-07-08"] or [z["date"] for z in p4["ziel"]] != ["2026-07-08"]:
        f.append(f"Plan: Wochentag vor dem ersten Yahoo-Tag angefasst {p4['loeschen']} {[z['date'] for z in p4['alt']]}")
    # Laufender Tag bleibt außerhalb des Plans
    p3 = plane("EURUSD=X", db, y, bis="2026-12-24")
    if any(z["date"] > "2026-12-24" for z in p3["ziel"]) or any(d > "2026-12-24" for d in p3["loeschen"]):
        f.append("Plan: Zeilen nach dem Stichtag angefasst")
    return f


def pruefe_schreiben() -> list[str]:
    """Schreiben, Abbruch bei fremder Änderung, Wiederaufnahme und Rückweg gegen eine Tabelle im Speicher."""
    import contextlib
    import copy
    import io
    from devisen_datum_plan import FELDER, uebertrage
    f = []
    zeile = lambda d, c: {"date": d, **{k: None for k in FELDER}, "close": c, "source": "yahoo"}  # noqa: E731
    alt = [zeile("2026-07-05", 1.0), zeile("2026-07-06", 1.1), zeile("2026-07-07", 1.2)]
    ziel = [zeile("2026-07-06", 1.15), zeile("2026-07-07", 1.2), zeile("2026-07-08", 1.3)]
    plan = [{"ticker": "A", "ab": "2026-07-06", "bis": "2026-07-09", "alt": alt, "ziel": ziel}]
    plan.append({**copy.deepcopy(plan[0]), "ticker": "B"})

    def lauf(tab, von="alt", nach="ziel", kaputt=False):
        n = []

        def upsert(zz):
            n.append(len(zz))
            for z in zz:
                tab[z["ticker"]][z["date"]] = {k: v for k, v in z.items() if k != "ticker"}
                if kaputt:
                    tab[z["ticker"]][z["date"]]["close"] = 9

        def loesche(t, tage):
            n.append(len(tage))
            for d in tage:
                del tab[t][d]
        with contextlib.redirect_stdout(io.StringIO()):
            return uebertrage(plan, von, nach, lambda t: copy.deepcopy(list(tab[t].values())), upsert, loesche), n

    def tabelle():
        rest = [zeile("2026-07-01", 7), zeile("2026-07-10", 8)]   # außerhalb des Plans
        return {t: {z["date"]: copy.deepcopy(z) for z in alt + rest} for t in "AB"}

    def ist(tab, s):
        soll = {z["date"]: z for z in s + [zeile("2026-07-01", 7), zeile("2026-07-10", 8)]}
        return all(tab[t] == soll for t in "AB")
    tab = tabelle()
    if lauf(tab)[0] or not ist(tab, ziel):
        f.append("Schreiben: Ziel nicht erreicht")
    if lauf(tab) != ([], []):
        f.append("Schreiben: Wiederholung schreibt erneut")
    if lauf(tab, "ziel", "alt")[0] or not ist(tab, alt):
        f.append("Rückweg: Bestand nicht wiederhergestellt")
    tab["A"]["2026-07-06"]["close"] = 1.15     # halb geschrieben: Wiederaufnahme
    if lauf(tab)[0] or not ist(tab, ziel):
        f.append("Schreiben: Wiederaufnahme scheitert")
    tab = tabelle()
    tab["B"]["2026-07-07"]["close"] = 5.0      # fremde Änderung am ZWEITEN Ticker: auch der erste bleibt unberührt
    vorher = copy.deepcopy(tab)
    fehler, n = lauf(tab)
    if not fehler or n or tab != vorher:
        f.append("Schreiben: trotz fremder Änderung geschrieben")
    if not lauf(tabelle(), kaputt=True)[0]:
        f.append("Schreiben: Rücklesen meldet falschen Wert nicht")
    return f


def pruefe_anwenden() -> list[str]:
    """Kompletter Weg `_anwenden` mit den echten Hilfsfunktionen; nur der Datenbank-Client ist nachgebaut."""
    import contextlib
    import copy
    import io
    import json
    import tempfile
    import httpx
    import devisen_datum_plan as dp
    import shared.db_wiederholung as dw
    import shared.supabase_client as sc
    f, tab, stand = [], {}, {"bruch": 0, "neu": 0}

    class Anfrage:
        def __init__(self):
            self.art, self.filter = "select", []

        def select(self, *_):
            return self

        def upsert(self, zeilen, on_conflict):
            self.art, self.zeilen = "upsert", zeilen
            return self

        def delete(self):
            self.art = "delete"
            return self

        def eq(self, k, v):
            self.filter.append(lambda z: z[k] == v)
            return self

        def gt(self, k, v):
            self.filter.append(lambda z: z[k] > v)
            return self

        def in_(self, k, v):
            self.filter.append(lambda z: z[k] in v)
            return self

        def order(self, _):
            return self

        def limit(self, n):
            self.n = n
            return self

        def execute(self):
            if self.art != "select" and stand["bruch"]:
                stand["bruch"] -= 1
                raise httpx.RemoteProtocolError("ConnectionTerminated")
            treffer = [k for k, z in sorted(tab.items()) if all(p(z) for p in self.filter)]
            if self.art == "upsert":
                for z in self.zeilen:
                    tab[(z["ticker"], z["date"])] = dict(z)
            elif self.art == "delete":
                for k in treffer:
                    del tab[k]
            return types.SimpleNamespace(data=[copy.deepcopy(tab[k]) for k in treffer[:self.n]] if self.art == "select" else [])

    def client(force_new=False):
        stand["neu"] += bool(force_new)
        return types.SimpleNamespace(table=lambda _t: Anfrage())

    tage = [(dt.date(2015, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(1300)]   # mehr als eine Ladeseite
    zeile = lambda d, c: {"date": d, **{k: None for k in dp.FELDER}, "close": c, "source": "yahoo"}  # noqa: E731
    alt, ziel = [zeile(d, 1.0) for d in tage], [zeile(d, 2.0) for d in tage[200:]]
    plan = {"plaene": [{"ticker": "A", "ab": tage[0], "bis": tage[-1], "alt": alt, "ziel": ziel}]}
    tab.update({("A", z["date"]): {"ticker": "A", **z} for z in alt})
    gesichert = sc.get_client, dw.warte
    sc.get_client, dw.warte = client, lambda v: None
    try:
        with tempfile.TemporaryDirectory() as ordner, contextlib.redirect_stdout(io.StringIO()):
            datei = pathlib.Path(ordner) / "plan.json"
            datei.write_text(json.dumps(plan), encoding="utf-8")
            for von, nach, soll in (("alt", "ziel", ziel), ("ziel", "alt", alt)):
                stand.update(bruch=1, neu=0)
                rc = dp._anwenden(str(datei), von, nach)
                if rc or {k[1]: z["close"] for k, z in tab.items()} != {z["date"]: z["close"] for z in soll}:
                    f.append(f"Anwenden {von}→{nach}: Ergebnis falsch (rc {rc})")
                if stand["neu"] != 1:
                    f.append(f"Anwenden {von}→{nach}: kein neuer Client nach Verbindungsabbruch")
    except Exception as e:  # noqa: BLE001
        f.append(f"Anwenden: {type(e).__name__} {e}")
    finally:
        sc.get_client, dw.warte = gesichert
    return f


MUTATIONEN = [
    ("Ersatzkurs greift nicht", '            df.loc[i, "Open"] = kurs\n', ''),
    ("Yahoo-Kürzel unbekannt", '_YAHOO_ALIAS.get(symbol, symbol)', 'symbol'),
    ("falsches Hoch bleibt", 'if abs(df.loc[i, spalte] / kurs - 1) > 0.02:', 'if False:'),
    ("bleibt in UTC", '.tz_convert(zone).tz_localize(None)', '.tz_localize(None)'),
    ("Wochenende bleibt", 'df.index.day_of_week < 5', 'df.index.day_of_week < 7'),
    ("Samstag bleibt", 'df.index.day_of_week < 5', 'df.index.day_of_week < 6'),
    ("Kerze ohne Kurse bleibt ein Tag", '    df = df[(df["Open"].notna() | df["Close"].notna()).to_numpy()]\n', ''),
    ("Kerze ohne Schluss zählt als leer", 'df = df[(df["Open"].notna() | df["Close"].notna()).to_numpy()]', 'df = df[df["Close"].notna().to_numpy()]'),
    ("Kerze ohne Eröffnung zählt als leer", 'df = df[(df["Open"].notna() | df["Close"].notna()).to_numpy()]', 'df = df[df["Open"].notna().to_numpy()]'),
    ("erster Stand gewinnt", 'normalize().duplicated(keep="last")', 'normalize().duplicated(keep="first")'),
    ("kleinste statt erster Eröffnung", 'erste = df["Open"].groupby(tag).first()', 'erste = df["Open"].groupby(tag).min()'),
    ("Stand ohne Kurs verdrängt den gültigen", '    df = df[(hat | ~hat.groupby(tag).transform("any")).to_numpy()]\n', ''),
    ("Schluss = Eröffnung", 'df["Close"] = df["Open"].shift(-1)', 'df["Close"] = df["Open"]'),
    ("laufende Kerze entfällt", '    if laufend:\n', '    if False:\n'),
    ("letzte Kerze gilt immer als laufend", 'df.index[-1] != df.index[-1].normalize() or', 'True or'),
    ("Kerze vor einer leeren gilt als laufend", 'laufend = df.index[-1].date() == juengster and (', 'laufend = ('),
    ("laufend nur über den Zeitstempel", ' or _laeuft_noch(meta, zone, juengster, letzter))', ')'),
    ("laufend nur über die Metadaten", '        df.index[-1] != df.index[-1].normalize() or ', '        '),
    ("Kurszeit in UTC statt Anbieterzone", 'timezone.utc)).tz_convert(zone).date()', 'timezone.utc)).date()'),
    ("Kurstag wird nicht verglichen", 'return kurstag == tag and abs(', 'return abs('),
    ("Schluss wird nicht mit dem letzten Kurs verglichen", 'return kurstag == tag and abs(schluss - meta["regularMarketPrice"]) <= 0.5 * 10 ** -meta["priceHint"] + 1e-9',
     'return kurstag == tag'),
    ("Rundungsstellen fest 4", '10 ** -meta["priceHint"]', '10 ** -4'),
    ("ganze statt halbe letzte Stelle", '<= 0.5 * 10 **', '<= 1.5 * 10 **'),
    ("unbrauchbare Metadaten gelten als laufend", '    except (KeyError, TypeError, ValueError, OverflowError, OSError):\n        return False',
     '    except (KeyError, TypeError, ValueError, OverflowError, OSError):\n        return True'),
    ("Hoch nicht erweitert", 'df[["High", "Open", "Close"]].max(axis=1)', 'df["High"]'),
    ("Tief nicht erweitert", 'df[["Low", "Open", "Close"]].min(axis=1)', 'df["Low"]'),
    ("Hoch ohne Eröffnung", 'df[["High", "Open", "Close"]]', 'df[["High", "Close"]]'),
    ("Tief ohne Eröffnung", 'df[["Low", "Open", "Close"]]', 'df[["Low", "Close"]]'),
    ("späterer Kurs rückt nach", '.shift(-1).where(direkt)', '.shift(-1)'),
    ("Kerzen ohne Schluss vorab verworfen", '    meta = result.get("meta") or {}\n',
     '    df = df.dropna(subset=["Close"])\n    meta = result.get("meta") or {}\n'),
    ("spätere Eröffnung gewinnt", '    df["Open"] = erste.reindex(df.index.normalize()).to_numpy()\n', ''),
    ("Folgetag = nächster Kalendertag",
     '        while not is_trading_day(tag, "FOREX"):\n            tag += timedelta(days=1)\n', ''),
    ("gilt für alle Instrumente", 'meta.get("instrumentType") == "CURRENCY" and ', ''),
    ("gilt für Wochenkerzen", ' and meta.get("dataGranularity") == "1d"', ''),
    ("Zeitzone fehlt still", 'raise ValueError(f"{meta.get(\'symbol\')}: Devisen ohne', 'return df  # ValueError(f"{meta.get(\'symbol\')}: Devisen ohne'),
]


def main() -> int:
    fehler = pruefe(_parser(QUELLE)) + pruefe_plan() + pruefe_schreiben() + pruefe_anwenden()
    for name, alt, neu in MUTATIONEN:
        if QUELLE.count(alt) != 1:
            fehler.append(f"Mutation {name}: Anker {QUELLE.count(alt)}× gefunden")
        else:
            # Eine Ausnahme ist kein Nachweis: es zählt nur ein abweichendes ERGEBNIS
            rot = [x for x in pruefe(_parser(QUELLE.replace(alt, neu))) if ": [Ausnahme]" not in x.split(" statt ")[0]]
            if not rot:
                fehler.append(f"Mutation unbemerkt: {name}")
    for x in fehler:
        print("FEHL", x)
    print(f"verify_devisen_datum: {'DURCHGEFALLEN' if fehler else 'BESTANDEN'} (52 Parserfälle, Plan, Schreiben, Anwenden, {len(MUTATIONEN)} Mutationen)")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
