# Codex Runde 6 — Antwort (2026-12-28)

Prompt: [2026-12-28_luecken_code_r6.md](2026-12-28_luecken_code_r6.md). Beide Auflagen (R6-1, R6-2) sind im selben Commit umgesetzt.

**1) Urteil: FREIGABE MIT AUFLAGEN**

Arbeitsbaum gegen HEAD `3d98a8e` geprüft. Die Produktivkorrekturen aus Runde 5 halten in den geprüften Fällen. Zwei **belegte Wächterlücken** bleiben; die Auflagen betreffen deren Absicherung.

**2) Befunde nach Schwere**

**R6-1 — MITTEL — BELEGT: Rückbau des Skript-Exitcodes bleibt grün**

Testlücke: [verify_sitzungsluecke.py:787](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:787). Der Wächter prüft den Rückgabewert von `main()`, aber nicht dessen Übernahme am Skripteinstieg.

Konkreter Rückbau in [backfill_log_return.py:75](C:/dev/SeasonalEdge/scripts/backfill_log_return.py:75):

```python
sys.exit(main())
```

wird zu:

```python
main()
```

Nachgerechnet mit SPY: 21.12. Schluss 100/Rendite 0; 22.12. Schluss 110/Rendite NULL; 23.12. Schluss 121/Rendite 0,3. Der Download enthält dieselben Schlüsse.

- Originaler `__main__`-Block: Exit 1.
- Rückbau: reguläres Ende mit Exit 0; die Rendite bleibt NULL.
- Vollständiger Sitzungswächter mit diesem Rückbau: **Exit 0, 0 Fehler**.

**Kleinste Korrektur:** Zusätzlich den echten `__main__`-Block im Speicher ausführen und `SystemExit(1)` verlangen. Diesen Rückbau als Mutation ergänzen.

**R6-2 — MITTEL — BELEGT: Aufteilung in mehrere Upserts bleibt grün**

Testlücke: Der protokollierende Schreibtest in [verify_sitzungsluecke.py:260](C:/dev/SeasonalEdge/scripts/verify_sitzungsluecke.py:260) verwendet zwei Zeilen. Auch die Integrationstests überschreiten keine übliche Batchgrenze.

Konkreter Rückbau: Den gemeinsamen Upsert aus [sitzungsluecke.py:205](C:/dev/SeasonalEdge/shared/sitzungsluecke.py:205) in **500er-Pakete** aufteilen. Der vollständige Sitzungswächter bleibt damit **grün: Exit 0, 0 Fehler**.

Gegenbeispiel über den echten Renditenschreibweg mit Speichertabelle:

- 502 NYSE-Sitzungen vom 02.01.2024 bis 31.12.2025; Schluss für Sitzung `k`: `100 × exp(k × 0,001)`.
- Anker-Rendite 0; anschließend 500 NULL-Renditen; letzte Zeile trägt die Mehrtagesrendite **0,501**.
- Erstes Paket schreibt die 500 neuen Renditen. Zweites Paket mit der gekürzten Folgezeile scheitert.
- Beim Wiederholen existiert keine NULL-Rendite mehr: `gefuellt=0`, `ungeklaert=[]`.

| Ergebnis nach Wiederholung | Aktueller Code | Rückbau |
|---|---:|---:|
| Summe der Logrenditen | 0,501 | **1,001** |
| Folgerendite | 0,001 | **0,501** |

**Kleinste Korrektur:** Einen Fall mit mindestens 501 Schreibzeilen ergänzen. Auch über dieser Grenze genau einen Upsert verlangen und den Paket-Rückbau als Mutation prüfen.

**3) Geprüft und in Ordnung**

- **R5-1:** Lesen und Vollständigkeitsprüfung erfolgen vor dem einzigen Upsert. Die Renditen werden gemeinsam geschrieben. Der frühere Teilzustand entsteht im aktuellen Schreibweg nicht.
- Das exakte R5-Beispiel mit verändertem zweiten Download bleibt nach einem fehlgeschlagenen Schreibversuch unverändert und meldet beide offenen Tage als ungeklärt.
- **250 Wiederaufnahmeszenarien mit 750 Lückenprüfungen**, einschließlich Lesefehlern, gescheitertem Upsert und **50 verlorenen Antworten nach vollständigem Commit**: keine falsche Summe ohne Meldung.
- **R5-2:** Ungeklärtes wird durch `backfill_log_return.main()` korrekt mit Rückgabewert 1 weitergegeben; der bisherige Rückbau wird erkannt.
- Sitzungswächter: **0 Fehler**. Nightly-Hauptlaufblock: **12/12**. Lückenfüllerblock des Nummernwächters: **4/4**, keine unerwarteten Ausnahmen. Devisen-Parsergrundlinie: keine Fehler.

Das bekannte Parallelitätsfenster bleibt bestehen. Seine Beschränkung auf „heute“ stimmt allerdings nicht: [intraday_refresh.py:122](C:/dev/SeasonalEdge/scripts/intraday_refresh.py:122) lädt `5d` und schreibt die gelieferten Zeilen ab [Zeile 166](C:/dev/SeasonalEdge/scripts/intraday_refresh.py:166). Damit können auch abgeschlossene Folgetage betroffen sein. Wie vorgegeben kein zusätzlicher Befund.

**4) Nicht prüfbar**

Live-Schema, Trigger, PostgREST-Konfiguration und tatsächliche Parallelzugriffe wurden offline nicht verifiziert. Für Häufigkeit und Auswirkungen des bekannten Überschreibfensters fehlen Lauf- und Änderungsprotokolle. Keine zusätzlichen Verdachtsbefunde.

Keine Dateien geändert oder angelegt; keine Netzwerk- oder Datenbankzugriffe. Ausgeschlossene Reparaturen und andere Mutationstestprogramme wurden nicht ausgeführt.
