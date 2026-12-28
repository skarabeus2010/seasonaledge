## 1. Urteil – KEINE FREIGABE

Geprüft wurde Commit `c0bfb97` auf HEAD `684bbed`, einschließlich der inzwischen geänderten Devisenverarbeitung.

**Die mathematische Kernregel stimmt. Die gesamte Schreibkette garantiert jedoch keine korrekte Renditesumme.** Ich konnte sowohl Doppelzählungen als auch verloren gegangene Renditen bei erfolgreich gemeldeten Läufen reproduzieren.

Der Health-Check behebt den Weihnachtsfehlalarm korrekt. Ungültige Datumsstempel können weiterhin einen Ausfall verdecken.

Alle nachfolgenden Rechnungen erfolgten ausschließlich im Speicher mit synthetischen Kursen und Datenbankattrappen. Keine Netzwerk- oder Datenbankzugriffe, keine Dateiänderungen, keine Mutationstests.

## 2. Befunde nach Schwere – BELEGT

Die Prozentangaben sind einfache Gesamtrenditen, zurückgerechnet aus der Summe der gespeicherten logarithmischen Renditen.

### B1 – HOCH – Phase C und D erzeugen erneut Doppelzählungen

`scripts/nightly_refresh.py:419–447, 454–468, 275–310`  
`scripts/fix_missing_days.py:118–158`

**Nachgerechnet mit den Produktionsfunktionen und dem Phase-D-Code.**

| Datum | Schluss | Phase B | Nach Phase C und D |
|---|---:|---:|---:|
| 21.12.2026 | 100 | Ausgangswert | Ausgangswert |
| 22.12.2026 | 110 | fehlt | +10 % |
| 23.12.2026 | 121 | +21 % | +21 % |

Phase B erhält im `max`-Download keinen 22.12. Auch in der DB fehlt er. Die Mehrtagesrendite am 23.12. ist zunächst korrekt.

Phase C findet den 22.12. im `1mo`-Download und fügt ihn ohne Rendite ein. Phase D ergänzt dessen Rendite aus den Schlusskursen. Die bereits vorhandene Rendite des 23.12. bleibt unverändert.

**Ergebnis 33,1 % statt 21 %.** Phase C meldet vollständige Kurse und einen erfolgreichen Auto-Fix.

Ein weiterer Nightly-Lauf kann das reparieren, solange der 23.12. noch im Schreibfenster liegt. `fix_missing_days` erzeugt dieselbe Ausgangslage mit explizitem `log_return=None`, auch für ältere Daten.

**Kleinste Korrektur:** Beim Einfügen einer Sitzung die bisherige Rendite der ersten vorhandenen Folgezeile mit aufteilen. Bei mehreren Einfügungen die gesamte betroffene Kette gemeinsam behandeln. Die ursprüngliche Gesamtrendite muss erhalten bleiben.

### B2 – HOCH – Wiederauftauchen am Fensterrand verliert Rendite dauerhaft

`scripts/nightly_refresh.py:90–108, 132–138, 243–246`  
`scripts/intraday_refresh.py:122–142, 166–186`  
`shared/yahoo_downloader.py:315–337`  
`shared/supabase_client.py:177–196`

Drei nachgerechnete Varianten.

| Eingabe | Ist | Soll |
|---|---:|---:|
| 22.12. fehlt zunächst vollständig und erscheint am 30.12. wieder | 10 % | 21 % |
| Gespeicherter 22.12. mit 110 erscheint außerhalb des Schreibfensters korrigiert auf 105 | 26,761905 % | 21 % |
| Nightly-Download beginnt mit 21.12. = 100, dann 23.12. = 121, DB enthält 22.12. = 110 | 33,1 % | 21 % |

Im ersten Fall schreibt der Nightly am 30.12. ausschließlich ab dem 23.12. Die Rendite des 23.12. wird jetzt gegen 110 berechnet. Der 22.12. selbst bleibt außerhalb des Schreib- und Prüfzeitraums. Seine Bewegung fehlt anschließend dauerhaft.

