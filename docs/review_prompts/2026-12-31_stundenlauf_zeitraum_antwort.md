# Review – Stundenlauf mit 10 statt 5 Tagen

**Der Wechsel auf `10d` behebt die beiden gemessenen Fehler unter den beschriebenen Bedingungen.** Das größere Schreibfenster eröffnet allerdings einen dauerhaften Datenfehler, den der Nightly bisher noch korrigieren konnte.

Geprüft habe ich den Diff gegen `HEAD`, die beteiligten Produktionspfade, die Aufrufer und die neuen Prüfungen. Ausschließlich lesend, ohne Python, Node, Datenbankzugriff oder Live-Abrufe.

## 1. Befunde nach Schwere

### P1 – Geänderter Schluss neben alter Rendite kann dauerhaft bestehen bleiben

`scripts/intraday_refresh.py:143,175–190`  
`shared/supabase_client.py:177–198`  
`scripts/nightly_refresh.py:100–106,225–244`

Die erste Zeile des Downloads hat wegen `shift(1)` keine Rendite. Trotzdem schreibt der Stundenlauf ihren Schlusskurs. Der nach Spaltensätzen gruppierte Upsert erhält die bisherige Rendite.

Das bisherige Problem verschiebt sich damit an den Anfang des längeren Downloads. Entscheidend ist, dass dieser jetzt außerhalb des siebentägigen Schreibfensters des Nightly liegen kann.

**Gegenbeispiel** am 31.12. mit einem Download, dessen erste verfügbare Zeile der 21.12. ist.

| Datum | Bisheriger Schluss | Neuer Schluss | Gespeicherte Log-Rendite nach dem Lauf |
|---|---:|---:|---:|
| 18.12. | 100 | außerhalb | unverändert |
| 21.12. | 102 | 103 | ln(102/100) |
| 22.12. | 104 | 104 | ln(104/103) |

Die zusammengesetzte Rendite beträgt jetzt rund **+2,99 % statt +4,00 %**.

- `5d` hätte diese beiden historischen Zeilen nicht angefasst.
- Der Nightly schreibt am 31.12. erst ab dem 24.12.
- Phase D sucht ausschließlich NULL-Renditen. Die falsche Rendite ist bereits befüllt.
- Der nächste Stundenlauf kann mit einer noch späteren ersten Zeile beginnen.

Damit gibt es keinen garantierten automatischen Reparaturweg.

**Auflage:** Downloadfenster und Schreibfenster trennen. Die zusätzlichen Zeilen als Rechenvorlauf nutzen. Nur Zeilen mit berechenbarer Rendite innerhalb eines festgelegten Schreibfensters aktualisieren. Die erste Zeile darf auch bei einer verkürzten Yahoo-Antwort keinen bestehenden Schluss überschreiben.

Das bloße Überspringen der ersten Zeile reicht bei einer echten Kurskorrektur außerhalb des Schreibfensters allerdings nicht aus, wenn die nächste Rendite anschließend gegen den korrigierten, aber nicht gespeicherten Schluss gerechnet wird. Diese Grenze braucht einen eigenen Test und eine ausdrückliche Regel.

### P2 – Eine ältere Lücke kann den gesamten aktuellen Stundenlauf blockieren

`scripts/intraday_refresh.py:147`  
`shared/sitzungsluecke.py:48–79`  
`scripts/nightly_refresh.py:100–106`

Der Stundenlauf ruft `bereinige(ticker, df)` ohne `relevant` auf. Damit bewertet er jede Lücke des vergrößerten Downloads.

**Gegenbeispiel:** Der Download enthält den 21. und 23.12., der 22.12. fehlt bei Yahoo und steht mit `log_return = NULL` in der Datenbank. Die Kurse vom 28. bis 31.12. sind vollständig.

- `5d` hätte die aktuellen Kurse aktualisiert.
- `10d` löst in `abzuege` einen `ValueError` aus.
- Der gesamte Ticker bleibt ohne Aktualisierung.

Der Fehler wird korrekt als Fehlschlag gemeldet. Die Verfügbarkeit verschlechtert sich dennoch. Genau diese Fehlerklasse wurde beim Nightly bereits als B7 behandelt.

**Auflage:** Bei getrenntem Schreibfenster auch `relevant` entsprechend setzen. Eine unbekannte Rendite innerhalb des tatsächlich benötigten Bereichs muss weiterhin den Schreibvorgang verhindern.

### P2 – Der neue `ValueError` bricht einen dokumentierten Aufruf

`shared/yahoo_downloader.py:24,295–298`  
`scripts/ml/regime_clustering.py:16,55,369–370,384`  
`shared/data.py:123–129`

Es gibt mindestens einen konkreten Gegenbeleg zur Annahme, alle bisherigen Aufrufer verwendeten ausschließlich gültige Zeiträume.

In `regime_clustering.py:16` steht das Aufrufbeispiel:

```text
py -3.14 scripts/ml/regime_clustering.py --ticker QQQ --period 15y
```

