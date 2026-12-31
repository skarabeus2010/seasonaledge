# shared/yahoo_downloader.py
# Direkter Yahoo Finance Downloader — ersetzt yfinance komplett.
from __future__ import annotations

import requests
import pandas as pd
import numpy as np
import streamlit as st
from datetime import datetime, date, timezone

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

_BASE_URL  = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
_BASE_URL2 = "https://query2.finance.yahoo.com/v8/finance/chart/{ticker}"

_VALID_PERIODS   = ["1d","5d","10d","1mo","3mo","6mo","1y","2y","5y","10y","ytd","max"]
_VALID_INTERVALS = ["1d","1wk","1mo"]

# Ticker die lange Historie von Stooq beziehen koennen
_STOOQ_TICKERS = {
    "^DJI":      "^dji",
    "^GSPC":     "^spx",
    "^GDAXI":    "^dax",
    "^FTSE":     "^ukx",
    "^N225":     "^nkx",
    "^FCHI":     "^cac",
    "^STOXX50E": "^sx5e",
    "^SSMI":     "^smi",
    "^HSI":      "^hsi",
    "^KS11":     "^kospi",
}


def _fetch_stooq(stooq_ticker: str, timeout: int = 15) -> pd.DataFrame:
    """Laedt historische Daten von Stooq.com (Langzeit-Fallback)."""
    url = f"https://stooq.com/q/d/l/?s={stooq_ticker}&i=d"
    try:
        # Stooq erfordert ein Session-Cookie (cookie_uu) — ohne liefert es leeren Body
        session = requests.Session()
        session.get("https://stooq.com/", headers=_HEADERS, timeout=timeout)
        resp = session.get(url, headers=_HEADERS, timeout=timeout)
        if resp.status_code != 200 or len(resp.text) < 50:
            return pd.DataFrame()

        from io import StringIO
        df = pd.read_csv(StringIO(resp.text))

        if "Date" not in df.columns or "Close" not in df.columns:
            return pd.DataFrame()

        df["Date"] = pd.to_datetime(df["Date"])
        df = df.set_index("Date").sort_index()
        df.index.name = "Date"

        # Spalten normalisieren
        for col in ["Open", "High", "Low", "Close"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        if "Volume" in df.columns:
            df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(0).astype(int)
        else:
            df["Volume"] = 0

        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        return df

    except Exception:
        return pd.DataFrame()


def _fetch_yahoo(ticker: str, params: dict, timeout: int) -> dict | None:
    """HTTP-Request gegen Yahoo Finance API. Versucht query1, dann query2."""
    for base_url in [_BASE_URL, _BASE_URL2]:
        url = base_url.format(ticker=ticker.upper())
        try:
            resp = requests.get(
                url, headers=_HEADERS, params=params,
                timeout=timeout, allow_redirects=True
            )
            if resp.status_code == 200:
                data  = resp.json()
                chart = data.get("chart", {})
                if chart.get("error") is None and chart.get("result"):
                    return data
        except (requests.exceptions.RequestException, ValueError):
            continue
    return None


# Einzelne Yahoo-Kerzen sind komplett falsch (EURUSD 08.12.2008: 1,49 statt 1,29). Ihre Eröffnung wäre der Schluss des
# Vortags; ersetzt wird sie durch den EZB-Referenzkurs des Vortags (14:15 Uhr MEZ, Kreuzkurse gerechnet).
# {Ticker: {Datum der falschen Kerze: (Datum des ersetzten Schlusses, EZB-Kurs)}}
DEVISEN_ERSATZ = {
    "EURUSD=X": {"2008-01-08": ("2008-01-07", 1.4723), "2008-02-08": ("2008-02-07", 1.4569),
                 "2008-09-08": ("2008-09-05", 1.4247), "2008-10-08": ("2008-10-07", 1.3632),
                 "2008-12-08": ("2008-12-05", 1.2665)},
    "USDJPY=X": {"2008-04-08": ("2008-04-07", 102.6764), "2008-10-08": ("2008-10-07", 102.3401),
                 "2008-12-08": ("2008-12-05", 92.3095)},
    "AUDUSD=X": {"2022-10-10": ("2022-10-07", 0.6418)},
    "USDCAD=X": {"2021-01-01": ("2020-12-31", 1.2740)},
}
_YAHOO_ALIAS = {"JPY=X": "USDJPY=X", "CAD=X": "USDCAD=X", "CHF=X": "USDCHF=X"}   # Yahoo kürzt USD-Paare in `meta.symbol`


def _devisen_ersatz(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Falsche Kerzen aus DEVISEN_ERSATZ: Eröffnung ersetzen, davon über 2 % entfernte Hoch/Tief verwerfen."""
    for tag, (_, kurs) in DEVISEN_ERSATZ.get(_YAHOO_ALIAS.get(symbol, symbol), {}).items():
        for i in df.index[df.index.normalize() == pd.Timestamp(tag)]:
            df.loc[i, "Open"] = kurs
            for spalte in ("High", "Low"):
                if abs(df.loc[i, spalte] / kurs - 1) > 0.02:
                    df.loc[i, spalte] = kurs
    return df


def _laeuft_noch(meta: dict, zone: str, tag, schluss) -> bool:
    """Ist die 0-Uhr-Kerze von `tag` die laufende, ihr `schluss` also der letzte Kurs?

    Zwei Belege aus den Metadaten, beide nötig: der letzte Kurs (`regularMarketTime`, Anbieterzone) stammt von
    diesem Tag, UND der Schluss der Kerze ist dieser letzte Kurs (`regularMarketPrice`, auf `priceHint` Stellen
    gerundet — 29.12.2026 bei allen elf Paaren so gemessen). Das Datum allein genügt nicht: am Wochenende nennt die
    Kurszeit weiter den Freitag, und eine fertige Kerze trägt als Schluss etwa ihre Eröffnung (Codex, 2026-12-29).
    Fehlt ein Beleg oder ist er unbrauchbar, gilt die Kerze als fertig."""
    try:
        kurstag = pd.Timestamp(datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)).tz_convert(zone).date()
        return kurstag == tag and abs(schluss - meta["regularMarketPrice"]) <= 0.5 * 10 ** -meta["priceHint"] + 1e-9
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return False


def _devisen_tage(df: pd.DataFrame, meta: dict) -> pd.DataFrame:
    """Tageskerzen von Devisen richtigstellen: Londoner Datum, nur Mo–Fr, echter Schlusskurs.

    1. Datum: Yahoo stempelt Devisenkerzen mit 0 Uhr Londoner Zeit, in UTC also während der Sommerzeit am Vortag.
    2. Wochenende: dort steht nur ein vorläufiger Stand, der später in den Montag eingeht.
    3. Schluss: seit etwa 2009 trägt eine fertige Kerze als `close` den Eröffnungskurs desselben Tages (EURCHF
       15.01.2015: close 1,2008 bei Tief 0,8643). Der echte Schluss ist die Eröffnung der nächsten Kerze. Bis 2008
       sind beide gleich, die Regel gilt deshalb für alle Jahre. Gegen die EZB-Kurse geprüft (2026-12-28).
       Nur die laufende Kerze trägt einen echten letzten Kurs. Laufend ist die letzte Kerze, wenn ihr Zeitstempel
       nicht auf 0 Uhr steht ODER die Metadaten sie als laufend belegen (`_laeuft_noch`): Yahoo stempelt auch die
       laufende Kerze mit 0 Uhr (29.12.2026 — der Tag fehlte dadurch bis zur Eröffnung des nächsten). Eine fertige
       letzte Kerze ohne Nachfolger hat keinen bekannten Schluss und entfällt.
    4. Lücke: als Schluss gilt nur die Eröffnung des DIREKT folgenden Handelstags. Fehlt dessen Kerze oder ihre
       Eröffnung, ist der Schluss unbekannt und der Tag entfällt (die Zeile in `prices` bleibt, wie sie ist). Früher
       rückte die Eröffnung eines späteren Tages nach: der Vortag trug dann die Bewegung zweier Tage (Codex A1).
       Die Funktion bekommt deshalb auch Kerzen ohne `Close`: deren Eröffnung ist der Schluss des Vortags.
       Eine Kerze ganz ohne Kurse zählt wie eine fehlende: sie bekommt keine Zeile, ihr Vortag keinen Schluss.
    Freitags enthält der Schluss damit auch die Bewegung bis Montag 0 Uhr. Hoch/Tief umschließen Eröffnung und Schluss.
    """
    from datetime import timedelta
    from shared.exchange_holidays import is_trading_day
    zone = meta.get("exchangeTimezoneName")
    if not zone:
        raise ValueError(f"{meta.get('symbol')}: Devisen ohne Zeitzone, Datum unbekannt")
    df = df.copy()
    df.index = df.index.tz_localize("UTC").tz_convert(zone).tz_localize(None)
    df.index.name = "Date"
    df = df[df.index.day_of_week < 5]
    if df.empty:
        return df
    # Tag der jüngsten Wochentagskerze, auch wenn sie gleich als leer entfällt. Wochenendstände zählen hier nicht:
    # die Freitagskerze bleibt bis zur Montagseröffnung der vorläufige Stand (wie bisher, Codex A7)
    juengster = df.index[-1].date()
    # Kerze ganz ohne Kurse (25.12., 1.1., Datenausfall): kein Tag mit Schluss. Sie bekam sonst als Schluss die
    # nächste Eröffnung und eine Zeile ohne Eröffnung, an Feiertagen also eine Phantomzeile (2026-12-29).
    df = df[(df["Open"].notna() | df["Close"].notna()).to_numpy()]
    # Mehrere Stände eines Tages: der letzte MIT Kurs gilt (ein späterer Stand ohne Close verdrängte sonst den
    # gültigen Intraday-Kurs, Codex R2-3); die Eröffnung bleibt die erste bekannte (Kerze von 0 Uhr)
    tag = df.index.normalize()
    erste = df["Open"].groupby(tag).first()
    hat = df["Close"].notna()
    df = df[(hat | ~hat.groupby(tag).transform("any")).to_numpy()]
    df = df[~df.index.normalize().duplicated(keep="last")].copy()
    if df.empty:
        return df
    df["Open"] = erste.reindex(df.index.normalize()).to_numpy()
    df = _devisen_ersatz(df, str(meta.get("symbol")))
    letzter = df["Close"].iloc[-1]
    # Laufen kann nur die Kerze des jüngsten Tages: folgt ihr eine leere Kerze, ist der Tag vorbei und sein
    # Intraday-Stand kein Schluss (Codex R3, 2026-12-29)
    laufend = df.index[-1].date() == juengster and (
        df.index[-1] != df.index[-1].normalize() or _laeuft_noch(meta, zone, juengster, letzter))

    def folgetag(tag):
        tag += timedelta(days=1)
        while not is_trading_day(tag, "FOREX"):
            tag += timedelta(days=1)
        return tag
    tage = [t.date() for t in df.index]
    direkt = [n is not None and n == folgetag(t) for t, n in zip(tage, tage[1:] + [None])]
    df["Close"] = df["Open"].shift(-1).where(direkt)
    if laufend:
        df.iloc[-1, df.columns.get_loc("Close")] = letzter
    df = df[df["Close"] > 0].copy()
    df["High"] = df[["High", "Open", "Close"]].max(axis=1)
    df["Low"] = df[["Low", "Open", "Close"]].min(axis=1)
    return df


def _parse_yahoo_response(data: dict) -> pd.DataFrame:
    """Parst Yahoo Finance JSON zu sauberem DataFrame."""
    result     = data["chart"]["result"][0]
    timestamps = result.get("timestamp", [])
    if not timestamps:
        return pd.DataFrame()

    quotes   = result["indicators"]["quote"][0]
    adj_list = result["indicators"].get("adjclose", [{}])
    adjclose = adj_list[0].get("adjclose") if adj_list else None

    index      = pd.to_datetime(timestamps, unit="s", utc=True).tz_localize(None)
    raw_close  = quotes.get("close", [np.nan] * len(timestamps))
    close_data = adjclose if adjclose is not None else raw_close

    raw_open = quotes.get("open",   [np.nan] * len(timestamps))
    raw_high = quotes.get("high",   [np.nan] * len(timestamps))
    raw_low  = quotes.get("low",    [np.nan] * len(timestamps))

    # Open/High/Low mit Adjustierungsfaktor skalieren (Splits + Dividenden)
    if adjclose is not None:
        adj_factor = [
            (a / c) if c and a and c != 0 else 1.0
            for a, c in zip(adjclose, raw_close)
        ]
        raw_open = [o * f if o is not None else np.nan for o, f in zip(raw_open, adj_factor)]
        raw_high = [h * f if h is not None else np.nan for h, f in zip(raw_high, adj_factor)]
        raw_low  = [l * f if l is not None else np.nan for l, f in zip(raw_low,  adj_factor)]

    df = pd.DataFrame({
        "Open":   raw_open,
        "High":   raw_high,
        "Low":    raw_low,
        "Close":  close_data,
        "Volume": quotes.get("volume", [np.nan] * len(timestamps)),
    }, index=index)

    df.index.name = "Date"
    for col in ["Open", "High", "Low", "Close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Devisen VOR dem Verwerfen der Kerzen ohne Schluss: ihre Eröffnung ist der Schluss des Vortags
    meta = result.get("meta") or {}
    if meta.get("instrumentType") == "CURRENCY" and meta.get("dataGranularity") == "1d":
        df = _devisen_tage(df, meta)
    df = df.dropna(subset=["Close"]).copy()
    df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(0).astype(int)
    return df


@st.cache_data(ttl=900, show_spinner=False)
def download_data(
    ticker:   str,
    period:   str = "max",
    interval: str = "1d",
    timeout:  int = 15,
) -> pd.DataFrame:
    """
    Lädt historische Kursdaten direkt von Yahoo Finance.

    WICHTIG: period="max" mit interval="1d" liefert bei Yahoo nur
    monatliche Daten. Wir umgehen das mit einem expliziten Datumsrange
    (period1/period2 statt range=max).

    Args:
        ticker   : z.B. "SPY", "^GSPC", "BTC-USD", "EURUSD=X"
        period   : "1d","5d","10d","1mo","3mo","6mo","1y","2y","5y","10y","ytd","max"
        interval : "1d","1wk","1mo"
        timeout  : HTTP-Timeout in Sekunden

    Returns:
        pd.DataFrame mit DatetimeIndex und Spalten: Open, High, Low, Close, Volume
        Leerer DataFrame bei Fehler. ValueError bei unbekanntem Zeitraum.
    """
    if interval not in _VALID_INTERVALS:
        interval = "1d"

    # ── Spezialfall: max mit 1d → expliziter Datumsrange ──────────────────────
    # Yahoo liefert bei range=max&interval=1d nur monatliche Daten (Bug/Limit).
    # Fix: period1=0 (Unix-Epoch) + period2=heute → volle tägliche Historie.
    if period == "max" and interval == "1d":
        params = {
            "interval": "1d",
            "period1":  0,                          # 1970-01-01
            "period2":  int(datetime.now().timestamp()),
        }
    else:
        if period not in _VALID_PERIODS:
            # Früher still "max": Yahoo antwortet auf range=max mit Monatskerzen, die ein Schreiber als Tage speichert
            raise ValueError(f"unbekannter Zeitraum {period!r}, erlaubt: {', '.join(_VALID_PERIODS)}")
        params = {"interval": interval, "range": period}

    data = _fetch_yahoo(ticker, params, timeout)

    if data is None:
        print(f"[yahoo_downloader] Keine Daten für '{ticker}' erhalten.")
        return pd.DataFrame()

    try:
        df = _parse_yahoo_response(data)
        if len(df) == 0:
            print(f"[yahoo_downloader] Leerer DataFrame für '{ticker}'.")
            return pd.DataFrame()

        # Stooq-Fallback: Wenn Yahoo < 40 Jahre liefert und Ticker lange Historie hat
        if ticker.upper() in _STOOQ_TICKERS and period == "max":
            yahoo_years = df.index[-1].year - df.index[0].year
            if yahoo_years < 40:
                stooq_ticker = _STOOQ_TICKERS[ticker.upper()]
                stooq_df = _fetch_stooq(stooq_ticker, timeout)
                if len(stooq_df) > len(df):
                    # Stooq-Daten vor Yahoo-Start anhaengen
                    yahoo_start = df.index[0]
                    stooq_pre = stooq_df[stooq_df.index < yahoo_start]
                    if len(stooq_pre) > 0:
                        df = pd.concat([stooq_pre, df]).sort_index()
                        # Duplikate entfernen (gleicher Tag)
                        df = df[~df.index.duplicated(keep="last")]
                        print(f"[yahoo_downloader] Stooq-Backfill: {len(stooq_pre)} Tage vor {yahoo_start.strftime('%Y-%m-%d')}")

        return df
    except Exception as e:
        print(f"[yahoo_downloader] Parse-Fehler für '{ticker}': {e}")
        return pd.DataFrame()


def get_current_price(ticker: str, timeout: int = 10) -> dict | None:
    """Aktueller Preis (nicht gecacht)."""
    params = {"interval": "1d", "range": "1d"}
    data   = _fetch_yahoo(ticker, params, timeout)
    if data is None:
        return None
    try:
        meta = data["chart"]["result"][0]["meta"]
        return {
            "symbol":      meta.get("symbol", ticker),
            "price":       meta.get("regularMarketPrice"),
            "currency":    meta.get("currency", ""),
            "market_time": datetime.fromtimestamp(meta.get("regularMarketTime", 0)),
            "exchange":    meta.get("fullExchangeName", ""),
        }
    except Exception:
        return None


def preprocess(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ergänzt rohen OHLCV-DataFrame um berechnete Spalten.
    Fügt hinzu: return, log_return, day_of_year, year, month, tdoy.

    Wenn log_return bereits aus Supabase vorhanden ist, wird die
    Berechnung uebersprungen (Performance-Optimierung).
    """
    if df is None or len(df) == 0:
        return df
    df = df.copy()

    # Renditen: nur berechnen wenn nicht bereits aus DB vorhanden
    if "return" not in df.columns or df["return"].isna().all():
        df["return"] = df["Close"].pct_change()
    elif df["return"].isna().any():
        df["return"] = df["return"].fillna(df["Close"].pct_change())
    if "log_return" not in df.columns or df["log_return"].isna().all():
        df["log_return"] = np.log(df["Close"] / df["Close"].shift(1))
    elif df["log_return"].isna().any():
        df["log_return"] = df["log_return"].fillna(
            np.log(df["Close"] / df["Close"].shift(1)))

    # Metadata-Spalten (immer setzen — sehr guenstig)
    df["day_of_year"] = df.index.dayofyear          # CDOY (Kalendertag)
    df["year"]        = df.index.year
    df["month"]       = df.index.month

    # TDOY/TDOM: DB-Spalten nutzen wenn vorhanden, sonst Fallback cumcount
    if "tdoy" in df.columns and df["tdoy"].notna().sum() > 0:
        pass  # Bereits aus Supabase geladen
    else:
        df["tdoy"] = df.groupby("year").cumcount() + 1  # Fallback
    if "tdom" not in df.columns or df["tdom"].isna().all():
        df["tdom"] = df.groupby(["year", "month"]).cumcount() + 1  # Fallback
    df = df.dropna(subset=["return"])
    return df


def clear_cache():
    """Leert den Streamlit-Cache für download_data."""
    download_data.clear()
