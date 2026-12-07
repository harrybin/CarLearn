# ADR 005 - CarLearn Studio als Windows-PC-App

- Status: Akzeptiert
- Datum: 2026-12-07

## Kontext

Android ist der Offline-Player, das Hermes-Plugin die Agent-Integration auf dem
Raspberry Pi. Die CPU-intensive Kurserzeugung braucht eine bedienbare PC-App:
Ein Pi-Test erreichte nach 90 Minuten erst 64 Prozent. Die bestehende Python-Pipeline
muss unverändert wiederverwendbar bleiben. React ist ein bevorzugter UI-Stack.

## Entscheidung

`desktop/` enthält React/TypeScript in **pywebview mit Windows WebView2**.
Die gebündelten, vertrauenswürdigen UI-Dateien sprechen über die pywebview-Bridge
direkt mit Python. Keine UI-HTTP-API, kein zusätzlicher Backend-Dienst, kein
.NET-Projekt und keine Node-Laufzeit in der ausgelieferten App. WebView2 nutzt
intern die Windows-Interop von pywebview; dies ist keine .NET-Anwendungsarchitektur.

Ein separater Python-Worker ruft `carlearn_studio.pipeline.build_package` auf.
Fortschritt kommt als JSON-Zeilen, Abbruch über eine auftragsspezifische
`cancel.request`-Datei und ein Cancellation-Event. Kein blockierender stdin-Leser:
Dieser blockierte im Windows-Test das Laden nativer NumPy-Bibliotheken.
Die bestehenden validierten Kapitelentwürfe bleiben im Studio-Cache. Nach einem
Neustart können dieselbe URL und Sprache erneut gestartet werden. Ein abgebrochener
Auftrag wird nie als fertiges Paket angeboten.

Ein optionaler Token liegt ausschließlich im Windows Credential Manager.
Der Worker liest ihn selbst und setzt ihn nur in seiner Prozessumgebung für das
Copilot SDK. Alternativ wird die vorhandene Copilot-CLI-Anmeldung verwendet.
Die UI kann gespeicherte Secrets weder abfragen noch zurücklesen.

Nur nach explizitem Start der Kopplung bindet die App die vorhandene authentifizierte
HTTPS-API an eine konkrete private IPv4-Adresse. Zertifikat-Pinning, einmaliges
QR-Pairing und signierte Pakete bleiben unverändert. Ein Desktop-Adapter ergänzt
eine authentifizierte Bibliotheksliste, ohne die parallele Studio-Entwicklung zu ändern.

## Alternativen

- Tauri + Python-Sidecar: zusätzliche Rust-Toolchain und zwei Prozess-/IPC-Systeme,
  ohne Nutzen für die bereits vollständig vorhandene Python-Pipeline.
- Electron: unnötig zweite Chromium-/Node-Laufzeit auf Windows.
- Native Python-Widgets: weniger passend zur gewünschten React-Oberfläche.
- .NET: zusätzlicher Stack und Python-Interop statt direkter Bibliotheksnutzung.

## Konsequenzen

- PyInstaller-One-Directory als portables Windows-ZIP, mit Python und nativen
  Bibliotheken; WebView2 Runtime ist Voraussetzung. Keine Administration nötig.
- Frontend-Build braucht Node, der Nutzer nicht. Keine CDN-Skripte, kein Remote-UI,
  kein HTML aus Kursen. React escaped Inhalte; CSP sperrt Netzwerk und Navigation.
- Download der verifizierten Piper-Stimmen beim ersten Erzeugen wie im Studio.
  Keine TTS-Cloud. CLI und Desktop teilen die Implementierung, aber standardmäßig
  nicht die privaten Datenordner oder Signierschlüssel.
- Der Worker kann bei erzwungenem Schließen beendet werden; unfertige Aufträge
  bleiben fortsetzbar, bereits fertig erzeugte Pakete bleiben erhalten.
