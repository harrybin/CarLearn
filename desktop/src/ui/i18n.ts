export type Lang = "de" | "en";
export type LanguageSetting = "system" | Lang;

const de = {
    "update.title": "Studio aktualisieren",
    "update.currentVersion": "Installiert: {version}",
    "update.available": "Verfügbar: {version}",
    "update.idle": "Prüft stabile Versionen im öffentlichen GitHub-Repository.",
    "update.checking": "Version wird geprüft …",
    "update.current": "Studio ist aktuell.",
    "update.downloading": "Setup wird heruntergeladen …",
    "update.verifying": "SHA-256 wird geprüft …",
    "update.staging": "Update wird sicher vorbereitet …",
    "update.ready": "Update geprüft und bereit.",
    "update.restarting": "Studio beendet sich für das Update …",
    "update.installed": "Update installiert.",
    "update.error": "Update fehlgeschlagen. Erneut prüfen und versuchen.",
    "update.source":
        "In der Quellcode-Version sind nur Versionsprüfungen verfügbar.",
    "update.active":
        "Produktion läuft. Installation ist bis zum Abschluss gesperrt.",
    "update.check": "Nach Updates suchen",
    "update.download": "Setup herunterladen und prüfen",
    "update.install": "Installieren und neu starten",
    "update.confirm":
        "Studio wird geschlossen und aktualisiert. Kurse, Einstellungen und Entwürfe bleiben erhalten. Jetzt installieren?",
    "update.cancel": "Abbrechen",
    "tab.studio": "Kurs erstellen",
    "tab.library": "Bibliothek",
    "tab.pairing": "Handy koppeln",
    "tab.settings": "Einstellungen",
    "nav.label": "Hauptnavigation",
    "brand.logo": "LearnOnTheRoad Logo",
    "brand.workspace": "DEIN LERN-WORKSPACE",
    "mini.running": "Produktion läuft · {progress}%",
    "mini.background": "Produktion im Hintergrund",
    "side.local": "Lokal auf deinem PC",
    "side.tagline1": "Deine Stimme. Dein Tempo.",
    "side.tagline2": "Dein Wissen. Auf deinem Handy.",
    "header.eyebrow": "WISSEN WIRD HÖRBAR",
    "header.connected": "Studio verbunden",
    "header.connecting": "Studio verbindet …",
    "footer.text": "Fürs Lernen gebaut. Nicht für die Cloud.",
    "bridge.missing":
        "Desktop-Verbindung fehlt. Bitte LearnOnTheRoad Studio als Windows-App starten.",

    "send.paired":
        "Freigegeben. Öffne LearnOnTheRoad auf dem Handy im selben WLAN – der Kurs wird automatisch geladen.",
    "send.unpaired":
        "Noch kein Handy gekoppelt: QR-Code mit der LearnOnTheRoad-App scannen, danach lädt das Handy den Kurs automatisch.",
    "send.button": "An Handy senden",
    "send.again": "Erneut senden",
    "delivery.waitingPaired":
        "Wartet aufs Handy – LearnOnTheRoad auf dem Handy öffnen (gleiches WLAN).",
    "delivery.waitingUnpaired":
        "Erst koppeln: QR-Code mit der LearnOnTheRoad-App scannen.",
    "delivery.transferring": "Wird übertragen … {progress} %",
    "delivery.sent": "Übertragen – das Handy importiert den Kurs.",
    "delivery.received": "Auf dem Handy ✓",
    "delivery.outdated":
        "Umbenannt – erneut senden, damit das Handy den neuen Titel bekommt.",

    "inlinePair.label": "Handy koppeln",
    "qr.alt": "Einmaliger QR-Code zur sicheren Studio-Kopplung",
    "inlinePair.eyebrow": "EINMAL KOPPELN",
    "inlinePair.title": "Mit LearnOnTheRoad scannen – dann geht der Kurs los.",
    "inlinePair.text":
        "In der LearnOnTheRoad-App „QR-Code scannen“ tippen. Nach der Kopplung lädt das Handy wartende Kurse automatisch. Beim nächsten Mal ist kein Scan mehr nötig.",

    "hero.title": "Dein nächster Aha-Moment. Auf deinem Handy.",
    "hero.text1":
        "Aus Microsoft Learn wird ein Hörkurs mit synchronen Visuals.",
    "hero.text2": "Audio und Bilder entstehen direkt hier auf deinem PC.",
    "form.eyebrow": "01 / QUELLE",
    "form.title": "Was möchtest du lernen?",
    "form.url": "Microsoft-Learn-URL",
    "form.urlPlaceholder": "https://learn.microsoft.com/de-de/training/…",
    "form.urlHint": "Zertifikat, Lernpfad, Modul oder einzelne Lerneinheit.",
    "form.language": "Sprache des Hörkurses",
    "form.voice": "Stimme",
    "form.voiceHint":
        "Offline-Stimme von Piper. Die Wahl bleibt beim Fortsetzen erhalten.",
    "voice.male": "Männlich",
    "voice.female": "Weiblich",
    "voice.option": "{gender} · {name}",
    "form.examCode": "Prüfungscode",
    "form.courseTitle": "Kurstitel",
    "form.titlePlaceholder": "Wird aus der Seite übernommen",
    "form.detecting": "Titel und Prüfungscode werden erkannt …",
    "form.identityHint":
        "Leer lassen = automatisch erkennen. Beides später in der Bibliothek änderbar.",
    "form.codeInvalid":
        "Prüfungscode wie GH-200 oder AB-730 – oder leer lassen.",
    "form.detect": "Erkennen",
    "form.instructions": "Hinweise zur Erstellung (optional)",
    "form.parallelism": "Parallele Kapitel",
    "form.parallelismHint":
        "2–5 Kapitel gleichzeitig für KI und Audio/Visuals. Standard: 2; höhere Werte benötigen mehr Arbeitsspeicher und CPU.",
    "form.instructionsPlaceholder":
        "z. B. „Mehr Praxisbeispiele aus dem Alltag“\n„Prüfungsrelevante Begriffe wiederholen“\n„Kapitel kurz halten, Fachbegriffe auf Englisch lassen“",
    "form.instructionsHint":
        "Copilot berücksichtigt die Hinweise bei Struktur und Text.",
    "form.submit": "Hörkurs erstellen",
    "form.footer":
        "Copilot erstellt die Inhalte. Piper spricht sie offline ein.",
    "studio.resumed":
        "Produktion wird fortgesetzt; fertige Kapitel werden übernommen.",
    "studio.discarded":
        "Verworfen. Quelle ist eingetragen – mit „Hörkurs erstellen“ neu starten.",
    "studio.pauseTitle": "Eine Pause ist kein Neustart.",
    "studio.pauseText":
        "Fertige Kapiteltexte und Audio bleiben erhalten. Nach einer Unterbrechung setzt „Produktion fortsetzen“ dort an.",

    "card.eyebrow": "02 / PRODUKTION",
    "card.notes": "Hinweise: {notes}",
    "card.idle": "Bereit, wenn du es bist.",
    "card.runningFor": "läuft seit {elapsed}",
    "card.finished": "abgeschlossen",
    "card.progress": "Fortschritt",
    "card.progressLabel": "Gesamtfortschritt",
    "card.resume": "Produktion fortsetzen ↻",
    "card.discard": "Verwerfen / neu starten",
    "card.reuseHint":
        "Fertige Kapiteltexte und Audiodateien werden wiederverwendet.",
    "card.current": "Aktuell",
    "card.stalled":
        "Arbeitet noch … seit über einer Minute keine neue Meldung. Lange Kapitel brauchen beim Vertonen etwas Zeit.",
    "card.cancelling": "Wird angehalten …",
    "card.cancel": "Anhalten",
    "card.empty": "Während der Erstellung kannst du hier jede Phase verfolgen.",
    "state.running": "Läuft",
    "state.interrupted": "Unterbrochen",
    "state.failed": "Fehlgeschlagen",
    "state.done": "Fertig",
    "stage.start": "Vorbereitung",
    "stage.crawl": "Quellen lesen",
    "stage.structure": "Kapitel schreiben",
    "stage.media": "Audio & Visuals",
    "stage.completed": "Paket bereit",
    "counter.working": "Kapitel {current} von {total}",
    "counter.done": "{completed} von {total} Kapiteln fertig",
    "phase.synthesis": "Sprachsynthese",
    "phase.encode": "Audio kodieren",
    "phase.visuals": "Visuals",
    "phase.packaging": "Paket erstellen",
    "phase.chapter": "Medienwarteschlange",
    "phase.counter": "{completed} / {total}",
    "phase.segments": "{completed} / {total} Segmente",
    "phase.visualCount": "{completed} / {total} Visuals",
    "phase.elapsed": "Phase dauert seit: {elapsed}",
    "phase.eta": "Restzeit dieser Phase (geschaetzt): {remaining}",

    "library.title": "Deine Hörkurse",
    "library.subtitle": "Fertige, signierte Pakete für dein Handy.",
    "library.explorer": "Im Explorer öffnen ↗",
    "library.emptyTitle": "Dein Wissen bekommt hier ein Zuhause.",
    "library.emptyText":
        "Erstelle deinen ersten Hörkurs. Fertige Pakete erscheinen automatisch.",
    "library.emptyAction": "Ersten Kurs erstellen →",
    "library.meta": "{chapters} Kapitel · {minutes} Min. · {language}",
    "library.voice": "Stimme: {voice}",
    "library.signed": "Ed25519-signiert · {date}",
    "library.openOriginal": "Original öffnen ↗",
    "library.notes": "Hinweise zur Erstellung",
    "library.renamed": "Umbenannt und neu signiert – ohne neue Produktion.",
    "library.original": "Original: {title}",
    "library.sourceUrl": "Original-Adresse",
    "library.save": "Speichern",
    "library.rename": "Umbenennen",
    "library.listen": "Anhören ▶",
    "library.drafts": "Entwürfe & unterbrochene Aufträge",
    "library.resume": "Fortsetzen ↻",
    "common.cancel": "Abbrechen",
    "common.delete": "Löschen",

    "pair.eyebrow": "DEIN WISSEN GEHT MIT",
    "pair.title": "Vom PC aufs Handy.",
    "pair.step1": "PC und Android-Handy mit demselben privaten WLAN verbinden.",
    "pair.step2":
        "„Freigabe & QR-Code starten“ klicken. Die IP-Adresse dieses PCs wird automatisch erkannt und steckt im QR-Code.",
    "pair.step3":
        "In der LearnOnTheRoad-App auf dem Handy „QR-Code scannen“ tippen und den Code scannen. Ältere App: Code mit einer Scanner-App öffnen.",
    "pair.step4":
        "Fertig: Die Kopplung bleibt gespeichert. Kurse schickst du in der Bibliothek mit „An Handy senden“.",
    "pair.detecting": "Netzwerkadresse wird erkannt …",
    "pair.detected": "Erkannt:",
    "pair.noHost":
        "Keine private WLAN- oder LAN-Adresse gefunden. PC mit dem Heimnetz verbinden und neu suchen oder unter „Erweitert“ eintragen.",
    "pair.advanced": "Erweitert",
    "pair.network": "Netzwerk für die Kopplung",
    "pair.recommended": " – empfohlen",
    "pair.manual": "IPv4-Adresse manuell eingeben",
    "pair.manualHint":
        "Nur nötig, wenn die erkannte Adresse nicht passt. Windows: Einstellungen → Netzwerk & Internet → Eigenschaften.",
    "pair.rescan": "Netzwerk neu suchen",
    "pair.start": "Freigabe & QR-Code starten →",
    "pair.phonePaired": "Handy gekoppelt",
    "pair.lastSeen": " · zuletzt gesehen {time}",
    "pair.forgotten":
        "Kopplung aufgehoben. Für ein Handy erneut den QR-Code scannen.",
    "pair.forget": "Kopplung aufheben",
    "pair.stop": "Freigabe stoppen",
    "pair.security1":
        "Port 8765 · TLS 1.2+ · Zertifikat-Pinning · Token erforderlich.",
    "pair.security2":
        "Firewall nur im privaten Netz freigeben. Kein Cloud-Upload.",
    "pair.scan": "Mit LearnOnTheRoad scannen",
    "pair.another":
        "Für ein weiteres Handy Freigabe stoppen und erneut starten.",
    "pair.secret":
        "Der QR-Code ist ein Zugangsschlüssel. Nicht teilen oder fotografieren.",
    "pair.offTitle": "Nur an, wenn du es willst.",
    "pair.offText": "Die Netzwerkfreigabe ist standardmäßig aus.",

    "settings.languageEyebrow": "SPRACHE / LANGUAGE",
    "settings.languageTitle": "Sprache der App",
    "settings.languageLabel": "Anzeigesprache",
    "settings.languageSystem": "Windows-Sprache ({language})",
    "settings.languageHint":
        "Gilt sofort für Oberfläche, Meldungen und neue Produktionen. Die Sprache des Hörkurses wählst du beim Erstellen.",
    "auth.unchecked": "Noch nicht geprüft",
    "auth.eyebrow": "GITHUB COPILOT",
    "auth.title": "Deine Anmeldung",
    "auth.text":
        "Nutze deine bestehende Copilot-CLI-Anmeldung oder einen GitHub-Token mit Copilot-Berechtigung.",
    "auth.loginStarted":
        "Anmeldung im separaten Copilot-Fenster abschließen, danach prüfen.",
    "auth.login": "Copilot anmelden ↗",
    "auth.signedIn": "Angemeldet · {source}",
    "auth.vault": "Windows-Tresor",
    "auth.signedOut": "Nicht angemeldet",
    "auth.check": "Anmeldung prüfen",
    "auth.hint":
        "Die erste Prüfung kann die Copilot-Laufzeit herunterladen und etwas dauern.",
    "token.eyebrow": "OPTIONAL / WINDOWS-TRESOR",
    "token.title": "Token sicher hinterlegen",
    "token.saved": "Token im Windows Credential Manager gespeichert.",
    "token.label": "GitHub-Token",
    "token.placeholder": "Wird niemals zurückgelesen oder angezeigt",
    "token.save": "Sicher speichern",
    "token.removed": "Gespeicherten Token entfernt.",
    "token.remove": "Token entfernen",
    "token.hint":
        "Nur im Windows Credential Manager, nie in Einstellungen, Paketen oder Logs. Die App zeigt gespeicherte Tokens nicht an.",
    "logs.title": "Studio-Protokoll",
    "logs.hint":
        "Lokale Phasenmeldungen, keine SDK-Debugausgaben oder Zugangsdaten.",
    "logs.label": "Protokoll",
    "logs.empty": "Noch keine Ereignisse.",

    "delete.title": "„{label}“ löschen?",
    "delete.package":
        "Das signierte Paket und alle Arbeitsdaten werden von diesem PC entfernt.",
    "delete.job":
        "Der Auftrag und seine Arbeitsdaten werden von diesem PC entfernt; ein Fortsetzen ist danach nicht mehr möglich.",
    "delete.running": "Die Produktion läuft gerade und wird dabei beendet.",
    "delete.phone":
        "Ein noch nicht abgeholter Versand ans Handy wird zurückgezogen. Auf dem Handy bereits gespeicherte Kurse bleiben erhalten.",
    "delete.done": "Gelöscht: {label}",
    "delete.stopAndDelete": "Anhalten und löschen",
    "delete.confirm": "Endgültig löschen",

    "player.label": "Vorschau-Player",
    "player.eyebrow": "Vorschau · signiert geprüft",
    "player.checking": "Paket wird geprüft …",
    "player.close": "Schließen ✕",
    "player.chapters": "Kapitel",
    "player.showChapters": "Kapitel anzeigen ({count})",
    "player.hideChapters": "Kapitel ausblenden ({count})",
    "player.currentChapter": "Aktuell: Kapitel {number} von {count}",
    "player.loading": "Kapitel wird geladen …",
    "player.back": "15 Sekunden zurück",
    "player.forward": "15 Sekunden vor",
    "player.pause": "Pause",
    "player.play": "Abspielen",
    "player.position": "Position",
    "player.speed": "Tempo",
    "player.showText": "Text einblenden",
    "player.transcript": "Transkript",
} as const;

