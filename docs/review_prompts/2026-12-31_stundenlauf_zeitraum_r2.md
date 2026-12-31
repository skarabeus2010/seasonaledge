# Review Runde 2: Stundenlauf lädt zehn Tage, schreibt fünf (2026-12-31)

Nur lesen. Runde 1: `docs/review_prompts/2026-12-31_stundenlauf_zeitraum_antwort.md`. Diff: `git diff HEAD`.

Umgesetzt:
- P1 Laden und Schreiben getrennt: geladen `10d`, geschrieben nur Zeilen ab (jüngste Kerze − 5 Kalendertage) und nur mit Rendite; sonst Ticker rot. Die Grenze (älteste geschriebene Rendite gegen Yahoos statt gegen den gespeicherten Vortagsschluss) steht im Kommentar, sie gilt im Nightly genauso.
- P2 `bereinige(…, relevant=…)` mit demselben Fenster.
- P2 Aufrufer: `15y`-Beispiel, `20y`-Hilfetext und `20y` in `shared/data.py` entfernt; `ValueError` bleibt.
- P2 Wächter: Futures-Antwort mit `FUTURE` und verschiedenen Eröffnungs-/Schlusskursen, echte Gruppen, 5d-Mutationen verlangen den Abruf und das Fehlerbild, fünf Quelltext-Mutationen, Altbestand, kurze Antwort, NULL-Lücke außerhalb und im Fenster, eine Kerze.
- `verify_schreiber_nummern.py` setzt `SCHREIB_TAGE = 60`, die erste Zeile entfällt.

Fragen: Sind die Auflagen erfüllt? Schreibt der Stundenlauf jetzt etwas nicht mehr, was er vorher zu Recht schrieb und was auch der Nightly nicht heilt? Neue Fehler? Am Ende FREIGABE / FREIGABE MIT AUFLAGEN / NICHT FREIGEGEBEN.
