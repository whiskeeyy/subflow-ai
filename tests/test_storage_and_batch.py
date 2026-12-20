"""
Unit tests for SettingsManager, HistoryStore, BatchManager.update_task_srt,
and installer.iss user-data preservation.

All tests isolate APPDATA to tmp_path / "appdata" and storage.output_dir
to tmp_path / "outputs" so neither real %APPDATA%\\SubFlowAI nor
%USERPROFILE%\\Videos\\SubFlowAI nor repo outputs/ is ever touched.
"""
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch):
    """Provides an isolated SettingsManager backed by tmp_path / appdata & outputs."""
    appdata_dir = tmp_path / "appdata"
    outputs_dir = tmp_path / "outputs"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APPDATA", str(appdata_dir))

    import backend.settings_manager as sm_mod

    fresh_sm = sm_mod.SettingsManager()
    fresh_sm.save_settings({"storage": {"output_dir": str(outputs_dir)}})

    monkeypatch.setattr(sm_mod, "settings_manager", fresh_sm)
    monkeypatch.setattr(sm_mod.SettingsManager, "_instance", fresh_sm)

    return {
        "appdata": appdata_dir,
        "outputs": outputs_dir,
        "sm_mod": sm_mod,
        "sm": fresh_sm,
    }


@pytest.fixture
def isolated_history(isolated_settings, monkeypatch):
    """Provides history_store bound to the isolated SettingsManager."""
    import backend.history_store as hs_mod

    monkeypatch.setattr(hs_mod, "settings_manager", isolated_settings["sm"])
    return {
        **isolated_settings,
        "hs_mod": hs_mod,
    }


@pytest.fixture
def isolated_batch(isolated_settings, monkeypatch):
    """Provides a fresh BatchManager bound to the isolated SettingsManager."""
    import backend.batch_manager as bm_mod

    monkeypatch.setattr(bm_mod, "settings_manager", isolated_settings["sm"])
    manager = bm_mod.BatchManager()
    return {
        **isolated_settings,
        "bm_mod": bm_mod,
        "bm": manager,
    }


# ---------------------------------------------------------------------------
# 1. SettingsManager & DEFAULT_OUTPUTS_DIR
# ---------------------------------------------------------------------------

def test_default_outputs_dir_points_to_user_videos_subflowai(isolated_settings):
    sm_mod = isolated_settings["sm_mod"]
    default_path = Path(sm_mod.DEFAULT_OUTPUTS_DIR)

    assert default_path.parts[-2:] == ("Videos", "SubFlowAI")
    assert default_path.resolve() != (sm_mod.PROJECT_ROOT / "outputs").resolve()
    assert sm_mod.DEFAULT_SETTINGS["storage"]["output_dir"] == sm_mod.DEFAULT_OUTPUTS_DIR


def test_resolve_default_outputs_dir_uses_userprofile_on_windows(isolated_settings, tmp_path, monkeypatch):
    sm_mod = isolated_settings["sm_mod"]
    fake_profile = tmp_path / "fake_profile"
    monkeypatch.setenv("USERPROFILE", str(fake_profile))

    resolved = Path(sm_mod._resolve_default_outputs_dir())
    if sys.platform == "win32":
        assert resolved == fake_profile / "Videos" / "SubFlowAI"
    else:
        assert resolved.parts[-2:] == ("Videos", "SubFlowAI")