`15y` fehlt in `_VALID_PERIODS`. Der Parameter wird ungeprüft weitergereicht. Dieser dokumentierte Aufruf endet künftig mit `ValueError`. Auch die CLI-Hilfe erwähnt `20y`.

Außerdem behandelt `shared.data.download_data` den Zeitraum `20y` ausdrücklich als möglichen Supabase-Zeitraum. Scheitert der Supabase-Pfad, wird `20y` an den Yahoo-Downloader weitergereicht und dort abgelehnt.

Bei den festen Zeiträumen der regulären Batch-Jobs habe ich keinen weiteren ungültigen Wert gefunden. Insbesondere sind die dynamisch ausgewählten Zeiträume in `fix_missing_days.py:97–111` gültig.

**Empfehlung:** `ValueError` beibehalten. Das frühere stille Ausweichen auf `range=max` war gefährlich. Die dokumentierten Aufrufer und die zulässigen CLI-Parameter anpassen. Falls tatsächlich 15 oder 20 Jahre benötigt werden, einen unterstützten Tagesdatenabruf mit anschließendem Datumsfilter verwenden.

### P2 – Der neue Futures-Test verarbeitet eine Devisenkerze

`scripts/verify_sitzungsluecke.py:604–612,638–646`  
`scripts/verify_devisen_datum.py:32–40`  
`shared/yahoo_downloader.py:250–253`

Die gestellte Antwort für `GC=F` entsteht durch:

```python
return antwort(KERZEN_FX, symbol=ticker)
```

Der Standardwert von `antwort` lautet `art="CURRENCY"`. Damit wird Gold im Test durch `_devisen_tage` verarbeitet. Der Schluss des 30.12. entsteht aus der Eröffnung des 31.12.

Der Test weist den Wechsel des angeforderten Zeitraums nach. Den tatsächlichen Futures-Verarbeitungspfad deckt er nicht ab.

**Gegenbeispiel:** Eine Änderung, die ausschließlich Antworten mit `instrumentType == "FUTURE"` verwirft, ließe diesen Test grün.

Hinzu kommt, dass `intraday()` in Zeile 497 immer die Gruppe `"eu"` übergibt. Produktiv laufen Gold unter `"us"` und EURUSD unter `"fx"`. Gegenwärtig beeinflusst `group_name` die Berechnung nicht. Eine spätere gruppenabhängige Zeitraumwahl könnte jedoch unbemerkt am Wächter vorbeigehen.

**Auflage:** Eigene Futures-Antwort mit `art="FUTURE"`, unterschiedlichen Eröffnungs- und Schlusskursen und tatsächlicher Gruppe. Schluss und Rendite numerisch prüfen.

### P2 – Die beiden 5d-Mutationen akzeptieren auch eine abgefangene Ausnahme

`scripts/verify_sitzungsluecke.py:630–653`  
`scripts/intraday_refresh.py:199–201`

Die Mutationen verlangen lediglich:

```python
not zeitraum_fx()
not zeitraum_futures()
```

Beide Hilfsfunktionen liefern auch dann `False`, wenn `refresh_tickers` eine Ausnahme abgefangen und den Ticker als Fehler gemeldet hat.

**Konkreter Rückbau, der grün bliebe:** `"5d"` aus `_VALID_PERIODS` entfernen. Die beiden regulären `10d`-Prüfungen bestehen weiterhin. Beide Mutationen enden mit abgefangenem `ValueError` und gelten trotzdem als erfolgreich erkannt.

Damit beweisen die Mutationen nicht mehr die ursprünglich gemessenen Fehler.

**Auflage:** Die erwarteten Ergebnisse des alten Verhaltens ausdrücklich prüfen.

- Devisen mit `5d` müssen einen erfolgreichen Abruf und Schreibvorgang ergeben, mit geändertem Schluss und unveränderter alter Rendite im bisherigen Produktionspfad.
- Futures mit `5d` müssen tatsächlich die gestellte leere HTTP-Antwort durchlaufen und ohne geschriebene Zeilen scheitern.
- In beiden Fällen muss der protokollierte Abruf tatsächlich `range=5d` enthalten.

Nach einer Korrektur des Schreibfensters ist für den Devisenfall entsprechend zu prüfen, dass die notwendige Aktualisierung mit `5d` ausbleibt.

## 2. Weitere Prüfung des größeren Fensters

| Bereich | Bewertung |
|---|---|
| Lückenregel | Die Rechnung selbst bleibt korrekt, sofern die gespeicherten Lückenrenditen stimmen. Die größere Reichweite kann zusätzliche Fehler auslösen, siehe P2. |
| Erste Zeile | Dauerhafte Inkonsistenz möglich, siehe P1. |
| Dividende und Split | Innerhalb eines Downloads werden die Renditen aus derselben Kursbasis gerechnet. An der Grenze zum unveränderten Bestand kann sich die Kursbasis verschieben. |
| EZB-Ersatzkurse | Keine unmittelbare Verschlechterung für den aktuellen Lauf. Alle derzeit hinterlegten Ersatzdaten liegen zwischen 2008 und 2022. |
| Geschlossene Tage | Die bestehende Filterung erfolgt weiterhin vor der Renditeberechnung. Sie gilt ausschließlich für die entsprechend konfigurierten Börsen. |
| Nightly | Sein siebentägiges Schreibfenster deckt das neue Stundenfenster nicht vollständig ab. Phase D repariert keine falschen, bereits befüllten Renditen. |

