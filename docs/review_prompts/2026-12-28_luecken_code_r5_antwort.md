# Codex Runde 5 — Antwort (2026-12-28)

Prompt: [2026-12-28_luecken_code_r5.md](2026-12-28_luecken_code_r5.md).

**1) Urteil: KEINE FREIGABE**

Geprüft: Arbeitsbaum gegen HEAD `3d98a8e`, einschließlich `git diff HEAD` und `git status`. Die R4-Gegenbeispiele sind behoben. Ein weiterer nachgerechneter Teilabbruch kann jedoch erneut eine doppelte Kürzung verursachen.

**2) Befunde nach Schwere**

Alle folgenden Befunde sind **BELEGT**, mit synthetischen Daten im Speicher. Sie belegen keine bereits eingetretenen Produktionsschäden.

**R5-1 — HOCH — Eine kleine Kurskorrektur zwischen den Läufen ermöglicht erneut eine zweite Kürzung**

Fundstellen: Entscheidung in [shared/sitzungsluecke.py:161](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:161), Kürzung in [Zeile 169](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:169), erneuter Download im Wiederholungsweg in [scripts/fix_missing_days.py:193](C:/dev/SeasonalEdge/scripts/fix_missing_days.py:193).

Nachgerechnet über das echte `fix_missing_days.main()` mit `--ticker SPY`, vollständigem Vorlauf vom 28.–30.10. und diesen bereits vorhandenen Datumszeilen:

| Datum | Schluss im ersten Download | Gespeicherte Rendite |
|---|---:|---:|
| 02.11.2026 | 100 | `ln(100/98)` |
| 03.11.2026 | 101 | NULL |
| 04.11.2026 | `101 × exp(0,000275)` | NULL |
| 05.11.2026 | 110,001 | 0,09540927 |

Die gespeicherte Folgerendite liegt **0,89999328 Bp** neben der Mehrtagesrendite und wird zulässig aufgeteilt. Ohne Abbruch entstehen:

```text
03.11.: 0,00995033
04.11.: 0,00027500
05.11.: 0,08518394
Summe:  0,09540927
```

Jetzt scheitert das **dritte Update**: Der 05.11. wurde gekürzt, der 03.11. gefüllt; der 04.11. bleibt NULL. Dieser erste Lauf meldet korrekt Exit 1.

Beim nächsten Lauf enthält der Download für den abgeschlossenen 05.11. eine Korrektur um lediglich **−0,9 Bp**:

```text
110,001 × exp(−0,00009) = 109,99110035549069
```

Alle anderen Schlüsse bleiben gleich. Die bereits gekürzte Folgerendite liegt jetzt:

- **1,80000181 Bp** neben der Einzelrendite: passt nicht.
- **−0,94999819 Bp** neben der Mehrtagesrendite: passt.

Dadurch kürzt der Wiederholungslauf den 05.11. **erneut um 0,000275**:

| Ergebnis | Ohne Teilabbruch | Nach Teilabbruch und Wiederholung |
|---|---:|---:|
| Rendite 05.11. | 0,08518394 | **0,08490894** |
| Summe 03.–05.11. | 0,09540927 | **0,09513427** |
| Gesamtrendite | 10,01090046 % | **9,98065162 %** |

Der Wiederholungslauf endet mit **Exit 0, `FEHLER=[]`**. Auch der anschließende Lauf bleibt grün; alle Renditen sind gefüllt. Der offene Tag bewegt sich um **2,75 Bp**, die Folgezeile ist historisch abgeschlossen.

Die Begründung zur sicheren Wiederaufnahme gilt somit für **unveränderte Downloadrenditen**. Ein neuer Download kann die Einzelrendite wieder aus der erweiterten Toleranz schieben.

**Kleinste sichere Korrektur:** Kürzung und Füllungen je zusammenhängender Lücke atomar schreiben. Alternativ müssen Aufteilungsstatus und Rechenbasis einen Teilabbruch überleben, sodass die Wiederaufnahme die bereits ausgeführte Kürzung verbindlich erkennt. Dieses Gegenbeispiel als Wiederholungstest mit zwei Downloadständen ergänzen.

**R5-2 — MITTEL — Rückbau der Fehlerweitergabe im historischen Rendite-Backfill bleibt unentdeckt**

Produktivstelle: [scripts/backfill_log_return.py:40](C:/dev/SeasonalEdge/scripts/backfill_log_return.py:40). Testlücke: Die Fälle ab [scripts/verify_sitzungsluecke.py:727](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:727) prüfen dort ausschließlich erfolgreiche Ergebnisse.

Konkreter Rückbau, ausschließlich an der echten Funktion im Speicher:

```python
if erg["ungeklaert"]:
```

wird zu:

```python
if False:
```

Gegenbeispiel:

```text
21.12.: Schluss 100, Rendite 0
22.12.: Schluss 110, Rendite NULL
23.12.: Schluss 121, Rendite 0,3
```

Der frische Download enthält dieselben Schlüsse. Die Folgerendite passt zu keiner Lesart.

- **Original:** `backfill_log_return.main()` endet mit Exit 1 und meldet den ungeklärten 22.12.
- **Rückbau:** Exit 0, „0 Ticker mit Fehler“, obwohl der 22.12. NULL bleibt.

Mit diesem Rückbau bestand der vollständige Sitzungswächter weiterhin mit **Exit 0 / 0 Fehlern**. Der Nightly-Hauptlaufblock bestand ebenfalls mit **12/12 Prüfungen**.

**Kleinste Korrektur:** Einen ungeklärten Fall über `backfill_log_return.main()` prüfen: NULL bleibt erhalten, Meldung vorhanden, Exit 1. Den genannten Rückbau als Mutation ergänzen.

**3) Geprüft und in Ordnung**

- Das ursprüngliche R4-Rundungsbeispiel kürzt beim Wiederholen nicht erneut und meldet den verbleibenden Tag als ungeklärt.
- **6.991 Wiederaufnahmen mit unverändertem Download**, mehreren Lücken und unterschiedlichen Schreibabbruchstellen: keine Abweichung von der unabhängig berechneten Summe.
- Die beiden R4-Rückbauten werden jetzt erkannt: zweiter Ticker ausgelassen sowie offene Rendite bei gleichzeitigem Datumsloch übergangen.
- Sitzungswächter: **0 Fehler**. Nightly-Hauptlaufblock: **12/12 Prüfungen**.
- Lückenfüllerblock des Nummernwächters: **4/4 Prüfungen**, keine unerwarteten Ausnahmen.
- Devisen-Parsergrundlinie: keine Fehler.

**4) Nicht prüfbar**

Die betriebliche Häufigkeit des R5-1-Ablaufs ist unbekannt. Dafür fehlen historische Downloadstände und Schreibprotokolle. Zusätzliche Verdachtsbefunde ergeben sich nicht.

Ausgeschlossene Reparaturen, andere Mutationstestprogramme und dateischreibende Wächterteile wurden nicht ausgeführt. Keine Dateien geändert oder angelegt; keine Netzwerk- oder Datenbankzugriffe.
