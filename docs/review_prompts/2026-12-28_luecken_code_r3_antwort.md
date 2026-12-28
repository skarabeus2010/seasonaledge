# Codex Runde 3 — Antwort (2026-12-28)

Prompt: [2026-12-28_luecken_code_r3.md](2026-12-28_luecken_code_r3.md).

**1) Urteil: KEINE FREIGABE**

Geprüft wurde der Arbeitsbaum gegen HEAD `3d98a8e`, einschließlich `git status`. Die ursprünglichen Kursbasisbeispiele sind behoben. Die Wiederaufnahme ist jedoch weiterhin nicht zuverlässig; historische Nachträge können außerdem trotz verbleibender NULL-Rendite Erfolg melden.

Alle folgenden Befunde sind **BELEGT**, mit synthetischen Eingaben im Speicher nachgerechnet. Sie belegen keine bereits eingetretenen Produktionsschäden.

**2) Befunde nach Schwere**

**R3-1 — HOCH — Die Lesart kann nach einem Teilabbruch wechseln und die Folgezeile erneut kürzen**

Fundstellen: [shared/sitzungsluecke.py:149](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:149), dort Entscheidung bis Zeile 153; Schreibreihenfolge ab Zeile 199.

Nachgerechnet auch über die echten Nightly-Funktionen Phase C und D:

| Datum | Frischer Schluss | Gespeicherte Rendite vor Phase D |
|---|---:|---:|
| 21.12.2026 | 100 | 0 |
| 22.12.2026 | 110 | NULL |
| 23.12.2026 | 110,88 | NULL |
| 24.12.2026 | 121,968 | `ln(121,968 / 100) + 0,0045` |

Die Abweichung von `0,0045` liegt innerhalb der ausdrücklich zugelassenen Toleranz für korrigierte Schlüsse.

Ohne Abbruch schreibt die Regel:

```text
22.12.: 0,09531018
23.12.: 0,00796817
24.12.: 0,09981018
```

Die Gesamtrendite beträgt **22,518093 %**.

Jetzt scheitert das **dritte Update**, nachdem die Folgezeile gekürzt und der 22.12. gefüllt wurde. Beim Wiederholungslauf steht nur noch der 23.12. auf NULL. Die bereits gekürzte Folgerendite liegt nun näher an dessen Mehrtageslesart. Sie wird **erneut um 0,00796817 gekürzt**:

```text
22.12.: 0,09531018
23.12.: 0,00796817
24.12.: 0,09184201
```

Ergebnis: **21,545727 % statt 22,518093 % bei identischen Eingangsdaten**. Der Wiederholungslauf meldet `fehler=[]`, `ungeklaert=[]`; der anschließende Lauf findet keine NULL-Rendite mehr.

Auch die Begründung zur Mehrdeutigkeit hält mathematisch nicht: Liegen beide Lesarten innerhalb von `0,005`, können sie bis zu `0,010` auseinanderliegen. Die neuen Renditen müssen daher nicht unter 0,5 % liegen.

Konkretes Beispiel über `fix_missing_days.download_and_fill()`:

- Frische Schlüsse: **100 → 100,9 → 101**.
- Gespeicherte Folgezeile stammt aus einer Mehrtagesbewegung **100 → 100,54**, also `ln(1,0054)`.
- Abstand zur Einzelrendite: **0,00439488**.
- Abstand zur Mehrtagesrendite: **0,00456486**.
- Die Regel lässt die Folgezeile stehen und ergänzt den neuen Tag: **1,444860 % Gesamtrendite**, `FEHLER=[]`.

**Kleinste sichere Korrektur:** Zwei innerhalb der Toleranz passende, unterschiedliche Lesarten als ungeklärt behandeln. Für eine automatisch vollständige Wiederaufnahme Kürzung und Füllungen je Lücke atomar schreiben oder den bereits ausgeführten Aufteilungsschritt verbindlich erkennbar machen.

**R3-2 — HOCH — Wiederholte historische Reparaturen übersehen ihre eigenen unvollständigen Nachträge**

Fundstellen: [scripts/backfill_new_ticker.py:119](C:/dev/SeasonalEdge/scripts/backfill_new_ticker.py:119), Aufrufbedingung in Zeile 178; [scripts/fix_missing_days.py:243](C:/dev/SeasonalEdge/scripts/fix_missing_days.py:243), vorzeitiges Weitergehen in Zeile 245.

Eingabe, vollständig im frischen Download vorhanden:

| Datum | Schluss | Ursprünglicher Bestand |
|---|---:|---|
| 02.11.2026 | 100 | vorhanden |
| 03.11.2026 | 110 | fehlt |
| 04.11.2026 | 121 | Rendite `ln(1,21)` |

Der erste Voll-Backfill fügt den 03.11. ein, kürzt anschließend die Folgezeile auf `ln(1,1)` und scheitert beim Füllen der neuen Rendite.

Der zweite Aufruf von `backfill_ticker()` liefert:

```text
ok=True
03.11.: log_return=NULL
04.11.: log_return=0,09531018
```

Ursache: Der 03.11. gehört jetzt zu `schon_da`; `innen` ist leer. Die Nachtragsregel wird überhaupt nicht mehr aufgerufen.

