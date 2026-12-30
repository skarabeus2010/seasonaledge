# KI-Features für SeasonAlpha — Recherche mit Codex (2026-12-30)

> **Status: Vorschläge, nichts davon gebaut.** Auftrag des Nutzers: welche KI-Funktionen sich einbauen lassen
> (Charterkennung, automatisch optimierte Indikatoren, Elemente aus der Finanztheorie), wie sie technisch aufgebaut
> sind und ob es neue Modelle gibt, auch LLMs für den eigenen Server.
> Zwei unabhängige Recherchen: Codex mit Websuche ([Auftrag](../review_prompts/2026-12-30_ki_features.md),
> [Bericht mit 23 Funktionen und allen Quellen](../review_prompts/2026-12-30_ki_features_antwort.md)) und eine eigene
> Quellensammlung. Dieses Dokument führt beide zusammen und baut auf dem Modellkatalog vom Oktober auf
> ([KI_ANALYSEN.md](../KI_ANALYSEN.md)). Modelle wurden nicht installiert, Geschwindigkeiten nicht gemessen.

## Kurzfassung

- **Charterkennung** ist gut machbar, und zwar ohne neuronales Netz: Wendepunkte bestimmen, Formationen über
  geometrische Regeln prüfen, im Browser einzeichnen. Bildmodelle (YOLO, Vision-LLMs) sind für uns der Umweg: wir
  haben die Zahlen, aus denen das Bild entsteht. Erkennen und Vorhersagen sind zwei Aufgaben; für einen
  Prognosewert klassischer Formationen gibt es keinen belastbaren aktuellen Beleg.
- **Automatisch optimierte Indikatoren** sind als Werkzeug sinnvoll, wenn die Optimierung ihr eigenes Auswahlrisiko
  ausweist: Walk-forward, Zahl der Versuche, Deflated Sharpe Ratio, Probability of Backtest Overfitting. Ohne das
  liefert eine Optimierung den zufällig besten Parameter der Vergangenheit.
- **Finanztheorie** liefert die brauchbarsten neuen Ansichten: marktbereinigter Chart (Residualrendite),
  Momentum/Reversal-Zerlegung, Portfolio-Risiko, Liquiditätskontext, Volatilitätslücke zwischen impliziter und
  erwarteter realisierter Schwankung.
- **Neue Prognosemodelle** seit Oktober: Chronos-3 (Amazon, 4.12.2026, Apache-2.0, Tiny 25 Mio. Parameter) und
  Timestral (Mistral, 15.10.2026, Umsatzklausel). Für Kerzendaten gibt es Kronos (MIT). Unabhängige Finanztests
  zeigen bisher keinen Vorteil gegenüber einfachen Referenzen: bei Volatilität schlägt nur eines von neun Modellen
  knapp das Log-HAR-Modell, bei Renditen liegt nichts verlässlich über dem Random Walk.
- **LLM auf dem eigenen Server:** auf dem jetzigen Rechner nicht sinnvoll (2 vCPU, 3,8 GB RAM, rund 1,1 GB frei,
  keine GPU). Es passen nur Modelle um 1 Mrd. Parameter, deren deutsche Finanztexte niemand geprüft hat. Unser
  Bedarf (ein Marktbericht und rund 400 Kurztexte am Tag) kostet über eine API etwa 1–2 USD im Monat.
- **Bestehender Fehler, von Codex gefunden und am Code bestätigt:** der Filter „ML-Regime“ der Backtest-Engine
  rechnet seine Perzentile über die gesamte Kursreihe, also mit Zukunftswissen
  ([indicators.js](../../landing/js/indicators.js), `calcRegime`). Backtests mit diesem Filter sind zu gut.

## 1. Rahmen