Im dritten Fall entfernt das echte `preprocess()` die erste Zeile wegen der fehlenden `return`. `bereinige()` sieht dadurch keinen Vorgänger mehr. Die 15-Zeilen-Kopie schützt diesen Fall nicht.

Intraday hat ein verwandtes Problem. Die erste Downloadzeile wird mit aktualisiertem Schluss, aber ohne neue Rendite geschrieben. Der gruppierte Upsert bewahrt die alte Rendite. Bei einer Änderung von 110 auf 105 ergibt sich ebenfalls 26,761905 % statt 21 %.

**Kleinste Korrektur:** Einen echten Vorgänger als Rechenanker erhalten und die erste zu schreibende Rendite mit dem tatsächlich verbleibenden DB-Bestand abstimmen. Bei wieder aufgetauchten oder korrigierten Randzeilen das Schreibfenster entsprechend erweitern.

### B3 – HOCH – Andere Schreiber überschreiben bereits bereinigte Renditen

`scripts/backfill_new_ticker.py:94–108, 136–153`  
`scripts/onboard_ticker.py:97–102`  
`scripts/backfill_ohlc.py:50–71, 91–100`  
`scripts/fix_ohlc_adjustment.py:64–103`  
`scripts/backfill_log_return.py:34–62, 72–84`

Den Voll-Backfill habe ich mit `backfill_ticker("SPY")` und einer DB-Attrappe ausgeführt.

Ausgangsbestand 100 → 110 → 121, korrekt bereinigt auf zweimal +10 %. Yahoo liefert weiterhin nur 100 → 121.

`backfill_new_ticker` schützt ausschließlich vorhandene TDOM/TDOY-Werte. Die Rendite von 121 wird erneut mit +21 % überschrieben.

**Ergebnis 33,1 % statt 21 %, Rückgabe `ok=True`.**

Das betrifft auch die Reparatur bestehender Ticker über `scripts/check_db_completeness.py:651–674`. Der Prüfworkflow kann diese Reparaturen mit `--fix` auslösen, siehe `.github/workflows/db_completeness.yml:13–15, 105–113`.

Der globale `backfill_log_return` hat ein zusätzliches Problem. Er berechnet sämtliche gültigen Renditen aus DB-Schlusskursen neu. Bei gemischter Kursbasis habe ich folgendes Ergebnis reproduziert.

| DB-Schluss | Richtige `log_return` | Nach Backfill |
|---:|---:|---:|
| 50 | – | – |
| 110 | 0,09531018 | 0,78845736 |
| 60,5 | 0,09531018 | −0,59783700 |

Damit geht gerade der Schutz vor unterschiedlichen Kursbasen verloren, den die neue Bereinigung bietet.

**Kleinste Korrektur:** Bestehende gültige Renditen bei reinen Ergänzungsarbeiten erhalten. Alle Schreiber, die Renditen tatsächlich ersetzen, müssen dieselbe Lückenregel und dieselbe Prüfung der Kursbasis verwenden.

### B4 – HOCH – Forex verschiebt bei einer Lücke bereits den Schlusskurs des Vortags

`shared/yahoo_downloader.py:142–155, 202–204`  
`shared/sitzungsluecke.py:48–60, 64–69`

Dieser Befund entsteht durch das Zusammenspiel mit der Devisenänderung nach `c0bfb97`.

Die Devisenaufbereitung setzt den Schluss auf die nächste vorhandene Eröffnung. Fehlt eine Kerze, überspringt `shift(-1)` die Sitzung.

Nachgerechnet für `EURUSD=X`.

