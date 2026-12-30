# KI-Features für SeasonAlpha — Recherche (2026-12-30)

Du arbeitest read-only im Repo `C:\dev\Seasonaledge`, **mit Websuche**, Deutsch mit echten Umlauten. Heute ist der
30.12.2026. Belege Modelle, Versionen, Lizenzen, Speicherbedarf und Preise mit Quellen (URL) und kennzeichne, was du
nicht prüfen konntest. Trenne „in der Quelle belegt“ von „eigene Einschätzung“.

## Auftrag des Nutzers (sinngemäß)

„Welche KI-Features können wir in SeasonAlpha einbauen? Zum Beispiel eine automatische Charterkennung. Mich
interessiert auch, wie das technisch aufgebaut ist. Oder automatisch optimierte Indikatoren. Geht in die technische
Analyse und die Chart-Analyse, lasst aber auch Elemente aus der Finanztheorie einfließen. Gibt es neue Modelle für
Prognosen oder anderes — auch LLMs, die wir selbst auf dem Server betreiben können?“

Es geht um **Produktfunktionen** (Seiten, Morgen-Mail, Werkzeuge), nicht um Marketing-KI.

## Was schon existiert (lesen, nicht wiederholen)

- `docs/KI_ANALYSEN.md` (Oktober 2026): Modellkatalog (Zeitreihen-Foundation-Modelle, Ökonometrie, Tabellen-ML,
  Sprachmodelle) und 18 Analysevorschläge A1–A18. Baue darauf auf; nenne nur, was sich seitdem geändert hat
  (neue Modellversionen, geänderte Lizenzen), und prüfe dessen Lizenzangaben stichprobenartig nach.
- Validierungen mit Ergebnis „kein Effekt“: Saison-Score (Rangkorrelation 0,019), Intermarket-Matrix (0 von 470),
  Williams-Kursmuster (`scripts/research/williams_muster.py`: Smash Day ~14 Bp, im Prüfzeitraum nicht bestätigt;
  Inside Day und Blast-Off ohne Effekt). Jede neue Funktion braucht ein vorab festgelegtes Protokoll, eine einfache
  Referenz und Walk-forward.
- Vorhandene Bausteine: `landing/js/indicators.js` (RSI, MACD/LBR, Bollinger, EMA, Regime-Filter),
  `landing/js/strategy-compute.js` + `/backtest-engine` (Ereignis × Indikator, Walk-forward, Stop-Grid),
  `shared/kursmuster.py`, `shared/stress_score.py`, `/event-chart`, `/korrelationen`, `/drawdown`, Optionsdaten
  (Skew, IV, GEX), Polymarket, Morgen-Mail (`shared/daily_report.py`).

## Rahmen

- Daten: Tageskurse OHLCV + `log_return` für 372 Ticker (Supabase), Stundenläufe nur als laufende Tageszeile, keine
  Intraday-Historie, keine Nachrichten-/Fundamentaldaten. Optionsdaten US (Massive/Polygon), Historie ab 2025-09.
- Rechner (gemessen): VPS mit **2 vCPU (AMD EPYC Genoa), 3,8 GB RAM, davon ~1,1 GB frei, kein Swap, keine GPU**,
  geteilt mit einem zweiten Projekt. Frontend ist statisches HTML + JS (ApexCharts), Rechnen im Browser ist üblich.
- Budget klein (ein Entwickler). YMYL-Finanzseite in Deutschland: keine Anlageberatung, keine Kauf-/Verkaufssignale
  als Empfehlung; „KI“ darf nichts versprechen, was nicht gemessen ist.

## Gewünschte Ausgabe

