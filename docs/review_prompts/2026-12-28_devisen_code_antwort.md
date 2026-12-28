# 1. Urteil — KEINE FREIGABE

Die Londoner Datumszuordnung funktioniert bei vollständigen, korrekt gekennzeichneten Yahoo-Antworten. Die Umstellung auf die nächste Eröffnung hat jedoch reproduzierbare Fehler bei Datenlücken. **Ein bereits richtiger Schlusskurs kann überschrieben werden, eine positive Tagesrendite kann negativ werden und der Lauf trotzdem Erfolg melden.**

Auch die abgeschlossene Produktionsreparatur kann ich anhand des Rückleseverfahrens allein nicht freigeben. Es gibt Fehler, die ausdrücklich mit „0 Abweichungen“ enden.

Geprüft wurden beide Commits einschließlich `684bbed`, der aktuelle Quellstand und die relevanten Aufrufer. Alle Rechnungen liefen ausschließlich im Speicher mit der vorgegebenen Python-Umgebung. Keine Netzwerk- oder Datenbankzugriffe, keine Dateien angelegt, keine Mutationstests gestartet.

# 2. Befunde nach Schwere

## BELEGT — nachgerechnet oder durch eindeutigen Codepfad nachgewiesen

### A1 · HOCH — Fehlende Kerze verschiebt den Schluss auf den falschen Handelstag

**Fundstellen:** `shared/yahoo_downloader.py:146–152,169–171,196–204`, `shared/sitzungsluecke.py:48–70`, `scripts/intraday_refresh.py:137–142,166–186`.

Der Parser entfernt Zeilen ohne `Close` bereits vor der Devisenkorrektur. Anschließend verwendet `shift(-1)` die nächste verbliebene Eröffnung, unabhängig vom Abstand der Handelstage.

Nachgerechnet für EURUSD im Dezember 2026:

| Datum | Yahoo Open | Yahoo Close | Richtiger Schluss | Parser |
|---|---:|---:|---:|---:|
| Fr 04.12. | 0,99 | 0,99 | 1,00 | 1,00 |
| Mo 07.12. | 1,00 | 1,00 | 1,01 | **1,03** |
| Di 08.12. | 1,01 | `None` | 1,03 | entfällt |
| Mi 09.12. | 1,03 | 1,03 | 1,05 | 1,05 |
| Do 10.12. | 1,05 | 1,05 | unbekannt | entfällt |

Die Eröffnung vom Dienstag ist vorhanden und wird trotzdem weggeworfen. Dasselbe passiert bei vorhandenem Rohschluss und `adjclose=None` für Dienstag.

Mit bereits korrektem Dienstag in der simulierten Datenbank ergab der echte Intraday-Schreibpfad:

| Datum | Soll `log_return` | Geschrieben |
|---|---:|---:|
| Montag | 0,00995033 | **0,02955880** |
| Dienstag | 0,01960847 | 0,01960847, unverändert |
| Mittwoch | 0,01923136 | **−0,00037711** |

`refresh_tickers()` meldete `(1, [])`.

Der Lückenabzug funktioniert algebraisch für seine ursprüngliche Aufgabe. Hier wird die Bewegung des Dienstags aber bereits dem Montag zugeschlagen. Der anschließende Abzug verfälscht den Mittwoch.

Fehlt die gesamte Dienstagskerze, entsteht derselbe falsche Montagsschluss.

**Kleinste Korrektur:** Devisen vor dem allgemeinen `dropna(Close)` verarbeiten. Eine Eröffnung ausschließlich dem unmittelbar vorhergehenden FOREX-Handelstag zuordnen. Bei fehlender Folgeeröffnung keinen späteren Kurs vorziehen. Betroffene Bestandstage gezielt nachladen oder als ungeklärt melden.

### A2 · HOCH — Vorläufige Schlüsse können dauerhaft im Bestand bleiben

**Fundstellen:** `shared/yahoo_downloader.py:143–152`, `scripts/intraday_refresh.py:122–128`, `scripts/nightly_refresh.py:95–108,243–269,439–467`.

Bei `Open=None` wird der Schluss der vorangehenden Kerze ebenfalls `NaN`. Diese Kerze entfällt. Ein vorhandener vorläufiger Datenbankkurs bleibt dadurch bestehen.

