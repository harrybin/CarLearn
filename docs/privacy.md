# Datenschutzerklärung – CarLearn

Stand: Dezember 2026

**Kurz gesagt:** CarLearn erhebt keine personenbezogenen Daten, enthält kein Tracking, keine Werbung und keine Analyse-SDKs. Es werden keine Daten an den Entwickler übertragen.

## App (Android, Android Auto)

- **Lokal gespeichert:** importierte Lernpakete, Hörposition, zuletzt gehörtes Kapitel und Lesezeichen. Alles liegt im privaten App-Speicher des Geräts. Android-Backups sind deaktiviert (`allowBackup=false`).
- **Netzwerk:** Die App lädt in der aktuellen Version nichts aus dem Internet. Ab der Verbindung mit CarLearn Studio (geplant) spricht sie nur mit **deinem eigenen PC im lokalen Netzwerk**, verschlüsselt (TLS mit gepinntem Zertifikat). Unverschlüsselter Verkehr ist gesperrt.
- **Berechtigungen:** Wiedergabe im Vordergrunddienst (Medien), Wake-Lock. Kein Zugriff auf Standort, Kontakte, Mikrofon oder Kamera. Der Datei-Import nutzt den System-Dateiauswähler und gewährt nur Zugriff auf die gewählte Datei.
- **Android Auto:** Die App stellt Titel, Artwork und Wiedergabestatus der Medien-Session bereit. Google verarbeitet diese Daten gemäß den eigenen Bedingungen von Android Auto.

## CarLearn Studio (PC)

Studio läuft auf deinem eigenen Rechner. Es ruft öffentliche Seiten von `learn.microsoft.com` ab und sendet deren Inhalt zur Aufbereitung an das KI-Modell von **GitHub Copilot** unter deinem eigenen GitHub-Konto. Dafür gelten die Datenschutzbestimmungen von GitHub. Sprachsynthese und MP3-Erzeugung laufen offline.

## Kontakt

Fragen und Anliegen bitte als Issue in [github.com/harrybin/CarLearn](https://github.com/harrybin/CarLearn/issues).
