# Review Runde 3: Schreibfenster des Stundenlaufs (2026-12-31)

Nur lesen. Runde 2: `docs/review_prompts/2026-12-31_stundenlauf_zeitraum_r2_antwort.md`. Diff: `git diff HEAD`.

Umgesetzt:
- `schreibbeginn(juengste)` = das spätere von (jüngste Kerze − 5 Tage) und (heute UTC − 7 Tage). Damit schreibt der Stundenlauf nie vor dem Fenster des Nightly. Nur noch veraltete Kerzen → Ticker rot, nichts geschrieben.
- Mutationen: jeder Fall liefert (ok, Fehler, geschriebene Tage, Grund im Log, Werte); je Mutation ist das genaue Fehlerbild vorgegeben, eine andere Ausnahme fällt durch. Neu: „Grenze am Lauftag entfernt“, feste Uhr in den Tests, Prüfung, dass der Nightly dieselben sieben Tage schreibt.

Zum Übergang (dein Gegenbeispiel, Schluss vom 23.12. nachträglich von 100 auf 101, beide Läufe schreiben ab 24.12.): das ist das bestehende Verhalten des Nightly und entsteht auch ohne Stundenlauf. Eine Prüfung „gespeicherter Vortagsschluss = Yahoos Vortagsschluss“ schlüge bei jeder Dividende an, weil Yahoo die Historie dann neu skaliert (im Probelauf MAGS, VNO, MO, BTI). Eine Korrektur eines über sieben Tage alten Schlusses bleibt deshalb außerhalb dieser Änderung. Die kurze Antwort (28.12. ohne Vorzeile) heilt der Nightly am selben Abend, weil der Tag in seinem Fenster liegt.

Frage: Auflagen erfüllt, neue Fehler? Bitte trennen: Fehler dieser Änderung und bestehende Grenzen. Am Ende FREIGABE / FREIGABE MIT AUFLAGEN / NICHT FREIGEGEBEN.