Ich habe mehrere aufeinanderfolgende Nightly-Läufe mit den echten Funktionen `refresh_ticker_data()` und `health_check()` und einer Speichertabelle nachgestellt.

- Montag 07.12. vorläufig gespeichert mit 1,045.
- Tatsächliche Dienstagseröffnung 1,05, zunächst durchgehend `None`.
- Dienstagsschluss 1,06.
- Ab Dienstag 15.12. liefert Yahoo wieder die vollständige Historie.

Am 15.12. beginnt das siebentägige Schreibfenster am 08.12. Der Montag liegt bereits außerhalb.

| Ergebnis am 15.12. | Wert |
|---|---:|
| Gespeicherter Montagsschluss | **1,045** |
| Endgültiger Montagsschluss | 1,05 |
| Geschriebene Dienstagsrendite | 0,00947874 |
| Passend zum gespeicherten Montagsschluss | 0,01425202 |

Der Health-Check meldete in allen simulierten Läufen vollständige Ticker. Der 14-Tage-Backfill greift ebenfalls nicht, weil die vorhandenen Renditen keine NULL-Werte sind.

**Kleinste Korrektur:** Vorläufige und endgültige Devisenschlüsse unterscheidbar speichern. Offene Schlussbestätigungen unabhängig vom regulären Siebentagefenster nacharbeiten und die zugehörigen Folgerenditen mitprüfen. Ein längeres festes Fenster allein garantiert die Korrektur nicht.

### A3 · HOCH — Reparatur lässt die erste Folgerendite unter Umständen falsch stehen

**Fundstellen:** `scripts/devisen_datum_plan.py:40–50,62–77,124–125,142–145,204`.

Der Plan verändert den letzten Schluss vor dem Stichtag und lässt die erste Zeile danach vollständig unberührt. Die Behauptung in Zeile 74 setzt voraus, dass deren bisheriger Bezugskurs unverändert richtig bleibt.

Gegenbeispiel passend zum Reparaturdatum:

| Datum | Alter Schluss | Neuer Schluss |
|---|---:|---:|
| Fr 25.12. | 1,010 | 1,020 |
| So 27.12. | 1,015 | gelöscht |
| Mo 28.12. | 1,030 | 1,030 |

Stichtag 27.12.2026.

- Montag bisher `ln(1,030 / 1,015)` = **0,01467019**
- Montag richtig `ln(1,030 / 1,020)` = **0,00975617**

Die unveränderte Funktion `uebertrage()` meldete in der Simulation **0 Abweichungen beim Rücklesen**. Die falsche Montagsrendite blieb stehen.

Ein späterer vollständiger Stundenlauf kann das korrigieren. Ob das heute tatsächlich geschehen ist, ist offen.

**Kleinste Korrektur:** Erste Folgezeile samt bisheriger Rendite sichern und ihre Rendite gegen den neuen letzten Schluss berechnen. Alternativ einen verbindlichen anschließenden Refresh mit Prüfung genau dieser Übergangsrendite durchführen. Den Rückweg entsprechend berücksichtigen.

### A4 · HOCH — Gleichzeitiger Stundenlauf kann unbemerkt überschrieben werden

**Fundstellen:** `scripts/devisen_datum_plan.py:121–145,225–228`, `scripts/intraday_refresh.py:304–309`, `shared/produktionssperre.py:157–180`.

Beide Prozesse nehmen `LOCK_SH`. Damit dürfen sie gleichzeitig laufen.

Der Reparaturplan liest zunächst alle Ticker, prüft sie und schreibt danach auf Grundlage dieses früheren Zustands. Zwischen Prüfung und Upsert gibt es keinen erneuten Vergleich mit dem tatsächlichen Bestand.

Nachgestellte Reihenfolge:

1. Vorprüfung akzeptiert alten Freitagsschluss 1,010.
2. Stundenlauf aktualisiert ihn auf 1,025.
3. Reparatur schreibt ihren gespeicherten Zielwert 1,020.
4. Rücklesen ergibt **0 Abweichungen**.

Der zwischenzeitlich geschriebene Wert 1,025 ist verloren.

Zusätzlich begrenzt Zeile 142 das Rücklesen auf `max(max(b), max(ist))`. Eine während des Schreibens hinzugekommene Zeile innerhalb des Planzeitraums, aber hinter diesem Maximum, blieb in einer zweiten Simulation ebenfalls unentdeckt.