### Besonderheit bei Dividenden und Splits

`shared/yahoo_downloader.py:216–236` verwendet, sofern vorhanden, den adjustierten Schluss und skaliert Open, High und Low mit dem Adjustierungsfaktor.

Eine einheitliche rückwirkende Halbierung aller heruntergeladenen Kurse bei einem 2:1-Split verändert die Renditen innerhalb dieses Downloads nicht. Auch die gespeicherte Rendite der ersten Zeile kann in diesem Fall weiterhin korrekt sein.

Der Übergang zum älteren Datenbankbestand kann jedoch einen künstlichen Kurssprung zeigen. Das größere Fenster verschiebt diese Grenze weiter zurück. Eine allgemeine Reparatur historischer Kursbasen leistet diese Änderung nicht.

### Besonderheit bei den EZB-Ersatzkursen

`shared/yahoo_downloader.py:101–110,185` berücksichtigt die Ersatzwerte vor der Schlussbildung. Der Stundenlauf schreibt allerdings immer `source="yahoo"` (`scripts/intraday_refresh.py:176`).

Bei den aktuell hinterlegten Ersatzdaten ist dies für `10d` ohne praktische Auswirkung. Bei einem zukünftigen aktuellen EZB-Ersatz würde die Quellenkennzeichnung überschrieben. Das ist ein bereits bestehendes Problem.

## 3. Was die neuen Prüfungen tatsächlich nachweisen

Positiv ist, dass `ECHTER_DOWNLOAD` vor dem Ersetzen des Downloaders gesichert wird und die neuen Prüfungen den echten `refresh_tickers`, den echten Downloader und den echten Parser verbinden.

Auch der Sollwert für den 28.12. ist unabhängig nachvollziehbar. Da der FOREX-Kalender den 25.12. als Wochentag behandelt, entfällt die Kerze vom 24.12. im gestellten Download mangels direkter Folgeeröffnung. Die gespeicherte Rendite vom 24.12. wird durch `bereinige` abgezogen.

Damit ergibt sich rechnerisch:

\[
\ln(1{,}031/1{,}020)-\ln(1{,}025/1{,}020)
=\ln(1{,}031/1{,}025)
\]

Der Devisentest prüft somit tatsächlich das Zusammenspiel aus längerem Abruf, Parser, Lückenregel und neuer Rendite.

| Rückbau | Erwartete Wirkung im neuen Wächter |
|---|---|
| `ZEITRAUM` wieder auf `5d` | Rot |
| `10d` aus `_VALID_PERIODS` entfernen | Rot |
| Unbekannten Zeitraum wieder auf `max` setzen | Rot |
| Bereinigung der Weihnachtslücke entfernen | Rot |
| `5d` aus `_VALID_PERIODS` entfernen | **Grün** |
| Echte Futures-Antworten verwerfen | **Grün** |
| Nur für die produktiven Gruppen `us` und `fx` wieder `5d` verwenden | **Grün** |
| Erste historische Zeile mit korrigiertem Schluss und alter Rendite überschreiben | **Grün** |
| Ältere NULL-Lücke außerhalb des gewünschten Schreibfensters blockiert den Ticker | **Grün** |

Diese Bewertungen sind aus dem Kontrollfluss hergeleitet. Ich habe keine Mutation ausgeführt.

## 4. Bedingungen für die Freigabe

1. **Download und Schreiben trennen.** `10d` als Rechenvorlauf beibehalten, die Änderungen am historischen Bestand begrenzen und die Renditekonsistenz an der Fenstergrenze sichern.
2. **Lückenprüfung begrenzen.** Nur Lücken berücksichtigen, die für die tatsächlich geschriebenen Renditen relevant sind.
3. **Wächter ergänzen.** Historische Schlusskorrektur außerhalb des Nightly-Fensters, ältere NULL-Lücke, echte Futures-Metadaten und produktive Gruppen aufnehmen.
4. **Mutationen verschärfen.** Den tatsächlichen `5d`-Abruf und das jeweilige fachliche Fehlerbild verlangen.
5. **Aufrufer bereinigen.** Das dokumentierte `15y`-Beispiel und den `20y`-Fallback klären. Den neuen `ValueError` erhalten.

Der fachliche Anlass für `10d` ist überzeugend. Der entscheidende Einwand betrifft die Ausweitung des Schreibbereichs über die Reichweite der automatischen Korrektur hinaus.

**NICHT FREIGEGEBEN**
