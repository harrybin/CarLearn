# LearnOnTheRoad – Benutzerhandbuch

LearnOnTheRoad spielt Lernkurse auf Android mit Audio, synchronen Bildern und
Text ab. Android Auto ist optional. Kurse erstellt Studio auf einem Windows-PC
aus Microsoft-Learn-Seiten; alternativ kann ein eigener Hermes-Host helfen.
Nach dem Import funktioniert die Wiedergabe ohne Netzwerk.

Die folgenden Abbildungen zeigen die tatsächlichen Oberflächen mit Beispieldaten:
Die Telefonbilder stammen aus einem isolierten Android-Emulator, die
Studio-Bilder aus einer headless gerenderten Oberfläche. Produktionsfortschritt
und fertiger Kurs in den Studio-Bildern sind illustrative Zustände, keine echte
Produktion. Die Mediensteuerung wurde zuvor auf einem Emulator aufgenommen.

## Installation und Voraussetzungen

- **Android:** Installiere LearnOnTheRoad über den für dich verfügbaren
  Google-Play-Testzugang. Eine allgemeine Verfügbarkeit im Produktions-Store ist
  damit nicht zugesichert. Der Beispielkurs ist bereits enthalten.
- **Windows:** Lade `LearnOnTheRoad-Studio-Setup-<Version>-windows-x64.exe` (Intel/AMD-PCs)
  oder `LearnOnTheRoad-Studio-Setup-<Version>-windows-arm64.exe` (Windows 11 auf ARM, z. B.
  Snapdragon) aus einem stabilen [GitHub-Release](https://github.com/harrybin/LearnOnTheRoad/releases).
  Benötigt werden für x64 Windows 10/11 und .NET Framework 4.6.2 oder neuer,
  für ARM64 Windows 11 und .NET Framework 4.8.1 (vorinstalliert), jeweils mit
  WebView2 Evergreen; fehlende Voraussetzungen installiert das Setup von Microsoft nach.
  Python und Node sind für die installierte App nicht nötig. Schließe Studio, bevor du das
  Setup erneut ausführst: Es beendet ein laufendes Studio, auch während einer Produktion.
  Windows-Builds sind ohne eingerichtete Signierung unsigniert; Windows kann
  deshalb eine Warnung anzeigen. Prüfe Quelle und Prüfsumme, statt Warnungen
  automatisch zu umgehen. Details: [Windows-Installation](desktop.md#installation-windows-setup).
- Für die Erstellung brauchst du Internet, ein GitHub-Konto mit Copilot-Zugang,
  freien Speicher und Zeit für die lokale Sprachsynthese. Beim ersten Einsatz
  werden Copilot-Laufzeit und Stimmen bei Bedarf heruntergeladen.

## Copilot in Studio einrichten

Öffne **Einstellungen** in Studio. Über **Bei Copilot anmelden** meldest du
dich interaktiv in der installierten Copilot CLI an und wählst danach
**Anmeldung prüfen**. Die CLI muss dafür im PATH liegen. Alternativ kannst du
ein GitHub-Token mit Copilot-Berechtigung über **Sicher speichern** im Windows
Credential Manager ablegen. Ein gewöhnliches Repository-Token genügt nicht.
**Token entfernen** löscht diesen Tresoreintrag, nicht die CLI-Anmeldung.
Teile weder Token noch Anmeldedaten oder Kopplungscodes.

## Kurs am PC erstellen

![Studio-Formular zur Kurserstellung](images/studio-create.png)

*Studio-Oberfläche mit isolierten Beispieldaten.*

1. Öffne **Kurs erstellen** und gib eine HTTPS-Adresse von
   `learn.microsoft.com` ein: Zertifizierung, Lernpfad, Modul oder einzelne
   Lerneinheit. Für einen ersten Versuch eignet sich eine einzelne Einheit.
2. Wähle Hörbuchsprache und Stimme. Prüfungscode und Titel werden, falls
   ermittelbar, vorgeschlagen und können angepasst werden. Optionale
   Autorenhinweise beschreiben den gewünschten Schwerpunkt.
3. **Parallele Kapitel** steuert die Auslastung; Standard sind zwei. Mehr
   Parallelität braucht mehr Arbeitsspeicher und CPU.
4. Starte die Produktion. Studio zeigt Phasen und Fortschritt. **Stoppen**
   fordert einen Abbruch an; ein laufender Arbeitsschritt kann noch dauern.
   Unterbrochene oder fehlgeschlagene Aufträge lassen sich fortsetzen; bereits
   fertige Entwürfe und Audio werden nach Möglichkeit wiederverwendet.

![Studio-Produktionsanzeige](images/studio-progress.png)

*Illustrativer Produktionszustand, keine tatsächliche laufende Produktion.*

In der **Bibliothek** kannst du fertige Kurse anhören, umbenennen, löschen,
die ursprüngliche Quelle öffnen und an das Handy senden. Im Vorschauplayer
lässt sich die zunächst eingeklappte Kapitelliste einblenden; Textabsätze können
zum Springen verwendet werden.

![Studio-Bibliothek mit Beispielkurs](images/studio-library.png)

*Studio-Bibliothek mit illustrativem Beispielkurs.*

## Handy koppeln und Kurs übertragen

![Auswahl des Kursziels auf Android](images/manual-import-auswahl.png)

*Kursziel und Dateiimport im Android-Emulator.*

1. Verbinde PC und Handy mit demselben privaten WLAN. Öffne in Studio
   **Handy koppeln** und starte **Freigabe & QR-Code starten**; alternativ
   wähle bei einem fertigen Kurs **An Handy senden**.
2. Tippe auf dem Handy in der Bibliothek auf das QR-Symbol und scanne den
   QR-Code aus deinem Studio. Der integrierte Scanner startet die Kopplung
   unmittelbar. Der einmalige QR-Code enthält Zugangsdaten und darf nicht
   geteilt werden.
3. Wähle am PC **An Handy senden** und öffne die Android-App. Sie fragt die
   Freigabe ab, lädt das Paket und importiert es. Studio zeigt den Zustand bis
   **Auf dem Handy** an. Nach einem Neustart muss die Freigabe bei Bedarf erneut
   gestartet werden; die Kopplung bleibt erhalten.
4. Alternativ wähle auf dem Handy **Kurs erstellen → Datei öffnen …** und
   eine `.clpkg`-Datei. Für signierte Dateien muss zuvor das Studio mit dem
   passenden Signaturschlüssel gekoppelt sein.

Das Handy kann auch über **Kurs erstellen → PC** eine Learn-URL, Sprache und
optionale Hinweise an das gekoppelte Studio senden. Lade zuerst die Vorschau
und starte anschließend die Erzeugung. Laufende Aufträge und Fehler werden in
der App angezeigt.

![Studio-Kopplung auf Android](images/manual-studio-kopplung.png)

*Android-Eingabemaske vor der Kopplung, ohne Zugangsdaten.*

## Bibliothek und Wiedergabe

![Android-Bibliothek](images/manual-bibliothek.png)

*Bibliothek auf einem Android-Emulator.*

Die Bibliothek zeigt Kurse und Fortschritt. Kapitel sind zunächst eingeklappt:
Tippe auf **Kapitel anzeigen**, um ein Kapitel zu wählen. **Weiterhören**
setzt die letzte Position fort, auch wenn die Liste eingeklappt ist. Das
Papierkorb-Symbol entfernt einen Kurs nach Bestätigung samt lokalem Fortschritt
und zugehörigen Lesezeichen.

![Ausgeklappte Kapitel in der Android-Bibliothek](images/manual-kapitel.png)

*Der Beispielkurs mit eingeblendeten Kapiteln.*

![Android-Player](images/manual-player.png)

*Player auf einem Android-Emulator.*

Im Player stehen Wiedergabe/Pause, Kapitelwechsel, 15 Sekunden vor/zurück und
der Positionsregler bereit. Ein synchrones Bild und der aktuelle Text erscheinen
zur passenden Stelle; tippe auf ein Bild für die Vollbildansicht. Die
Geschwindigkeit lässt sich von 0,8 bis 2-fach durchschalten. **Timer** schaltet
zwischen 15, 30, 45 und 60 Minuten und anschließend wieder aus. **Nochmal**
springt zum Anfang des aktuellen markierten Abschnitts. Unter dem Player stehen
gegebenenfalls Merksätze und die Quellenangabe.

**Merken** legt ein Lesezeichen an. Öffne **Lesezeichen** in Bibliothek oder
Player, um gespeicherte Stellen anzusehen oder einzeln zu löschen. Tippe auf
einen Eintrag und wähle **Audiostelle in der App abspielen** oder, falls eine
sichere Quelle vorhanden ist, **Originalquelle im Browser öffnen**. Bei älteren
Kursen kann nur die ausdrücklich gekennzeichnete Kursquelle verfügbar sein;
ohne geeignete Quelle bleibt die Browseraktion deaktiviert. Für den Browser
werden eine passende App und eine Netzwerkverbindung benötigt.

![Lesezeichenliste](images/manual-lesezeichen.png)

*Gespeicherte Stelle im Beispielkurs.*

![Aktionen eines Lesezeichens](images/manual-lesezeichen-aktionen.png)

*Aktionsdialog mit ausdrücklich gekennzeichneter Kursquelle.*

## Android Auto

Verbinde das Handy mit einem kompatiblen Android-Auto-Fahrzeug. Android Auto
stellt die Medienoberfläche bereit: Kurse und Kapitel durchsuchen und Audio
abspielen. Der Fortschritt wird mit der Handy-App geteilt. Das Cover zeigt ein
kurzes, kontrastreiches Fahrbild; vollständige Diagramme und laufende
Untertitel bleiben auf dem Handy. Es gibt keine eigene Fahrzeugoberfläche.
Bediene das Handy nicht während der Fahrt. Verfügbarkeit einzelner Aktionen
hängt von Android Auto und dem Fahrzeug ab.

![Mediensteuerung auf dem Handy](images/phone-media-controls.png)

*Handy-Mediensteuerung mit dem reduzierten Fahrbild; kein Android-Auto-Screenshot.*

## Optional: Hermes

Hermes ist eine optionale Integration auf deinem eigenen Host. Installation,
Copilot-Token, geschützte Dashboard-Anmeldung und HTTPS-Zugang sind im
[Hermes-Leitfaden](hermes.md) beschrieben. In der Android-Bibliothek öffnet
das Wolkensymbol die Verbindung: HTTPS-Adresse, Benutzername und Passwort des
Dashboards eingeben. Vergleiche den angezeigten Signaturschlüssel-Fingerabdruck
mit dem Wert deines Hosts. Bei einer Schlüsseländerung nur nach eigener Prüfung
vertrauen.

![Hermes-Verbindung in Android](images/manual-hermes.png)

*Hermes-Einstellungen auf einem Emulator ohne Zugangsdaten.*

Nach der Verbindung kannst du vorhandene Pakete laden oder mit einer
Microsoft-Learn-URL und Sprache einen neuen Auftrag erstellen. Hermes kann
auch per Chat mit einer URL und Sprache beauftragt werden. Das Herunterladen
prüft Prüfsumme und Signatur vor dem Import.

## Datenschutz, Löschen und Updates

Android speichert Kurse, Fortschritt und Lesezeichen lokal; Backups der App
sind deaktiviert. Studio lädt Microsoft-Learn-Seiten und sendet deren Inhalt
zur Verarbeitung an GitHub Copilot. Sprachsynthese und MP3-Erzeugung erfolgen
lokal. Optionale Verbindungen gehen zum eigenen PC oder Hermes-Host. Einzelheiten:
[Datenschutz](privacy.md).

Das Löschen eines Kurses am Handy löscht ihn nicht am PC und umgekehrt. Studio
behält bei der Deinstallation Kurse und Einstellungen; gemeinsame Entwurfs-
und Audio-Caches bleiben beim Löschen eines einzelnen Kurses erhalten. Die
Studio-Daten liegen standardmäßig unter `%LOCALAPPDATA%\CarLearnStudio`; der
Copilot-Tresoreintrag ist separat. Sichere benötigte Daten und Schlüssel vor
einer manuellen Entfernung.

Studio prüft unter **Einstellungen → Studio aktualisieren** auf stabile
Releases. Download, Prüfung und Installation erfordern deine Bestätigung;
während einer Produktion ist die Installation gesperrt. Studio startet nach dem
Update automatisch neu. Von Version 0.1.6 oder älter ist ein Update in der App nicht
möglich: Studio schließen und das neue Setup einmal ausführen; beim nächsten Start
entfernt Studio die alte Installation, Kurse und Einstellungen bleiben erhalten. Android-Updates
erfolgen über den jeweils verfügbaren Play-Zugang.

## Häufige Probleme

| Problem | Vorgehen |
|---|---|
| Studio startet nicht | WebView2 und Voraussetzungen prüfen; aktuelles vollständiges Setup verwenden. |
| Copilot-Anmeldung fehlt | CLI-Anmeldung prüfen oder Copilot-berechtigtes Token sicher speichern. |
| Kursproduktion dauert lange | Phase und Fortschritt prüfen; große Kurse benötigen Zeit und Speicher. Unterbrochene Aufträge können fortgesetzt werden. |
| Handy erreicht PC nicht | Gleiches privates WLAN, Freigabe, passende PC-Adresse und Firewall für Port 8765 prüfen; Gastnetz-Isolation vermeiden. |
| QR-Code bereits benutzt oder Zertifikat falsch | Freigabe neu starten, neuen Code scannen und Fingerabdruck vergleichen. |
| Datei wird abgelehnt | Mit dem ursprünglichen Studio koppeln und die Datei erneut öffnen; Prüfsummen- oder Signaturfehler nicht umgehen. |
| Hermes-Schlüssel geändert | Ursache am eigenen Host prüfen und den Fingerabdruck unabhängig vergleichen, bevor du den neuen Schlüssel akzeptierst. |
| Originalquelle fehlt | Ältere Pakete enthalten möglicherweise nur eine Kursquelle oder gar keine sichere Quelle; Audio bleibt davon unabhängig. |

Weitere Details und Fehlerfälle: [Studio für Windows](desktop.md),
[Hermes](hermes.md) und [Android Auto](android-auto.md).
