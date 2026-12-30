**Meine Empfehlung:** SeasonAlpha sollte zuerst nachvollziehbare Chart-Werkzeuge, bessere Prüfungen von Backtests und einen datengebundenen Sprachassistenten ergänzen. Für einen neuen Rendite-„KI-Score“ liefern weder die vorhandenen Ergebnisse noch die recherchierten Modelle eine tragfähige Grundlage. Auf dem aktuellen VPS würde ich kein LLM dauerhaft betreiben.

Stand: **30.12.2026**. Gelesen wurden die drei neuesten Einträge in `CLAUDE.md`, der Oktober-Katalog und relevante Berechnungspfade. Keine Dateien oder Datenbanken verändert, keine Modelle ausgeführt.

**Kennzeichnung:** „Quelle“ bezeichnet veröffentlichte Angaben oder Studienergebnisse. „Einschätzung“ bezeichnet meine Produktempfehlungen, Aufwände, Speicherplanungen und vorgeschlagenen Abbruchkriterien. Die A1–A18 aus Oktober werden nicht nochmals als neue Forschungsvorschläge ausgeführt; Überschneidungen sind als konkrete Produkterweiterungen gekennzeichnet.

**1. Feature-Katalog: 23 konkrete Funktionen**

Für die Tabellen gilt:

- **Browser:** Berechnung im Web Worker, Darstellung in ApexCharts.
- **Nightly:** Berechnung nach abgeschlossener Börsensitzung; kleine Ergebnisse mit Datenstand und Methodenversion ausliefern.
- **API:** neuer schmaler Backend-Endpunkt; Schlüssel und Datenzugriff bleiben serverseitig.
- **Aufwand:** eigene Schätzung für einen ersten brauchbaren Ausbau: klein ≈ 2–5, mittel ≈ 5–15, groß >15 Entwicklertage, ohne neue Datenbeschaffung.
- **Prüfung P:** das unten beschriebene gemeinsame Prognoseprotokoll. Auch beschreibende Funktionen bekommen ein vorab eingefrorenes Prüfprotokoll; Walk-forward prüft dort beispielsweise Erkennungsqualität und Stabilität statt Rendite.

Verfahren ohne vortrainierte Gewichte benötigen keine Gewichtelizenz. Mögliche Implementierungen: eigene JS-Berechnung; [statsmodels, BSD-3-Clause](https://github.com/statsmodels/statsmodels/blob/main/LICENSE.txt); [scikit-learn, BSD-3-Clause](https://github.com/scikit-learn/scikit-learn/blob/main/COPYING). Neu gegenüber Oktober ist **scikit-learn 1.10.0 vom Dezember**; daraus folgt kein Anlass, funktionierende Produktionsabhängigkeiten sofort zu aktualisieren. [Release](https://scikit-learn.org/1.10/whats_new/v1.10.html)

**a) Chart-Analyse und Mustererkennung**