| | Stand |
|---|---|
| Rechner | 2 vCPU (AMD EPYC Genoa), 3 814 MB RAM, davon 1 096 MB verfügbar, kein Swap, keine GPU; gemessen 30.12.2026. Der Server wird mit einem zweiten Projekt geteilt. |
| Daten | Tageskurse (OHLCV, `log_return`) für 372 Ticker; keine Intraday-Historie, keine Nachrichten, keine Fundamentaldaten. Optionsdaten US ab 09/2025. |
| Frontend | statisches HTML und JavaScript, Rechnen im Browser ist üblich (Rechenkerne `*-compute.js`). |
| Eigene Messungen | Saison-Score ohne Vorhersagekraft (Rangkorrelation 0,019), Intermarket-Matrix 0 von 470, Williams-Kursmuster im Prüfzeitraum nicht bestätigt. |

Folge: Funktionen, die etwas **zeigen, erklären oder prüfbar machen**, sind tragfähig. Funktionen, die eine
Kursrichtung vorhersagen sollen, brauchen ein vorab festgelegtes Protokoll und sind nach unseren eigenen Messungen
und der Literatur wahrscheinlich nicht belegbar.

## 2. Charterkennung

### 2.1 Drei Bauweisen

| Bauweise | Wie es arbeitet | Trainingsdaten | Wo es läuft | Bewertung |
|---|---|---|---|---|
| **Wendepunkte + Regeln** | Kursverlauf glätten (Kernregression wie bei Lo/Mamaysky/Wang 2000, ZigZag oder „Perceptually Important Points“), lokale Hochs und Tiefs bestimmen, Formation als Regel über deren Abfolge (z. B. Schulter-Kopf-Schulter: fünf Wendepunkte, Kopf über beiden Schultern, Schultern auf 1,5 % gleich hoch) | keine; nur ein Prüfsatz von Hand | Browser für einen Chart, Nightly für alle Ticker | **Empfohlen.** Jede Markierung ist begründbar, kein Modell, keine Lizenzfrage. |
| **Schablonen und Ähnlichkeit** | Fenster normieren und gegen Musterverläufe oder die eigene Historie vergleichen (Korrelation, Dynamic Time Warping, Matrix Profile) | keine Etiketten nötig | kurze Vergleiche im Browser, Suchindex im Nightly | Gut für „dieser Chart sah schon einmal so aus“. Sagt nur, dass etwas ähnlich ist. |
| **Gelernte Modelle** | 1D-Netz auf Kursfenstern, Bildnetz auf gerenderten Charts, Objektdetektor (YOLO) oder Vision-LLM auf Chartbildern | Tausende etikettierte Beispiele; in offenen Projekten stammen die Etiketten meist aus Regeln (TA-Lib), das Netz lernt dann die Regel nach | Training außerhalb des Servers; kleine Netze danach per ONNX Runtime Web im Browser (WASM, optional WebGPU) | **Nachrangig.** Mehr Aufwand, weniger Nachvollziehbarkeit, kein belegter Mehrwert. |

Weitere Befunde zu gelernten Modellen:

- **Vision-LLMs lesen Kerzencharts schlecht.** Ein Benchmark zur Kursrichtung aus Chartbildern findet 51–53 %
  Trefferquote, ein kleiner Praxistest 51 % (ein Muster von 215 richtig benannt), eine dritte Arbeit zeigt, dass die
  Modelle in Märkten ohne Signal Trends „sehen“. Erst feinabgestimmte kleine Modelle, die Werte ablesen und die
  Regel im Code anwenden, erreichen 78–81 % auf ihrer Aufgabe — also wieder Regel plus Zahl.
- **YOLO:** Ultralytics steht unter AGPL-3.0 oder einer kostenpflichtigen Lizenz. YOLOX ist Apache-2.0, bräuchte
  aber eigene Trainingsdaten. Offene Chart-Datensätze (z. B. Roboflow, 1 455 Bilder, CC BY 4.0) sind klein und in
  Herkunft und Etikettenqualität ungeprüft.
- **Jiang/Kelly/Xiu (2023)** zeigen, dass ein Bildnetz auf standardisierten Kursbildern Renditeinformation findet.
  Das ist ein Forschungsergebnis auf einem großen US-Datensatz, kein fertiger Formationserkenner.

### 2.2 Vorgeschlagener Aufbau

