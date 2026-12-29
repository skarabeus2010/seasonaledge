# Codex-Review 2026-12-29, Runde 3: Devisen — Kerzen ohne Kurse, Planskript nach Lückenregel

1. **[P2] shared/yahoo_downloader.py:169, :182:** Der Filter kann eine abgeschlossene Intraday-Kerze wieder als laufend behandeln. Reproduziert: 7.12. mit Ständen um 00:00 und 14:00, danach eine leere Kerze vom 8.12.; Metadaten nennen den 8.12. HEAD verwirft den 7.12., der Diff liefert dessen alten 14-Uhr-Kurs als Schluss. Der Zeitstempel-Zweig umgeht `_laeuft_noch`; dadurch kann ein gespeicherter endgültiger Schluss überschrieben werden. Diesen Fall absichern und im Wächter ergänzen.

2. **[P2] scripts/devisen_datum_plan.py:60, zusammen mit :47–49:** Am linken Rand bleibt die Preisgleichheitsheuristik aktiv. Beginnt das Yahoo-Ergebnis am 9.12. und entspricht der gespeicherte Schluss des 8.12. dessen Eröffnung, nimmt `rand` den 8.12. auf und löscht ihn weiterhin als „verschobene Kerze“. Reproduziert mit bereits korrekt datiertem Bestand. Die zugesagte Erhaltung von Wochentagszeilen ist damit unvollständig; auch dieser Fall fehlt im Wächter.

Weitere Prüfergebnisse:

- **25.12.:** Echte Intraday- und Nightly-Schreiber gegen Speicher-DB ergeben auch bei Wiederholung keine Doppelzählung; die gespeicherte Feiertagsrendite bleibt unverändert.
- **4.1.:** Ein gespeicherter 31.12. bleibt erhalten und wird bei der Lückenverrechnung berücksichtigt; der leere 1.1. erhält keine Zeile. Phase C meldet ihn weiterhin als ungeklärt, Phase D erzeugt keine Ersatzzeile.
- **Gespeicherte Pläne:** `--schreiben`, `--zurueck` und `uebertrage()` verwenden weiterhin die gespeicherten Zustände. Alte fehlerhafte Zielpläne werden durch den Fix **nicht** nachträglich korrigiert und müssen neu erstellt werden.
- Parser-Grundlinie, Plan-/Übertragungstests und sämtliche **34 Mutationen** bestanden; keine äquivalente Mutation gefunden. Keine Dateien geändert.

**KEINE FREIGABE**