def test_settings_manager_load_save_get_output_dir_and_reset(tmp_path, monkeypatch):
    appdata_dir = tmp_path / "appdata"
    outputs_dir = tmp_path / "outputs"
    custom_dir = tmp_path / "custom_outputs"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APPDATA", str(appdata_dir))

    import backend.settings_manager as sm_mod

    sm = sm_mod.SettingsManager()
    expected_file = appdata_dir / "SubFlowAI" / "settings.json"
    if sys.platform == "win32":
        assert sm.file_path == expected_file
    assert sm.file_path.exists()

    # Save custom output_dir and AI setting
    updated = sm.save_settings({
        "storage": {"output_dir": str(outputs_dir)},
        "ai": {"whisper_model": "small"},
    })
    assert updated["storage"]["output_dir"] == str(outputs_dir)
    assert updated["ai"]["whisper_model"] == "small"
    assert sm.get_output_dir() == outputs_dir.resolve()

    # Reload from disk into a fresh instance and verify persistence
    sm_reloaded = sm_mod.SettingsManager()
    assert sm_reloaded.get_settings()["ai"]["whisper_model"] == "small"
    assert sm_reloaded.get_output_dir() == outputs_dir.resolve()

    # Switch output_dir to another temp folder
    sm_reloaded.save_settings({"storage": {"output_dir": str(custom_dir)}})
    assert sm_reloaded.get_output_dir() == custom_dir.resolve()
    assert custom_dir.exists()

    # Reset restores factory defaults without touching real Videos dir
    reset_cfg = sm_reloaded.reset_settings()
    assert reset_cfg["ai"]["whisper_model"] == sm_mod.DEFAULT_SETTINGS["ai"]["whisper_model"]
    assert reset_cfg["storage"]["output_dir"] == sm_mod.DEFAULT_OUTPUTS_DIR


def test_settings_manager_get_output_dir_falls_back_on_permission_error(isolated_settings, tmp_path, monkeypatch):
    sm = isolated_settings["sm"]
    appdata_dir = isolated_settings["appdata"]
    blocked_dir = (tmp_path / "blocked_videos" / "SubFlowAI").resolve()
    sm._settings["storage"]["output_dir"] = str(blocked_dir)

    real_mkdir = Path.mkdir

    def fake_mkdir(self, *args, **kwargs):
        if self.resolve() == blocked_dir:
            raise PermissionError("Access is denied")
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fake_mkdir)

    resolved = sm.get_output_dir()
    expected_fallback = (appdata_dir / "SubFlowAI" / "outputs").resolve()
    if sys.platform == "win32":
        assert resolved == expected_fallback
    assert resolved.exists()


# ---------------------------------------------------------------------------
# 2. HistoryStore dynamic output_dir sync
# ---------------------------------------------------------------------------

def test_history_store_uses_dynamic_helpers_not_static_config(isolated_history):
    hs_mod = isolated_history["hs_mod"]
    outputs_dir = isolated_history["outputs"]

    assert not hasattr(hs_mod, "HISTORY_FILE")
    assert hs_mod._get_outputs_dir() == outputs_dir.resolve()
    assert hs_mod._get_history_file() == outputs_dir.resolve() / "history.json"


def test_history_create_and_mark_done(isolated_history):
    hs_mod = isolated_history["hs_mod"]
    outputs_dir = isolated_history["outputs"]

    hs_mod.create_task_entry("task_abc123", "demo.mp4")
    history_file = outputs_dir / "history.json"
    assert history_file.exists()

    items = hs_mod.load_history()
    assert len(items) == 1
    assert items[0]["task_id"] == "task_abc123"
    assert items[0]["filename"] == "demo.mp4"
    assert items[0]["status"] == "processing"

    hs_mod.mark_task_done("task_abc123")
    updated = hs_mod.load_history()
    assert len(updated) == 1
    assert updated[0]["status"] == "done"


def test_history_upsert_caps_at_50_items(isolated_history):
    hs_mod = isolated_history["hs_mod"]

    for i in range(60):
        hs_mod.upsert_history({
            "task_id": f"task_{i:03d}",
            "filename": f"video_{i:03d}.mp4",
            "status": "done",
        })

    items = hs_mod.load_history()
    assert len(items) == 50
    assert items[0]["task_id"] == "task_059"
    assert items[-1]["task_id"] == "task_010"


