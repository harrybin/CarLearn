"""Hermes plugin ``carlearn``: turn Microsoft Learn pages into LearnOnTheRoad audiobook packages.

Tools run inside the Hermes gateway; the dashboard routes in ``dashboard/plugin_api.py`` serve
the finished packages to the LearnOnTheRoad app. Both share state only through files under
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

from .core import CarLearnService as CarLearnService
from .core import LearnOnTheRoadService, ServiceError, Settings
from .core.i18n import DEFAULT_UI_LANGUAGE, UI_LANGUAGES, resolve_ui_language, t
from .core.jobs import JobRecord
from .core.language import COURSE_LANGUAGES
from .core.service import format_duration, job_to_api, package_to_api
from .core.settings import COPILOT_PROVIDERS, VOICES

logger = logging.getLogger("hermes_plugins.carlearn")

# Durable Hermes identities preserve installed tools, settings, permissions and data.
PLUGIN_ID = "carlearn"
TOOLSET = "carlearn"
AUX_TASK = "carlearn"
PROGRESS_EDIT_SECONDS = 20.0


def tool_schemas(lang: str = DEFAULT_UI_LANGUAGE) -> dict[str, dict[str, Any]]:
    """Tool schemas with descriptions in ``lang``; ``language`` is the course language, ``ui_language`` the chat's."""
    return {
        "carlearn_create_package": {
            "name": "carlearn_create_package",
            "description": t("tool.create.description", lang),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": t("tool.create.url", lang)},
                    "language": {
                        "type": "string",
                        "enum": list(COURSE_LANGUAGES),
                        "description": t("tool.create.language", lang),
                    },
                    "voice": {
                        "type": "string",
                        "enum": list(VOICES),
                        "description": t("tool.create.voice", lang),
                    },
                    "ui_language": {
                        "type": "string",
                        "enum": list(UI_LANGUAGES),
                        "description": t("tool.create.ui_language", lang),
                    },
                },
                "required": ["url"],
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
        "carlearn_job_status": {
            "name": "carlearn_job_status",
            "description": t("tool.status.description", lang),
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": t("tool.status.job_id", lang)},
                    "cancel": {"type": "boolean", "description": t("tool.status.cancel", lang)},
                },
            },
        },
        "carlearn_list_packages": {
            "name": "carlearn_list_packages",
            "description": t("tool.list.description", lang),
            "parameters": {"type": "object", "properties": {}},
        },
        "carlearn_delete_package": {
            "name": "carlearn_delete_package",
            "description": t("tool.delete.description", lang),
            "parameters": {
                "type": "object",
                "properties": {"package_id": {"type": "string", "description": t("tool.delete.package_id", lang)}},
                "required": ["package_id"],
            },
        },
    }


_DEFAULT_SCHEMAS = tool_schemas()
CREATE_SCHEMA = _DEFAULT_SCHEMAS["carlearn_create_package"]
STATUS_SCHEMA = _DEFAULT_SCHEMAS["carlearn_job_status"]
LIST_SCHEMA = _DEFAULT_SCHEMAS["carlearn_list_packages"]
DELETE_SCHEMA = _DEFAULT_SCHEMAS["carlearn_delete_package"]


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _fail(error: ServiceError, lang: str = DEFAULT_UI_LANGUAGE) -> str:
    return json.dumps(error.to_dict(lang), ensure_ascii=False)


def _internal(exc: Exception) -> ServiceError:
    return ServiceError.of("internal", "internal", detail=type(exc).__name__)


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


def make_llm_bridge(llm: Any, lang: str = DEFAULT_UI_LANGUAGE) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """LLM requests from the Studio subprocess, answered by Hermes - but only via GitHub Copilot."""

    def bridge(request: dict[str, Any]) -> dict[str, Any]:
        result = llm.complete_structured(
            instructions=str(request.get("instructions", "")),
            input=[{"type": "text", "text": str(request.get("input", ""))}],
            json_schema=request.get("json_schema"),
            json_mode=request.get("json_schema") is None,
            purpose="Build a LearnOnTheRoad learning package",
            task=AUX_TASK,
        )
        provider = str(getattr(result, "provider", "") or "").lower()
        if provider not in COPILOT_PROVIDERS:
            raise RuntimeError(t("llm.copilot_only", lang, provider=repr(provider)))
        return {"text": result.text, "parsed": result.parsed, "model": result.model}

    return bridge