| Funktion: Was der Nutzer sieht | Aufbau · Verfahren/Lizenz · Aufwand | Belegbarkeit · größtes Risiko · Validierung |
|---|---|---|
| **1. Formationen mit nachvollziehbaren Ankern:** Doppelboden, Doppeltop, Schulter-Kopf-Schulter, Dreieck; markierte Wendepunkte und Bestätigungsdatum | OHLC → logarithmierter Kurspfad → bestätigte Wendepunkte → geometrische Regeln → Browser-Overlay; eigener Code. **Mittel.** | **Quelle:** LMW finden Informationsgehalt bestimmter Formationen, keinen allgemeinen heutigen Nettorenditenachweis. Risiko: rückblickend schöne Muster. Prüfung: verblindete Etiketten, Wiederholung an historischen Stichtagen; Prognose separat nach P. [LMW](https://www.nber.org/papers/w7613) |
| **2. Kerzenmuster-Lupe:** Kerzen markieren, Regel erklären, historische Fallzahl und Kontrollgruppe zeigen | Bestehende Kerzenprüfung erweitern; Verhältnis von Körper, Dochten und Vorkerzen; Browser, gemeinsame Regeln für Mail/Nightly. Eigener Code. **Klein.** | **Quelle:** Marshall/Young/Rose finden für untersuchte DJIA-Aktien keinen Nutzen der Kerzenstrategien. Eure Williams-Nullbefunde bleiben sichtbar. Risiko: Mustername suggeriert Signal. Prüfung: geometrische Referenzfälle; neuer Prognosetest nur mit vorab begrenzter Musterfamilie. [Studie](https://www.sciencedirect.com/science/article/abs/pii/S0378426605002116) |
| **3. Unterstützungs- und Widerstandszonen:** Preisbereiche mit bisherigen Berührungen statt einer scheinbar exakten Linie | Bestätigte Hochs/Tiefs clustern, Bandbreite etwa an vergangener Vola orientieren; Browser oder Nightly. Eigener Code/scikit-learn. **Mittel.** | **Quelle:** Osler findet Effekte bei **Intraday-Devisen**; das überträgt sich nicht automatisch auf unsere Tagesaktien. Risiko: nachträglich gewählte Zonen. Prüfung: Zonen am Entstehungstag einfrieren; Berührungen gegen vorher festgelegte Vergleichszonen prüfen. [Osler](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf) |
| **4. Trendlinien und Kanäle:** Steigung, Verletzungen und Alter einer Linie | Bestätigte Wendepunkte → robuste Regression/RANSAC → logarithmierter Kanal; Browser. Eigener Code/scikit-learn. **Klein bis mittel.** | **Einschätzung:** als Zeichenhilfe plausibel; eigenständiger Prognosewert hier nicht belegt. Risiko: Auswahl der „passenden“ Linie aus vielen. Prüfung: feste Fenster und Toleranzen, keine nachträgliche Auswahl; Breakout-Prognose nur nach P. |
| **5. „Ähnliche Charts finden“:** historische Vergleichsfenster mit Distanz und unterschiedlichen Folgeverläufen | Produktausbau von A13: Renditefenster → zunächst Korrelation/euklidische Distanz, optional DTW → historischer Index → Browseranzeige. [DTW, Apache-2.0](https://github.com/wannesm/dtaidistance/blob/master/LICENSE); [STUMPY, BSD-3-Clause](https://github.com/stumpy-dev/stumpy/blob/main/LICENSE.txt). **Mittel.** | **Quelle:** Matrix Profile findet ähnliche Teilsequenzen; daraus folgt keine Renditeprognose. Risiko: Nachbarfenster und ausgesuchte Gewinner. Prüfung: vollständige zeitliche Ausschlusszone, Zufallsreferenz, Wiederholung an früheren Stichtagen; zunächst keine verdichtete „Prognosekurve“. [Methodik](https://stumpy.readthedocs.io/en/stable/Tutorial_The_Matrix_Profile.html) |

**b) Indikatoren und automatische Parameterwahl**

| Funktion: Was der Nutzer sieht | Aufbau · Verfahren/Lizenz · Aufwand | Belegbarkeit · größtes Risiko · Validierung |
|---|---|---|
| **6. Parameter-Stabilitätskarte:** Welche RSI-/EMA-Einstellungen funktionieren in mehreren Zeitblöcken ähnlich? | Vorhandene Backtest-Engine → kleines festes Parameterraster → innere Auswahl → äußeres Walk-forward → Heatmap. Eigener Code. **Mittel.** | **Quelle:** DSR adressiert Auswahlverzerrung und nichtnormale Renditen. Risiko: zufälliger Spitzenparameter. Prüfung P; stabile Flächen gegen Standardparameter vergleichen, sämtliche Versuche zählen. [DSR](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) |
| **7. Adaptive Glättung:** ein Indikator passt seine Reaktionsgeschwindigkeit nachvollziehbar an | KAMA-artige Effizienzregel oder kausale Vola-Skalierung → Browser; feste Anpassungsformel, keine tägliche Renditeoptimierung. Eigener Code. **Klein.** | **Einschätzung:** adaptives Verhalten ist technisch messbar; bessere Renditen sind nicht nachgewiesen. Risiko: zusätzliche versteckte Parameter. Prüfung: Verzögerung und Umschalthäufigkeit, anschließend P gegen feste EMA/RSI. |
| **8. Indikator nach Marktumgebung:** getrennte historische Ergebnisse bei hoher/niedriger Vola oder Trendstärke | Vorhandene Indikatorwerte + ausschließlich damalige Zustandsmerkmale → Nightly-Statistik → Browser. Zunächst feste Zustandsregel; später Markov-Modell/statsmodels. **Mittel.** | Ausbau der Regime-Idee aus A10. Risiko: rückblickende Zustände und kleine Untergruppen. Prüfung: zeitlich gefilterte Zustände; Mindestfallzahlen; P gegen denselben Indikator ohne Zustandsaufteilung. |
| **9. Divergenz-Screener:** Kurs bildet ein neues Hoch, RSI/MACD bestätigt es nicht | Bestätigte Preis- und Indikatorwendepunkte → feste Paarungsregel → Browser/Nightly. Eigener Code. **Klein bis mittel.** | **Einschätzung:** geometrische Erkennung machbar; belastbaren allgemeinen Renditevorteil habe ich nicht verifiziert. Risiko: viele plausible Definitionen. Prüfung: eine Definition und ein Horizont einfrieren, gegen einfache Momentum-Abschwächung testen. |
| **10. Optimierungsbericht mit Kosten und Auswahlrisiko:** „Bester Backtest“ erhält eine nachvollziehbare Einordnung | Alle getesteten Kombinationen protokollieren → Nettorenditen, DSR, PBO, Reality Check/SPA → Ergebnis neben vorhandener Auswertung. Eigene Implementierung bzw. geeignete Statistikbibliothek. **Mittel bis groß.** | **Quelle:** PBO untersucht die Auswahl eines historischen Gewinners. Risiko: Kennzahl wirkt wie ein Gütesiegel. Prüfung: kontrollierte Nullsimulationen, unabhängige Referenzrechnung und Walk-forward; keine automatische Freigabe durch einen Grenzwert. [PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) |

**c) Finanztheorie und Risiko**

| Funktion: Was der Nutzer sieht | Aufbau · Verfahren/Lizenz · Aufwand | Belegbarkeit · größtes Risiko · Validierung |
|---|---|---|
| **11. Marktbereinigter Chart:** welcher Teil einer Bewegung bleibt nach Markt-/Sektorbewegung übrig? | Synchronisierte Renditen → rollende Regression gegen vorhandene passende ETF-/Index-Proxys → kumulierte Residuen; Nightly, Anzeige im Browser. statsmodels/BSD. **Mittel.** | **Quelle:** Faktormodelle und GKX begründen die Trennung gemeinsamer Exposures und weiterer Information. Unsere Proxys ergeben noch kein Fama-French-Modell. Risiko: Residuum wird als „Alpha“ verkauft. Prüfung: eingefrorene Betas, Stabilität außerhalb des Schätzfensters; keine Renditebehauptung. [GKX](https://www.nber.org/papers/w25398) |
| **12. Momentum/Reversal-Zerlegung:** mittelfristiger Trend und jüngste Gegenbewegung nebeneinander | Bestehende Momentum-/Reversal-Bausteine → einheitliche Renditedefinition → Browser; optional residualisiert. Eigener Code. **Klein.** | **Quelle:** Zeitreihenmomentum ist über verschiedene Futures dokumentiert; das beweist keine konkrete RSI-Strategie. Risiko: Futures-Rollrenditen und heutiges Universum verzerren. Prüfung P gegen einfache feste Momentum-Regel, nach Assetklasse getrennt. [Moskowitz/Ooi/Pedersen](https://www.sciencedirect.com/science/article/pii/S0304405X11002613) |
| **13. Portfolio-Risikolabor:** Risikobeiträge, Konzentration, Drawdowns und historische Verlustverteilungen eigener Gewichte | Gewichte im Browser + Renditen → Shrinkage-Kovarianz, historische Simulation, Expected Shortfall; Browser, größere Bootstrap-Läufe Nightly. scikit-learn/BSD. **Mittel.** | **Quelle:** Ledoit/Wolf zeigen Vorteile geschrumpfter Kovarianzschätzungen. Keine Garantie optimaler künftiger Gewichte. Risiko: instabile Korrelationen. Prüfung: rollende Risikoprognosen gegen einfache Kovarianz/gleiche Gewichte, Krisenblöcke gesondert. [Ledoit/Wolf](https://ledoit.net/honey_abstract.htm) |
| **14. Liquiditätskontext aus Tagesdaten:** ungewöhnlich große Bewegung bei kleinem Handelswert | Für geeignete Aktien/ETFs: \|Rendite\| / Handelswert, Nullvolumentage, Tagespreisspanne → Nightly-Perzentile. Eigener Code. **Klein.** | **Quelle:** Amihud ist ein grober Tagesdaten-Proxy für Illiquidität. Kein gemessener Spread und keine Orderbuchanalyse. Risiko: unbrauchbares Index-/FX-Volumen. Prüfung: nur vergleichbare Instrumente, Datenfehlerfälle, Stabilität gegen Handelswert allein. [Amihud](https://www.sciencedirect.com/science/article/pii/S1386-4181%2801%2900024-6) |
| **15. Optionsimplizite Verteilung:** vom Optionsmarkt bepreiste Endkursverteilung einer Laufzeit | **Zusatzbedarf:** ausreichend dichte, zeitgleiche Strike-Kette mit Bid/Ask → arbitragearme Callpreiskurve → zweite Strike-Ableitung → Nightly. Eigener Code. **Groß.** | **Quelle:** Breeden/Litzenberger liefert zustandsabhängige Preise beziehungsweise risikoneutrale Verteilungen. Keine reale Eintrittswahrscheinlichkeit. Risiko: zweite Ableitung verstärkt Preisfehler; US-Einzelaktienoptionen sind häufig amerikanisch. Prüfung: zunächst geeignete europäische Indexoptionen, Arbitrage- und Sensitivitätsprüfungen. [Originalarbeit](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2642349) |
| **16. IV-/Vola-Lücke mit Unsicherheit:** implizite Varianz neben einer nachvollziehbaren Schätzung realisierter Varianz | Produktausbau von A5/A7: gleiche Laufzeit und Annualisierung → EWMA/GJR-GARCH; ein kleines Foundation-Modell als Vergleich → Nightly. Eigener Code; Modelllizenzen unten. **Mittel.** | **Einschätzung:** nützlicher Risikokontext; IV² minus erwartete realisierte Varianz ist nur ein Proxy für die Varianzrisikoprämie, keine sichere Optionsrendite. Prüfung P mit QLIKE und Kalibrierung; kurze Optionshistorie begrenzt Aussagen. |
| **17. Historischer Szenario-Stresstest:** „Was hätte diese Gewichtung in ausgewählten Marktphasen verloren?“ | Nutzereigene Gewichte → gemeinsame historische Renditeblöcke oder explizite Faktorschocks → Browser; Bootstrap Nightly. Eigener Code/scikit-learn. **Mittel.** | **Einschätzung:** rechnerisch gut prüfbar, keine Prognose der nächsten Krise. Risiko: Extremverluste außerhalb der Historie fehlen. Prüfung: unabhängige Portfoliorechnung, gemeinsame statt einzeln gezogener Marktpfade; Szenarien und FX-Annahmen offenlegen. |

**d) Sprachmodelle für Seiten, Werkzeuge und Morgen-Mail**

Für diese sechs Funktionen sind Datenfluss und Modellfähigkeiten technisch dokumentierbar. **Einen Nutzervorteil für SeasonAlpha belegt das noch nicht.** Dafür braucht es einen eigenen Vergleich mit Suchmaske beziehungsweise Textvorlage. API-Modelle unterliegen den Anbieterbedingungen; konkrete Preise stehen unten.

| Funktion: Was der Nutzer sieht | Aufbau · Verfahren/Lizenz · Aufwand | Größtes Risiko · Validierung |
|---|---|---|
| **18. Erklärung einer Kennzahl:** „Wie entsteht dieser Wert?“ | Konkreter Ausbau von A18: gerechnetes Faktenobjekt + freigegebene Methodentexte → API-LLM → Quellen-/Zahlenprüfung → zwischengespeicherter Text. **Klein.** | Erfundenes „Warum“. Gegen deterministische Vorlage prüfen: richtige Zahlen, Richtung, Zeitraum, Fallzahl und Nullbefund; keine freien Marktursachen. |
| **19. Fragen über eigene Daten:** „Wie oft lag SPY nach solchen Wochen im Minus?“ | LLM wählt erlaubtes Werkzeug → Backend rechnet → Ergebnis mit Datenstand → Antwort. Kleine API, keine freie SQL- oder Python-Ausführung. **Mittel.** | Frage wird anders berechnet als formuliert. Historische Frage-Antwort-Sammlung mit unabhängigen Sollrechnungen; Unklarheiten und fehlende Daten müssen zu Rückfragen/Enthaltung führen. |
| **20. Text-zu-Screener:** „Zeige Aktien mit RSI unter 30 und Kurs über EMA 200“ | Sprache → begrenztes JSON-Regelschema → sichtbare Filterchips → bestehender Browser-Screener. API-LLM; eigentliche Filter deterministisch. **Mittel.** | Falsche Einheiten oder umgedrehte Bedingungen. DE/EN-Testfälle, Negationen, „mindestens/höchstens“, unbekannte Ticker; exakte Regelübereinstimmung messen. |
| **21. Text-zu-Backtest:** „Vergleiche Monatswechsel mit und ohne RSI-Filter“ | Sprache → erlaubte Strategieparameter → überprüfbare Konfiguration → vorhandene Engine → Ergebnis. API + Browser. **Mittel bis groß.** | Unbemerkt wird eine andere Strategie getestet; zusätzliche Suche bleibt ungezählt. Prüfung gegen manuell konfigurierte Backtests; jeder erzeugte Versuch ins Forschungsregister. |
| **22. Datengebundener Morgenbericht:** Veränderungen, Auffälligkeiten, Termine und Unsicherheit | Gerechnetes Tagesfaktenblatt → LLM nach Börsenschluss → automatischer Faktencheck → redaktioneller Ablauf → Morgen-Mail. Eine gemeinsame Fassung cachen. **Mittel.** | Erfundenes Nachrichtenwissen bei fehlender Nachrichtenquelle. Prüfen gegen reine Vorlage; veraltete/fehlende Werte und Nullbefunde ausdrücklich in Testfällen; Zeitersparnis und Korrekturbedarf messen. |
| **23. DE/EN-Übersetzung mit Zahlenschutz:** gleiche Aussage in beiden Sprachen | Freigegebener Text → Zahlen, Ticker und Quellen als geschützte Felder → API-Übersetzung → Vergleich/Glossar. **Klein.** | Aus „kein Nachweis“ wird eine positive Aussage. Bilinguale Stichprobe, Negationen und Unsicherheiten prüfen; Änderungen an Übersetzungsdateien weiterhin mit Versionsanhebung. |

**2. Charterkennung: Bauweisen und tatsächliche Grenzen**

**Erkennung und Prognose sind zwei verschiedene Aufgaben.** Eine zuverlässig erkannte Schulter-Kopf-Schulter kann ohne messbaren Prognosewert bleiben.

| Bauweise | Daten und Etiketten | Rechnen und Betrieb – Einschätzung | Typische Falschtreffer und Evidenz |
|---|---|---|---|
| **Wendepunkte + Regeln** | Tageskurse reichen. Kernregression/Glättung, ZigZag oder PIP reduzieren den Pfad; Relationen zwischen Hochs/Tiefs definieren Formationen. Kein Training nötig. Menschen etikettieren nur die Prüfmenge. | Für einzelne Charts gut im Browser; Universum Nightly auf dem VPS. Wenige Arrays, keine großen Gewichte. Naive Kernregression kann quadratisch sein; kurze rollende Fenster begrenzen das. | Glättung und Schwellen erzeugen unterschiedliche Muster. ZigZag-Endpunkte ändern sich bis zur Bestätigung. **LMW liefert historischen Informationsgehalt bestimmter Muster, keinen universellen Handelsnachweis.** |
| **Schablonen, DTW, Matrix Profile, Shapelets** | Normalisierte numerische Fenster. Schablonen manuell oder nur aus Trainingsdaten; Matrix Profile braucht keine Klassenlabels. Gelernte Shapelets benötigen Muster- oder Zukunftslabels, je nach Aufgabe. | Kurze Schablonen/DTW im Browser; großen Suchindex Nightly bauen. Matrix Profile hat bei exakten Standardverfahren typischerweise quadratischen Zeitaufwand, jedoch beherrschbaren Speicher. DTW-Korridor begrenzen. | Zu freies zeitliches Verziehen macht fast alles ähnlich. Standardisierung entfernt möglicherweise relevante Vola. **Methoden belegen Ähnlichkeit/Klassifizierbarkeit, keinen eigenständigen Börsen-Prognosewert.** |
| **1D-CNN auf OHLCV** | Normalisierte Renditen, Kerzenkörper/Dochte, Volumen. Benannte Muster: manuelle Labels oder Regeln als schwache Labels. Prognose: später beobachtete Rendite/Varianz als Ziel. | Kleines selbst trainiertes Netz mit etwa 0,1–2 Mio. Parametern wäre ein plausibler Pilot. Inferenz nach ONNX-Export im Browser oder Nightly; Training separat. Planung: etwa 0,4–8 MB reine FP32-Gewichte, zusätzlicher Laufzeitspeicher. | Regel-Labels lehren zunächst die Regel nach. Stark überlappende Fenster erzeugen scheinbar große Stichproben. Kein von mir verifizierter, frei einsetzbarer Fertigcheckpoint mit unabhängig belegtem Vorteil für unser Universum. |
| **Bild-CNN auf gerenderten Charts** | Aus denselben OHLCV-Daten standardisierte Bilder erzeugen; keine Screenshots fremder Websites nötig. Zukunftslabels für Prognosen, menschliche Labels für Formationserkennung. | Training außerhalb des Produktions-VPS; kleines Netz anschließend ONNX/WASM/WebGPU. Charts müssen bei Training und Nutzung gleich gerendert werden. | Achsenskalierung, Farben, Text und Zeitraum können Abkürzungen verraten. **Jiang/Kelly/Xiu berichten Renditeinformation aus Chartbildern. Das ist keine Validierung eines fertigen Formationserkenners oder unseres Datenbestands.** [Originalstudie](https://onlinelibrary.wiley.com/doi/pdf/10.1111/jofi.13268) |
| **Objektdetektor, etwa YOLO** | Chartbilder plus Rechtecke und Klassen. Zusätzlich viele echte Negativbeispiele und unvollständige Formationen. | Training extern; kleiner Detektor später im Browser möglich. Für Zahlen, die bereits vorliegen, entsteht zusätzlicher Render-/Rückübersetzungsaufwand. | Ein Rechteck lokalisiert eine subjektive Form, keine rentable Gelegenheit. Hohe mAP auf ähnlichen Screenshots beweist weder Übertragbarkeit noch Rendite. Für SeasonAlpha derzeit nachrangig. |
| **Vision-LLM** | Chartbild + eng formulierte Aufgabe; optional zugrunde liegende Zahlen. Kein eigenes Training für einen Versuch nötig. | Praktisch API; brauchbarer lokaler Vision-Betrieb passt nicht in den bestehenden RAM-Spielraum. Für jede Antwort entstehen variable Kosten und Latenz. | Plausible Erzählungen, erfundene Linien und wechselnde Antworten. Ich habe keinen unabhängigen Nachweis verifiziert, der daraus einen verlässlichen Prognosevorteil für unsere Tagesdaten ableitet. |

LMW nutzt nichtparametrische Kernregression zur automatischen Erkennung. ZigZag und PIP sind alternative Vereinfachungen, nicht identische Nachbauten des Verfahrens. [LMW-Original](https://www.nber.org/papers/w7613)

Für Browser-Inferenz ist **ONNX Runtime Web** geeignet: WASM nutzt die CPU; WebGPU kann die GPU des Nutzers nutzen. Die offizielle Dokumentation nennt umfassendere Operatorunterstützung für WASM und nur Teilmengen für GPU-Backends. Ein vorhandener ONNX-Export garantiert deshalb noch keinen funktionierenden WebGPU-Pfad. Worker, Downloadgröße und mobile Geräte gehören in den Pilot. [Dokumentation](https://onnxruntime.ai/docs/tutorials/web/)

**Offene Bausteine und Datensätze:**

- **Eigene numerische Musterbibliothek** auf rechtmäßig verwendbaren Kursdaten ist meine erste Wahl. Für ein öffentliches Prüfset zunächst etwa 300–500 zufällig und geschichtet gezogene Fenster durch zwei Personen unabhängig beurteilen; Uneinigkeit gehört zum Ergebnis.
- **tsai** bietet 1D-Netzarchitekturen unter Apache-2.0, **tslearn** unter BSD-2-Clause unter anderem Shapelet-Verfahren. Das sind Werkzeugbibliotheken, keine validierten Börsenmodelle. [tsai](https://github.com/timeseriesAI/tsai), [tslearn](https://github.com/tslearn-team/tslearn/)
- Ein überprüfter **Roboflow-Datensatz enthält 1.455 Chartbilder und nennt CC BY 4.0**. Die Herkunftsrechte aller Bilder, Etikettenqualität und Unabhängigkeit der Aufteilung habe ich nicht geprüft. Er ist ein möglicher Prototypbestand, keine belastbare Produktgrundlage. [Datensatz v2](https://universe.roboflow.com/ebtihel/chart-pattern/dataset/2)
- **Ultralytics** verwendet AGPL-3.0 beziehungsweise eine gesonderte Enterprise-Lizenz. Ein öffentliches Repo allein erfüllt nicht automatisch sämtliche Pflichten. **YOLOX-Code** ist Apache-2.0; die separate Freigabe konkreter vortrainierter Gewichte sollte ausdrücklich dokumentiert werden. Für Charts wären ohnehin eigene Trainingsdaten nötig. [Ultralytics](https://www.ultralytics.com/license), [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/LICENSE)

**Mein technischer Start:** numerische Wendepunkte plus Regeln. Speichern würde ich getrennt `Wendepunktdatum`, `Bestätigungsdatum` und `erstmals_erkannt_am`. Historische Tests dürfen ein Muster erst ab dem tatsächlichen Erkennungszeitpunkt verwenden.

Bei Ähnlichkeitssuche genügt die übliche Matrix-Profile-Ausschlusszone nicht für eine Prognosestudie: Überlappungen von **Suchfenster und anschließendem Zielhorizont** müssen ausgeschlossen werden. Für öffentlich gezeigte Analogien außerdem benachbarte Treffer zu einem historischen Ereignis zusammenfassen.

**3. Prognosemodelle: Was seit Oktober tatsächlich hinzugekommen ist**

**Belegte Änderungen gegenüber dem Katalog vom 9. Oktober:**

| Änderung | Quelle: Version, Gewichtelizenz, Größe | Einschätzung für SeasonAlpha |
|---|---|---|
| **Chronos-3, veröffentlicht 06.12.2026** | Tiny **25M / 49,5 MB**, Mini **46M / 92,9 MB**, Small **156M / 311 MB**, Base **473M / 947 MB**, Large **1,5B / 3,02 GB**; Tiny-Modellkarte Apache-2.0. Multivariat, Kovariaten, bis 32K Kontext; optional Textsteuerung. [Release/Größen](https://github.com/amazon-science/chronos-forecasting), [Tiny-Gewichte](https://huggingface.co/amazon/chronos-3-tiny) | Tiny ist ein sinnvoller neuer Vergleichskandidat für **Vola**, nicht automatisch für Renditen. Nur kurzer Kontext und kleine Batches. Dateigröße ist kein Prozess-RAM; PyTorch kann den freien Speicher trotzdem überschreiten. |
| **Timestral 1.0, 15.10.2026** | **5M, 28M, 123M, 209M**, multivariat und mit Kovariaten. **Modified MIT**: Nutzung an Umsatzbedingung gebunden; ausgeschlossen oberhalb von 20 Mio. USD konsolidiertem Monatsumsatz im Vormonat. [Release](https://mistral.ai/news/timestral/), [Gewichtelizenz 28M](https://huggingface.co/mistralai/Timestral-28M/blob/main/LICENSE) | 5M/28M passen als CPU-Kandidaten. Rechnerisch nur etwa 10/56 MB FP16-Gewichte; tatsächliche Auslieferungsform und Prozessspitze separat messen. Hersteller meldet CPU-Latenzen auf **8 Threads**, nicht auf unserem VPS. |
| **TiRex-2-Paket 0.5.0, 03.11.2026** | Weiterhin TiRex-2, keine belegte neue Modellgeneration. ONNX-Anleitung und Deployment-Änderungen; alte Checkpointformate entfernt. Gewichte Apache-2.0. [Changelog](https://nx-ai.github.io/tirex-2/changelog/), [Modellkarte](https://huggingface.co/NX-AI/TiRex-2) | ONNX ohne PyTorch ist für knappen RAM besonders interessant. Der dokumentierte ONNX-Pfad hat ein festes Eingabefenster; das muss der Vergleich berücksichtigen. [ONNX-Vertrag](https://nx-ai.github.io/tirex-2/how-to/onnx/) |
| **TabPFN-4, 01.12.2026** | Neue Generation über die **gehostete API**, bis 10 Mio. Trainingszeilen; Clientfunktionen versionsabhängig. Keine daraus ableitbare kommerzielle Freigabe herunterladbarer v4-Gewichte. [Release](https://docs.priorlabs.ai/changelog/tabpfn-4) | Kein lokaler Kandidat. Preis für unseren konkreten Zeitreihenlauf und Integration in TabPFN-TS nicht verifiziert. Mehr Tabellenkapazität löst unser Problem kleiner unabhängiger Finanzstichproben nicht. |

**Stichprobenprüfung des Oktober-Katalogs und Ergänzungen ohne belegte neue Veröffentlichung seit Oktober:**

| Familie | Geprüfter Stand/Lizenz | Speicheruntergrenze und Entscheidung |
|---|---|---|
| **Chronos-2 / Bolt** | Bereits im Oktober vorhanden; durch Chronos-3 als neue Generation ergänzt. Für die damaligen Checkpoints keine neue Lizenzänderung belegt. | Alten Katalog nicht neu aufrollen; Bolt Tiny bleibt einfache kleine Vergleichsoption. |
| **TimesFM 3.0 / 2.5** | Oktober-Angabe bestätigt: **3.0-Gewichte nichtkommerziell/nichtproduktiv**, 2.5 weiterhin Apache-2.0. Kommerzielle 3.0-Nutzung über autorisierte Google-Cloud-Dienste. [Lizenzabgrenzung](https://github.com/google-research/timesfm) | 2.5: 200M → rechnerisch 0,4 GB FP16 nur Gewichte. 3.0 ist etwa 0,3B/F32 laut Modellkarte; Lizenz schließt unseren heruntergeladenen Produktbetrieb aus. [3.0-Karte](https://huggingface.co/google/timesfm-3.0-pytorch) |
| **Moirai 2.0-R Small** | **CC-BY-NC-4.0**, 11,4M Parameter/F32. Oktober-Angabe bestätigt. [Gewichte](https://huggingface.co/Salesforce/moirai-2.0-R-small) | Rechnerisch etwa 46 MB Gewichte; trotz kleiner Größe keine kommerzielle Produktionsempfehlung. Keine neue Freigabe verifiziert. |
| **Toto 2.0** | Bereits seit April; 4M bis 2,5B. **22M-Gewichte Apache-2.0** bestätigt. Fine-Tuning und exogene Variablen für 2.0 laut Repo weiterhin nicht verfügbar. [Repo](https://github.com/DataDog/toto), [22M](https://huggingface.co/Datadog/Toto-2.0-22m) | 22M → rechnerisch 44 MB FP16; Framework und multivariate Aktivierungen zusätzlich. Kein belegtes Dezember-Upgrade. |
| **Sundial / Timer 3.0, Base 128M** | Modellkarte Apache-2.0; Veröffentlichung bereits 2025. Keine neuere Version in den geprüften Quellen belegt. [Gewichte](https://huggingface.co/thuml/sundial-base-128m) | Rechnerisch 256 MB FP16 nur Gewichte; Sampling erhöht Laufzeit. Gegenüber kleinen direkten Quantilmodellen kein erster VPS-Kandidat. |
| **Kronos Mini/Small/Base** | Ergänzung zum Oktober-Katalog, **keine neue Dezember-Erfindung**: Veröffentlichung 2025. 4,1M / 24,7M / 102,3M; geprüfte Karten MIT. Large 499,2M laut Repo nicht offen veröffentlicht. [Modellübersicht](https://github.com/shiyu-coder/Kronos), [Mini-Lizenz](https://huggingface.co/NeoQuasar/Kronos-mini) | Rechnerisch etwa 8/49/205 MB FP16 für den Prognoseteil; **Tokenizer zusätzlich**. Für OHLCV passend, aber unsere Daten-/Volumenkonventionen müssen erst passen. |
| **TabPFN-TS** | TS-Code Apache-2.0; Lizenz hängt vom Basismodell ab. TabPFN-3.5-Gewichte weiterhin nichtkommerziell/nichtproduktiv. [TS-Code](https://github.com/PriorLabs/tabpfn-time-series), [Gewichtelizenz](https://huggingface.co/Prior-Labs/tabpfn_3_5/blob/main/LICENSE) | RAM hängt stark von Tabellenumfang, Ensemble und Cache ab; keine belastbare VPS-Zahl verifiziert. Kein erster Produktionskandidat. |

Die rechnerischen Speicherzahlen oben sind **eigene Untergrenzen aus Parameterzahl × Bytes**, keine gemessenen RAM-Anforderungen und keine Zusicherung, dass die jeweilige Implementierung FP16 auf CPU sinnvoll unterstützt.

**Was Finanzbenchmarks tatsächlich zeigen:**

- Ein unabhängiger **Preprint vom Juni 2026** vergleicht unter anderem TimesFM-2.5, Moirai-2.0 und Chronos-2 auf **fünf US-Aktien**. Gute relative Modellränge stehen dort kleinen und seltenen Verbesserungen gegenüber der Random-Walk-Referenz gegenüber. Das ist keine breite Bestätigung handelbaren Alphas. [Original](https://arxiv.org/abs/2606.27100)
- **Kronos’ eigene Arbeit** berichtet unter anderem bessere RankIC- und Vola-Ergebnisse auf ihren Benchmarks. Das ist relevante finanzspezifische Evidenz der Autoren; eine unabhängige Bestätigung für unsere Tagesdaten habe ich nicht verifiziert. [Original](https://arxiv.org/abs/2508.02739)
- Ein neuer **Preprint von Cuong Nguyen vom November 2026** berichtet laut auffindbarem Abstract über 45 ETFs/Kryptowerte: nach Kalibrierung teilweise Verbesserungen, jedoch keinen Sieg gegen GJR-GARCH beziehungsweise die beste ex ante gewählte ökonometrische Referenz. **Volltextzugriff scheiterte; nur Abstract geprüft.** [Primärfundstelle](https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=7756621&mirid=1&type=2)
- Für **Chronos-3 und Timestral** belegen die Herstellerquellen allgemeine Forecasting-Benchmarks. Einen unabhängigen, kostenbereinigten Finanznachweis dieser neuen Generationen habe ich nicht gefunden.

**Einschätzung:** Für einen ersten Versuch genau **ein** neues kleines Modell gegen EWMA und GJR-GARCH auswählen. Nicht gleichzeitig neun Modellfamilien auf Renditen durchsuchen.

**4. LLMs im Eigenbetrieb und API-Kosten**

**Auf dem vorhandenen VPS**

Die folgende RAM-Planung gilt für **Textbetrieb, kurze Kontexte um 2K Tokens, eine Anfrage gleichzeitig und ungefähr 4-Bit-Quantisierung**. Es sind eigene grobe Planungsbereiche; weder deutsche Ausgabequalität noch Geschwindigkeit wurden auf eurem Server gemessen.

| Konkretes Modell | Quelle: Lizenz und Besonderheit | RAM-Planung · Deutsch · Eignung |
|---|---|---|
| **Qwen3.5-0.8B** | Apache-2.0. ggml-org bietet eine **563-MB-Q4_0-Datei**; Textbetrieb ohne Visionanteil betrachten. [Original](https://huggingface.co/Qwen/Qwen3.5-0.8B), [Dateien](https://huggingface.co/ggml-org/Qwen3.5-0.8B-GGUF/tree/main) | Etwa **0,9–1,6 GB**. Enges Klassifizieren/Umformulieren als Pilot; deutsche Finanzqualität ungeprüft. Bei 1,1 GB frei zu wenig Betriebsreserve. |
| **Llama-3.2-1B-Instruct** | Eigene Llama-Community-Lizenz, Deutsch unterstützt. [Karte/Lizenz](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct) | Etwa **1,1–1,9 GB**. Bei tatsächlich 2 GB frei testbar; kein verlässlicher freier Finanzredakteur. |
| **Gemma-3-1B-IT** | **Gemma-Nutzungsbedingungen**, nicht pauschal Apache. [Karte](https://huggingface.co/google/gemma-3-1b-it) | Etwa **1,1–2 GB**. Mehrsprachiger Kandidat; lokale deutsche Faktentreue muss gemessen werden. |
| **SmolLM2-360M-Instruct** | Apache-2.0; Schwerpunkt Englisch. [Karte](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct) | Etwa **0,4–0,9 GB**. Am ehesten passend; für deutsche Veröffentlichung würde ich es nicht auswählen. |
| **DeepSeek-R1-Distill-Qwen-1.5B** | MIT; abgeleitete Qwen-Gewichte und Hinweise beachten. [Karte](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B) | Etwa **1,3–2,3 GB**. Lange Generierung erhöht Aufwand; kein plausibler Vorteil für kurze deutsche Faktenblätter. |
| **SmolLM3-3B / Ministral-3-3B-2512** | Beide Apache-2.0; SmolLM3 nennt Deutsch ausdrücklich. [SmolLM3](https://huggingface.co/HuggingFaceTB/SmolLM3-3B), [Ministral](https://docs.mistral.ai/models/ministral-3-3b-25-12) | Etwa **2,3–3,5 GB**. Für den aktuellen freien RAM ungeeignet; auf separatem Rechner Kandidaten für kontrollierte deutsche Texte. |
| **Phi-4-mini-instruct, etwa 3,8B** | MIT; Deutsch in unterstützten Sprachen. [Karte](https://huggingface.co/microsoft/Phi-4-mini-instruct) | Etwa **2,8–4,5 GB**. Passt nicht in den freien Speicher. |
| **Gemma-4-E2B** | Apache-2.0; **2,3B effektiv, aber 5,1B einschließlich Embeddings** laut Karte. [Original](https://huggingface.co/google/gemma-4-E2B) | „E2B“ bedeutet nicht, dass nur zwei Milliarden Gewichte gespeichert werden. Kein Kandidat für 1–2 GB freien RAM. |

**Neu im Dezember:** Qwen4-35B-A3B ist als Apache-2.0-Modell belegt. Es gehört trotz kleiner aktiver Teilmenge in eine erheblich größere Speicherklasse; kein Ersatz für ein 1B-Modell auf diesem VPS. Eine vollständige neue Liste aller Qwen-Varianten habe ich nicht verifiziert. [Modellkarte](https://huggingface.co/Qwen/Qwen4-35B-A3B)

**FinGPT und Fin-R1:** FinGPT ist eine Sammlung von Verfahren und Anpassungen; die MIT-Lizenz des Codes ersetzt nicht die Lizenz des jeweiligen Basismodells oder der Trainingsdaten. Fin-R1 basiert laut Karte auf Qwen2.5-7B-Instruct. Eine eindeutige zusätzliche Gewichtelizenz konnte ich dort nicht verifizieren. Finanzbenchmarks dieser Modelle belegen weder deutsche Redaktion noch Renditeprognosen. [FinGPT](https://github.com/AI4Finance-Foundation/FinGPT), [Fin-R1](https://huggingface.co/SUFE-AIFLM-Lab/Fin-R1)

**Geschwindigkeit:** Eine belastbare Tokens/s-Zahl für **zwei geteilte Genoa-vCPU** konnte ich nicht prüfen. Zahlen von Desktop-CPUs, acht Threads oder GPUs wären dafür kein Nachweis.

Ein kurzer eigener Test müsste Promptverarbeitung und Ausgabe getrennt messen, etwa mit `llama-bench`, anschließend den vollständigen deutschen Arbeitsablauf samt maximalem RAM. Das Werkzeug selbst misst nicht alle Anwendungskosten wie Tokenisierung und Sampling. [Benchmark-Dokumentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md)

Zur Kapazitätsplanung: Die unten angenommenen Texte ergeben **49.200 Output-Tokens täglich**. Bei hypothetischen 2 Tokens/s sind das **6,8 Stunden reine Ausgabe**, bei 10 Tokens/s **1,4 Stunden**, jeweils zusätzlich zu Promptverarbeitung, Wiederholungen und Prüfungen. Das sind Rechenbeispiele, keine Geschwindigkeitsprognosen.

**Was ein brauchbares 7–14B-Modell realistischer braucht**

| Betriebsziel | Eigene Hardwareplanung | Preisstatus |
|---|---|---|
| **7–8B quantisiert, Hintergrundarbeit** | Separat etwa **12–16 GB RAM**, 4–8 vCPU; kurze Kontexte und einzelne Anfragen. Reine Q4-Gewichte typischerweise mehrere GB. | Hetzner führt etwa CX43 mit 8 vCPU/16 GB. **Livepreis war in der auslesbaren Primärseite nicht sichtbar.** Als Budgetreserve würde ich 20–40 €/Monat planen; das ist kein verifiziertes Angebot. [Anbieter](https://www.hetzner.com/cloud/cost-optimized/) |
| **14B quantisiert, Hintergrundarbeit** | Eher **24–32 GB RAM**, mindestens 8 vCPU; 16 GB nur bei passendem Modell/Kontext und knapper Reserve. | Eigener Planungsrahmen etwa 40–100 €/Monat; konkrete aktuelle Konfiguration und Preis nicht verifiziert. |
| **Interaktiver 7–14B-Dienst** | Praktisch **16–24 GB VRAM**, ausreichend Host-RAM; Kontext und Parallelität entscheiden. GPU ist technisch nicht zwingend, für Antwortzeiten aber oft sinnvoll. | Hetzner nennt für **GEX45: 24 GB VRAM, 64 GB RAM, 214 €/Monat plus 209 € Einrichtung**. Das ist ein belegter veröffentlichter Preis; endgültige Steuern/Konfiguration im Angebot prüfen. [Pressemitteilung](https://www.hetzner.com/pressroom/hetzner-expands-its-gpu-portfolio-with-the-gex45/) |

**API-Vergleich für euren Bedarf**

**Eigene, bewusst einfache Kalkulation:** täglich 400 Kurztexte mit je 800 Input-/120 Output-Tokens plus ein Bericht mit 8.000/1.200 Tokens; 30 Tage. Das ergibt **9,84 Mio. Input und 1,476 Mio. Output pro Monat**. Keine Suchaufrufe, Cacheeffekte, Wiederholungen, zusätzlichen Reasoning-Tokens oder Steuern.

| Modell/API | Quelle: USD je Mio. Input / Output | Eigene Rechnung pro Monat |
|---|---:|---:|
| **GPT-6 Luna** | **0,10 / 0,50**, Batch 50 % günstiger. [Offizielle OpenAI-Dokumentation](https://developers.openai.com/api/docs/models/gpt-6-luna) | **1,72 USD**, Batch **0,86 USD** |
| **Claude Haiku 5.5** | **0,10 / 0,50** bei kurzen Prompts; Batch 50 %. [Preise](https://platform.claude.com/docs/en/about-claude/pricing) | **1,72 USD**, Batch **0,86 USD** |
| **Claude Sonnet 5.6** | **2,00 / 10,00**; Batch 50 %. [Preise](https://platform.claude.com/docs/en/about-claude/pricing) | **34,44 USD**, Batch **17,22 USD** |
| **Gemini 3.5 Flash-Lite** | **0,30 / 2,50**; Batch **0,15 / 1,25**. [Preise](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) | **6,64 USD**, Batch **3,32 USD** |
| **Ministral-3-3B-2512** | **0,10 / 0,10**. [Modell/Tarif](https://docs.mistral.ai/models/ministral-3-3b-25-12) | **1,13 USD** |
| **Mistral 5 Nano** | **0,105 / 0,30** Standard laut aktueller Tabelle. [Preise](https://docs.mistral.ai/inference/pricing) | **1,48 USD** |

Preise zeigen keine gleiche Qualität. Konkrete Snapshot-Verfügbarkeit, Kontolimits und deutsche Finanzqualität wurden nicht praktisch getestet.

**Empfehlung:** API, tägliche Ergebnisse zwischenspeichern, zunächst beispielsweise 10 USD Monatslimit. Kurztexte können asynchron entstehen. Für die Morgen-Mail braucht es einen festen Fertigstellungstermin und eine deterministische Ersatzvorlage: Eine asynchrone Batch-API ist kein Nachweis pünktlicher Lieferung. Den langen Bericht würde ich zunächst redaktionell prüfen. Eigenbetrieb lohnt sich hier eher bei einer konkreten Datenschutz-/Unabhängigkeitsanforderung als durch Tokenersparnis.

**5. Finanztheorie und Schutz vor Überanpassung**

Die Literatur gibt einen Forschungsrahmen, keine Freigabe für konkrete Produktversprechen:

- **Effizienzmarkthypothese:** Öffentliche Information und Kosten bilden eine anspruchsvolle Hürde. Sie behauptet nicht, dass jede Rendite unabhängig und identisch verteilt sein muss. [Fama 1970](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.1970.tb00518.x)
- **Lo/MacKinlay:** Ablehnung eines Random Walk bei untersuchten Wochenrenditen ist kein Beweis einer nach Kosten handelbaren Chartstrategie. [Original](https://web.mit.edu/Alo/www/Papers/lo-mackinlay-88.html)
- **Harvey/Liu/Zhu:** Viele getestete Faktoren erfordern strengere Evidenz als einen einzelnen ungeprüften t-Wert. Ein pauschaler Grenzwert repariert kein undokumentiertes Herumprobieren. [Original](https://people.duke.edu/~charvey/Media/2018/SSRN-id2249314.pdf)
- **Gu/Kelly/Xiu:** Nichtlineare Verfahren können in umfangreichen Asset-Pricing-Daten zusätzliche Information nutzen. Unsere 372 heutigen Ticker ohne historische Fundamentaldaten bilden dieses Experiment nicht nach.
- **Jiang/Kelly/Xiu:** Chartbilder sind ein ernstzunehmender Forschungsansatz. Ihre Ergebnisse begründen einen kontrollierten Vergleich mit Zahlenmodellen, keine Annahme, Bilder seien grundsätzlich überlegen.

**Vorgeschlagenes gemeinsames Protokoll P:**

1. **Vorher einfrieren:** Universum, eine primäre Zielgröße, Horizont, Modell-/Parameterfamilie, Referenz, Kostenannahmen und Entscheidungskriterium. Jede spätere Variante zählt als weiterer Versuch.
2. **Zeitkonvention festlegen:** abgeschlossene Sitzungen je Börse; Signal nach Schluss, hypothetische Ausführung frühestens danach. Skalierung, Cluster, Schwellen und Merkmalsauswahl nur aus damaliger Vergangenheit.
3. **Verschachteltes Walk-forward:** innen auswählen, außen bewerten. Noch nicht ausgereifte Zukunftslabels aus dem Training entfernen. Gleiche Markttage über alle Ticker gemeinsam behandeln; überlappende Ziele und gemeinsame Krisen berücksichtigen.
4. **Einfache Referenz:** Rendite gegen Null/historischen Mittelwert; Vola gegen EWMA und GJR-GARCH; Parameterwahl gegen festen Standard; Texte gegen Vorlage.
5. **Auswahlrisiko passend messen:** DSR für selektierte Sharpe-Werte; PBO für Instabilität der Gewinnerauswahl; White Reality Check/SPA für die gesamte dokumentierte Kandidatenfamilie gegen eine Referenz. [White](https://onlinelibrary.wiley.com/doi/full/10.1111/1468-0262.00152), [Hansen/SPA](https://papers.ssrn.com/sol3/Delivery.cfm/SSRN_ID264569_code244328.pdf?abstractid=264569)
6. **CPCV ergänzend:** überlappende Labelintervalle bereinigen und zeitliche Abstände berücksichtigen; Verteilung mehrerer Testpfade untersuchen. CPCV kann Trainingsdaten nach einem Testblock enthalten und ersetzt deshalb keinen echten vorwärts laufenden Produktionstest. PBO/CSCV und CPCV sind nicht dasselbe Verfahren. [Dokumentation](https://random-docs.readthedocs.io/en/latest/implementations/cross_validation.html)
7. **Prospektiv bestätigen:** nach Modell-Freeze unveränderte Prognosen archivieren. Unbekannte Vortrainingsdaten eines Foundation-Modells schwächen die Unabhängigkeit rein historischer Tests.

**Konkrete Voraussetzung im Repo:** `calcRegime` berechnet Perzentile aus der gesamten übergebenen Reihe. Ein anschließendes `shift(1)` beseitigt diese Zukunftsinformation nicht. Vor regimeabhängiger Optimierung muss die Referenzverteilung je historischem Stichtag ausschließlich aus dessen Vergangenheit stammen. [Code](/C:/dev/SeasonalEdge/landing/js/indicators.js:192)

**Meine Top 5 – jeweils ein Experiment von einer Woche**

Die Reihenfolge bewertet Nutzen, Aufwand und Prüfbarkeit. Die Schwellen sind **Vorschläge**, keine Literaturkonstanten.

| Priorität | Erstes Experiment | Vorher festgelegtes Abbruchkriterium |
|---|---|---|
| **1. Text-zu-Screener** | 100 deutsche Anfragen, darunter Negationen und unklare Bedingungen; gegen manuell erstellte Filter prüfen. Konfiguration stets sichtbar machen. | Nicht veröffentlichen bei stillen Bedeutungsänderungen oder <95 % exakter Regelübereinstimmung im eingefrorenen Satz. Bei fehlendem Zeitgewinn gegenüber Filterchips Ausbau beenden. |
| **2. Parameter-Stabilitätskarte** | Zwei vorhandene Strategien, höchstens zwölf Konfigurationen, äußeres Walk-forward und alle Versuche protokollieren. | Automatische Auswahl beenden, wenn sie den festen Standard außerhalb des Trainings nicht belastbar verbessert; die Stabilitätsanzeige kann trotzdem nützlich sein. |
| **3. Regelbasierte Formationen** | Zwei Formationen, 300 verblindet beurteilte Fenster einschließlich Negativfällen; Erkennungszeitpunkt Tag für Tag rekonstruieren. | Bei <80 % Präzision im eingefrorenen Satz oder relevanten rückwirkenden Änderungen keine automatische Anzeige. Kein Prognoseversprechen aus diesem Pilot. |
| **4. Marktbereinigter Chart** | Zehn liquide Aktien/ETFs, passende Markt-/Sektor-Proxys; Roh- und Residualbewegung mit Erklärung vergleichen. | Bei unklarer Kursbasis, schlechter zeitlicher Vergleichbarkeit oder fehlendem Verständnisgewinn in Nutzeraufgaben nicht ausrollen. |
| **5. Morgenbericht aus Fakten** | 30 historische Tageslagen mit Nullbefunden und fehlenden Daten; Vorlage gegen zwei günstige APIs; Korrekturzeit messen. | Kein automatischer Versand bei einer erfundenen Zahl oder unbelegten Ursache im eingefrorenen Satz. Bei <30 % redaktioneller Zeitersparnis Vorlage behalten. |

Eine Woche kann Machbarkeit und Fehler zeigen. Sie kann keinen langfristigen Prognosevorteil prospektiv bestätigen.

**Nicht tun:**

- Einen neuen Renditescore durch Modell- oder Parametersuche auf den bereits untersuchten Jahren erzeugen.
- Williams-Muster oder neue Kerzennamen als Prognosesignal darstellen, obwohl der Prüfzeitraum sie nicht bestätigt.
- Ein LLM mit „Analysiere diesen Chart und sage, was morgen passiert“ in die Morgen-Mail schreiben lassen.
- Den bestehenden gemeinsamen VPS für ein dauerhaftes 3–14B-Modell verplanen.
- Millionen überlappende Bildfenster als Millionen unabhängige Trainingsfälle zählen.
- Aus Skew und ATM-IV allein eine vollständige Optionsverteilung rekonstruieren.
- Mit Tagesdaten Orderflow, historische 0DTE-Ausführung oder Intraday-Stopreihenfolgen behaupten.
- Nichtkommerzielle Gewichte wegen frei verfügbarem Code einsetzen.
- Foundation-Modelle anhand ihres besten allgemeinen Leaderboard-Rangs auswählen.

**6. Rechtliche Folgen für diese Funktionen**

**Quelle:** Art. 50 AI Act gilt für die hier relevanten Transparenzpflichten seit **2. August 2026**. Bei direkter KI-Interaktion ist grundsätzlich über die Interaktion zu informieren. Für KI-Texte zur Information der Öffentlichkeit über Angelegenheiten öffentlichen Interesses besteht eine Offenlegungspflicht; die Ausnahme setzt menschliche Prüfung beziehungsweise redaktionelle Kontrolle **und** redaktionelle Verantwortung voraus. Es gibt keine pauschale Pflicht, jeden KI-unterstützten Satz identisch zu kennzeichnen. [Kommissions-FAQ](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act), [Art. 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50)

**Praktische Einschätzung:** Assistent sichtbar als KI kennzeichnen; automatisierte Markttexte entsprechend ausweisen. Für redaktionell geprüfte Texte Prüfung und verantwortliche Person dokumentieren. Eine maschinelle Zahlenprüfung allein würde ich nicht als gesicherte Erfüllung der menschlichen Ausnahme behandeln. Bei eigenem Produkt sind außerdem Anbieter- und Betreiberrolle zu klären.

**Quelle:** Persönliche Empfehlungen unter Berücksichtigung individueller Umstände beziehungsweise als geeignet dargestellte Empfehlungen können Anlageberatung sein. Öffentliche Empfehlungen sind deshalb nicht automatisch unreguliert: Auch indirekte Strategieempfehlungen oder Meinungen zum künftigen Wert können unter **MAR Art. 20** fallen. § 85 WpHG enthält ergänzende Organisationspflichten. [§ 2 WpHG](https://www.gesetze-im-internet.de/wphg/__2.html), [ESMA](https://www.esma.europa.eu/press-news/esma-news/requirements-when-posting-investments-recommendations-social-media), [§ 85 WpHG](https://www.gesetze-im-internet.de/wphg/__85.html)

**Praktische Einschätzung, keine Rechtsberatung:** Historische Werkzeuge, sichtbare Filterdefinitionen und Risikobeschreibungen sind der sinnvollste Start. Persönliche Eignungsurteile, optimierte Kauf-/Verkaufsvorschläge und aktuelle Kursziele vor Veröffentlichung konkret rechtlich prüfen lassen. Der Satz „keine Anlageberatung“ ändert den tatsächlichen Inhalt nicht.

**Nicht verifiziert:** reale Modellgeschwindigkeit und RAM-Spitzen auf eurem VPS; deutsche Finanzqualität aller Kandidaten; vollständige Trainingsdatenüberschneidungen; Rechte sämtlicher Fremddatensätze; aktuelle buchbare CPU-Hostingpreise; API-Kontozugang und unveränderliche Snapshots. Die genannten Produktaufwände und Abbruchschwellen sind eigene Planungsvorschläge.