export type MessageKey = keyof typeof de;

const en: Record<MessageKey, string> = {
    "update.title": "Update Studio",
    "update.currentVersion": "Installed: {version}",
    "update.current": "Studio is up to date.",
    "update.available": "Available: {version}",
    "update.idle": "Checks stable releases in the public GitHub repository.",
    "update.checking": "Checking version …",
    "update.downloading": "Downloading setup …",
    "update.verifying": "Verifying SHA-256 …",
    "update.staging": "Preparing the update safely …",
    "update.ready": "Update verified and ready.",
    "update.restarting": "Studio is exiting for the update …",
    "update.installed": "Update installed.",
    "update.error": "Update failed. Check again to retry.",
    "update.source": "Source installations support version checks only.",
    "update.active":
        "Production is active. Installation is blocked until it finishes.",
    "update.check": "Check for updates",
    "update.download": "Download and verify setup",
    "update.install": "Install and restart",
    "update.confirm":
        "Studio will close and update. Courses, settings and drafts will be preserved. Install now?",
    "update.cancel": "Cancel",
    "tab.studio": "Create course",
    "tab.library": "Library",
    "tab.pairing": "Pair phone",
    "tab.settings": "Settings",
    "nav.label": "Main navigation",
    "brand.logo": "LearnOnTheRoad logo",
    "brand.workspace": "YOUR LEARNING WORKSPACE",
    "mini.running": "Production running · {progress}%",
    "mini.background": "Production in the background",
    "side.local": "Local on your PC",
    "side.tagline1": "Your voice. Your pace.",
    "side.tagline2": "Your knowledge. On your phone.",
    "header.eyebrow": "KNOWLEDGE YOU CAN HEAR",
    "header.connected": "Studio connected",
    "header.connecting": "Studio connecting …",
    "footer.text": "Built for learning. Not for the cloud.",
    "bridge.missing":
        "Desktop connection missing. Please start LearnOnTheRoad Studio as the Windows app.",

    "send.paired":
        "Shared. Open LearnOnTheRoad on the phone on the same Wi-Fi – the course downloads automatically.",
    "send.unpaired":
        "No phone paired yet: scan the QR code with the LearnOnTheRoad app, then the phone downloads the course automatically.",
    "send.button": "Send to phone",
    "send.again": "Send again",
    "delivery.waitingPaired":
        "Waiting for the phone – open LearnOnTheRoad on the phone (same Wi-Fi).",
    "delivery.waitingUnpaired":
        "Pair first: scan the QR code with the LearnOnTheRoad app.",
    "delivery.transferring": "Transferring … {progress} %",
    "delivery.sent": "Transferred – the phone is importing the course.",
    "delivery.received": "On the phone ✓",
    "delivery.outdated":
        "Renamed – send again so the phone gets the new title.",

    "inlinePair.label": "Pair phone",
    "qr.alt": "One-time QR code for secure Studio pairing",
    "inlinePair.eyebrow": "PAIR ONCE",
    "inlinePair.title":
        "Scan with LearnOnTheRoad – then the course is on its way.",
    "inlinePair.text":
        "In the LearnOnTheRoad app, tap “Scan QR code”. After pairing, the phone downloads waiting courses automatically. Next time no scan is needed.",

    "hero.title": "Your next aha moment. On your phone.",
    "hero.text1":
        "Microsoft Learn becomes an audio course with synchronized visuals.",
    "hero.text2": "Audio and images are created right here on your PC.",
    "form.eyebrow": "01 / SOURCE",
    "form.title": "What do you want to learn?",
    "form.url": "Microsoft Learn URL",
    "form.urlPlaceholder": "https://learn.microsoft.com/en-us/training/…",
    "form.urlHint": "Certification, learning path, module or single unit.",
    "form.language": "Audio course language",
    "form.voice": "Voice",
    "form.voiceHint": "Offline Piper voice. Resuming keeps the chosen voice.",
    "voice.male": "Male",
    "voice.female": "Female",
    "voice.option": "{gender} · {name}",
    "form.examCode": "Exam code",
    "form.courseTitle": "Course title",
    "form.titlePlaceholder": "Taken from the page",
    "form.detecting": "Detecting title and exam code …",
    "form.identityHint":
        "Leave empty = detect automatically. Both can be changed later in the library.",
    "form.codeInvalid": "Exam code like GH-200 or AB-730 – or leave empty.",
    "form.detect": "Detect",
    "form.instructions": "Authoring notes (optional)",
    "form.parallelism": "Parallel chapters",
    "form.parallelismHint":
        "2–5 chapters at once for AI and audio/visuals. Default: 2; higher values need more memory and CPU.",
    "form.instructionsPlaceholder":
        "e.g. “More real-world examples”\n“Repeat exam-relevant terms”\n“Keep chapters short”",
    "form.instructionsHint":
        "Copilot takes the notes into account for structure and text.",
    "form.submit": "Create audio course",
    "form.footer": "Copilot creates the content. Piper narrates it offline.",
    "studio.resumed": "Resuming production; finished chapters are reused.",
    "studio.discarded":
        "Discarded. The source is filled in – start again with “Create audio course”.",
    "studio.pauseTitle": "A pause is not a restart.",
    "studio.pauseText":
        "Finished chapter texts and audio are kept. After an interruption, “Resume production” continues from there.",

    "card.eyebrow": "02 / PRODUCTION",
    "card.notes": "Notes: {notes}",
    "card.idle": "Ready when you are.",
    "card.runningFor": "running for {elapsed}",
    "card.finished": "finished",
    "card.progress": "Progress",
    "card.progressLabel": "Overall progress",
    "card.resume": "Resume production ↻",
    "card.discard": "Discard / start over",
    "card.reuseHint": "Finished chapter texts and audio files are reused.",
    "card.current": "Current",
    "card.stalled":
        "Still working … no new message for over a minute. Long chapters take a while to narrate.",
    "card.cancelling": "Stopping …",
    "card.cancel": "Stop",
    "card.empty": "Follow every phase here while the course is being created.",
    "state.running": "Running",
    "state.interrupted": "Interrupted",
    "state.failed": "Failed",
    "state.done": "Done",
    "stage.start": "Preparing",
    "stage.crawl": "Reading sources",
    "stage.structure": "Writing chapters",
    "stage.media": "Audio & visuals",
    "stage.completed": "Package ready",
    "counter.working": "Chapter {current} of {total}",
    "counter.done": "{completed} of {total} chapters done",
    "phase.synthesis": "Speech synthesis",
    "phase.encode": "Encoding audio",
    "phase.visuals": "Visuals",
    "phase.packaging": "Packaging",
    "phase.chapter": "Media queue",
    "phase.counter": "{completed} / {total}",
    "phase.segments": "{completed} / {total} segments",
    "phase.visualCount": "{completed} / {total} visuals",
    "phase.elapsed": "Phase elapsed: {elapsed}",
    "phase.eta": "Estimated phase remaining: {remaining}",

    "library.title": "Your audio courses",
    "library.subtitle": "Finished, signed packages for your phone.",
    "library.explorer": "Open in Explorer ↗",
    "library.emptyTitle": "Your knowledge gets a home here.",
    "library.emptyText":
        "Create your first audio course. Finished packages appear automatically.",
    "library.emptyAction": "Create first course →",
    "library.meta": "{chapters} chapters · {minutes} min · {language}",
    "library.voice": "Voice: {voice}",
    "library.signed": "Ed25519-signed · {date}",
    "library.openOriginal": "Open original ↗",
    "library.notes": "Authoring notes",
    "library.renamed": "Renamed and re-signed – without a new production.",
    "library.original": "Original: {title}",
    "library.sourceUrl": "Original address",
    "library.save": "Save",
    "library.rename": "Rename",
    "library.listen": "Listen ▶",
    "library.drafts": "Drafts & interrupted jobs",
    "library.resume": "Resume ↻",
    "common.cancel": "Cancel",
    "common.delete": "Delete",

    "pair.eyebrow": "YOUR KNOWLEDGE COMES ALONG",
    "pair.title": "From PC to phone.",
    "pair.step1":
        "Connect the PC and the Android phone to the same private Wi-Fi.",
    "pair.step2":
        "Click “Start sharing & QR code”. This PC's IP address is detected automatically and included in the QR code.",
    "pair.step3":
        "In the LearnOnTheRoad app on the phone, tap “Scan QR code” and scan the code. Older app: open the code with a scanner app.",
    "pair.step4":
        "Done: the pairing is saved. Send courses from the library with “Send to phone”.",
    "pair.detecting": "Detecting network address …",
    "pair.detected": "Detected:",
    "pair.noHost":
        "No private Wi-Fi or LAN address found. Connect the PC to your home network and search again, or enter it under “Advanced”.",
    "pair.advanced": "Advanced",
    "pair.network": "Network for pairing",
    "pair.recommended": " – recommended",
    "pair.manual": "Enter IPv4 address manually",
    "pair.manualHint":
        "Only needed if the detected address doesn't fit. Windows: Settings → Network & internet → Properties.",
    "pair.rescan": "Search network again",
    "pair.start": "Start sharing & QR code →",
    "pair.phonePaired": "Phone paired",
    "pair.lastSeen": " · last seen {time}",
    "pair.forgotten": "Unpaired. Scan the QR code again to pair a phone.",
    "pair.forget": "Unpair",
    "pair.stop": "Stop sharing",
    "pair.security1":
        "Port 8765 · TLS 1.2+ · certificate pinning · token required.",
    "pair.security2":
        "Allow the firewall only on private networks. No cloud upload.",
    "pair.scan": "Scan with LearnOnTheRoad",
    "pair.another": "For another phone, stop sharing and start again.",
    "pair.secret":
        "The QR code is an access key. Don't share or photograph it.",
    "pair.offTitle": "Only on when you want it.",
    "pair.offText": "Network sharing is off by default.",

    "settings.languageEyebrow": "SPRACHE / LANGUAGE",
    "settings.languageTitle": "App language",
    "settings.languageLabel": "Display language",
    "settings.languageSystem": "Windows language ({language})",
    "settings.languageHint":
        "Applies immediately to the interface, messages and new productions. You choose the audio course language when creating a course.",
    "auth.unchecked": "Not checked yet",
    "auth.eyebrow": "GITHUB COPILOT",
    "auth.title": "Your sign-in",
    "auth.text":
        "Use your existing Copilot CLI sign-in or a GitHub token with Copilot access.",
    "auth.loginStarted":
        "Finish signing in in the separate Copilot window, then check.",
    "auth.login": "Sign in to Copilot ↗",
    "auth.signedIn": "Signed in · {source}",
    "auth.vault": "Windows vault",
    "auth.signedOut": "Not signed in",
    "auth.check": "Check sign-in",
    "auth.hint":
        "The first check may download the Copilot runtime and take a moment.",
    "token.eyebrow": "OPTIONAL / WINDOWS VAULT",
    "token.title": "Store a token securely",
    "token.saved": "Token saved in Windows Credential Manager.",
    "token.label": "GitHub token",
    "token.placeholder": "Never read back or displayed",
    "token.save": "Save securely",
    "token.removed": "Stored token removed.",
    "token.remove": "Remove token",
    "token.hint":
        "Only in Windows Credential Manager, never in settings, packages or logs. The app never shows stored tokens.",
    "logs.title": "Studio log",
    "logs.hint": "Local phase messages, no SDK debug output or credentials.",
    "logs.label": "Log",
    "logs.empty": "No events yet.",

    "delete.title": "Delete “{label}”?",
    "delete.package":
        "The signed package and all working data are removed from this PC.",
    "delete.job":
        "The job and its working data are removed from this PC; it can't be resumed afterwards.",
    "delete.running": "The production is running and will be stopped.",
    "delete.phone":
        "A delivery the phone hasn't picked up yet is withdrawn. Courses already stored on the phone are kept.",
    "delete.done": "Deleted: {label}",
    "delete.stopAndDelete": "Stop and delete",
    "delete.confirm": "Delete permanently",

    "player.label": "Preview player",
    "player.eyebrow": "Preview · signature verified",
    "player.checking": "Verifying package …",
    "player.close": "Close ✕",
    "player.chapters": "Chapters",
    "player.showChapters": "Show chapters ({count})",
    "player.hideChapters": "Hide chapters ({count})",
    "player.currentChapter": "Current: chapter {number} of {count}",
    "player.loading": "Loading chapter …",
    "player.back": "Back 15 seconds",
    "player.forward": "Forward 15 seconds",
    "player.pause": "Pause",
    "player.play": "Play",
    "player.position": "Position",
    "player.speed": "Speed",
    "player.showText": "Show text",
    "player.transcript": "Transcript",
};

export const catalogs: Record<Lang, Record<MessageKey, string>> = { de, en };

let current: Lang = "de";

export function setLanguage(lang: Lang) {
    current = lang;
    if (typeof document !== "undefined") document.documentElement.lang = lang;
}

export function language(): Lang {
    return current;
}

/** BCP 47 locale for dates and numbers. */
export function locale(): string {
    return current === "en" ? "en-US" : "de-DE";
}

export function t(
    key: MessageKey,
    params: Record<string, string | number> = {},
): string {
    return catalogs[current][key].replace(
        /\{(\w+)\}/g,
        (match, name: string) =>
            name in params ? String(params[name]) : match,
    );
}