class LearnOnTheRoadPlugin:
    def __init__(
        self,
        ctx: Any,
        *,
        service_factory: Callable[[Settings], LearnOnTheRoadService] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ctx = ctx
        self._factory = service_factory or self._default_service
        self._service: LearnOnTheRoadService | None = None
        self._settings: Settings | None = None
        self._lock = threading.Lock()
        self._clock = clock

    # --- service ---------------------------------------------------------------------------------

    def settings(self) -> Settings:
        return Settings.from_getter(lambda key, default: self.ctx.get_config(key, default))

    def _default_service(self, settings: Settings) -> LearnOnTheRoadService:
        llm = None
        if settings.model_backend == "hermes":
            llm = make_llm_bridge(self.ctx.llm, settings.ui_language)
        return LearnOnTheRoadService(data_dir(), settings, secret=get_secret, llm=llm)

    def service(self) -> LearnOnTheRoadService:
        settings = self.settings()
        with self._lock:
            if self._service is None or settings != self._settings:
                self._service = self._factory(settings)
                self._settings = settings
            return self._service

    # --- tools -----------------------------------------------------------------------------------

    def _lang(self, args: dict[str, Any] | None = None) -> str:
        """Message language: the tool's ``ui_language`` argument, else the ``ui_language`` setting."""
        try:
            default = self.settings().ui_language
        except Exception:
            default = DEFAULT_UI_LANGUAGE
        value = (args or {}).get("ui_language")
        return resolve_ui_language(str(value) if value else None, default)

    def create_package(self, args: dict[str, Any], **kwargs: Any) -> str:
        lang = self._lang(args)
        try:
            service = self.service()
            listener = self._conversation_listener(service.settings, kwargs.get("session_key"), lang)
            job = service.create_package(
                str(args.get("url", "")),
                args.get("language"),
                origin="chat",
                listener=listener,
                instructions=args.get("instructions"),
                voice=args.get("voice"),
                ui_language=lang,
            )
            return _ok(
                job_id=job.id,
                state=job.state,
                language=job.language,
                voice=job.voice,
                ui_language=job.ui_language,
                message=t("tool.created", lang),
            )
        except ServiceError as exc:
            return _fail(exc, lang)
        except Exception as exc:
            logger.exception("carlearn_create_package failed")
            return _fail(_internal(exc), lang)

    def job_status(self, args: dict[str, Any], **_: Any) -> str:
        lang = self._lang(args)
        try:
            service = self.service()
            job_id = args.get("job_id")
            if job_id:
                job = service.cancel_job(str(job_id)) if args.get("cancel") else service.job(str(job_id))
                return _ok(job=job_to_api(job))
            return _ok(jobs=[job_to_api(j) for j in service.jobs.recent(limit=10)])
        except ServiceError as exc:
            return _fail(exc, lang)
        except Exception as exc:
            logger.exception("carlearn_job_status failed")
            return _fail(_internal(exc), lang)

    def list_packages(self, args: dict[str, Any], **_: Any) -> str:
        lang = self._lang(args)
        try:
            service = self.service()
            packages = [{**package_to_api(p), "duration": format_duration(p.duration_ms)} for p in service.packages()]
            return _ok(packages=packages, storage=service.store.usage())
        except ServiceError as exc:
            return _fail(exc, lang)
        except Exception as exc:
            logger.exception("carlearn_list_packages failed")
            return _fail(_internal(exc), lang)

    def delete_package(self, args: dict[str, Any], **_: Any) -> str:
        lang = self._lang(args)
        try:
            self.service().delete_package(str(args.get("package_id", "")))
            return _ok(message=t("tool.deleted", lang))
        except ServiceError as exc:
            return _fail(exc, lang)
        except Exception as exc:
            logger.exception("carlearn_delete_package failed")
            return _fail(_internal(exc), lang)

    # --- conversation feedback ---------------------------------------------------------------------

    def _conversation_listener(
        self, settings: Settings, session_key: str | None, lang: str = DEFAULT_UI_LANGUAGE
    ) -> Callable[[JobRecord], None]:
        """Post one progress message now (bound to this turn) and keep editing it from the job thread."""
        handle = self._post(t("chat.preparing", lang))
        last_edit = [self._clock()]

        def listener(job: JobRecord) -> None:
            if job.state == "succeeded":
                text = t("chat.done", lang, title=job.title, duration=format_duration(job.duration_ms))
                self._edit(handle, text)
                if settings.completion_card:
                    self._card(job, text, session_key)
            elif job.state == "failed":
                self._edit(handle, t("chat.failed", lang, error=job.error or "").strip())
            elif job.state == "cancelled":
                self._edit(handle, t("chat.cancelled", lang))
            elif self._clock() - last_edit[0] >= PROGRESS_EDIT_SECONDS:
                last_edit[0] = self._clock()
                self._edit(handle, t("chat.progress", lang, progress=job.progress, message=job.message))

        return listener

    def _post(self, text: str) -> Any:
        try:
            return self.ctx.post_message(text)
        except Exception:
            logger.debug("LearnOnTheRoad: post_message unavailable", exc_info=True)
            return None

    @staticmethod
    def _edit(handle: Any, text: str) -> None:
        if handle is None or not getattr(handle, "ok", False):
            return
        try:
            handle.edit(text[:2000])
        except Exception:
            logger.debug("LearnOnTheRoad: edit failed", exc_info=True)

    def _card(self, job: JobRecord, text: str, session_key: str | None) -> None:
        if not session_key or not hasattr(self.ctx, "post_card"):
            return
        try:
            self.ctx.post_card({"id": f"carlearn-{job.id}", "text": text[:2000]}, session_key=session_key)
        except Exception:
            logger.debug("LearnOnTheRoad: post_card failed", exc_info=True)

    # --- slash command -----------------------------------------------------------------------------

    def command(self, raw_args: str, **_: Any) -> str:
        lang = self._lang()
        try:
            service = self.service()
            packages = service.packages()
            usage = service.store.usage()
            lines = [t("command.summary", lang, count=usage["count"], mb=usage["bytes"] // (1024 * 1024))]
            lines += [f"• {p.title} ({p.language}, {format_duration(p.duration_ms)})" for p in packages[:10]]
            key = service.signing_key()
            lines.append(t("command.fingerprint", lang, fingerprint=key["fingerprint"][:16]))
            return "\n".join(lines)
        except ServiceError as exc:
            return f"LearnOnTheRoad: {exc.render(lang)}"
        except Exception as exc:
            return t("command.error", lang, detail=type(exc).__name__)


# Existing integrations may import the old class name.
CarLearnPlugin = LearnOnTheRoadPlugin


def register(ctx: Any) -> None:
    plugin = LearnOnTheRoadPlugin(ctx)
    lang = plugin._lang()
    schemas = tool_schemas(lang)
    handlers = {
        "carlearn_create_package": plugin.create_package,
        "carlearn_job_status": plugin.job_status,
        "carlearn_list_packages": plugin.list_packages,
        "carlearn_delete_package": plugin.delete_package,
    }
    for name, handler in handlers.items():
        ctx.register_tool(name, TOOLSET, schemas[name], handler, emoji="🎧")
    skill = Path(__file__).parent / "skills" / "carlearn" / "SKILL.md"
    if skill.is_file():
        ctx.register_skill("carlearn", skill, description=t("skill.description", lang))
    if hasattr(ctx, "register_command"):
        ctx.register_command("carlearn", plugin.command, description=t("command.description", lang))
    if hasattr(ctx, "register_auxiliary_task"):
        try:
            ctx.register_auxiliary_task(
                AUX_TASK,
                display_name="LearnOnTheRoad",
                description=t("aux.description", lang),
                defaults={"provider": "copilot"},
            )
        except ValueError:
            logger.warning("LearnOnTheRoad: auxiliary task already registered")