```
Kurse (SA.kurse, OHLC)
  → Wendepunkte: Kernregression oder ZigZag mit Schwelle in Vielfachen der Schwankung (ATR)
       je Wendepunkt: Datum, Kurs, Bestätigungsdatum (erst ab hier ist er bekannt)
  → Regelkatalog: Doppelboden/-top, Schulter-Kopf-Schulter, Dreiecke, Kanäle,
       Unterstützungs- und Widerstandszonen (Wendepunkte nach Kursniveau bündeln)
  → Treffer: Formation, Ankerpunkte, „erstmals erkannt am“, Regelversion
  → Anzeige: Linien und Zonen als Annotationen im Chart (ApexCharts), Liste mit Begründung je Treffer
  → Statistik je Formation und Ticker: Fallzahl, Verlauf danach, daneben eine Kontrollgruppe
```

- Rechenkern als `landing/js/formationen-compute.js` mit Python-Zwilling für den Nightly-Lauf über alle Ticker
  (Screener „welche Ticker zeigen gerade eine Formation“).
- Entscheidend ist das **Bestätigungsdatum**: ein Hoch steht erst fest, wenn der Kurs danach um die Schwelle
  gefallen ist. Historische Auswertungen dürfen eine Formation erst ab dem Tag verwenden, an dem sie erkennbar war.
  Wer das auslässt, baut Zukunftswissen ein — dieselbe Fehlerklasse wie beim Regime-Filter.
- Prüfung der Erkennung: 300 zufällig gezogene Fenster, von zwei Personen unabhängig beurteilt, einschließlich
  Fenster ohne Formation. Prüfung eines Prognosewerts getrennt, mit Protokoll wie bei der Williams-Studie.

### 2.3 Was die Forschung zum Prognosewert sagt

- Lo/Mamaysky/Wang (2000): einige Formationen verändern die Renditeverteilung messbar; ein Handelsvorteil nach
  Kosten folgt daraus nicht.
- Marshall/Young/Rose (2006): Kerzenmuster ohne Nutzen bei den untersuchten Dow-Aktien.
- Osler (2000): Unterstützungs- und Widerstandsniveaus wirken bei Devisen im Tagesverlauf; auf Tagesdaten von
  Aktien nicht übertragbar.
- Eigene Williams-Studie: Smash Day etwa 14 Bp, im Prüfzeitraum nicht bestätigt; Inside Day und Blast-Off ohne
  Effekt.

Die Seite sollte Formationen deshalb als Zeichen- und Suchhilfe anbieten und die historische Statistik samt
Kontrollgruppe daneben zeigen.

## 3. Automatisch optimierte Indikatoren

Die Backtest-Engine kann Ereignis × Indikator, Walk-forward und Stop-Raster. Was fehlt, ist der Schutz vor dem
zufällig besten Parameter.

| Funktion | Was der Nutzer sieht | Aufbau |
|---|---|---|
| **Parameter-Stabilitätskarte** | Heatmap: Ergebnis je Einstellung (z. B. RSI-Periode × Schwelle), getrennt nach Zeitblöcken. Stabile Flächen statt einzelner Spitzen. | Festes kleines Raster, innen Auswahl, außen Walk-forward; im Browser als Web Worker. |
| **Optimierungsbericht** | Neben dem „besten“ Backtest: wie viele Varianten getestet wurden, Deflated Sharpe Ratio, Wahrscheinlichkeit der Überanpassung (PBO), Ergebnis nach Kosten. | Alle Versuche protokollieren; DSR nach Bailey/López de Prado, PBO über kombinatorisch symmetrische Kreuzvalidierung, optional White Reality Check/SPA gegen eine Referenz. |
| **Adaptive Indikatoren** | Gleitender Durchschnitt, der seine Geschwindigkeit an Trendstärke oder Schwankung anpasst (Kaufman-Art). | Feste Formel, kein Nachoptimieren; Vergleich gegen den festen Indikator. |
| **Indikator nach Marktumgebung** | Dieselbe Regel getrennt nach ruhigen und unruhigen Phasen, mit Fallzahl. | Zustand nur aus damals bekannten Daten; Mindestfallzahl; setzt die Korrektur von `calcRegime` voraus. |
| **Divergenz-Screener** | Kurs macht ein neues Hoch, RSI/MACD nicht. | Dieselben Wendepunkte wie in Abschnitt 2, eine fest definierte Paarungsregel. |