| Datum | Richtiger Schluss | Schluss nach fehlender Kerze vom 22.12. | Gespeicherte Tagesrendite |
|---|---:|---:|---:|
| 18.12. | 1,00 | 1,00 | – |
| 21.12. | 1,10 | 1,21 | +21 % |
| 22.12. | 1,21 | 1,21 aus DB | +10 % |
| 23.12. | 1,21 | 1,21 | −9,0909 % |

Die Gesamtrendite bleibt bei 21 %. Die richtige Tagesfolge wäre +10 %, +10 %, 0 %.

**Die Bereinigung erzeugt hier eine künstliche Gegenbewegung**, weil die Bewegung der fehlenden Sitzung bereits in den vorausgehenden Schlusskurs verschoben wurde.

**Kleinste Korrektur:** Bei einer fehlenden Forex-Sitzung den unmittelbar vorausgehenden Schluss nicht ungeprüft aus der übernächsten Eröffnung übernehmen. Den vorhandenen bestätigten Schluss erhalten oder die betroffene Kette als ungeklärt behandeln.

### B5 – HOCH – Nightly-Statistiken verwenden weiterhin die lückenhafte Kursfolge

`scripts/nightly_refresh.py:104–108, 146–172`  
`shared/cache_manager.py:96–104, 151–165, 213–225`  
`shared/tdom_analysis.py:38–44, 75–85, 112–113`  
`shared/tdoy_analysis.py:37–43, 70–71`

Die Bereinigung verändert ausschließlich `_recent`. Die Statistikfunktionen erhalten weiterhin `df`.

Entscheidend ist, dass TDOM/TDOY ihre Strategierenditen selbst aus benachbarten Kurszeilen berechnen und die Handelstage mit `cumcount()` neu nummerieren.

Nachgerechnet mit dem echten Nightly-Statistikpfad, leerem Cache und `close_to_next_close`.

| Sitzung Januar 2026 | Schluss | Richtige Strategierendite | TDOM/TDOY tatsächlich |
|---|---:|---:|---:|
| 02.01. | 100 | +10 % | +21 % |
| 05.01. | 110, nur DB | +10 % | fehlt |
| 06.01. | 121 | 0 % | 0 %, als zweiter Handelstag |
| 07.01. | 121 | – | – |

Beide Statistik-Upserts enthielten für den ersten Handelstag `avg_return=21.0`.

Monthly verwendet ersten und letzten Monatsschluss. Eine innere Lücke verändert diese Rechnung gewöhnlich nicht. Ein fehlender Monatsrand kann sie dagegen verändern.

**Kleinste Korrektur:** Für die Statistikberechnung die konsolidierte Kursfolge einschließlich vorhandener DB-Sitzungen verwenden. Tagesnummern aus dem Börsenkalender übernehmen. Allein das Zurückkopieren der korrigierten `log_return` genügt nicht.

### B6 – MITTEL – Unplausible Datumsstempel machen beide Health-Checks grün

`scripts/daily_health_check.py:91–95, 331–368, 857–882`  
`shared/stress_score.py:167–176, 195–212`

Die Zählung liefert bei `letzte >= bis` immer null. Sie prüft weder die Gültigkeit der letzten Sitzung noch ein Datum in der Zukunft.

Beide Verbraucher habe ich mit synthetischen Kursreihen und echter Stress-Nachrechnung geprüft.

Health-Lauf am Montag, 28.12.2026, 05:00 UTC.

| Letztes Datum | SPY | Stress bei passender Kursreihe |
|---|---|---|
| 24.12., letzte gültige Sitzung | Grün | Grün |
| 25.12., Feiertag | Grün | Grün |
| 26.12., Samstag | Grün | Grün |
| 28.12., vor Handelsbeginn | Grün | Grün |
| 29.12., Zukunft | Grün | Grün |
| 01.02.2027, Zukunft | Grün | Grün |

Bei einem zukünftigen Stress-Datum ohne entsprechenden Kurs wird der Stress-Check korrekt rot. Sind beide Datenbestände falsch gestempelt, schützt die Nachrechnung nicht.

