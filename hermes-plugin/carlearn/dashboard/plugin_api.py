"""Dashboard API for LearnOnTheRoad, mounted by Hermes at ``/api/plugins/carlearn/`` behind its auth gate.

Every route is a plain ``def`` so file I/O runs in a worker thread, never on the gateway loop.
Messages and errors follow the ``Accept-Language`` header (de/en), else the ``ui_language`` setting.
"""

from __future__ import annotations

import importlib.util
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Annotated, Any

from fastapi import APIRouter, Header
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

_PLUGIN_DIR = Path(__file__).resolve().parent.parent
_MODULE_NAME = "_carlearn_plugin"


def _load_plugin() -> ModuleType:
    """Import the sibling plugin package (``../__init__.py``) without relying on Hermes' plugin loader."""
    for name in ("hermes_plugins.carlearn", _MODULE_NAME):
        module = sys.modules.get(name)
        if module is not None and hasattr(module, "LearnOnTheRoadPlugin"):
            return module
    spec = importlib.util.spec_from_file_location(
        _MODULE_NAME, _PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(_PLUGIN_DIR)]
    )
    if spec is None or spec.loader is None:
        raise ImportError("LearnOnTheRoad plugin package not found")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()
core: Any = sys.modules[plugin.__name__ + ".core.service"]

router = APIRouter()

API_VERSION = 1


AcceptLanguage = Annotated[str | None, Header(max_length=256)]


class CreateJobBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    url: str = Field(min_length=8, max_length=2048)
    # Course (audio) language; uiLanguage only selects the language of job messages.
    language: str | None = Field(default=None, max_length=16)
    instructions: str | None = Field(default=None, max_length=2000)
    ui_language: str | None = Field(default=None, max_length=16, alias="uiLanguage")
    # Narrator voice (male/female); omitted = plugin setting, then the course language's default voice.
    voice: str | None = Field(default=None, max_length=16)


def _settings_from_config() -> Any:
    try:
        from hermes_cli.config import load_config_readonly

        config = load_config_readonly() or {}
    except Exception:
        config = {}
    entry = ((config.get("plugins") or {}).get("entries") or {}).get("carlearn") or {}
    return plugin.Settings.from_mapping(entry.get("settings") or {})


def _hermes_llm() -> Any:
    try:
        from agent.plugin_llm import PluginLlm
    except ImportError:
        return None
    return plugin.make_llm_bridge(PluginLlm(plugin_id="carlearn"))


class _Holder:
    lock = threading.Lock()
    service: Any = None
    settings: Any = None


def service() -> Any:
    settings = _settings_from_config()
    with _Holder.lock:
        if _Holder.service is None or settings != _Holder.settings:
            llm = _hermes_llm() if settings.model_backend == "hermes" else None
            _Holder.service = plugin.LearnOnTheRoadService(
                plugin.data_dir(), settings, secret=plugin.get_secret, llm=llm
            )
            _Holder.settings = settings
        return _Holder.service


def _error(exc: Any, lang: str) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content=exc.to_dict(lang), headers={"Content-Language": lang})


def _key_to_api(key: dict[str, str]) -> dict[str, str]:
    return {"algorithm": key["algorithm"], "publicKey": key["public_key"], "fingerprint": key["fingerprint"]}


def _usage_to_api(usage: dict[str, Any]) -> dict[str, Any]:
    result = {"count": usage["count"], "bytes": usage["bytes"], "quotaBytes": usage["quota_bytes"]}
    if usage.get("error"):
        result["error"] = usage["error"]
    return result


@router.get("/info")
def info(accept_language: AcceptLanguage = None) -> dict[str, Any]:
    svc = service()
    raw = svc.info(svc.ui_language(accept_language))
    return {
        "apiVersion": API_VERSION,
        "plugin": raw["plugin"],
        "languages": raw["languages"],
        "uiLanguage": raw["ui_language"],
        "allowedHosts": raw["allowed_hosts"],
        "storage": _usage_to_api(raw["storage"]),
        "signingKey": _key_to_api(raw["signing_key"]),
    }


@router.get("/signing-key")
def signing_key() -> dict[str, str]:
    return _key_to_api(service().signing_key())


@router.get("/packages", response_model=None)
def list_packages(accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        packages = [core.package_to_api(p) for p in svc.packages()]
        usage = svc.store.usage()
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    return {"packages": packages, "storage": _usage_to_api(usage)}


@router.get("/packages/{package_id}", response_model=None)
def get_package(package_id: str, accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        record, _path = svc.package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    result: dict[str, Any] = core.package_to_api(record)
    return result


@router.get("/packages/{package_id}/download", response_model=None)
def download_package(package_id: str, accept_language: AcceptLanguage = None) -> FileResponse | JSONResponse:
    svc = service()
    try:
        record, path = svc.package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    return FileResponse(
        path,
        media_type="application/vnd.carlearn.package+zip",
        filename=f"{record.id}.clpkg",
        headers={"X-Content-SHA256": record.sha256, "Cache-Control": "no-store"},
    )


@router.delete("/packages/{package_id}", response_model=None)
def delete_package(package_id: str, accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        svc.delete_package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    return {"ok": True}


@router.post("/jobs", response_model=None)
def create_job(body: CreateJobBody, accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    lang = svc.ui_language(body.ui_language or accept_language)
    try:
        job = svc.create_package(
            body.url,
            body.language,
            origin="app",
            instructions=body.instructions,
            ui_language=lang,
            voice=body.voice,
        )
    except plugin.ServiceError as exc:
        return _error(exc, lang)
    result: dict[str, Any] = core.job_to_api(job)
    return result


@router.get("/jobs")
def list_jobs() -> dict[str, Any]:
    return {"jobs": [core.job_to_api(j) for j in service().jobs.recent(limit=20)]}


@router.get("/jobs/{job_id}", response_model=None)
def get_job(job_id: str, accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        job = svc.job(job_id)
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    result: dict[str, Any] = core.job_to_api(job)
    return result


@router.delete("/jobs/{job_id}", response_model=None)
def cancel_job(job_id: str, accept_language: AcceptLanguage = None) -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        job = svc.cancel_job(job_id)
    except plugin.ServiceError as exc:
        return _error(exc, svc.ui_language(accept_language))
    result: dict[str, Any] = core.job_to_api(job)
    return result