Regeln für jede Optimierung (Protokoll, ausführlich im Codex-Bericht, Abschnitt 5): Universum, Zielgröße, Horizont
und Parameterfamilie vorher festlegen; jede spätere Variante zählt als Versuch; einfache Referenz (fester
Standardparameter); Signal nach Börsenschluss, Ausführung frühestens danach; am Ende eine unveränderte Prognose
vorwärts archivieren.

## 4. Elemente aus der Finanztheorie

| Funktion | Was der Nutzer sieht | Grundlage | Aufwand |
|---|---|---|---|
| **Marktbereinigter Chart** | Kurs einer Aktie nach Abzug der Markt- und Sektorbewegung (kumulierte Residualrendite). | Faktormodelle; rollende Regression gegen Index- und Sektor-ETF, Betas nur aus der Vergangenheit. | mittel |
| **Momentum/Reversal-Zerlegung** | Mittelfristiger Trend (12 Monate ohne den letzten) und kurzfristige Gegenbewegung nebeneinander. | Jegadeesh/Titman, Moskowitz/Ooi/Pedersen; Bausteine sind in `indicators.js` vorhanden. | klein |
| **Portfolio-Risikolabor** | Für eigene Gewichte: Risikobeiträge, Klumpen, Drawdown, Expected Shortfall. | Geschrumpfte Kovarianz (Ledoit/Wolf), historische Simulation; passt zu Watchlist und `/korrelationen`. | mittel |
| **Szenario-Stresstest** | „Was hätte diese Gewichtung 2008, 2020, 2022 verloren?“ | Gemeinsame historische Renditeblöcke. | mittel |
| **Liquiditätskontext** | Ungewöhnlich große Bewegung bei kleinem Handelswert. | Amihud-Maß; nur Aktien und ETFs. | klein |
| **Volatilitätslücke** | Implizite Schwankung neben einer Schätzung der kommenden realisierten (EWMA, GJR-GARCH), mit Unsicherheit. | Varianzrisikoprämie; baut auf `/skew` auf, Optionshistorie erst ab 09/2025. | mittel |
| **Optionsimplizite Verteilung** | Vom Optionsmarkt bepreiste Kursverteilung einer Laufzeit. | Breeden/Litzenberger; braucht dichte, zeitgleiche Kette mit Geld-/Briefkursen. | groß |

Grenzen, die jede dieser Ansichten nennen muss: Effizienzmarkthypothese und Kosten als Hürde; viele getestete
Faktoren verlangen strengere Schwellen (Harvey/Liu/Zhu); Gu/Kelly/Xiu arbeiten mit Fundamentaldaten und Tausenden
Aktien, die wir nicht haben; eine risikoneutrale Verteilung ist keine Eintrittswahrscheinlichkeit.

## 5. Neue Prognosemodelle seit Oktober

| Modell | Stand | Lizenz der Gewichte | Für uns |
|---|---|---|---|
| **Chronos-3** (Amazon) | 4.12.2026; Tiny 25 Mio. / Mini 46 Mio. / Small 156 Mio. Parameter, multivariat, Kovariaten, optional Textsteuerung | Apache-2.0 | Tiny als ein Vergleichskandidat für Volatilität. |
| **Timestral** (Mistral) | 15.10.2026; 5 / 28 / 123 / 209 Mio. Parameter, läuft auf CPU, öffentliche Vorschau | „Modified MIT“ mit Umsatzgrenze (für uns unkritisch) | Kleine Varianten als Alternative zu Chronos-3 Tiny. |
| **Kronos** | 2025, AAAI 2026; Mini 4 Mio. / Small 25 Mio. / Base 102 Mio.; eigens für Kerzendaten (OHLCV) | MIT | Fachlich am nächsten, aber die Ergebnisse stammen von den Autoren. |
| **TiRex-2** | Paket 0.5.0 mit ONNX-Weg ohne PyTorch | Apache-2.0 | Speicherschonend. |
| TimesFM 3.0, Moirai 2.0, TabPFN 3.x/4 | unverändert | nicht kommerziell bzw. nur API | scheiden aus. |