**Kleinste Korrektur:** Zukunftsdaten und geschlossene Sitzungen ausdrücklich ablehnen. Eine heutige SPY-Intraday-Zeile bei verspätetem Health-Lauf zulassen, aber die letzte abgeschlossene Sitzung separat prüfen. Für den Stress-Lauf die erwartete abgeschlossene Sitzung verwenden. Ein vergleichbarer Plausibilitätsschutz existiert bereits in `daily_health_check.py:967–986`.

### B7 – MITTEL – NULL außerhalb des Reparaturfensters blockiert aktuelle Kurse

`shared/sitzungsluecke.py:51–60`  
`scripts/nightly_refresh.py:100–108, 139–144, 439–480`

Nachgerechnet für den 08.01.2027 mit einer bei Yahoo fehlenden Sitzung vom 22.12.2026 und gespeichertem `log_return=NULL`.

Die Sitzung liegt noch innerhalb der letzten 15 Downloadzeilen. Ihre Folgezeile liegt längst außerhalb der sieben zu schreibenden Kalendertage.

Trotzdem scheitert der komplette Ticker-Upsert. Phase D sucht erst ab dem 25.12. und meldet anschließend `keine NULL-Rows ✓`.

Die Blockade endet normalerweise, sobald die Lücke aus den 15 Zeilen herauswandert. Bei einem stehen gebliebenen Download kann sie unbegrenzt bestehen bleiben.

Zusätzlich meldet Phase D bei gefundenen NULL-Zeilen ohne verwendbaren Vorgänger ebenfalls `keine NULL-Rows`, sofern keine andere Zeile repariert wurde.

**Kleinste Korrektur:** Nur solche Lücken bewerten, deren Folgezeile tatsächlich geschrieben werden soll. Zusätzlich verbleibende NULL-Zeilen gesondert zählen und melden.

### B8 – MITTEL – Der Wächter übersieht die entscheidenden Integrationsfehler

`scripts/verify_sitzungsluecke.py:119–145, 153–170`

Der Wächter ersetzt das echte `preprocess()` durch `_pre()`. Diese Attrappe behält die erste Zeile. Damit kann sie den in B2 nachgewiesenen Fehler nicht erkennen.

Außerdem werden sämtliche Statistikfunktionen ersetzt. Phase C, Phase D, erneute Läufe mit verändertem Bestand und weitere Schreiber sind nicht abgedeckt.

Für die Health-Verbraucher wird lediglich gezählt, ob der Funktionsaufruf zweimal im Quelltext vorkommt. Die tatsächliche Statusentscheidung wird nicht ausgeführt.

**Kleinste Korrektur:** Das echte `preprocess()` verwenden, einen zustandsbehafteten DB-Ersatz über mehrere Läufe einsetzen und die Gegenbeispiele B1 bis B7 als Regressionstests ergänzen. Beide Health-Verbraucher mit fester Uhr ausführen.

## 3. Geprüft und in Ordnung – BELEGT

### Mathematischer Kern

`shared/sitzungsluecke.py:19–69`

Für zwei vorhandene Downloadkurse \(A,B\) und gespeicherte Zwischenrenditen \(r_i\) gilt

\[
r_B=\ln(B/A)-\sum_i r_i
\]

und folglich

\[
\sum_i r_i+r_B=\ln(B/A).
\]

Ich habe **729 Kombinationen** mit sechs möglichen Zwischensitzungen durchgerechnet. Jede Sitzung war entweder im Download vorhanden, ausschließlich in der DB vorhanden oder vollständig abwesend.

Die größte absolute Abweichung der logarithmischen Gesamtrendite betrug nach Rundung auf acht Nachkommastellen \(1{,}04\cdot10^{-8}\).

Weitere Ergebnisse:

- Mehrere zusammenhängende Lücken funktionieren.
- Wiederholte reguläre Läufe ziehen dieselbe Rendite nicht mehrfach ab, weil beide Schreiber die Ausgangsrendite neu berechnen.
- Wiederauftauchen innerhalb des vollständig geschriebenen Bereichs funktioniert.
- Der ursprüngliche STOXX-Fall ergibt `−0,0015450445` gegenüber der unabhängigen Schlusskursreferenz `−0,0015450329`.

### Bereits falsche oder vorläufige Zwischenrendite

Die Gesamtsumme hält innerhalb eines vollständig begrenzten Abschnitts sogar bei einer falschen gespeicherten Zwischenrendite. Die Tagesverteilung kann erheblich falsch sein.

| Fall | Tatsächliche Rechnung |
|---|---|
| Vorläufiger Kurs 105, endgültig 110, Endkurs 121 | +5 % und +15,2381 % anstelle zweimal +10 % |
| Gespeicherte Mehrtagesrendite +21 %, inzwischen davor wieder +10 % vorhanden, Endkurs 133,10 | +10 %, +21 %, 0 % anstelle dreimal +10 % |

Die Gesamtrenditen betragen korrekt 21 % beziehungsweise 33,1 %. Der Kern kann aus einer einzelnen gespeicherten Rendite deren Herkunft nicht erkennen.

### Börsenkalender

`shared/symbols.py:92–128`  
`shared/exchange_holidays.py:313–327, 468–487, 622–648`

Für den Downloadabschnitt 23. bis 28.12.2026 ergaben sich folgende fehlende Sitzungen.

| Ticker | Kalender | Erkannte Lücken |
|---|---|---|
| BTC-USD | CRYPTO | 24., 25., 26., 27. |
| EURUSD=X | FOREX | 24., 25. |
| NG=F | NYSE | 24. |
| ^VIX | NYSE | 24. |
| ^STOXX50E | EURONEXT | 24. |
| ^GDAXI | XETRA | keine |

Alle zwölf registrierten Futures verwenden NYSE. Der vorhandene Filter verwirft geschlossene NYSE-Tage vor der Renditeberechnung.

**Grenze:** Bereits vorhandene DB-Zeilen an geschlossenen Tagen werden dabei nicht entfernt. Mit einer solchen Feiertagszeile von +10 % und einer anschließenden Zweitagesbewegung von +21 % reproduzierte ich wiederum 33,1 %. Das betrifft mögliche Altbestände.

### Fehlerweitergabe

`shared/sitzungsluecke.py:34–60`  
`scripts/intraday_refresh.py:197–201, 258–285, 294–301`  
`scripts/nightly_refresh.py:139–144, 186–190, 627–631`

Eine geworfene DB-Ausnahme, eine NULL-Rendite und eine nicht endliche Rendite verhindern jeweils den betroffenen Kurs-Upsert. Beide Schreiber behandeln den Fehler auf Tickerebene.

- Nightly markiert die Phase als gescheitert und endet mit Exit 1. Die Health-Auswertung erkennt den Phasenfehler.
- Intraday protokolliert den Tickerfehler. Ein einzelner Fehler bei 229 US-Tickern ergibt aufgrund der bestehenden Toleranz Exit 0.
- Der Intraday-Health-Check wird bei mindestens drei betroffenen Läufen innerhalb von 24 Stunden gelb (`daily_health_check.py:49–52, 124–134`).

Die Aussage „Ticker rot“ trifft damit zu. Ein einzelner Intraday-Fehler macht den Gesamtlauf nicht rot.

### Feiertage, Wochenenden und Montag

Die NYSE-Zählung wurde für alle 365 Tage des Jahres 2026 gegen eine separat vorgegebene Feiertagsliste geprüft. Keine Abweichung.

Bei einem letzten gültigen Stand vom 24.12.2026 ergeben beide Verbraucher:

