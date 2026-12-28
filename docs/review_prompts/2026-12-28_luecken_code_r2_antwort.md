# Codex Runde 2 — Antwort (2026-12-28)

Prompt: [2026-12-28_luecken_code_r2.md](2026-12-28_luecken_code_r2.md). Geprüft wurde der Arbeitsbaum gegen HEAD `3d98a8e`.

**1) Urteil: KEINE FREIGABE**

Geprüft wurde der Arbeitsbaum gegen HEAD `3d98a8e`, einschließlich `git status` für neue Dateien. Zwei nachgerechnete Fehler können weiterhin Renditen beschädigen. Dazu kommen ein neuer Devisen-Datenverlust, ein Health-Fehlalarm und Lücken in den Wächtern.

Alle folgenden Gegenbeispiele sind synthetisch und wurden ausschließlich im Speicher ausgeführt. Sie belegen das Codeverhalten, keine bereits eingetretenen Produktionsschäden.

**2) Befunde nach Schwere — BELEGT**

**R2-1 · HOCH · Die Nachtragsregel kann gemischte Kursbasen als gültig akzeptieren**

Fundstellen: `shared/sitzungsluecke.py:116`, `:123–132`; produktiver Aufrufer `scripts/fix_missing_days.py:168–173`.

Nachgerechnet mit dem echten `download_and_fill()` und der echten Nachtragsregel gegen eine Speichertabelle:

| Datum | Gespeicherter beziehungsweise nachgetragener Schluss | Rendite vor Nachtrag |
|---|---:|---:|
| 21.12.2026 | 100, alte Kursbasis | 0 |
| 22.12.2026 | 99,3, neu nachgetragen | NULL |
| 23.12.2026 | 99,6 | `ln(99,6 / 99)` |

Der aktuelle Yahoo-Download enthält für den 21.12. bereits **99 statt 100**, entsprechend einer Dividendenanpassung von 1 %. `fix_missing_days` übernimmt nur den fehlenden 22.12.; der alte DB-Anker bleibt 100.

Die Regel schreibt für den 22.12. **−0,00702461**, lässt die Folgerendite stehen und meldet keinen Fehler:

- Ergebnis: **−0,0981813 %**
- Richtige Gesamtrendite auf einheitlicher Kursbasis: **+0,6060606 %**
- Rückgabe des Schreibers: ein Tag gefüllt, `FEHLER=[]`.

Auch ein exakter Treffer schützt nicht: Bei DB-Schlüssen **100 → 50 (NULL) → 55**, einer korrekt gespeicherten Folgerendite `ln(1,1)` und einem Split 2:1 vor der neuen Zeile ergänzt die Regel `−ln(2)`. Ergebnis: **−45 % statt +10 %**, wiederum ohne ungeklärten Tag.

**Kleinste sichere Korrektur:** Neue Renditen nur mit einem nachweislich gleich adjustierten Anker berechnen. Ohne diesen Nachweis NULL und Fehler beibehalten. Die Lesart der Folgerendite braucht zusätzlichen Herkunftsnachweis.

**0,02 ist als Sicherheitsgrenze nicht ausreichend:** Schon die 1-%-Anpassung führt zur falschen Entscheidung; das Split-Gegenbeispiel passiert sogar bei Abstand null. Eine andere Schwelle allein behebt das nicht.

**R2-2 · HOCH · Ein Schreibabbruch hinterlässt eine dauerhaft doppelt gezählte Bewegung**

Fundstellen: `shared/sitzungsluecke.py:169–173`, Wiederaufnahme über `:109–111`.

Nachgerechnet über den tatsächlichen Client-/Update-Pfad, ohne die optionalen Lade- und Schreibcallbacks:

1. Bestand: **100 → 110 (NULL) → 121**, Folgerendite `ln(1,21)`.
2. Das Update für 110 gelingt: `log_return=0,09531018`.
3. Das anschließende Update zum Kürzen der 121-Zeile scheitert.
4. Ein erneuter Aufruf findet keine NULL-Rendite mehr.

Der zweite Aufruf meldet:

```text
gefuellt=0, aufgeteilt=[], ungeklaert=[]
```

Die gespeicherte Gesamtrendite bleibt **33,1 % statt 21 %**. Der erste Lauf meldet den Schreibfehler korrekt; der Wiederholungslauf erkennt den beschädigten Zustand nicht.

**Kleinste Korrektur:** Füllungen und Folgekürzung je zusammenhängender Lücke gemeinsam atomar schreiben. Die bestehende Reihenfolge lässt keinen sicher wiederholbaren Zwischenzustand zurück.

**R2-3 · MITTEL · Ein späterer Stand ohne Close verdrängt einen gültigen Intraday-Kurs**

Fundstellen: `shared/yahoo_downloader.py:151`, `:157–169`; Änderung der Vorfilterung bei `:216–220`.

Parser-Eingabe für `EURUSD=X`, Winterzeit:

| Zeitstempel | Open | Close |
|---|---:|---:|
| 04.12., 00:00 | 0,99 | 0,99 |
| 07.12., 00:00 | 1,02 | 1,02 |
| 07.12., 12:00 | 1,02 | 1,04 |
| 07.12., 14:00 | NULL | NULL |

Der Arbeitsbaum behält zunächst den letzten Tagesstand. Dessen NULL-Close wird anschließend als laufender Schluss übernommen und die Montagzeile verworfen.

**Vergleich mit dem unveränderten HEAD-Parser:**

- HEAD liefert Freitag **1,02** und Montag **1,04**.
- Arbeitsbaum liefert nur Freitag **1,02**.