Was unabhängige Tests auf Finanzdaten zeigen:

- **Volatilität:** neun Foundation-Modelle gegen acht ökonometrische Modelle auf 50 Werten (Brini, Juli 2026): je
  Wert verglichen schlägt nur Tiny Time Mixers das Log-HAR-Modell auf allen Horizonten, und nur knapp.
- **Renditen:** eine vorab registrierte Studie zu Index-Futures und ein Vergleich auf US-Aktien finden keine
  verlässliche Verbesserung gegenüber einfachen Referenzen.
- **Kronos:** ein unabhängiger Test auf Bitcoin-Fünfminutendaten liegt gleichauf mit einer Zufallsbewegung; Kritiker
  weisen darauf hin, dass Backtests im Trainingszeitraum Gedächtnistests sind.

Empfehlung beider Recherchen: höchstens **ein** kleines Modell gegen EWMA und GJR-GARCH prüfen, Zielgröße
Volatilität, nicht Rendite. Das ist Analyse A5/A17 aus dem Oktober-Katalog.

## 6. Sprachmodelle

### 6.1 Eigenbetrieb auf dem Server

| Klasse | Beispiele (quantisiert, GGUF, llama.cpp) | RAM-Bedarf | Auf unserem Server |
|---|---|---|---|
| unter 1 Mrd. | Qwen3.5-0.8B (Apache-2.0), SmolLM2-360M (Englisch) | 0,5–1,6 GB | passt knapp, ohne Reserve; nur Klassifizieren und Umformulieren |
| 1–2 Mrd. | Llama 3.2 1B, Gemma 3 1B | 1,1–2 GB | nur mit mehr freiem Speicher; gemessen andernorts 16 Tokens/s auf 2 Kernen bei 14 von 20 richtigen Kontrollfragen |
| 3–4 Mrd. | SmolLM3-3B, Ministral-3-3B, Phi-4-mini (alle mit Deutsch) | 2,3–4,5 GB | passt nicht |
| 7–14 Mrd. | Qwen-, Gemma-, Mistral-Varianten | 12–32 GB | eigener Rechner nötig |

- Geschwindigkeit und deutsche Textqualität auf unserem Rechner sind **nicht gemessen**; die Zahlen stammen von
  fremden Geräten.
- Ein eigener Rechner für ein 7–8-Mrd.-Modell (16 GB RAM, ohne GPU) kostet bei Hetzner nach Drittquellen etwa
  16–30 € im Monat und erzeugt wenige Tokens je Sekunde: für eine Stapelverarbeitung über Nacht ausreichend, für
  einen Assistenten mit Antwort in Sekunden nicht. Ein GPU-Server (24 GB) liegt bei 214 € im Monat plus Einrichtung.
- Finanz-Feinabstimmungen (FinGPT, Fin-R1) sind auf Englisch und Chinesisch und auf Benchmarks geprüft, nicht auf
  deutsche Redaktion.

### 6.2 API

Bedarf: 400 Kurztexte (je 800 Tokens Eingabe, 120 Ausgabe) und ein Bericht (8 000 / 1 200) am Tag, also rund
9,8 Mio. Eingabe- und 1,5 Mio. Ausgabe-Tokens im Monat (Rechnung Codex, Preise der Anbieterseiten):

| Modell | USD je Mio. Tokens (Ein / Aus) | Monat | als Stapel |
|---|---|---|---|
| Claude Haiku 5.5 | 0,10 / 0,50 | 1,72 USD | 0,86 USD |
| GPT-6 Luna | 0,10 / 0,50 | 1,72 USD | 0,86 USD |
| Mistral 5 Nano | 0,105 / 0,30 | 1,48 USD | – |
| Gemini 3.5 Flash-Lite | 0,30 / 2,50 | 6,64 USD | 3,32 USD |
| Claude Sonnet 5.6 | 2,00 / 10,00 | 34,44 USD | 17,22 USD |

