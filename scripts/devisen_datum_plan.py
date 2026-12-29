"""Einmalige Reparatur (2026-12): Devisen-Historie in `prices` auf Londoner Datum und echten Schluss umstellen.

Bis 2026-12 trugen Devisenzeilen den Yahoo-Schluss (seit etwa 2009 der Eröffnungskurs) und in der Sommerzeit das Datum
des Vortags; dazu kamen Wochenendzeilen (siehe `shared.yahoo_downloader._devisen_tage`). Der Plan ersetzt ab dem ersten Yahoo-Tag jede Zeile
durch die Yahoo-Kerze desselben Londoner Datums. Ältere Zeilen (andere Quelle) bleiben unangetastet.

Aufruf (Server, docker exec seasonalpha-app python3 scripts/devisen_datum_plan.py …):
    (ohne)              Probelauf, nur Bericht
    --ziel DATEI        Probelauf, Plan samt vollständigem bisherigem Bestand speichern (= Sicherung)
    --schreiben DATEI   gespeicherten Plan schreiben, danach alles zurücklesen und vergleichen; wiederholbar
    --zurueck DATEI     bisherigen Bestand aus der Plandatei wiederherstellen
Geschrieben wird nur, wenn jede Zeile der Datenbank dem alten Bestand oder schon dem Ziel entspricht.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
if __name__ != "__main__":   # Produktionssperre auch beim Import (shared/produktionssperre.py)
    from shared.produktionssperre import modul_sperre
    modul_sperre("devisen_datum_plan")

KURSE = ("open", "high", "low", "close")


def _wochentag(iso: str) -> int:
    return date.fromisoformat(iso).weekday()


def plane(ticker: str, db: list[dict], yahoo: dict[str, dict], bis: str) -> dict:
    """Reiner Rechenkern, ohne Datenbank. `db` = Zeilen aus prices, `yahoo` = {Londoner Datum: Kerze}, `bis` = letzter Tag einschließlich."""
    from shared.exchange_holidays import tdom_tdoy_fuer_ticker
    from shared.yahoo_downloader import DEVISEN_ERSATZ
    ezb = {tag for tag, _ in DEVISEN_ERSATZ.get(ticker, {}).values()}
    yahoo = {d: k for d, k in yahoo.items() if d <= bis}
    y_tage = sorted(yahoo)
    ab = y_tage[0]
    alle = sorted(db, key=lambda z: z["date"])
    # Eine Sommerzeile vor dem ersten Yahoo-Tag kann dessen verschobene Kerze sein (Sonntag vor dem ersten Montag)
    # Alter Bestand trägt den Schluss oder (seit etwa 2009) die Eröffnung der Folgekerze
    gleich = lambda z, t: any(abs(z["close"] / yahoo[t][f] - 1) < 1e-4 for f in ("open", "close") if yahoo[t].get(f))  # noqa: E731
    # Nur eine Wochenendzeile: eine Wochentagszeile vor dem ersten Yahoo-Tag bleibt unangetastet (Codex R3, 2026-12-29)
    rand = {z["date"] for z in alle if z["date"] < ab and z["date"] >= (date.fromisoformat(ab) - timedelta(days=1)).isoformat()
            and _wochentag(z["date"]) > 4 and gleich(z, ab)}
    alt = {z["date"]: z for z in alle if (ab <= z["date"] <= bis) or z["date"] in rand}
    davor = [z for z in alle if z["date"] < ab and z["date"] not in rand]

    # Eine Wochentagszeile ohne Yahoo-Tag bleibt (`nur_db`): Yahoo kennt ihren Schluss nicht (Lückenregel: der
    # Folgetag fehlt oder trägt keine Kurse) oder führt den Tag nicht. Bis 2026-12-29 galt sie als „verschoben“ und
    # wurde gelöscht, wenn ihr Kurs der nächsten Yahoo-Eröffnung glich — das trifft seit der Reparatur vom 28.12.
    # (Londoner Datum im Bestand) genau die Tage vor einer Lücke.
    loeschen, nur_db, grund = [], [], {}
    for d in alt:
        if d in yahoo:
            continue
        if _wochentag(d) > 4:
            loeschen.append(d)
            grund[d] = "Wochenende"
        else:
            nur_db.append(d)

    tage = sorted(set(y_tage) | set(nur_db))
    grund.update({d: "Yahoo-Tag ohne Zeile in prices" for d in y_tage if d not in alt})
    nummern = dict(zip(tage, tdom_tdoy_fuer_ticker(ticker, tage)))
    ziel, vor = [], (davor[-1]["close"] if davor else None)
    for d in tage:
        k = yahoo.get(d) or alt[d]
        z = {"ticker": ticker, "date": d}
        for f in KURSE:
            z[f] = round(float(k[f]), 4) if k.get(f) is not None else None
        z["volume"] = int(k.get("volume") or 0)
        z["log_return"] = round(math.log(k["close"] / vor), 8) if vor else None
        z["tdom"], z["tdoy"] = nummern[d]
        z["source"] = "ezb" if d in ezb else "yahoo" if d in yahoo else alt[d].get("source")
        ziel.append(z)
        vor = k["close"]
    # Die erste Zeile nach dem Stichtag (laufender Tag) rechnet weiter gegen ihren Vortag und bleibt unberührt.
    return {"ticker": ticker, "ab": ab, "bis": bis, "alt": list(alt.values()), "ziel": ziel,
            "loeschen": sorted(loeschen), "nur_db": sorted(nur_db), "grund": grund,
            "wochenende_vor_yahoo": sum(_wochentag(z["date"]) > 4 for z in davor)}


def bericht(p: dict) -> dict:
    """Kennzahlen eines Plans."""
    alt = {z["date"]: z for z in p["alt"]}
    ziel = {z["date"]: z for z in p["ziel"]}
    kurs = lambda a, b: a is None or b is None or abs(a / b - 1) > 1e-4  # noqa: E731
    summe = lambda zz: sum(z["log_return"] or 0 for z in zz[1:]) - math.log(zz[-1]["close"] / zz[0]["close"])  # noqa: E731
    a_s = sorted(p["alt"], key=lambda z: z["date"])
    return {
        "ticker": p["ticker"], "ab": p["ab"], "bestand": len(alt), "ziel": len(ziel),
        "loeschen": len(p["loeschen"]), "davon_wochenende": sum(_wochentag(d) > 4 for d in p["loeschen"]),
        "neu": sum(d not in alt for d in ziel),
        "kurs_geaendert": sum(d in alt and kurs(alt[d]["close"], z["close"]) for d, z in ziel.items()),
        "nur_rendite_oder_nummer": sum(
            d in alt and not kurs(alt[d]["close"], z["close"]) and
            (abs((alt[d]["log_return"] or 0) - (z["log_return"] or 0)) > 1e-4 or (alt[d]["tdom"], alt[d]["tdoy"]) != (z["tdom"], z["tdoy"]))
            for d, z in ziel.items()),
        "nur_db": len(p["nur_db"]),
        "renditefehler_vorher_pct": round(100 * summe(a_s), 2), "renditefehler_nachher_pct": round(100 * summe(p["ziel"]), 4),
        "spruenge_ueber_5pct_vorher": sum(abs(z["log_return"] or 0) > .05 for z in a_s),
        "spruenge_ueber_5pct_nachher": [(z["date"], round(z["log_return"], 4)) for z in p["ziel"] if abs(z["log_return"] or 0) > .05],
        "wochenende_vor_yahoo": p["wochenende_vor_yahoo"],
    }


FELDER = (*KURSE, "volume", "log_return", "tdom", "tdoy", "source")


def _gleich(a: dict, b: dict) -> bool:
    for f in FELDER:
        x, y = a.get(f), b.get(f)
        if x is None or y is None or isinstance(x, str) or isinstance(y, str):
            if x != y:
                return False
        elif abs(float(x) - float(y)) > 1e-9 * max(1.0, abs(float(y))):
            return False
    return True


def uebertrage(plaene: list[dict], von: str, nach: str, lade, upsert, loesche) -> list[str]:
    """Bestand `von` durch `nach` ersetzen ("alt"/"ziel"). Erst ALLE Ticker prüfen, dann schreiben, dann zurücklesen.
    lade(ticker) → Zeilen, upsert(zeilen), loesche(ticker, tage). Rückgabe: Fehler (leer = nachgewiesen)."""
    ist_je, fehler = {}, []
    for p in plaene:
        a, b = ({z["date"]: z for z in p[s]} for s in (von, nach))
        rand = min(p["ab"], min(z["date"] for z in p["alt"]))
        ist = {z["date"]: z for z in lade(p["ticker"]) if rand <= z["date"] <= p["bis"]}
        fremd = [d for d in set(ist) | set(a) | set(b)
                 if not ((d in ist and any(d in s and _gleich(ist[d], s[d]) for s in (a, b)))
                         or (d not in ist and (d not in a or d not in b)))]
        if fremd:
            fehler.append(f"{p['ticker']}: {len(fremd)} Zeilen weder alter Bestand noch Ziel, z. B. {sorted(fremd)[-3:]}")
        ist_je[p["ticker"]] = (ist, b, rand)
    if fehler:
        return ["ABBRUCH, nichts geschrieben"] + fehler
    for t, (ist, b, rand) in ist_je.items():
        neu = [{"ticker": t, "date": d, **{f: z.get(f) for f in FELDER}} for d, z in b.items()
               if d not in ist or not _gleich(ist[d], z)]
        weg = sorted(d for d in ist if d not in b)
        for i in range(0, len(neu), 500):
            upsert(neu[i:i + 500])
        for i in range(0, len(weg), 100):
            loesche(t, weg[i:i + 100])
        bis = max(max(b), max(ist))
        nun = {z["date"]: z for z in lade(t) if rand <= z["date"] <= bis}
        abw = [d for d in set(nun) | set(b) if d not in nun or d not in b or not _gleich(nun[d], b[d])]
        print(f"{t}: {len(neu)} geschrieben, {len(weg)} gelöscht, {len(abw)} Abweichungen beim Rücklesen", flush=True)
        if abw:
            fehler.append(f"{t}: Rücklesen weicht ab, z. B. {sorted(abw)[-3:]}")
    return fehler


def _anwenden(datei: str, von: str, nach: str) -> int:
    from shared.db_wiederholung import mit_wiederholung
    from shared.supabase_client import get_client, upsert_prices   # Schreiben und Löschen sind wiederholbar
    with open(datei, encoding="utf-8") as f:
        plaene = json.load(f)["plaene"]

    def loesche(t, tage):
        mit_wiederholung(lambda neu: get_client(force_new=neu).table("prices").delete().eq("ticker", t).in_("date", tage).execute(),
                         was=f"löschen {t}", log=print)

    def upsert(zeilen):
        def versuch(neu):
            get_client(force_new=neu)
            upsert_prices(zeilen)
        mit_wiederholung(versuch, was="schreiben", log=print)

    fehler = uebertrage(plaene, von, nach, lambda t: mit_wiederholung(lambda neu: _lade_db(t, neu), was=f"laden {t}", log=print),
                        upsert, loesche)
    for x in fehler:
        print("FEHLER", x)
    print("Ergebnis:", "GESCHEITERT" if fehler else "vollständig geschrieben und zurückgelesen")
    return 1 if fehler else 0


def _lade_db(ticker: str, neuer_client: bool = False) -> list[dict]:
    from shared.supabase_client import get_client
    get_client(force_new=neuer_client)
    raus, letzte = [], "1800-01-01"
    while True:
        teil = (get_client().table("prices").select("date,open,high,low,close,volume,log_return,tdom,tdoy,source")
                .eq("ticker", ticker).gt("date", letzte).order("date").limit(1000).execute().data) or []
        raus += teil
        if len(teil) < 1000:
            return raus
        letzte = teil[-1]["date"]


def main() -> int:
    ap = argparse.ArgumentParser()
    gruppe = ap.add_mutually_exclusive_group()
    for option in ("--ziel", "--schreiben", "--zurueck"):
        gruppe.add_argument(option, metavar="DATEI")
    arg = ap.parse_args()
    if arg.schreiben:
        return _anwenden(arg.schreiben, "alt", "ziel")
    if arg.zurueck:
        return _anwenden(arg.zurueck, "ziel", "alt")
    ziel = arg.ziel
    if ziel and pathlib.Path(ziel).exists():
        print(f"ABBRUCH: {ziel} existiert bereits")
        return 1
    from shared.symbols import get_all_tickers, get_exchange_for_holidays
    from shared.yahoo_downloader import download_data
    bis = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    plaene = []
    for t in [t for t in get_all_tickers() if get_exchange_for_holidays(t) == "FOREX"]:
        df = download_data(t, period="max")
        if df is None or df.empty or (df.index.day_of_week > 4).any():
            print(f"ABBRUCH {t}: Download leer oder mit Wochenendzeilen")
            return 1
        nz = lambda x: None if x is None or not math.isfinite(float(x)) else float(x)  # noqa: E731
        yahoo = {i.strftime("%Y-%m-%d"): {"open": nz(r.Open), "high": nz(r.High), "low": nz(r.Low), "close": float(r.Close),
                                          "volume": int(r.Volume)} for i, r in df.iterrows()}
        p = plane(t, _lade_db(t), yahoo, bis)
        plaene.append(p)
        print(json.dumps(bericht(p), ensure_ascii=False))
    if ziel:
        with open(ziel, "x", encoding="utf-8") as f:
            json.dump({"erstellt": datetime.now(timezone.utc).isoformat(), "bis": bis, "plaene": plaene}, f)
        print(f"Plan gespeichert: {ziel}")
    print("Nichts geschrieben (Probelauf).")
    return 0


if __name__ == "__main__":
    from shared.produktionssperre import produktion
    with produktion("devisen_datum_plan"):
        sys.exit(main())