**Kleinste Korrektur:** Reparatur und Rückweg gegenüber allen konkurrierenden Kursschreibern exklusiv sperren. Den gesamten Zeitraum bis `p["bis"]` nachprüfen. Bei Nutzung des vorhandenen Sperrmechanismus muss die Exklusivität mit dessen Wiedereintritt und Schreibschutz abgestimmt werden.

### A5 · HOCH — Kursähnlichkeit kann echte Handelstage löschen

**Fundstellen:** `scripts/devisen_datum_plan.py:44–60`.

Die Entscheidung, ob eine fehlende Yahoo-Sitzung eine verschobene Altzeile ist, hängt allein von der Kursnähe zur folgenden Eröffnung oder zum folgenden Schluss ab. Die Toleranz beträgt 0,01 %.

Gegenbeispiel im **Winter**:

- Dienstag 08.12.2026 ist ein echter gespeicherter Handelstag mit Schluss 1,01005.
- Yahoo liefert den Dienstag aktuell nicht.
- Mittwoch eröffnet mit 1,01000.

Die relative Differenz beträgt rund 0,00495 %. `plane()` nimmt den Dienstag in `loeschen` auf.

Im Winter gibt es in diesem Beispiel gar keine sommerzeitbedingte UTC-Datumsverschiebung.

Auch am linken Rand kann eine echte Vorzeile verschwinden. Bei erstem Yahoo-Tag Dienstag mit Open 1,00 und gespeichertem Montagsschluss 1,00 löscht `plane()` den Montag und setzt die Dienstagsrendite auf `None`.

**Kleinste Korrektur:** Eine Löschung nur bei nachweisbarer zeitlicher Verschiebung zulassen. Die bloße Kursähnlichkeit reicht nicht. Unklare Wochentage im Plan separat ausweisen und bis zur Klärung erhalten.

### A6 · MITTEL — Erste Intraday-Zeile erhält neuen Kurs mit alter Rendite

**Fundstellen:** `scripts/intraday_refresh.py:137–142,166–186`, `shared/supabase_client.py:177–196`.

Die erste Zeile des Downloads hat wegen `shift(1)` keine berechnete Rendite. Der Schreiber sendet ihren Schluss trotzdem. Der gruppierte Upsert erhält die bisherige Rendite.

Nachgerechnet:

- Vorheriger Datenbankschluss 1,00.
- Erster Fenstertag bisher 1,01 mit Rendite 0,00995033.
- Korrigierter Schluss dieses Tages 1,02.

Nach dem Stundenlauf steht in der Speichertabelle:

| Feld | Ist | Soll |
|---|---:|---:|
| `close` | 1,02 | 1,02 |
| `log_return` | **0,00995033** | 0,01980263 |

Der Lauf meldet Erfolg. Bei einer neu eingefügten ersten Zeile fehlt die Rendite zunächst ganz.

**Kleinste Korrektur:** Einen zusätzlichen Vorgängertag als Rechenbasis laden oder den ersten Downloadtag ausschließlich als Anker verwenden. Bei notwendiger Korrektur dieses Tages dessen Vorgängerschluss berücksichtigen.

Der Nightly vermeidet diesen konkreten Fehler bei vollständiger Historie durch die Berechnung vor dem Abschneiden des Schreibfensters. A2 bleibt bestehen.

### A7 · MITTEL — Vorläufiger Freitag erscheint am Wochenende als abgeschlossener Kurs

**Fundstellen:** `shared/yahoo_downloader.py:142–152`, `scripts/nightly_refresh.py:108–138`, `shared/drawdown.py:61–64,238–250`, `landing/js/drawdown-compute.js:47–49,185–189`.

Eine letzte Freitagskerze mit Mitternachtsstempel entfällt am Wochenende, solange die Montagseröffnung fehlt. Der vorher gespeicherte Freitagsstand wird dabei weder gelöscht noch als vorläufig gekennzeichnet.

Nachgestellter Verlauf:

| Abruf | Freitagskurs im Bestand | Drawdown-Status |
|---|---:|---|
| Freitagabend | 0,98 | vorläufiger Kurs |
| Samstag | 0,98 | `ok`, −2 % |
| Sonntag | 0,98 | `ok`, −2 % |
| Montag nach Eröffnung 1,01 | 1,01 | `ok`, 0 % |

