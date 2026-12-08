from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import carlearn
from carlearn import LearnOnTheRoadPlugin, make_llm_bridge, register
from carlearn.core.service import LearnOnTheRoadService
from carlearn.core.settings import Settings

from .conftest import MS_URL, FakeBuilder, FakeCtx, FakeHandle, sync_spawn


def _plugin(tmp_path: Path, ctx: FakeCtx, builder: Any = None) -> LearnOnTheRoadPlugin:
    chosen = builder or FakeBuilder()

    def factory(settings: Settings) -> LearnOnTheRoadService:
        return LearnOnTheRoadService(tmp_path / "data", settings, builder_factory=lambda: chosen, spawn=sync_spawn)

    return LearnOnTheRoadPlugin(ctx, service_factory=factory, clock=lambda: 0.0)


def test_register_wires_tools_skill_command_and_aux_task() -> None:
    ctx = FakeCtx()
    register(ctx)
    assert set(ctx.tools) == {
        "carlearn_create_package",
        "carlearn_job_status",
        "carlearn_list_packages",
        "carlearn_delete_package",
    }
    schema = ctx.tools["carlearn_create_package"]["schema"]
    assert schema["parameters"]["required"] == ["url"]
    assert "frag" in schema["description"].lower()
    assert ctx.skills
    assert ctx.skills[0][1].is_file()
    assert "carlearn" in ctx.commands
    assert ctx.aux == ["carlearn"]
    register(ctx)  # second registration of the aux task must not raise


def test_create_package_reports_progress_and_card(tmp_path: Path) -> None:
    ctx = FakeCtx({"completion_card": True})
    plugin = _plugin(tmp_path, ctx)
    result = json.loads(plugin.create_package({"url": MS_URL}, session_key="s1"))
    assert result["ok"] is True
    assert result["language"] == "de"
    assert ctx.messages
    assert "vorbereitet" in ctx.messages[0]
    assert "in LearnOnTheRoad verfügbar" in ctx.handle.edits[-1]
    assert ctx.cards
    assert ctx.cards[0][1] == "s1"
    assert "AB-730" in ctx.cards[0][0]["text"]

    packages = json.loads(plugin.list_packages({}))
    assert packages["ok"]
    assert packages["packages"][0]["duration"] == "3 min"
    status = json.loads(plugin.job_status({"job_id": result["job_id"]}))
    assert status["job"]["state"] == "succeeded"
    assert json.loads(plugin.job_status({}))["jobs"][0]["id"] == result["job_id"]
    assert "1 Pakete" in plugin.command("")
    assert json.loads(plugin.delete_package({"package_id": result["job_id"]}))["ok"] is True
    assert json.loads(plugin.delete_package({"package_id": result["job_id"]}))["error"] == "not_found"


def test_create_package_requires_language(tmp_path: Path) -> None:
    ctx = FakeCtx()
    plugin = _plugin(tmp_path, ctx)
    result = json.loads(plugin.create_package({"url": "https://learn.microsoft.com/training/x"}))
    assert result == {
        "ok": False,
        "error": "language_required",
        "message": carlearn.core.language.ASK_LANGUAGE_MESSAGE,
    }
    assert json.loads(plugin.create_package({"url": "https://evil.example/"}))["error"] == "url_rejected"


def test_failure_and_no_card_when_disabled(tmp_path: Path) -> None:
    ctx = FakeCtx({"completion_card": False})
    plugin = _plugin(tmp_path, ctx, FakeBuilder(fail="kaputt"))
    plugin.create_package({"url": MS_URL, "language": "en"}, session_key="s1")
    assert ctx.handle.edits[-1].startswith("❌")
    assert "kaputt" in ctx.handle.edits[-1]
    assert ctx.cards == []


def test_conversation_listener_tolerates_missing_message_api(tmp_path: Path) -> None:
    class NoMessages(FakeCtx):
        def post_message(self, text: str) -> FakeHandle:
            raise RuntimeError("no_conversation")

    ctx = NoMessages()
    plugin = _plugin(tmp_path, ctx)
    assert json.loads(plugin.create_package({"url": MS_URL}))["ok"] is True
    ctx2 = FakeCtx()
    ctx2.handle = FakeHandle(ok=False)
    assert json.loads(_plugin(tmp_path, ctx2).create_package({"url": MS_URL}))["ok"] is True
    assert ctx2.handle.edits == []


def test_handlers_never_raise(tmp_path: Path) -> None:
    def broken(_settings: Settings) -> LearnOnTheRoadService:
        raise RuntimeError("boom")

    plugin = LearnOnTheRoadPlugin(FakeCtx(), service_factory=broken)
    for call in (plugin.create_package, plugin.job_status, plugin.list_packages, plugin.delete_package):
        assert json.loads(call({"url": MS_URL, "job_id": "x", "package_id": "x"}))["error"] == "internal"
    assert plugin.command("").startswith("LearnOnTheRoad: Fehler")


def test_service_rebuilt_when_settings_change(tmp_path: Path) -> None:
    ctx = FakeCtx()
    plugin = _plugin(tmp_path, ctx)
    first = plugin.service()
    assert plugin.service() is first
    ctx.config["quota_mb"] = 4096
    assert plugin.service() is not first


def test_llm_bridge_only_accepts_copilot() -> None:
    calls: list[dict[str, Any]] = []

    class Llm:
        provider = "copilot"

        def complete_structured(self, **kwargs: Any) -> Any:
            calls.append(kwargs)
            return SimpleNamespace(text="{}", parsed={"a": 1}, model="gpt-x", provider=self.provider)

    llm = Llm()
    bridge = make_llm_bridge(llm)
    assert bridge({"instructions": "i", "input": "x", "json_schema": {"type": "object"}}) == {
        "text": "{}",
        "parsed": {"a": 1},
        "model": "gpt-x",
    }
    assert calls[0]["task"] == "carlearn"
    assert calls[0]["json_mode"] is False
    llm.provider = "openrouter"
    with pytest.raises(RuntimeError, match="GitHub Copilot"):
        bridge({"instructions": "i", "input": "x"})


def test_skill_mentions_language_question() -> None:
    text = (Path(carlearn.__file__).parent / "skills" / "carlearn" / "SKILL.md").read_text(encoding="utf-8")
    assert "Sprache" in text
    assert "ask first" in text
    assert "ui_language" in text
    assert "carlearn_create_package" in text


def test_english_ui_language_setting_and_tool_argument(tmp_path: Path) -> None:
    ctx = FakeCtx({"ui_language": "en"})
    register(ctx)
    schema = ctx.tools["carlearn_create_package"]["schema"]
    assert "ask" in schema["description"].lower()
    assert schema["parameters"]["properties"]["ui_language"]["enum"] == ["de", "en"]

    plugin = _plugin(tmp_path, ctx)
    missing = json.loads(plugin.create_package({"url": "https://learn.microsoft.com/training/x"}))
    assert missing["message"] == carlearn.core.i18n.t("language.ask", "en")
    result = json.loads(plugin.create_package({"url": MS_URL}, session_key="s1"))
    assert result["ok"] is True
    assert "available in LearnOnTheRoad" in ctx.handle.edits[-1]
    assert "packages" in plugin.command("")

    german = _plugin(tmp_path / "de", FakeCtx())
    created = json.loads(german.create_package({"url": MS_URL, "ui_language": "en"}))
    assert (
        json.loads(german.job_status({"job_id": created["job_id"]}))["job"]["message"] == "Available in LearnOnTheRoad."
    )
