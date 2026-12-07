"""Dashboard API for the CarLearn app, mounted by Hermes at ``/api/plugins/carlearn/`` behind its auth gate.

Every route is a plain ``def`` so file I/O runs in a worker thread, never on the gateway loop.
"""

from __future__ import annotations

import importlib.util
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

_PLUGIN_DIR = Path(__file__).resolve().parent.parent
_MODULE_NAME = "_carlearn_plugin"


def _load_plugin() -> ModuleType:
    """Import the sibling plugin package (``../__init__.py``) without relying on Hermes' plugin loader."""
    for name in ("hermes_plugins.carlearn", _MODULE_NAME):
        module = sys.modules.get(name)
        if module is not None and hasattr(module, "CarLearnPlugin"):
            return module
    spec = importlib.util.spec_from_file_location(
        _MODULE_NAME, _PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(_PLUGIN_DIR)]
    )
    if spec is None or spec.loader is None:
        raise ImportError("carlearn plugin package not found")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


plugin = _load_plugin()
core: Any = sys.modules[plugin.__name__ + ".core.service"]

router = APIRouter()

API_VERSION = 1


class CreateJobBody(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    language: str | None = Field(default=None, max_length=16)
    instructions: str | None = Field(default=None, max_length=2000)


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
            _Holder.service = plugin.CarLearnService(plugin.data_dir(), settings, secret=plugin.get_secret, llm=llm)
            _Holder.settings = settings
        return _Holder.service


def _error(exc: Any) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content=exc.to_dict())


def _key_to_api(key: dict[str, str]) -> dict[str, str]:
    return {"algorithm": key["algorithm"], "publicKey": key["public_key"], "fingerprint": key["fingerprint"]}


def _usage_to_api(usage: dict[str, Any]) -> dict[str, Any]:
    result = {"count": usage["count"], "bytes": usage["bytes"], "quotaBytes": usage["quota_bytes"]}
    if usage.get("error"):
        result["error"] = usage["error"]
    return result


@router.get("/info")
def info() -> dict[str, Any]:
    raw = service().info()
    return {
        "apiVersion": API_VERSION,
        "plugin": raw["plugin"],
        "languages": raw["languages"],
        "allowedHosts": raw["allowed_hosts"],
        "storage": _usage_to_api(raw["storage"]),
        "signingKey": _key_to_api(raw["signing_key"]),
    }


@router.get("/signing-key")
def signing_key() -> dict[str, str]:
    return _key_to_api(service().signing_key())


@router.get("/packages", response_model=None)
def list_packages() -> dict[str, Any] | JSONResponse:
    svc = service()
    try:
        packages = [core.package_to_api(p) for p in svc.packages()]
        usage = svc.store.usage()
    except plugin.ServiceError as exc:
        return _error(exc)
    return {"packages": packages, "storage": _usage_to_api(usage)}


@router.get("/packages/{package_id}", response_model=None)
def get_package(package_id: str) -> dict[str, Any] | JSONResponse:
    try:
        record, _path = service().package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc)
    result: dict[str, Any] = core.package_to_api(record)
    return result


@router.get("/packages/{package_id}/download", response_model=None)
def download_package(package_id: str) -> FileResponse | JSONResponse:
    try:
        record, path = service().package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc)
    return FileResponse(
        path,
        media_type="application/vnd.carlearn.package+zip",
        filename=f"{record.id}.clpkg",
        headers={"X-Content-SHA256": record.sha256, "Cache-Control": "no-store"},
    )


@router.delete("/packages/{package_id}", response_model=None)
def delete_package(package_id: str) -> dict[str, Any] | JSONResponse:
    try:
        service().delete_package(package_id)
    except plugin.ServiceError as exc:
        return _error(exc)
    return {"ok": True}


@router.post("/jobs", response_model=None)
def create_job(body: CreateJobBody) -> dict[str, Any] | JSONResponse:
    try:
        job = service().create_package(body.url, body.language, origin="app", instructions=body.instructions)
    except plugin.ServiceError as exc:
        return _error(exc)
    result: dict[str, Any] = core.job_to_api(job)
    return result


@router.get("/jobs")
def list_jobs() -> dict[str, Any]:
    return {"jobs": [core.job_to_api(j) for j in service().jobs.recent(limit=20)]}


@router.get("/jobs/{job_id}", response_model=None)
def get_job(job_id: str) -> dict[str, Any] | JSONResponse:
    try:
        job = service().job(job_id)
    except plugin.ServiceError as exc:
        return _error(exc)
    result: dict[str, Any] = core.job_to_api(job)
    return result


@router.delete("/jobs/{job_id}", response_model=None)
def cancel_job(job_id: str) -> dict[str, Any] | JSONResponse:
    try:
        job = service().cancel_job(job_id)
    except plugin.ServiceError as exc:
        return _error(exc)
    result: dict[str, Any] = core.job_to_api(job)
    return result