Der Donnerstagsschluss war 1,00. Der Python-Drawdown wurde mit den simulierten Bestandszeilen tatsächlich berechnet. Der JS-Zwilling verwendet dieselbe Stichtagsregel.

Der Befund betrifft die fehlende Unterscheidung zwischen vorläufigem und abgeschlossenem Kurs. Die bewusst beschlossene Einbeziehung der Bewegung bis Montag bleibt unbeanstandet.

**Kleinste Korrektur:** Für Auswertungen abgeschlossener Sitzungen nur bestätigte FX-Schlüsse verwenden oder den vorläufigen Stand kenntlich machen.

### A8 · MITTEL — EZB-Ersatz und Quellenangabe können auseinanderlaufen

**Fundstellen:** `shared/yahoo_downloader.py:101–121,146–149`, `scripts/devisen_datum_plan.py:38–40,71`, `scripts/backfill_new_ticker.py:94–101,122–153`, `scripts/check_db_completeness.py:651–658`.

Der Ersatz enthält zwei Datumsangaben. `_devisen_ersatz()` verwendet nur das Datum der fehlerhaften Kerze. `plane()` verwendet für die Quellenangabe nur das Datum des ersetzten Schlusses.

Zwei nachgerechnete Fälle für EURUSD:

| Eingabe | Ergebnis |
|---|---|
| 05.12.2008 fehlt, 08.12. vorhanden | **04.12. erhält 1,2665 mit `source=yahoo`** |
| 05.12. vorhanden, 08.12. fehlt, 09.12. eröffnet mit 1,29 | **05.12. erhält 1,29 mit `source=ezb`** |

Im zweiten Fall wurde der hinterlegte EZB-Kurs 1,2665 überhaupt nicht verwendet.

Unabhängig davon schreibt ein späterer Voll-Backfill über `backfill_new_ticker.py` alle vorhandenen Zeilen erneut mit `source="yahoo"`. Dieser Pfad ist auch über die Reparatur veralteter Ticker erreichbar. Die EZB-Kennzeichnung geht dabei verloren.

**Kleinste Korrektur:** Den Ersatz direkt dem vorgesehenen Schlussdatum zuordnen und die tatsächlich verwendete Quelle aus der gemeinsamen Berechnung an sämtliche Schreiber weiterreichen.

### A9 · MITTEL — Ersetzte Eröffnung kann außerhalb von Hoch und Tief liegen

**Fundstellen:** `shared/yahoo_downloader.py:113–121,153–154`.

Für die Ersatzkerze EURUSD vom 08.12.2008 habe ich folgende synthetische Eingabe verwendet:

- Open 1,2800
- High 1,2850
- Low 1,2750
- nächste Eröffnung 1,2900

Nach der Ersetzung entsteht:

| Open | High | Low | Close |
|---:|---:|---:|---:|
| **1,2665** | 1,2900 | **1,2750** | 1,2900 |

Damit gilt `Open < Low`. Der alte Tiefstkurs liegt innerhalb der 2-%-Toleranz und bleibt stehen. Die abschließende Erweiterung berücksichtigt ausschließlich den Schluss.

Bei fehlendem Hoch und Tief entsteht derselbe Grundfehler auch ohne Ersatz. Open 1,02 und Schluss 1,01 ergaben High = Low = 1,01.

**Kleinste Korrektur:** Bei der Bereichsprüfung sowohl Open als auch Close berücksichtigen. Unbekannte Hochs und Tiefs gegebenenfalls als unbekannt erhalten.

### A10 · MITTEL — Fehlende Yahoo-Metadaten umgehen die gesamte Korrektur

**Fundstellen:** `shared/yahoo_downloader.py:79–95,202–205,249–256`, `shared/exchange_holidays.py:625–642`.

Der Parser erkennt Devisentageskerzen ausschließlich durch zwei Felder der Antwort. Der angeforderte Ticker und das angeforderte Intervall werden ihm nicht mitgegeben.

Gegenbeispiel mit `instrumentType="CURRENCY"` und fehlender `dataGranularity`:

| UTC-Stempel | Erwartetes Londoner Datum | Parser |
|---|---|---|
| 05.07.2026 23:00 | Montag 06.07. | **Sonntag 05.07.** |
| 06.07.2026 23:00 | Dienstag 07.07. | **Montag 06.07.** |

