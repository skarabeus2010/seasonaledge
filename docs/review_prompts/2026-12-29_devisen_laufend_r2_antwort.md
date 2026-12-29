# Codex-Review 2026-12-29, Runde 2: Devisen — laufender Tag fehlt (Freigabe mit Auflage)

1. **[P2] scripts/verify_sitzungsluecke.py:1043** – Die neue Integrationsprobe startet über `collect_health_data()` auch echte HTTP-Prüfungen: vier Durchläufe erzeugen **24 HEAD-Aufrufe mit jeweils 15 Sekunden Timeout**. Das kann das lokale und das Deployment-Gate minutenlang verzögern. Auflage: HTTP-Prüfung in dieser Probe stubben und anschließend wiederherstellen.

Die vier Altbefunde sind ansonsten behoben. Bei **Befund 4** genügt die Kombination aus ausgeführtem Health-Eintrag und unmittelbar gebundenem `downgrade(status)` für diesen Aufruf; der Gesamtstatus ist damit allerdings nicht dynamisch nachgewiesen. Alle **31 Parser- und 22 Health-Mutationen** erzeugten Ergebnisabweichungen.

**Restrisiko bei shared/yahoo_downloader.py:136:** Zeitlich auseinanderlaufende Preise verwerfen die laufende Kerze tatsächlich. Intraday/Nightly behalten dann vorhandene Tageswerte und können trotzdem erfolgreich enden; die Datumsprüfung erkennt deren veralteten Kurs nicht. Ein passender Folgeabruf aktualisiert sie, eine vorhandene nächste Tageseröffnung liefert später den Schluss. Die Häufigkeit lässt sich aus der gelieferten Momentaufnahme nicht abschätzen. Der Reparaturplan schließt den heutigen Tag weiterhin aus.

Keine Dateien geändert, keinen vollständigen Wächter gestartet.

**FREIGABE MIT AUFLAGEN**
