---
name: carlearn
description: Lernpakete (Hörbuch + Visuals) für die CarLearn-App aus Microsoft-Learn-Seiten erstellen, Status prüfen und verwalten.
---

# CarLearn-Lernpakete erstellen

Nutze diesen Skill, wenn der Nutzer eine Lernseite (vor allem `learn.microsoft.com`) als
Hörbuch für CarLearn / Android Auto haben möchte, z. B. „Mach mir daraus ein Lernpaket“ oder
„Schick das an CarLearn“.

## Ablauf

1. **URL prüfen.** Nur `https://`-Seiten der erlaubten Quellen (Standard: `learn.microsoft.com`).
   Geeignet sind Module, Lernpfade sowie Zertifizierungs- und Prüfungsseiten.
2. **Sprache klären – PFLICHT.**
   - Nennt der Nutzer eine Sprache („auf Deutsch“, „in English“), übergib `language` (`de` oder `en`).
   - Enthält die URL einen Sprachpfad (`/de-de/` → `de`, `/en-us/` → `en`), darf `language` fehlen.
   - Sonst **frage zuerst**: „Soll das Lernpaket auf Deutsch oder Englisch erstellt werden?“
     Rufe `carlearn_create_package` erst nach der Antwort auf. Rate nicht.
   - Antwortet das Tool mit `error: "language_required"`, stelle genau diese Frage.
3. **Auftrag starten** mit `carlearn_create_package(url, language)`. Das Tool kehrt sofort zurück.
   Sage dem Nutzer kurz, dass der Build einige Minuten dauert und der Fortschritt als Nachricht erscheint.
   Warte NICHT aktiv in einer Schleife auf das Ergebnis.
4. **Status** nur auf Nachfrage mit `carlearn_job_status(job_id)`; Abbruch mit `cancel: true`.
5. **Fertig:** Das Paket erscheint in der CarLearn-App unter „Pakete von Hermes“ (Wolken-Symbol oben rechts).

## Weitere Tools

- `carlearn_list_packages` – fertige Pakete mit Titel, Sprache, Dauer.
- `carlearn_delete_package(package_id)` – nur auf ausdrücklichen Wunsch löschen.

## Fehlermeldungen

| `error` | Bedeutung | Reaktion |
|---|---|---|
| `language_required` | Sprache fehlt | Nutzer nach Deutsch/Englisch fragen |
| `url_rejected` | Quelle nicht erlaubt / kein https | Meldung wörtlich weitergeben, keine andere URL raten |
| `busy` | Zu viele laufende Aufträge | Später erneut versuchen |
