**Die Auflagen aus Runde 2 sind weitgehend erfüllt. Ein Randfall bleibt.**

### P1 – Schreibfenster nach dem Nightly

`scripts/intraday_refresh.py:73,94–96`

Krypto läuft auch nach dem Nightly um 21:45 UTC im Winter.

Gegenbeispiel am 31.12. um 23:17 UTC:

- Veralteter Download mit jüngster Kerze vom 29.12.
- Der Stundenlauf darf noch den 24.12. überschreiben.
- Der nächste Nightly am 01.01. schreibt erst ab 25.12.

Ein falscher Schluss vom 24.12. kann damit dauerhaft stehen bleiben.

**Auflage:** Schreibbeginn auf frühestens heute minus sechs Tage begrenzen und diesen Fall testen.

### Bestehende Grenzen

- Das Übergangsproblem bei nachträglichen Kurskorrekturen besteht bereits im Nightly. Die Begründung zur Dividendenskalierung ist nachvollziehbar.
- Kurze Antworten heilt ein vollständiger, erfolgreicher Nightly innerhalb seines Schreibfensters.

### Wächter

Die sechs Quelltextmutationen verlangen jetzt konkrete Fehlerbilder. P2 erfüllt. Die Nightly-Prüfung in `verify_sitzungsluecke.py:720` prüft allerdings nur den Quelltext der Grenzberechnung, nicht das tatsächliche Schreibverhalten.

Nur statisch geprüft, ohne Python oder Node.

**FREIGABE MIT AUFLAGEN**
