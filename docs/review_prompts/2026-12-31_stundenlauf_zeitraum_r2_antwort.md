**Die Auflagen aus Runde 1 sind weitgehend erfüllt. Die Fenstergrenze bleibt problematisch.**

### P1 – Dauerhaft falsche Rendite weiterhin möglich

`scripts/intraday_refresh.py:152–157`  
`scripts/nightly_refresh.py:100–109`

Der Stundenlauf zählt ab der jüngsten Kerze zurück, der Nightly ab heute.

Gegenbeispiel am 31.12., jüngste Kerze vom 29.12.:

- Schreibbeginn beider Läufe ist der 24.12.
- Yahoo korrigiert den Schluss vom 23.12. von 100 auf 101.
- Beide Läufe schreiben für den 24.12. bei Schluss 102 die Rendite `ln(102/101)`.
- Der gespeicherte Schluss vom 23.12. bleibt 100. Phase D erkennt nichts.

Bei noch älteren Downloads kann der Stundenlauf sogar außerhalb der Nightly-Reichweite schreiben.

**Auflage:** Schreibfenster zusätzlich am Lauftag begrenzen und die Renditekonsistenz am Übergang ausdrücklich absichern. Der Kommentar allein genügt nicht.

### P2 – Mutationstests akzeptieren weiterhin Ausnahmen

`scripts/verify_sitzungsluecke.py:724`

Die fünf Quelltextmutationen verwenden `not fall()`. Eine abgefangene Ausnahme kann damit weiterhin als erfolgreicher Mutationsnachweis gelten. Je Mutation das erwartete fachliche Fehlerbild verlangen.

### Übrige Fragen

- **Entfallene Schreibvorgänge:** Für reguläre, vollständige Downloads sehe ich keinen neuen dauerhaften Datenverlust. Bei verkürzten Antworten kann die erste Kerze fehlen. Der Nightly kann sie innerhalb seiner Reichweite nachladen.
- **Lückenprüfung, Futures-Metadaten, produktive Gruppen, Zeitraumvalidierung und Aufrufer:** Auflagen erfüllt.
- **Grenztest:** `kurze_antwort()` prüft den unveränderten ersten Schluss, aber nicht die Konsistenz der anschließenden Rendite.

Nur statisch geprüft, ohne Python oder Node.

**NICHT FREIGEGEBEN**