Derselbe Fehler ist beim Lückenfüller nachgerechnet: Mit sechs vorhandenen Datumszeilen meldet dessen wiederholter echter `main()`-Aufruf **„✓ OK“ und Exit 0**, obwohl der 03.11. weiterhin NULL trägt. Er sucht ausschließlich fehlende Datumszeilen.

Die Nightly-Phase D erfasst diesen Novemberfall am 28.12. wegen ihres 14-Tage-Fensters ebenfalls nicht.

**Kleinste Korrektur:** Beide Reparaturwege müssen vorhandene NULL-Renditen im bearbeiteten Zeitraum unabhängig von neu eingefügten Datumszeilen prüfen und nacharbeiten. Verbleibende ungeklärte Renditen müssen den Wiederholungslauf weiterhin fehlschlagen lassen.

**R3-3 — MITTEL — Zwei konkrete Rückbauten bleiben vom Sitzungswächter unentdeckt**

Fundstellen: [scripts/verify_sitzungsluecke.py:493](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:493), Backfill-Fälle ab Zeile 522.

Jeweils ausschließlich den Produktivcode im Speicher verändert und danach den vollständigen Sitzungswächter ausgeführt:

| Rückbau | Falsches Produktivverhalten | Wächter |
|---|---|---|
| In `shared/sitzungsluecke.py:175` die Bedingung `if len(teil) < 1000:` durch `if True:` ersetzen | Bei **1.002 Zeilen**, letzte Rendite NULL, meldet `backfill_log_return` **0 gefüllt**, ohne Fehler. Die letzte Rendite bleibt NULL. Der Originalcode füllt sie. | **Exit 0, 0 Fehler** |
| In `scripts/nightly_refresh.py:474` `elif backfill_ungeklaert:` durch `elif False:` ersetzen | Ungeklärte Renditen gelangen nicht mehr nach `_FEHLGESCHLAGEN`; stattdessen greift gegebenenfalls die Meldung „NULL-Rows ohne Vorgänger“. | **Exit 0, 0 Fehler** |

Die neue Phase-C/D-Prüfung funktioniert, deckt aber weder die mehrseitige Umfeldladung noch die Fehlerübernahme im Nightly-Hauptlauf ab.

**Kleinste Korrektur:** Einen NULL-Fall hinter der ersten Ladeseite ergänzen und die tatsächliche Übernahme eines ungeklärten Phase-D-Ergebnisses in Laufstatus und Exit prüfen. Zusätzlich die beiden Wiederaufnahmefälle oben aufnehmen.

**3) Geprüft und in Ordnung**

- **R2-1, ursprüngliche Gegenbeispiele:** Dividendenanpassung und Split bestehen jetzt über die echte Phase-C/D-Kette; das Dividendenbeispiel auch über `fix_missing_days`. Gespeicherte Schlüsse werden nicht mehr als Rechenbasis verwendet.
- **R2-2, ursprünglicher Ein-Tages-Abbruch:** Die neue Schreibreihenfolge behebt ihn. Bei unveränderten Schlüssen bestanden außerdem **1.296 Kernprüfungen** mit verschiedenen Lückenfolgen und Schreibabbruchpunkten ohne Abweichung.
- **R2-3:** Der letzte gültige Close bleibt beim späteren Stand ohne Close erhalten; fallende Eröffnungen überschreiben die erste bekannte Eröffnung nicht.
- **R2-4:** Am 24.12.2026 akzeptiert der Stress-Verbraucher den heutigen Stand ab **18:00 UTC**, davor nicht. Die Schlussgrenze am 27.11.2026 funktioniert ebenfalls.
- Der vollständige Sitzungswächter bestand im Speicher mit **0 Fehlern**. Die beiden bisherigen R2-5-Rückbauten „Phase D füllt nichts“ und „SPY ohne heutige Intraday-Zeile“ werden jetzt erkannt.
- Die Devisen-Parsergrundlinie und alle **23 eingebauten Parsermutationen** bestanden beziehungsweise wurden erkannt.

**4) Nicht prüfbar**

- **VERDACHT, keine Aussage über Produktionshäufigkeit:** Für das tatsächliche Auftreten der mehrdeutigen Lesarten und Teilabbrüche fehlen historische Downloadantworten und Schreibprotokolle.
- **Intraday-Verhalten nachgerechnet, Häufigkeit offen:** Bei frischen Schlüssen **100 → 101 → 103** und gespeicherter Einzelrendite `ln(102/101)` bleibt der neue Tag ungeklärt, obwohl alle Schlüsse vorliegen. Eine normale Bewegung der laufenden Folgezeile kann die konservative Ablehnung also auslösen. Wie häufig das im Betrieb geschieht, ist offline nicht bestimmbar.
- Die ausgeschlossenen Reparatur-, Plan- und sonstigen Mutationstests wurden nicht gestartet. Der Devisen-Anwendungstest mit temporärer Plandatei wurde ebenfalls nicht ausgeführt.

Keine Dateien geändert oder angelegt; keine Netzwerk- oder Datenbankzugriffe.