**Empfehlung:** API mit Monatslimit, Ergebnisse je Tag zwischenspeichern, Schlüssel nur auf dem Server. Eigenbetrieb
lohnt sich erst, wenn Datenschutz oder Unabhängigkeit es verlangen, nicht wegen der Kosten.

### 6.3 Funktionen

| Funktion | Aufbau | Größtes Risiko |
|---|---|---|
| **Erklärung einer Kennzahl** („Wie entsteht dieser Wert?“) | gerechnetes Faktenobjekt + freigegebener Methodentext → LLM → Zahlenprüfung → zwischengespeicherter Text | erfundene Ursachen |
| **Morgenbericht aus Fakten** | Tagesfaktenblatt aus dem Nightly → LLM → automatischer Zahlenabgleich → Mail; feste Ersatzvorlage, falls der Text nicht rechtzeitig da ist | erfundenes Nachrichtenwissen (wir haben keine Nachrichtenquelle) |
| **Text-zu-Screener** („Aktien mit RSI unter 30 über der 200-Tage-Linie“) | Sprache → festes JSON-Regelschema → sichtbare Filter → bestehender Screener rechnet | umgedrehte Bedingung, falsche Einheit |
| **Text-zu-Backtest** | Sprache → erlaubte Parameter der Backtest-Engine → sichtbare Konfiguration | es wird eine andere Strategie getestet als gemeint; jeder Versuch zählt für das Auswahlrisiko |
| **Fragen über eigene Daten** | LLM wählt eines von wenigen erlaubten Werkzeugen, der Server rechnet; kein freies SQL | Frage wird anders gerechnet als gestellt |
| **Übersetzung DE/EN mit Zahlenschutz** | Zahlen, Ticker, Quellen als gesperrte Felder | aus „kein Nachweis“ wird eine positive Aussage |

Gemeinsames Prinzip: das Modell formuliert oder übersetzt in eine Konfiguration, **gerechnet wird immer von unserem
Code**. „Analysiere diesen Chart und sage, was morgen passiert“ gehört nicht dazu.

## 7. Reihenfolge

Vorschlag, je mit einem Versuch von einer Woche und vorab festgelegtem Abbruch:

| # | Funktion | Erster Versuch | Abbruch |
|---|---|---|---|
| 0 | **`calcRegime` korrigieren** (Fehler, keine Funktion) | Perzentile je Stichtag nur aus der Vergangenheit; betroffene Backtests neu rechnen | – |
| 1 | **Parameter-Stabilitätskarte + Optimierungsbericht** | zwei vorhandene Strategien, höchstens zwölf Einstellungen, alle Versuche protokolliert | automatische Auswahl entfällt, wenn sie den Standardparameter außerhalb des Trainings nicht verbessert; die Karte bleibt |
| 2 | **Formationen und Zonen im Chart** | zwei Formationen + Unterstützungs-/Widerstandszonen, 300 verblindet beurteilte Fenster | unter 80 % Präzision oder nachträglich wandernde Markierungen → keine automatische Anzeige |
| 3 | **Ähnliche Charts finden** | Ähnlichkeitssuche mit Zufallsreferenz und Ausschluss überlappender Fenster | Folgeverläufe der Treffer nicht von Zufallsfenstern unterscheidbar → nur als Suchhilfe, ohne Folgeverlauf |
| 4 | **Morgenbericht und Erklärtexte über API** | 30 historische Tageslagen, Vorlage gegen zwei günstige Modelle | eine erfundene Zahl oder Ursache im Prüfsatz → kein automatischer Versand |
| 5 | **Text-zu-Screener** | 100 deutsche Anfragen mit Verneinungen gegen von Hand erstellte Filter | unter 95 % exakt richtige Regeln |
| 6 | **Marktbereinigter Chart** | zehn liquide Aktien mit Sektor-ETF | unklare Kursbasis oder kein Verständnisgewinn |

Codex setzt Text-zu-Screener an die erste Stelle (kleinster Aufwand, am besten prüfbar). Die Reihenfolge hier stellt
die beiden vom Nutzer genannten Wünsche — optimierte Indikatoren und Charterkennung — voran, weil beide auf
vorhandenen Bausteinen aufsetzen und ohne laufende Kosten auskommen.

