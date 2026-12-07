"""Hermes plugin ``carlearn``: turn Microsoft Learn pages into CarLearn audiobook packages.

Tools run inside the Hermes gateway; the dashboard routes in ``dashboard/plugin_api.py`` serve
the finished packages to the CarLearn app. Both share state only through files under
``<HERMES_HOME>/plugin-data/carlearn``.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .core import CarLearnService, ServiceError, Settings
from .core.jobs import JobRecord
from .core.service import format_duration, job_to_api, package_to_api
from .core.settings import COPILOT_PROVIDERS

logger = logging.getLogger("hermes_plugins.carlearn")

PLUGIN_ID = "carlearn"
TOOLSET = "carlearn"
AUX_TASK = "carlearn"
PROGRESS_EDIT_SECONDS = 20.0

CREATE_SCHEMA: dict[str, Any] = {
    "name": "carlearn_create_package",
    "description": (
        "Erzeugt aus einer Lernseite (Microsoft Learn: Modul, Lernpfad, Zertifizierungs-/Prüfungsseite) "
        "ein CarLearn-Lernpaket (Hörbuch mit Visuals) im Hintergrund. Das Paket steht danach direkt in der "
        "CarLearn-App zum Download bereit. "
        "SPRACHE: Gib 'language' an, wenn der Nutzer sie genannt hat. Enthält die URL keinen Sprachpfad wie "
        "'/de-de/' oder '/en-us/' und hat der Nutzer keine Sprache genannt, MUSST du den Nutzer zuerst fragen "
        "('Deutsch oder Englisch?') und darfst das Tool erst danach aufrufen. Unterstützt: de, en. "
        "Das Tool kehrt sofort mit einer Auftrags-ID zurück; der Build dauert mehrere Minuten."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "https-URL der Lernseite, z. B. https://learn.microsoft.com/de-de/training/...",
            },
            "language": {
                "type": "string",
                "enum": ["de", "en"],
                "description": "Sprache des Lernpakets. Weglassen nur, wenn die URL die Sprache eindeutig enthält.",
            },
            "instructions": {
                "type": "string",
                "maxLength": 2000,
                "description": (
                    "Optionale Hinweise des Nutzers zur Erstellung, z. B. 'Fokus auf Prüfungsfragen', "
                    "'mehr Praxisbeispiele', 'kurze Kapitel'. Nur angeben, wenn der Nutzer sie genannt hat."
                ),
            },
        },
        "required": ["url"],
    },
}

STATUS_SCHEMA: dict[str, Any] = {
    "name": "carlearn_job_status",
    "description": "Zeigt Status und Fortschritt von CarLearn-Aufträgen. Ohne job_id: die letzten Aufträge.",
    "parameters": {
        "type": "object",
        "properties": {
            "job_id": {"type": "string", "description": "Auftrags-ID aus carlearn_create_package (optional)."},
            "cancel": {"type": "boolean", "description": "true bricht den laufenden Auftrag ab."},
        },
    },
}

LIST_SCHEMA: dict[str, Any] = {
    "name": "carlearn_list_packages",
    "description": (
        "Listet die fertigen CarLearn-Lernpakete, die die App herunterladen kann (Titel, Sprache, Dauer, Größe)."
    ),
    "parameters": {"type": "object", "properties": {}},
}

DELETE_SCHEMA: dict[str, Any] = {
    "name": "carlearn_delete_package",
    "description": (
        "Löscht ein fertiges CarLearn-Lernpaket vom Hermes-Speicher. Nur nach ausdrücklicher Bitte des Nutzers."
    ),
    "parameters": {
        "type": "object",
        "properties": {"package_id": {"type": "string", "description": "ID aus carlearn_list_packages."}},
        "required": ["package_id"],
    },
}


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _fail(error: ServiceError) -> str:
    return json.dumps(error.to_dict(), ensure_ascii=False)


def data_dir() -> Path:
    try:
        from plugins.plugin_storage import plugin_data_dir

        return Path(plugin_data_dir(PLUGIN_ID))
    except ImportError:
        from hermes_constants import get_hermes_home

        path = Path(get_hermes_home()) / "plugin-data" / PLUGIN_ID
        path.mkdir(parents=True, exist_ok=True)
        return path


def get_secret(name: str) -> str | None:
    try:
        from agent.secret_scope import get_secret as hermes_get_secret
    except ImportError:
        return None
    value = hermes_get_secret(name)
    return str(value) if value else None


def make_llm_bridge(llm: Any) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """LLM requests from the Studio subprocess, answered by Hermes - but only via GitHub Copilot."""

    def bridge(request: dict[str, Any]) -> dict[str, Any]:
        result = llm.complete_structured(
            instructions=str(request.get("instructions", "")),
            input=[{"type": "text", "text": str(request.get("input", ""))}],
            json_schema=request.get("json_schema"),
            json_mode=request.get("json_schema") is None,
            purpose="CarLearn-Lernpaket erzeugen",
            task=AUX_TASK,
        )
        provider = str(getattr(result, "provider", "") or "").lower()
        if provider not in COPILOT_PROVIDERS:
            raise RuntimeError(
                f"CarLearn verwendet ausschließlich GitHub Copilot; Hermes lieferte Provider {provider!r}. "
                "Setze auxiliary.carlearn.provider: copilot."
            )
        return {"text": result.text, "parsed": result.parsed, "model": result.model}

    return bridge


class CarLearnPlugin:
    def __init__(
        self,
        ctx: Any,
        *,
        service_factory: Callable[[Settings], CarLearnService] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ctx = ctx
        self._factory = service_factory or self._default_service
        self._service: CarLearnService | None = None
        self._settings: Settings | None = None
        self._lock = threading.Lock()
        self._clock = clock

    # --- service ---------------------------------------------------------------------------------

    def settings(self) -> Settings:
        return Settings.from_getter(lambda key, default: self.ctx.get_config(key, default))

    def _default_service(self, settings: Settings) -> CarLearnService:
        llm = None
        if settings.model_backend == "hermes":
            llm = make_llm_bridge(self.ctx.llm)
        return CarLearnService(data_dir(), settings, secret=get_secret, llm=llm)

    def service(self) -> CarLearnService:
        settings = self.settings()
        with self._lock:
            if self._service is None or settings != self._settings:
                self._service = self._factory(settings)
                self._settings = settings
            return self._service

    # --- tools -----------------------------------------------------------------------------------

    def create_package(self, args: dict[str, Any], **kwargs: Any) -> str:
        try:
            service = self.service()
            listener = self._conversation_listener(service.settings, kwargs.get("session_key"))
            job = service.create_package(
                str(args.get("url", "")),
                args.get("language"),
                origin="chat",
                listener=listener,
                instructions=args.get("instructions"),
            )
            return _ok(
                job_id=job.id,
                state=job.state,
                language=job.language,
                message=(
                    "Auftrag angenommen. Das Lernpaket wird im Hintergrund erstellt (meist 5-20 Minuten). "
                    "Der Fortschritt erscheint als Nachricht; danach ist es in der CarLearn-App unter "
                    "'Pakete von Hermes' (Wolken-Symbol) verfügbar."
                ),
            )
        except ServiceError as exc:
            return _fail(exc)
        except Exception as exc:
            logger.exception("carlearn_create_package failed")
            return _fail(ServiceError("internal", f"Interner Fehler: {type(exc).__name__}"))

    def job_status(self, args: dict[str, Any], **_: Any) -> str:
        try:
            service = self.service()
            job_id = args.get("job_id")
            if job_id:
                job = service.cancel_job(str(job_id)) if args.get("cancel") else service.job(str(job_id))
                return _ok(job=job_to_api(job))
            return _ok(jobs=[job_to_api(j) for j in service.jobs.recent(limit=10)])
        except ServiceError as exc:
            return _fail(exc)
        except Exception as exc:
            logger.exception("carlearn_job_status failed")
            return _fail(ServiceError("internal", f"Interner Fehler: {type(exc).__name__}"))

    def list_packages(self, _args: dict[str, Any], **_: Any) -> str:
        try:
            service = self.service()
            packages = [{**package_to_api(p), "duration": format_duration(p.duration_ms)} for p in service.packages()]
            return _ok(packages=packages, storage=service.store.usage())
        except ServiceError as exc:
            return _fail(exc)
        except Exception as exc:
            logger.exception("carlearn_list_packages failed")
            return _fail(ServiceError("internal", f"Interner Fehler: {type(exc).__name__}"))

    def delete_package(self, args: dict[str, Any], **_: Any) -> str:
        try:
            self.service().delete_package(str(args.get("package_id", "")))
            return _ok(message="Lernpaket gelöscht.")
        except ServiceError as exc:
            return _fail(exc)
        except Exception as exc:
            logger.exception("carlearn_delete_package failed")
            return _fail(ServiceError("internal", f"Interner Fehler: {type(exc).__name__}"))

    # --- conversation feedback ---------------------------------------------------------------------

    def _conversation_listener(self, settings: Settings, session_key: str | None) -> Callable[[JobRecord], None]:
        """Post one progress message now (bound to this turn) and keep editing it from the job thread."""
        handle = self._post("⏳ CarLearn: Lernpaket wird vorbereitet …")
        last_edit = [self._clock()]

        def listener(job: JobRecord) -> None:
            if job.state == "succeeded":
                text = (
                    f"✅ CarLearn: „{job.title}“ ist fertig ({format_duration(job.duration_ms)}) "
                    "und in CarLearn verfügbar."
                )
                self._edit(handle, text)
                if settings.completion_card:
                    self._card(job, text, session_key)
            elif job.state == "failed":
                self._edit(handle, f"❌ CarLearn: Lernpaket konnte nicht erstellt werden. {job.error or ''}".strip())
            elif job.state == "cancelled":
                self._edit(handle, "⏹️ CarLearn: Auftrag abgebrochen.")
            elif self._clock() - last_edit[0] >= PROGRESS_EDIT_SECONDS:
                last_edit[0] = self._clock()
                self._edit(handle, f"⏳ CarLearn: {job.progress} % - {job.message}")

        return listener

    def _post(self, text: str) -> Any:
        try:
            return self.ctx.post_message(text)
        except Exception:
            logger.debug("carlearn: post_message unavailable", exc_info=True)
            return None

    @staticmethod
    def _edit(handle: Any, text: str) -> None:
        if handle is None or not getattr(handle, "ok", False):
            return
        try:
            handle.edit(text[:2000])
        except Exception:
            logger.debug("carlearn: edit failed", exc_info=True)

    def _card(self, job: JobRecord, text: str, session_key: str | None) -> None:
        if not session_key or not hasattr(self.ctx, "post_card"):
            return
        try:
            self.ctx.post_card({"id": f"carlearn-{job.id}", "text": text[:2000]}, session_key=session_key)
        except Exception:
            logger.debug("carlearn: post_card failed", exc_info=True)

    # --- slash command -----------------------------------------------------------------------------

    def command(self, raw_args: str, **_: Any) -> str:
        try:
            service = self.service()
            packages = service.packages()
            usage = service.store.usage()
            lines = [f"CarLearn: {usage['count']} Pakete, {usage['bytes'] // (1024 * 1024)} MB belegt."]
            lines += [f"• {p.title} ({p.language}, {format_duration(p.duration_ms)})" for p in packages[:10]]
            key = service.signing_key()
            lines.append(f"Signaturschlüssel-Fingerprint: {key['fingerprint'][:16]}…")
            return "\n".join(lines)
        except ServiceError as exc:
            return f"CarLearn: {exc.message}"
        except Exception as exc:
            return f"CarLearn: Fehler - {type(exc).__name__}"


def register(ctx: Any) -> None:
    plugin = CarLearnPlugin(ctx)
    ctx.register_tool("carlearn_create_package", TOOLSET, CREATE_SCHEMA, plugin.create_package, emoji="🎧")
    ctx.register_tool("carlearn_job_status", TOOLSET, STATUS_SCHEMA, plugin.job_status, emoji="🎧")
    ctx.register_tool("carlearn_list_packages", TOOLSET, LIST_SCHEMA, plugin.list_packages, emoji="🎧")
    ctx.register_tool("carlearn_delete_package", TOOLSET, DELETE_SCHEMA, plugin.delete_package, emoji="🎧")
    skill = Path(__file__).parent / "skills" / "carlearn" / "SKILL.md"
    if skill.is_file():
        ctx.register_skill("carlearn", skill, description="Lernpakete für CarLearn aus Microsoft Learn erstellen")
    if hasattr(ctx, "register_command"):
        ctx.register_command("carlearn", plugin.command, description="CarLearn-Lernpakete anzeigen")
    if hasattr(ctx, "register_auxiliary_task"):
        try:
            ctx.register_auxiliary_task(
                AUX_TASK,
                display_name="CarLearn",
                description="KI-Anfragen beim Erstellen von CarLearn-Lernpaketen (nur GitHub Copilot).",
                defaults={"provider": "copilot"},
            )
        except ValueError:
            logger.warning("carlearn: auxiliary task already registered")
