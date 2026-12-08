from __future__ import annotations

import json
from pathlib import Path

import yaml

import carlearn
from carlearn import CarLearnPlugin, LearnOnTheRoadPlugin
from carlearn.core import CarLearnService, LearnOnTheRoadService, Settings
from carlearn.core.i18n import t

from .conftest import MS_URL, FakeBuilder, sync_spawn

PLUGIN = Path(carlearn.__file__).parent


def test_renamed_classes_keep_imports_and_persisted_keys_jobs_and_courses(tmp_path: Path) -> None:
    assert CarLearnPlugin is LearnOnTheRoadPlugin
    assert CarLearnService is LearnOnTheRoadService
    original = CarLearnService(tmp_path, Settings(), builder_factory=FakeBuilder, spawn=sync_spawn)
    key = original.signing_key()
    job = original.create_package(MS_URL, "de", origin="chat")

    renamed = LearnOnTheRoadService(tmp_path, Settings(), builder_factory=FakeBuilder, spawn=sync_spawn)
    assert renamed.signing_key() == key
    assert renamed.job(job.id).state == "succeeded"
    record, path = renamed.package(job.id)
    assert record.title == "AB-730 Grundlagen"
    assert path.is_file()
    assert renamed.info()["plugin"] == "carlearn"


def test_manifest_display_rename_keeps_installed_plugin_and_tool_ids() -> None:
    manifest = yaml.safe_load((PLUGIN / "plugin.yaml").read_text(encoding="utf-8"))
    assert manifest["name"] == "carlearn"
    assert manifest["provides_tools"] == list(carlearn.tool_schemas())
    assert manifest["config_schema"]["copilot_token"]["env"] == "CARLEARN_COPILOT_TOKEN"
    assert "LearnOnTheRoad" in manifest["description"]
    assert manifest["homepage"] == "https://github.com/harrybin/LearnOnTheRoad"
    dashboard = json.loads((PLUGIN / "dashboard/manifest.json").read_text(encoding="utf-8"))
    assert dashboard["name"] == "carlearn"
    assert dashboard["tab"]["path"] == "/carlearn"
    assert dashboard["label"] == "LearnOnTheRoad"


def test_installer_uses_renamed_studio_without_moving_plugin_or_data() -> None:
    script = (PLUGIN.parent / "scripts/install-in-container.sh").read_bytes()
    assert b"\r" not in script
    text = script.decode("utf-8")
    assert "tools/learnontheroad-studio/bin/python" in text
    assert "import learnontheroad_studio.pipeline" in text
    assert 'SRC="${CARLEARN_SRC:-/opt/data/carlearn-src}"' in text
    assert "hermes plugins enable carlearn" in text
    assert "plugin-data" not in text


def test_completion_messages_use_new_brand_in_both_languages() -> None:
    assert t("job.done", "en") == "Available in LearnOnTheRoad."
    assert t("job.done", "de") == "In LearnOnTheRoad verfügbar."
