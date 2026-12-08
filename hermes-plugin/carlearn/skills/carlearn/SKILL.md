---
name: carlearn
description: Create learning packages (audiobook + visuals) for the LearnOnTheRoad app from Microsoft Learn pages, check their status and manage them.
---

# Create LearnOnTheRoad learning packages

Use this skill when the user wants a learning page (mainly `learn.microsoft.com`) as an audiobook for
LearnOnTheRoad / Android Auto, e.g. "make a learning package from this", "send this to LearnOnTheRoad",
"Mach mir daraus ein Lernpaket" or "Schick das an LearnOnTheRoad".

Always talk to the user in their language. Pass `ui_language` (`de` or `en`) to `carlearn_create_package` so that
progress messages and errors arrive in that language.

## Steps

1. **Check the URL.** Only `https://` pages of allowed sources (default: `learn.microsoft.com`).
   Modules, learning paths, certification and exam pages are suitable.
2. **Clarify the course language (Sprache) – MANDATORY.**
   - If the user names a language ("in English", "auf Deutsch"), pass `language` (`de` or `en`).
   - If the URL contains a locale path (`/de-de/` → `de`, `/en-us/` → `en`), `language` may be omitted.
   - Otherwise **ask first**, in the user's language: "Should the learning package be created in German or English?"
     ("Soll das Lernpaket auf Deutsch oder Englisch erstellt werden?").
     Only call `carlearn_create_package` after the answer. Do not guess.
   - If the tool answers with `error: "language_required"`, ask exactly this question.
3. **Voice (optional):** if the user asks for a male or female narrator ("männliche/weibliche Stimme"), pass
   `voice` (`male` or `female`). Otherwise omit it; the plugin setting or the course language's default voice
   (German: male, English: female) is used. Do not ask about the voice unprompted.
4. **Start the job** with `carlearn_create_package(url, language, ui_language, voice)`. The tool returns immediately.
   Briefly tell the user that the build takes a few minutes and that progress appears as a message.
   Do NOT poll for the result in a loop.
5. **Status** only on request with `carlearn_job_status(job_id)`; cancel with `cancel: true`.
6. **Done:** the package appears in the LearnOnTheRoad app under "Packages from Hermes" (cloud icon, top right).

## Other tools

- `carlearn_list_packages` – finished packages with title, language, duration.
- `carlearn_delete_package(package_id)` – delete only when the user explicitly asks.

## Errors

| `error` | Meaning | Reaction |
|---|---|---|
| `language_required` | Course language missing | Ask the user: German or English |
| `url_rejected` | Source not allowed / not https | Pass the message on verbatim, do not guess another URL |
| `busy` | Too many running jobs | Try again later |
| `workdir_unavailable` | Working directory (e.g. NAS) unavailable | Pass the message on; the admin must fix the mount |