Auch die Schlusskorrektur entfällt. Der nachgelagerte Schließungstagsfilter verwirft ausschließlich NYSE-Schließungstage.

**Kleinste Korrektur:** Für angeforderte `=X`-Tagesdaten die Metadaten verbindlich prüfen. Bei fehlender oder widersprüchlicher Klassifikation den Abruf als Fehler behandeln.

Dass Yahoo solche Antworten tatsächlich liefert, ist nicht nachgewiesen.

### A11 · MITTEL — Weitere Reparaturskripte können Renditen an Lücken beschädigen

**Fundstellen:** `scripts/fix_missing_days.py:111–142,155–158`, `scripts/nightly_refresh.py:439–467`, `scripts/backfill_new_ticker.py:100–101,136–153`.

`fix_missing_days.py` fügt fehlende Tage mit `log_return=None` ein und korrigiert die bereits vorhandene Folgerendite nicht.

Beispiel mit Schlüssen Montag 1,01, Dienstag 1,03, Mittwoch 1,05:

- Ohne Dienstag trägt Mittwoch die Mehrtagesrendite `ln(1,05/1,01)` = 0,03883983.
- Dienstag wird nachgetragen.
- Wird anschließend nur dessen NULL-Rendite ergänzt, kommen weitere 0,01960847 hinzu.

Die Summe beträgt dann **0,05844830 statt 0,03883983**.

Ein vollständiger späterer Refresh beider Tage kann das korrigieren. Bei historischen Lücken liegt dieser außerhalb des regulären Fensters.

Der Voll-Backfill berechnet seinerseits sämtliche Renditen nur aus dem Download. Für bereits vorhandene Datenbanktage, die dort fehlen, verwendet er keine `sitzungsluecke`-Bereinigung.

**Kleinste Korrektur:** Beim Einfügen einer historischen Sitzung die Rendite dieser und der unmittelbar folgenden Bestandszeile gemeinsam korrigieren. Voll-Backfills gegen die vorhandenen Sitzungen abgleichen.

### A12 · MITTEL — Der Wächter bleibt bei wesentlichen echten Fehlern grün

**Fundstellen:** `scripts/verify_devisen_datum.py:32–41,48–101,104–138,199–285,288–315`, `scripts/verify_sitzungsluecke.py:70–79,119–145`.

Die unveränderten, rein lesenden Prüffunktionen `pruefe()` und `pruefe_plan()` lieferten beide `[]`. Die oben nachgerechneten Fehler sind im selben Quellstand vorhanden.

Die konkreten Prüflücken:

- Keine Parserfälle mit fehlendem Open, Close oder `adjclose`.
- Keine echte innere FX-Handelstagslücke zwischen zwei Yahoo-Kerzen.
- Keine Prüfung der Übergangsrendite nach dem Reparaturstichtag. Zeilen 134–137 verlangen lediglich, dass spätere Zeilen unangetastet bleiben.
- Keine Prüfung der gesamten EZB-Zuordnung einschließlich `source`.
- Kein gemeinsamer Durchlauf von Yahoo-JSON über den Parser und die realen Refresh-Schreiber bis zur resultierenden Tabelle.
- Keine konkurrierende Änderung zwischen Vorprüfung und Schreiben.

Der ergänzte Test in `684bbed` prüft `_anwenden()` mit 1.300 Zeilen und einem simulierten Verbindungsabbruch. Das ist eine sinnvolle Verbesserung. Seine Zielzeilen werden aber künstlich vorgegeben. Der Test kann deshalb einen sachlich falschen Reparaturplan nicht erkennen.

Auch der separate Sitzungswächter ersetzt den Yahoo-Downloader durch bereits fertige DataFrames. Er trifft den Fehler vor der Renditeberechnung nicht.

**Kleinste Korrektur:** Die Gegenbeispiele A1–A6 als durchgehende Tests mit unabhängigen Sollwerten aufnehmen. Insbesondere jede einzelne Rendite gegen ihren korrekten Bezug prüfen. Die Summe aller Renditen allein reicht nicht.

# 3. Geprüft und in Ordnung

## Zeitliche Zuordnung

Unter der vorausgesetzten Yahoo-Stempelkonvention ergeben die nachgerechneten Fälle folgendes Verhalten:

| Abruf beziehungsweise letzte Kerze | Verhalten |
|---|---|
| Werktags mittags | Laufender Kurs bleibt erhalten |
| Werktags abends | Laufender Kurs bleibt erhalten |
| Exakt 00:00 London | Neue Kerze liefert den vorherigen Schluss und entfällt selbst |
| 00:01 London | Neue laufende Kerze bleibt erhalten |
| Samstag | Samstagskerze wird verworfen |
| Sonntag vor Londoner Mitternacht | Sonntagskerze wird verworfen |
| Montag früh | Montagseröffnung liefert den Freitagsschluss |
| Sommerzeitbeginn 29.03.2026, 23:00 UTC | Korrekt Montag 30.03., 00:00 London |
| Sommerzeitende 26.10.2026, 00:00 UTC | Korrekt Montag 26.10., 00:00 London |

Belegt durch `shared/yahoo_downloader.py:136–152` und eigene Parserrechnungen.

## Reguläre Refresh-Fenster

- Intraday fordert `5d` an, werktags im FX-Fenster 06:00–20:00 UTC. Der Timer läuft jeweils um Minute 17, regulär also 06:17 bis 19:17 UTC.
- Nightly lädt `max`, berechnet die Renditen vor dem Abschneiden und schreibt ab heute minus sieben Kalendertagen.
- Nightly startet um 16:45 New Yorker Zeit, entsprechend 20:45 beziehungsweise 21:45 UTC.

Fundstellen: `scripts/intraday_refresh.py:69–73,95–105,122`, `scripts/nightly_refresh.py:77–108`, `deploy/systemd/sa-intraday.timer:5`, `deploy/systemd/sa-nightly.timer:5–13`.

**Bei lückenloser Versorgung reichen die Fenster für die reguläre nachträgliche Bestätigung aus.** Der erste erfolgreiche Montagsabruf kann den Freitag endgültig stellen. Eine Garantie bei verspäteten oder fehlenden Kursen besteht wegen A2 nicht.

## Abrufwege und Instrumente

- Genau elf FOREX-Ticker aus `get_all_tickers()` ermittelt. Alle elf sind auch als FX für Intraday registriert.
- Der Stooq-Ersatz enthält keinen dieser Ticker. `shared/yahoo_downloader.py:28–39,261–275`.
- Intraday, Nightly, dessen Nachladefunktion und die untersuchten allgemeinen Backfills verwenden den gemeinsamen Yahoo-Downloader.
- `repair_kopierte_zeilen.py` besitzt tatsächlich einen separaten Yahoo-Parser, schließt `=X` aber vor dem Aufruf aus. `scripts/repair_kopierte_zeilen.py:70–90,187–195`.
- Für die untersuchten JS-Kurspfade fand ich keinen parallelen Yahoo-Tageskerzenparser. Die Seiten beziehen `prices` aus Supabase, beispielsweise `landing/js/kurse.js:175`.
- Bei korrekt angegebenem `dataGranularity` bleiben Wochen-, Monats- und untertägige Kerzen im Parser von der Devisenkorrektur unberührt. Krypto- und Aktienfälle bleiben ebenfalls unverändert.

Eine bestehende Einschränkung außerhalb der beiden Änderungen bleibt bei `shared/data.py:122–129` bestehen. Der Supabase-First-Zweig berücksichtigt `interval` nicht. Ein Aufruf mit `period="max", interval="1wk"` kann damit Tagesdaten zurückgeben. Einen produktiven FX-Aufrufer mit diesem Intervall habe ich nicht gefunden.

## EZB-Ersatz

Alle zehn hinterlegten Zuordnungen wurden mit vollständigen synthetischen Kerzenfolgen einzeln nachgerechnet. **10 von 10** lieferten den eingetragenen Ersatzkurs am vorgesehenen Schlussdatum, einschließlich `JPY=X` und `CAD=X`.

Das bestätigt die technische Zuordnung bei vollständigen Daten. Die historische Richtigkeit der zehn Zahlen bleibt extern zu prüfen.

## Reparatur, Wiederaufnahme und Rückweg

Mit einer getrennten Speichertabelle und jeweils 1.200 Ausgangs- und Zielzeilen nachgerechnet:

| Versuch | Ergebnis |
|---|---|
| Abbruch nach 500 geschriebenen Zeilen | Teilbestand bleibt erwartungsgemäß bestehen |
| Wiederaufnahme Richtung Ziel | Restliche 700 geschrieben, 10 gelöscht, Ziel vollständig |
| Erneute Anwendung | 0 geschrieben, 0 gelöscht |
| Rückweg direkt nach Teilabbruch | Alter Bestand vollständig wiederhergestellt |
| Erneuter Rückweg | 0 geschrieben, 0 gelöscht |
| Fremde Kursänderung vor der Vorprüfung | Abbruch ohne weitere Schreiboperation |

Die Wiederaufnahme für reguläre Alt-/Ziel-Mischzustände funktioniert. Die Reparatur ist nicht atomar, aber unter Ausschluss konkurrierender Schreiber für diese Fälle wiederholbar.

Der Retry in `684bbed` reicht den erzwungenen Clientwechsel an die Lade-, Schreib- und Löschpfade weiter. Die Ursachenverkettung von `UpsertTeilfehler` wird berücksichtigt. Siehe `scripts/devisen_datum_plan.py:151–185`, `shared/db_wiederholung.py:31–54,72–90`, `shared/supabase_client.py:28–39,197–200`.

Wichtig für den realen Rückweg ist außerdem, dass `--zurueck` bei einer inzwischen legitimen Kursrevision außerhalb von Alt- und Zielwert absichtlich abbricht. Die Sicherung ist deshalb kein jederzeit automatisch ausführbarer Rückweg.

# 4. Nicht prüfbar — VERDACHT und fehlende Nachweise

| Behauptung oder Verdacht | Fehlender Nachweis |
|---|---|
| Yahoo stempelt die elf Paare durchgehend mit Londoner Mitternacht | Unveränderte historische Yahoo-Rohantworten einschließlich Metadaten |
| Seit ungefähr 2009 entspricht `close` der eigenen Eröffnung | Historische Rohreihen vor und nach dem vermuteten Wechsel |
| Vor 2009 entspricht der tatsächliche Schluss immer der nächsten Eröffnung | Vergleich der damaligen Close-/Open-Paare, besonders an Lücken |
| Winterkorrelation ungefähr 0,5 vor und 0 nach der Umstellung | EZB-Reihe, Yahoo-Reihe, Stichprobenzeitraum, Fallzahlen und genaue Lag-Berechnung |
| Alle zehn EZB-Ersatzwerte sind sachlich richtig | Originale Referenzkurse und Kreuzkursrechnung |
| Die heutige Produktion wurde für alle elf Paare vollständig korrigiert | Tatsächliche Plandatei, Ausführungsprotokoll und unabhängiger Bestandsvergleich |
| Die erste Rendite vom 28.12.2026 ist inzwischen richtig | Bestand der letzten Sitzungen vor und nach dem heutigen Refresh |
| Während der Reparatur lief kein konkurrierender Schreiber | Tatsächliche Laufzeiten und Sperrprotokolle |
| Die Sicherung ist vollständig und wiederherstellbar | Gespeicherte Datei, Integritätsprüfung und Vergleich mit dem ursprünglichen Bestand |

Ein weiterer offener Punkt betrifft mehrere Yahoo-Stände desselben Tages. Der Parser verwendet die letzte komplette Zeile. Bei einer ersten Montagseröffnung 1,02 und einem späteren Tagesstand mit `Open=None`, `Close=1,04` verschwindet in meiner Rechnung der Freitagsschluss trotz vorhandener Montagseröffnung. Mit späterem `Open=1,03` wird stattdessen der Freitag auf 1,03 gesetzt. Ob Yahoo solche widersprüchlichen Duplikate tatsächlich liefert, ist ohne Rohantworten nicht feststellbar.

**Gesamtbewertung:** Die Datumsreparatur ist im Normalfall nachvollziehbar. Vor einer Freigabe müssen insbesondere die Lückenzuordnung, die endgültige Bestätigung vorläufiger Kurse, die Übergangsrendite und der konkurrierende Schreibzugriff abgesichert werden. Für den bereits reparierten Bestand ist ein unabhängiger Vergleich der einzelnen Tagesrenditen und gelöschten Wochentage erforderlich. Das vorhandene Rücklesen beweist die Übereinstimmung mit dem erzeugten Plan, aber nicht dessen fachliche Richtigkeit.