**Nicht tun:**

- einen neuen Rendite-Score durch Durchprobieren von Modellen oder Parametern suchen;
- Formationen, Kerzennamen oder Williams-Muster als Signal ausgeben;
- Chartbilder von einem Vision-LLM deuten lassen;
- auf dem geteilten Server ein Sprachmodell dauerhaft betreiben;
- überlappende Fenster als unabhängige Fälle zählen;
- nichtkommerzielle Gewichte einsetzen, weil der Code frei ist;
- Modelle nach ihrem Rang in allgemeinen Bestenlisten auswählen.

## 8. Recht (Einschätzung, keine Rechtsberatung)

- **KI-Verordnung, Art. 50** (anwendbar seit 2.8.2026): ein Assistent muss als KI erkennbar sein; automatisch
  erzeugte Texte zu Themen öffentlichen Interesses sind zu kennzeichnen, außer ein Mensch prüft sie und trägt die
  redaktionelle Verantwortung. Eine maschinelle Zahlenprüfung ersetzt das nicht.
- **Anlageempfehlung (MAR Art. 20, § 85 WpHG):** auch allgemein veröffentlichte Aussagen zum künftigen Wert oder
  nahegelegte Strategien können darunterfallen. Historische Werkzeuge, sichtbare Filter und Risikobeschreibungen
  sind unkritisch; optimierte Kauf- oder Verkaufsvorschläge und Kursziele vor Veröffentlichung prüfen lassen.

## 9. Offen und nicht geprüft

- Geschwindigkeit, Speicherbedarf und deutsche Textqualität aller Modelle auf unserem Rechner.
- Aktuelle Hetzner-Preise (nur Drittquellen) und API-Preise im eigenen Konto.
- Welche veröffentlichten Backtests den Regime-Filter verwenden.
- Mehrere genannte Studien sind Vorabdrucke ohne Begutachtung.

## Quellen

Vollständige Quellenliste mit Lizenzangaben: [Codex-Bericht](../review_prompts/2026-12-30_ki_features_antwort.md).
Zusätzlich aus der eigenen Recherche:

- Chartbilder und Vision-LLMs: [Do VLMs Truly „Read“ Candlesticks?](https://arxiv.org/pdf/2604.12659) ·
  [Martingale Doppelgänger-Eval](https://arxiv.org/html/2606.17423) ·
  [Measure, Then Decide](https://arxiv.org/html/2612.40490v1) ·
  [Praxistest mit 40 Signalen](https://gist.github.com/roman-rr/c1cd675f7c35b68ae5ac281c30080166)
- YOLO auf Kerzencharts mit Regel-Etiketten: [Projekt](https://github.com/Rohanjain2312/candlestick-pattern-recognition-system) ·
  [1D-Detektor gegen YOLOv8](https://github.com/mahdimohamadiha/Realtime-Chart-Pattern-Detection)
- Volatilität: [Brini, Forecasting Realized Volatility with Time Series Foundation Models](https://arxiv.org/pdf/2607.05291)
- Renditen: [Vorab registrierte Studie zu Index-Futures](https://arxiv.org/pdf/2611.12141)
- Kronos: [Repository](https://github.com/shiyu-coder/Kronos) · [Arbeit](https://arxiv.org/pdf/2508.02739) ·
  [Kritik am Trainingsfenster](https://jiripik.com/2026/08/31/kronos-foundation-model-validation/)
- Chronos-3: [Modellkarte Tiny](https://huggingface.co/amazon/chronos-3-tiny) · Timestral: [Ankündigung](https://mistral.ai/news/timestral/)
- Kleine Modelle auf der CPU: [zehn Modelle auf zwei Kernen gemessen](https://aitoollabs.dev/posts/best-small-llm-for-cpu/) ·
  [Modelle unter 3 Mrd. Parametern](https://insiderllm.com/guides/best-models-under-3b-parameters/)
- Hetzner-Preise (Drittquellen): [trackvps](https://trackvps.com/hetzner-cloud-pricing) · [costgoat](https://costgoat.com/pricing/hetzner)