def test_history_auto_discovers_task_directories(isolated_history):
    hs_mod = isolated_history["hs_mod"]
    outputs_dir = isolated_history["outputs"]

    done_dir = outputs_dir / "task_done01"
    done_dir.mkdir()
    (done_dir / "final_video.mp4").write_bytes(b"mp4data")

    proc_dir = outputs_dir / "task_proc02"
    proc_dir.mkdir()
    (proc_dir / "video_goc.mp4").write_bytes(b"rawdata")

    # Empty task folder without media files should be ignored
    empty_dir = outputs_dir / "task_empty03"
    empty_dir.mkdir()

    items = hs_mod.load_history()
    by_id = {item["task_id"]: item for item in items}

    assert set(by_id.keys()) == {"task_done01", "task_proc02"}
    assert by_id["task_done01"]["status"] == "done"
    assert by_id["task_proc02"]["status"] == "processing"

    # Auto-discovered entries are persisted to history.json
    saved = json.loads((outputs_dir / "history.json").read_text(encoding="utf-8"))
    assert {item["task_id"] for item in saved} == {"task_done01", "task_proc02"}


def test_history_follows_runtime_output_dir_switch(isolated_history, tmp_path):
    hs_mod = isolated_history["hs_mod"]
    sm = isolated_history["sm"]
    dir_a = isolated_history["outputs"]
    dir_b = tmp_path / "outputs_b"
    dir_b.mkdir(parents=True, exist_ok=True)

    hs_mod.create_task_entry("task_in_a", "a.mp4")
    assert (dir_a / "history.json").exists()
    assert not (dir_b / "history.json").exists()

    # Switch output_dir mid-session
    sm.save_settings({"storage": {"output_dir": str(dir_b)}})
    assert hs_mod.load_history() == []

    hs_mod.create_task_entry("task_in_b", "b.mp4")
    assert (dir_b / "history.json").exists()

    items_b = hs_mod.load_history()
    assert [i["task_id"] for i in items_b] == ["task_in_b"]

    # dir_a's history remains untouched with only task_in_a
    saved_a = json.loads((dir_a / "history.json").read_text(encoding="utf-8"))
    assert [i["task_id"] for i in saved_a] == ["task_in_a"]


# ---------------------------------------------------------------------------
# 3. BatchManager.update_task_srt
# ---------------------------------------------------------------------------

def test_batch_update_task_srt_writes_utf8_in_output_dir(isolated_batch):
    bm = isolated_batch["bm"]
    outputs_dir = isolated_batch["outputs"]

    srt_content = "1\n00:00:00,000 --> 00:00:02,500\nXin chào SubFlow AI — phụ đề tiếng Việt!\n"
    ok = bm.update_task_srt("task_srt_01", srt_content)

    assert ok is True
    srt_file = outputs_dir / "task_srt_01" / "sub_viet.srt"
    assert srt_file.exists()
    assert srt_file.read_text(encoding="utf-8") == srt_content


@pytest.mark.parametrize(
    "bad_task_id",
    [
        "../evil",
        "..\\evil",
        "nested/../../evil",
        ".",
        "",
    ],
)
def test_batch_update_task_srt_rejects_path_traversal(isolated_batch, tmp_path, bad_task_id):
    bm = isolated_batch["bm"]
    outputs_dir = isolated_batch["outputs"]

    ok = bm.update_task_srt(bad_task_id, "1\n00:00:00,000 --> 00:00:01,000\nEvil\n")

    assert ok is False
    assert not (tmp_path / "evil" / "sub_viet.srt").exists()
    assert not (outputs_dir / "sub_viet.srt").exists()


# ---------------------------------------------------------------------------
# 4. installer.iss user data preservation
# ---------------------------------------------------------------------------

def test_installer_preserves_user_data_and_version():
    installer_path = Path(__file__).resolve().parents[1] / "installer.iss"
    text = installer_path.read_text(encoding="utf-8")

    assert 'Type: filesandordirs; Name: "{app}\\*"' not in text
    assert '#define MyAppVersion "2.1.1"' in text
    assert r"%APPDATA%\SubFlowAI" in text
    assert r"%USERPROFILE%\Videos\SubFlowAI" in text