| Health-Lauf, 05:00 UTC | Fehlende Sitzungen | Status |
|---|---:|---|
| Freitag, 25.12. | 0 | Grün |
| Samstag, 26.12. | 0 | Grün |
| Sonntag, 27.12. | 0 | Grün |
| Montag, 28.12. | 0 | Grün |
| Dienstag, 29.12. | 1 | Gelb |
| Mittwoch, 30.12. | 2 | Rot |

Auch Neujahr und das verlängerte Labor-Day-Wochenende stimmen. Verkürzte Sitzungen zählen korrekt als offene Sitzungen.

Die separate Nightly-Erwartung `erwarteter_nightly_tag()` ergab für sämtliche 365 Prüftage um 05:00 UTC den Vortag, einschließlich Sommerzeitwechsel.

### Weitere Health-Checks und Kalendersperre

- Der Daily Newsletter zählt weiterhin Mo–Fr (`daily_health_check.py:792–816`). Das entspricht seinem tatsächlichen Timer `deploy/systemd/sa-daily-briefing.timer:7`. Kein belegter börsenfeiertagsbedingter Fehlalarm.
- Die Optionsprüfungen verwenden bereits abgeschlossene NYSE-Sitzungen (`daily_health_check.py:482–515, 967–986`).
- Der Nightly-Timer läuft täglich, einschließlich Wochenenden und Feiertagen (`deploy/systemd/sa-nightly.timer:9`). Seine tägliche Überwachung ist daher richtig.
- Eine simulierte Kalenderausnahme führte bei erforderlicher Sitzungszählung in beiden Verbrauchern zu Rot. Bei leerem Zählintervall wird der Kalender überhaupt nicht aufgerufen.
- Die Produktionssperre unterbindet die Schreiber mit Exit 75. Der Health-Check ist ausdrücklich von ihr ausgenommen (`shared/produktionssperre.py:137–149, 356`). Ein dadurch ausgefallener erwarteter Nightly wird weiter als fehlend gemeldet.

## 4. Nicht prüfbar – VERDACHT

| Verdacht | Was zur Entscheidung fehlt |
|---|---|
| Bereits beschädigte Produktionsrenditen durch frühere Nachladungen oder Backfills | Historische `prices`-Zeilen und Schreibprotokolle |
| Gespeicherte Intraday-Renditen werden dauerhaft als endgültig behandelt | Historische Yahoo-Antworten und Kennzeichnung der Kursfinalität |
| Ungeprüfte Kalenderjahre erzeugen falsche Lücken | Verifizierte Sitzungskalender, insbesondere HKEX/KRX ab 2027 |
| DB-Antwort ohne Datenobjekt wird als leerer Bestand gewertet | Tatsächlicher Rückgabevertrag der eingesetzten Supabase-/PostgREST-Version |
| Gleichzeitige Schreiber erzeugen inkonsistente Zwischenstände | Produktionszeitpunkte, Transaktionsgrenzen und Laufprotokolle |

Zum vorletzten Punkt ist der Codepfad eindeutig. `shared/sitzungsluecke.py:37–39` wandelt `.data=None` durch `or []` in eine leere Trefferliste um. Mit dieser simulierten Antwort schrieben beide Schreiber erfolgreich 33,1 % statt 21 %. Ob der produktive Client diesen Zustand tatsächlich liefern kann, lässt sich offline nicht feststellen.

Auch bei ungeprüften Kalenderjahren erfolgt keine Sperre anhand von `kalender_status()`. Für `^HSI` und `^KS11` wurden im Februar 2027 trotz Status `ungeprueft` Sitzungen berechnet. Die tatsächliche Richtigkeit dieser Tage ist damit nicht belegt.

**Freigabeempfehlung:** Zuerst B1 bis B5 beheben und mit zustandsbehafteten Regressionstests absichern. Anschließend die Datumsvalidierung und NULL-Behandlung ergänzen. Die Subtraktionsformel selbst kann erhalten bleiben.