1. **Feature-Katalog** (15–25 Einträge), gegliedert in
   a) Chart-Analyse/Mustererkennung (klassische Formationen, Kerzenmuster, Unterstützung/Widerstand, Trendlinien,
      Ähnlichkeitssuche „dieser Chart sah schon einmal so aus“, Bild- gegen Zahlenansatz),
   b) Indikatoren (automatische Parameterwahl, adaptive Indikatoren, Regime-abhängige Indikatoren; wie verhindert man
      Überanpassung: Walk-forward, Deflated Sharpe Ratio, Probability of Backtest Overfitting, White Reality Check/
      SPA, Combinatorial Purged CV),
   c) Finanztheorie (Faktormodelle/Residualrenditen, Volatilitätsprognose und Risikoprämien, Momentum/Reversal,
      Portfolio-/Risikomaße, Mikrostruktur soweit mit Tagesdaten möglich, Options-implizite Verteilungen,
      Regime-Modelle, Grenzen: Effizienzmarkthypothese, Lo/MacKinlay, Lo-Mamaysky-Wang 2000 zu Chartmustern,
      Harvey-Liu-Zhu, Gu-Kelly-Xiu, Jiang-Kelly-Xiu „(Re-)Imag(in)ing Price Trends“),
   d) Sprachmodelle (Erklärtexte zu gerechneten Zahlen, Frage-Antwort über eigene Daten per Tool-Aufruf,
      Text-zu-Screener/Backtest, Marktbericht in der Morgen-Mail, Übersetzung).
   Je Eintrag: was der Nutzer sieht · technischer Aufbau (Datenfluss, wo gerechnet wird: Browser, Nightly, API) ·
   Verfahren/Modell mit Lizenz · Aufwand (klein/mittel/groß) · Belegbarkeit (was die Literatur zeigt, mit Quelle) ·
   größtes Risiko · wie man es bei uns validiert.
2. **Charterkennung technisch**: mindestens drei Bauweisen konkret vergleichen — (i) regelbasiert über Wendepunkte
   (Glättung/Kernregression, ZigZag, Perceptually Important Points) wie Lo-Mamaysky-Wang, (ii) Schablonen/DTW/Matrix
   Profile/Shapelets, (iii) gelernte Modelle (1D-CNN, Bild-CNN auf gerenderten Charts, Objekt-Detektoren wie YOLO auf
   Chartbildern, Vision-LLMs). Für jede: Datenbedarf, Trainingsdaten (woher Etiketten?), Rechenbedarf, Falschtreffer,
   ob sie auf unserem VPS oder im Browser läuft (ONNX Runtime Web/WASM, WebGPU), und was unabhängige Studien über den
   Prognosewert sagen. Gibt es offene, lizenzrechtlich nutzbare Modelle oder Datensätze?
3. **Neue Modelle seit Oktober 2026** für Prognosen: Zeitreihen-Foundation-Modelle (Chronos, TimesFM, Moirai, TiRex,
   Toto, Sundial, Kronos für Kerzendaten, TabPFN-TS u. a.) — Version, Lizenz der GEWICHTE, Speicher, was Benchmarks
   auf Finanzdaten zeigen (und was nicht).
4. **LLMs im Eigenbetrieb**: Welche offenen Modelle (Stand Dezember 2026; z. B. Qwen, Gemma, Phi, Llama, Mistral,
   SmolLM, DeepSeek-Destillate, Finanz-Feinabstimmungen wie FinGPT/Fin-R1) laufen quantisiert (GGUF, llama.cpp/
   Ollama) auf 2 vCPU und ~1–2 GB freiem RAM, mit welcher Geschwindigkeit und Qualität (Deutsch!)? Was bräuchte man
   realistisch (RAM, vCPU, GPU, Monatskosten bei Hetzner o. ä.) für ein brauchbares 7–14-Mrd.-Modell? Vergleich mit
   API-Preisen (Claude, GPT, Gemini, Mistral) für unseren Bedarf: ~1 Marktbericht + ~400 Kurztexte pro Tag.
   Empfehlung: Eigenbetrieb, API oder Stapelverarbeitung über Nacht?
5. **Top 5** nach Nutzen/Aufwand/Belegbarkeit, je mit erstem Experiment (eine Woche) und Abbruchkriterium, sowie eine
   Liste „nicht tun“ mit Begründung.
6. Rechtliches kurz: EU AI Act (Transparenzpflichten für KI-erzeugte Texte), Abgrenzung zur Anlageberatung/
   Finanzanalyse (WpHG/MAR Art. 20, Anlageempfehlung) — nur was für diese Funktionen praktisch folgt; als
   Einschätzung kennzeichnen, keine Rechtsberatung.

Schreibe knapp und prüfbar. Keine Werbesprache. Wenn etwas voraussichtlich keinen Prognosewert hat, sag es.