Damit geht ein zuvor ankommender, gültiger letzter bekannter Kurs verloren. Die Erhaltung der ersten bekannten Eröffnung funktioniert dabei korrekt.

**Kleinste Korrektur:** Für den laufenden Tag den letzten bekannten gültigen Close erhalten, wenn ein späterer Duplikatstand keinen Close enthält.

**R2-4 · MITTEL · Nach einem Halbtag wird ein gültiger Stress-Score als unmögliches Datum gemeldet**

Fundstellen: `scripts/daily_health_check.py:112–117`, `:894`; verwendete feste Schlusszeit in `shared/exchange_holidays.py:334`, `:389–391`.

Beide tatsächlichen Health-Verbraucher wurden mit fester Uhr ausgeführt. Die Stress-Nachrechnung verwendete 800 synthetische NYSE-Kurse und stimmte mit dem gespeicherten Score überein.

**Eingabe:** 24.12.2026, **18:30 UTC = 13:30 New York**, letzter Score vom 24.12. Nach dem verkürzten Handel ist dieser Stand zulässig.

Ergebnis:

- SPY: grün.
- Stress: **rot**, „2026-12-24 liegt nach der letzten möglichen Sitzung 2026-12-23“.

Erst ab 21:00 UTC akzeptiert die Funktion den Tag. Der reguläre Timer um 05:00 UTC ist davon nicht betroffen.

**Kleinste Korrektur:** Für diese Plausibilitätsprüfung die tatsächliche Schlusszeit verkürzter Sitzungen berücksichtigen.

**R2-5 · MITTEL · Die Wächter prüfen weiterhin nicht alle behaupteten Produktionspfade**

Fundstellen: `scripts/verify_sitzungsluecke.py:364–372`, `:456–459`; Produktivstellen `scripts/nightly_refresh.py:458` und `scripts/daily_health_check.py:380`.

Zwei getrennte Änderungen am ausschließlich im Speicher geladenen Produktivcode ließen den vollständigen Sitzungswächter jeweils mit **Exit 0, „OK: 0 Fehler“** bestehen:

1. Den Phase-D-Aufruf von `fuelle_null_renditen(...)` durch ein leeres Ergebnis ersetzen. Die tatsächliche Nightly-Nachtragsphase repariert dann nichts mehr. Der Wächter ruft an ihrer Stelle die Hilfsfunktion direkt auf.
2. Im SPY-Verbraucher `laufende_sitzung=True` auf `False` setzen. Eine zulässige heutige Intraday-Zeile würde dadurch rot. Die Helper-Tests bleiben unverändert grün; die Quelltextzählung findet weiterhin zwei Aufrufe.

Zusätzlich blieb beim Devisenwächter die Änderung **erste bekannte Eröffnung → kleinste Eröffnung** unentdeckt: Alle Parserfälle und alle 21 eingebauten Mutationsprüfungen bestanden weiter. Bei Montagseröffnungen **1,03**, später **1,02**, wird damit der Freitagsschluss falsch auf **1,02 statt 1,03** gesetzt.

**Kleinste Korrektur:** Die tatsächliche Nightly-Verkettung einschließlich Phase C/D und beide Health-Verbraucher ausführen. Für Duplikate zusätzlich fallende Eröffnungen und einen letzten Stand ohne Close prüfen.

**3) Geprüft und in Ordnung — BELEGT**

- **A1/B4:** Fehlender Close, vollständig fehlende Folgekerze und fehlendes Folge-Open funktionieren in den geprüften Devisenketten. Die Tagesrenditen stimmen auch nach wiederholten Intraday-Läufen.
- **A9:** Hoch und Tief umschließen jetzt Open und Close, einschließlich EZB-Ersatz und fehlender Hoch-/Tiefwerte.
- **B7:** Eine NULL-Rendite vor einer nicht geschriebenen Folgezeile blockiert den Nightly nicht mehr. Eine relevante NULL-Lücke verhindert weiterhin das Schreiben.
- Bei einheitlicher Kursbasis funktionieren die geprüften Nachträge einschließlich mehrerer neuer Tage und bereits aufgeteilter Folgerenditen.
- Voll-Backfill erhält in den geprüften Fällen bestehende Renditen und Quellen. `backfill_ohlc.py` sendet keine Rendite und Quelle mehr.
- Für den **05:00-UTC-Timer** lieferten beide Reihen an allen 365 Tagen von 2026 den richtigen grünen Status für die letzte abgeschlossene Sitzung: **730 Prüfungen, keine Abweichung**, gegen eine separat vorgegebene Feiertagsliste.
- Die Devisen-Parsergrundlinie und alle **21 vorhandenen Mutationsprüfungen** bestanden.

**4) Nicht prüfbar / VERDACHT**

- **Produktive Häufigkeit** der Dividendengrenzen, gemischten Kursbasen und unvollständigen Tagesduplikate: Dafür fehlen historische Rohantworten und gespeicherte Kurs-/Schreibstände. Die oben beschriebenen Fehlermechanismen sind nachgerechnet; ihr tatsächliches Auftreten bleibt offen.
- **Vollständig unveränderte Wächterausführung:** Direkte Starts scheiterten an einem schreibenden Lockdatei-Zugriff beim Import (`shared/produktionssperre.py:200`). Mit Lock-/Logger-Attrappen im Speicher bestand der Sitzungswächter.
- Der vollständige Devisenwächter benötigt zusätzlich eine temporäre Plandatei (`scripts/verify_devisen_datum.py:298–300`). Dieser Teil war unter der Schreibsperre nicht ausführbar. Parser und Mutationen wurden separat geprüft.

Keine Dateien geändert; keine Netzwerk- oder Datenbankzugriffe ausgeführt.
