# Codex-Review 2026-12-29, Runde 4: Devisen — Kerzen ohne Kurse, Planskript nach Lückenregel

Die beiden konkreten Runde-3-Befunde sind behoben. Zwei Punkte bleiben:

1. **[P1] Wochenendkerzen lassen Freitag wieder als laufend gelten** — `shared/yahoo_downloader.py:166`: `juengster` wird erst **nach** dem Wochenendfilter bestimmt. Reproduziert: Freitag 14 Uhr, Close 1,04, danach Sonntag 22 Uhr → Freitag bleibt mit 1,04 erhalten, obwohl sein Schluss unbekannt ist. Auch der Metadatenzweig ist betroffen. Den jüngsten Rohkerzentag vor dem Wochenendfilter merken; entsprechende Wächter ergänzen.

2. **[P2] Neuer Metadatenfall prüft den Datumswächter nicht wirksam** — `scripts/verify_devisen_datum.py:151`, Mutation bei `:415`: Beim Entfernen der `juengster`-Bedingung wird ausschließlich der Intradayfall rot. Im Metadatenfall scheitert bereits der Vergleich „Kurszeit Montag gegen `juengster` Dienstag“. Zusätzlich Kurszeit **Dienstag** mit passendem Kurs verwenden, damit allein die Datumsbedingung den alten Montag ausschließt.

Parser-Grundlinie, 35/35 Mutationen und Plan-/Schreibproben im Speicher bestanden; keine äquivalente Mutation gefunden. Leere Downloads und mehrere Stände desselben Tages unauffällig. Der Randfilter-Rückbau wird erkannt. Anwenden-Probe wegen temporärer Dateien unter read-only nicht vollständig ausführbar.

**KEINE FREIGABE**
