# Codex-Review 2026-12-29, Runde 1: Devisen — laufender Tag fehlt (Diff vor Commit)

1. **[P1] Fertiger Freitag kann einen falschen Schluss überschreiben** — [shared/yahoo_downloader.py:174](../../shared/yahoo_downloader.py). Setzt Yahoo den Freitags-Close zurück, während `regularMarketTime` weiter Freitag nennt, akzeptiert die neue Regel diesen Wert. Mit echtem Parser/Nightly synthetisch reproduziert: gespeicherter Schluss **1,04 → 1,02**, Rendite **→ 0**. `bereinige` und `nachtrag` verhindern das nicht. Die Montagseröffnung heilt beide Werte normalerweise ab dem FX-Lauf **06:17 UTC**; der Reparaturplan mit Stichtag Freitag übernimmt zuvor ebenfalls 1,02. Tagesgleichheit allein reicht deshalb nicht als Kursbestätigung. Eine Yahoo-Wochenend-Rohantwort als Gegenbeleg fehlt.

2. **[P1] Health meldet gesunde Werktage systematisch gelb** — [scripts/daily_health_check.py:155](../../scripts/daily_health_check.py). Der Health-Timer läuft **05:00 UTC**, FX-Intraday beginnt erst **06:17 UTC**; der vorherige Nightly schreibt noch den Vortag. Trotzdem verlangt der Check bereits die heutige Zeile. Reproduziert: 29.12., 05:00 UTC, Stand 28.12. → gelb. Erwartung und Wächterfälle müssen den tatsächlichen Schreibzeitplan berücksichtigen. Zusätzlich fehlt der Neujahrsfall: Ohne Yahoo-Kerze am 1.1. bleibt ein korrekter Stand 31.12. auch am 3.1. gelb.

3. **[P2] Zwei neue Mutationen gelten ausschließlich durch Ausnahmen als erkannt** — [scripts/verify_devisen_datum.py:364](../../scripts/verify_devisen_datum.py), [scripts/verify_devisen_datum.py:387](../../scripts/verify_devisen_datum.py). „Ohne Typprüfung“ liefert nur `TypeError`, „nicht abgefangen“ nur `ValueError`/`OSError`. Diese abgefangenen Ausnahmen zählen anschließend als erfolgreiche Mutationserkennung. Das erfüllt die vorgegebene Wächterregel nicht; erforderlich ist ein Nachweis über den Produktionspfad und dessen Ergebnis.

4. **[P2] Einbindung des Health-Ergebnisses bleibt unbewacht** — [scripts/verify_sitzungsluecke.py:1005](../../scripts/verify_sitzungsluecke.py). Geprüft wird lediglich der Aufruftext. In einer Mutation im Speicher habe ich das Anhängen des Devisen-Checks **und** `downgrade(status)` entfernt: Der gesamte Wächter blieb mit **0 Fehlern** grün. `collect_health_data` braucht einen Verhaltenstest für Prüfeintrag und Gesamtstatus.

Keine Dateien geändert. Parser-Grundlinie und Sitzungslücken-Wächter bestanden; für dessen Lauf wurden Dateilogging und Produktionslocks ausschließlich im Speicher ersetzt.

**KEINE FREIGABE**
