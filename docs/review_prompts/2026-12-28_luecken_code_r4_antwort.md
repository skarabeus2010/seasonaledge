# Codex Runde 4 — Antwort (2026-12-28)

Prompt: [2026-12-28_luecken_code_r4.md](2026-12-28_luecken_code_r4.md).

**1) Urteil: KEINE FREIGABE**

Geprüft: Arbeitsbaum gegen HEAD `3d98a8e`, einschließlich `git diff HEAD` und `git status`. R3-2 ist behoben. Bei R3-1 bleibt ein nachgerechneter Rundungsfall, der nach einem Teilabbruch erneut kürzt.

**2) Befunde nach Schwere**

Alle folgenden Befunde sind **BELEGT**, ausschließlich mit synthetischen Daten im Speicher. Sie belegen keine Produktionsschäden.

**R4-1 — HOCH — Rundung verletzt die Voraussetzung für eine sichere Wiederaufnahme**

Fundstellen: [shared/sitzungsluecke.py:156](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:156), Kürzung in [Zeile 164](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:164), anschließende Rundung in [Zeile 212](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:212).

Nachgerechnet über die echte Funktion `nightly_refresh.fuelle_fehlende_renditen()`:

| Datum | Frischer Schluss | Gespeicherte Rendite vor dem Lauf |
|---|---:|---:|
| 21.12.2026 | 100 | 0 |
| 22.12.2026 | 101 | NULL |
| 23.12.2026 | 101,0202 | NULL |
| 24.12.2026 | 110,001 | 0,09541927 |

Das Rauschen der gespeicherten Folgerendite gegenüber der Mehrtagesrendite beträgt:

```text
0,09541927 − ln(110,001 / 100)
= 0,00009999932790615
```

Es liegt damit **unter 1 Bp**. Zunächst passt ausschließlich die Mehrtageslesart.

Ohne Abbruch entstehen:

```text
22.12.: 0,00995033
23.12.: 0,00019998
24.12.: 0,08526896
Summe:  0,09541927
```

Jetzt scheitert das **dritte Update**, nachdem der 24.12. gekürzt und der 22.12. gefüllt wurde. Durch die Rundung liegt die gespeicherte Folgerendite nun im Abstand

```text
0,08526896 − ln(110,001 / 101,0202)
= 0,000100000183740706
```

zur Einzelrendite: **knapp über 1 Bp**. Die behauptete Voraussetzung „Einzelrendite passt beim Wiederholen immer“ gilt deshalb nicht mehr.

Beim Wiederholungslauf passt ausschließlich die Mehrtageslesart über den noch offenen 23.12. Der 24.12. wird erneut gekürzt:

| Ergebnis | Ohne Abbruch | Nach Abbruch und Wiederholung |
|---|---:|---:|
| Rendite 24.12. | 0,08526896 | **0,08506898** |
| Summe der Logrenditen | 0,09541927 | **0,09521929** |
| Gesamtrendite | 10,01200058 % | **9,99000258 %** |

Der Wiederholungslauf liefert `fehler=[]`, `ungeklaert=[]`; anschließend bleibt keine NULL-Rendite übrig.

**Kleinste Korrektur:** Vor einer Aufteilung zusätzlich prüfen, ob der tatsächlich zu speichernde Wert `round(alt - sum(r), 8)` innerhalb der Toleranz zur Einzelrendite liegt. Andernfalls die Folge vor jedem Schreiben als ungeklärt zurückgeben. Dazu diesen Grenzfall mit Abbruch beim dritten Update aufnehmen. Eine bloße Vergrößerung der Toleranz verschiebt die Grenze.

**R4-2 — MITTEL — Zwei konkrete Regressionen bleiben von den geprüften Wächtern unentdeckt**

Testlücken: [verify_sitzungsluecke.py:497](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:497) prüft Phase D ausschließlich mit einem Ticker; die Wiederholungsfälle ab [Zeile 592](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:592) enthalten kein zusätzliches Datumsloch.

Jeweils den Produktivcode ausschließlich im Speicher verändert, einschließlich der Quelltextansicht des Wächters:

| Regression | Nachgerechnetes falsches Verhalten |
|---|---|
| [nightly_refresh.py:238](C:/dev/SeasonalEdge/scripts/nightly_refresh.py:238): `for ticker in tickers:` → `for ticker in tickers[:1]:` | Aufruf mit `["SPY", "IWM"]`; SPY ohne offene Rendite, IWM mit `100 → 110 (NULL) → 121`, Folgerendite `ln(1,1)`. Ergebnis: `null=0`, `gefuellt=0`, keine Fehler; IWM bleibt NULL. Der Originalcode füllt IWM. |
| [fix_missing_days.py:277](C:/dev/SeasonalEdge/scripts/fix_missing_days.py:277): `if not dry_run:` → `if False:` | Bestand mit offenem 03.11. und zusätzlich fehlendem 05.11. Frische Schlüsse für 02.–06.11.: `100 → 110 → 121 → 133,1 → 146,41`; vollständiger Vorlauf vom 28.–30.10. vorhanden. Der Lauf repariert den 05.11., lässt den 03.11. auf NULL und endet mit **Exit 0, `FEHLER=[]`**. Der Originalcode füllt beide Renditen. |

Bei **beiden** Regressionen bestanden der vollständige Sitzungswächter mit **Exit 0 / 0 Fehlern** und der Hauptlaufblock des Nightly-Wächters mit **12/12 Prüfungen**.

**Kleinste Korrektur:** Einen Phase-D-Fall mit mindestens zwei Tickern ergänzen sowie einen echten `fix_missing_days.main()`-Fall mit gleichzeitig vorhandener NULL-Rendite und späterem Datumsloch. Beide Regressionen als Mutationen aufnehmen.

**3) Geprüft und in Ordnung**

- Die bisherigen R3-1-Gegenbeispiele werden jetzt als ungeklärt zurückgewiesen. Die Eindeutigkeitsregel behebt deren ursprüngliche Fehlentscheidung.
- Rauschen von 0,5 Bp wird akzeptiert; 3 Bp ohne passende andere Lesart bleiben ungeklärt. Trifft größeres Rauschen die andere Lesart, erfolgt die erwartete Zuordnung.
- R3-2: Beide historischen Wiederholungswege bearbeiten vorhandene NULL-Renditen. Beim Lückenfüller auch mit gleichzeitigem Datumsloch geprüft; Unklärbares führt zu Exit 1.
- R3-3: Der Fall hinter der ersten Ladeseite besteht. Der frühere Rückbau der Nightly-Übernahme ungeklärter Renditen wird jetzt erkannt: Der Hauptlaufblock meldet ausdrücklich den falschen Exit 0.
- Vollständiger Sitzungswächter: **0 Fehler**. Nightly-Hauptlaufblock: **12/12 Prüfungen**. Devisen-Parsergrundlinie: keine Fehler.
- Die bisherigen Dividenden-, Split- und unverrauschten Abbruchfälle bestehen weiterhin.

**4) Nicht prüfbar**

- Die Häufigkeit des Rundungsfalls im Betrieb ist unbekannt. Dafür fehlen historische Downloadantworten und Schreibprotokolle.
- Das tatsächliche Datenbankschema und die NOT-NULL-Begründung gegen den vorgeschlagenen Upsert wurden offline nicht verifiziert.
- Keine zusätzlichen Verdachtsbefunde. Ausgeschlossene Reparaturen, andere Mutationstests und dateischreibende Wächterteile wurden nicht ausgeführt.

Keine Dateien geändert oder angelegt; keine Netzwerk- oder Datenbankzugriffe.
