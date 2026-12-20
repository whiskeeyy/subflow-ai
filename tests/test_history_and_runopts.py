"""
Comprehensive tests for Phase 5 (v2.2):
- History interrupted detection, is_active, has_srt, and delete (with/without disk files + tombstone)
- Unified /api/pipeline/cancel and /api/batch/task/{task_id}/cancel + BatchManager cancel bugfix
- Per-run overrides (run_options) validation, transcribe/pipeline propagation, WS /ws/process, /api/batch/upload
- POST /api/tasks/{task_id}/retranslate (mode="all" & mode="cues")

All tests isolate APPDATA and storage.output_dir inside tmp_path.
"""
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Isolates APPDATA, SettingsManager, HistoryStore, BatchManager, and app active_pipelines."""
    appdata_dir = tmp_path / "appdata"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    out_dir = tmp_path / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APPDATA", str(appdata_dir))

    import backend.settings_manager as sm
    import backend.history_store as hs_mod
    import backend.batch_manager as bm_mod
    import backend.app as app_module

    settings_file = appdata_dir / "SubFlowAI" / "settings.json"
    fresh_settings = copy.deepcopy(sm.DEFAULT_SETTINGS)
    fresh_settings["storage"]["output_dir"] = str(out_dir)

    monkeypatch.setattr(sm.settings_manager, "file_path", settings_file)
    monkeypatch.setattr(sm.settings_manager, "_settings", fresh_settings)
    sm.settings_manager._write_file(fresh_settings)

    monkeypatch.setattr(hs_mod, "settings_manager", sm.settings_manager)

    fresh_bm = bm_mod.BatchManager()
    monkeypatch.setattr(bm_mod, "settings_manager", sm.settings_manager)
    monkeypatch.setattr(bm_mod, "batch_manager", fresh_bm)
    monkeypatch.setattr(app_module, "batch_manager", fresh_bm)
    monkeypatch.setattr(app_module, "active_pipelines", {})

    return SimpleNamespace(
        app=app_module.app,
        app_module=app_module,
        settings_manager=sm.settings_manager,
        hs_mod=hs_mod,
        bm_mod=bm_mod,
        batch_manager=fresh_bm,
        out_dir=out_dir,
        appdata_dir=appdata_dir,
        tmp_path=tmp_path,
    )


# ---------------------------------------------------------------------------
# 1. GET /api/history — interrupted detection, is_active, has_srt
# ---------------------------------------------------------------------------

def test_history_reconciles_stale_processing_to_interrupted_and_keeps_active(isolated_env):
    hs = isolated_env.hs_mod
    out_dir = isolated_env.out_dir

    # Stale processing task (not active anywhere) with sub_viet.srt
    hs.create_task_entry("task_stale01", "stale.mp4")
    (out_dir / "task_stale01").mkdir(parents=True, exist_ok=True)
    (out_dir / "task_stale01" / "sub_viet.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")

    # Active Single pipeline task (in active_pipelines), no SRT yet
    hs.create_task_entry("task_single02", "single.mp4")
    isolated_env.app_module.active_pipelines["task_single02"] = MagicMock()

    # Active Batch task (in batch_manager), with sub_viet_raw.srt
    hs.create_task_entry("task_batch03", "batch.mp4")
    (out_dir / "task_batch03").mkdir(parents=True, exist_ok=True)
    (out_dir / "task_batch03" / "sub_viet_raw.srt").write_text("raw", encoding="utf-8")
    isolated_env.batch_manager._tasks["task_batch03"] = {
        "task_id": "task_batch03",
        "filename": "batch.mp4",
        "status": "processing",
    }

    # Done task
    hs.create_task_entry("task_done04", "done.mp4")
    hs.mark_task_done("task_done04")

    client = TestClient(isolated_env.app)
    res = client.get("/api/history")
    assert res.status_code == 200
    items = {i["task_id"]: i for i in res.json()}

    assert items["task_stale01"]["status"] == "interrupted"
    assert items["task_stale01"]["is_active"] is False
    assert items["task_stale01"]["has_srt"] is True
    assert "date" in items["task_stale01"]

    assert items["task_single02"]["status"] == "processing"
    assert items["task_single02"]["is_active"] is True
    assert items["task_single02"]["has_srt"] is False

    assert items["task_batch03"]["status"] == "processing"
    assert items["task_batch03"]["is_active"] is True
    assert items["task_batch03"]["has_srt"] is True

    assert items["task_done04"]["status"] == "done"
    assert items["task_done04"]["is_active"] is False


# ---------------------------------------------------------------------------
# 2. DELETE /api/history/{task_id} & Tombstone
# ---------------------------------------------------------------------------

def test_delete_history_without_files_uses_tombstone_and_keeps_disk_folder(isolated_env):
    hs = isolated_env.hs_mod
    out_dir = isolated_env.out_dir

    task_dir = out_dir / "task_keepdisk"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "video_goc.mp4").write_bytes(b"video")
    (task_dir / "final_video.mp4").write_bytes(b"final")
    hs.create_task_entry("task_keepdisk", "keep.mp4")
    hs.mark_task_done("task_keepdisk")

    client = TestClient(isolated_env.app)
    res = client.delete("/api/history/task_keepdisk", params={"delete_files": "false"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "deleted"
    assert data["task_id"] == "task_keepdisk"
    assert data["delete_files"] is False
    assert data["deleted_files"] is False

    # Folder still exists on disk
    assert task_dir.exists()
    assert (task_dir / "final_video.mp4").exists()

    # Tombstone recorded and prevents auto-discovery resurrection
    dismissed_file = out_dir / ".history_dismissed.json"
    assert dismissed_file.exists()
    assert "task_keepdisk" in json.loads(dismissed_file.read_text(encoding="utf-8"))

    res_list = client.get("/api/history")
    assert res_list.status_code == 200
    assert all(i["task_id"] != "task_keepdisk" for i in res_list.json())


def test_delete_history_with_files_removes_folder_and_clears_tombstone(isolated_env):
    hs = isolated_env.hs_mod
    out_dir = isolated_env.out_dir

    task_dir = out_dir / "task_nukedisk"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "video_goc.mp4").write_bytes(b"video")
    hs.create_task_entry("task_nukedisk", "nuke.mp4")

    # Pre-seed tombstone to verify cleanup when delete_files=True
    dismissed_file = out_dir / ".history_dismissed.json"
    dismissed_file.write_text(json.dumps(["task_nukedisk", "task_other"]), encoding="utf-8")

    client = TestClient(isolated_env.app)
    res = client.delete("/api/history/task_nukedisk", params={"delete_files": "true"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "deleted"
    assert data["delete_files"] is True
    assert data["deleted_files"] is True
    assert not task_dir.exists()

    dismissed = json.loads(dismissed_file.read_text(encoding="utf-8"))
    assert "task_nukedisk" not in dismissed
    assert "task_other" in dismissed


def test_delete_history_rejects_path_traversal_and_missing_task(isolated_env):
    hs = isolated_env.hs_mod
    secret_dir = isolated_env.tmp_path / "outside_secret"
    secret_dir.mkdir(parents=True, exist_ok=True)

    # Unit level checks on delete_history_entry
    for bad_id in ["", ".", "..", "../outside_secret", "..\\outside_secret", "a/b"]:
        with pytest.raises(ValueError):
            hs.delete_history_entry(bad_id, delete_files=True)
    assert secret_dir.exists()

    client = TestClient(isolated_env.app)
    # Encoded path traversal
    res_bad = client.delete("/api/history/%2e%2e", params={"delete_files": "true"})
    assert res_bad.status_code == 400
    assert secret_dir.exists()

    res_bad2 = client.delete("/api/history/task..evil", params={"delete_files": "true"})
    assert res_bad2.status_code == 400

    # Missing task -> 404
    res_missing = client.delete("/api/history/task_does_not_exist")
    assert res_missing.status_code == 404


def test_delete_history_cancels_active_single_and_batch_tasks_first(isolated_env):
    hs = isolated_env.hs_mod
    out_dir = isolated_env.out_dir

    # Active single pipeline
    hs.create_task_entry("task_act_single", "s.mp4")
    (out_dir / "task_act_single").mkdir(parents=True, exist_ok=True)
    fake_single = MagicMock()
    isolated_env.app_module.active_pipelines["task_act_single"] = fake_single

    # Active batch task
    hs.create_task_entry("task_act_batch", "b.mp4")
    (out_dir / "task_act_batch").mkdir(parents=True, exist_ok=True)
    fake_batch_pipe = MagicMock()
    bm = isolated_env.batch_manager
    bm._tasks["task_act_batch"] = {"task_id": "task_act_batch", "filename": "b.mp4", "status": "processing"}
    bm._active_pipelines["task_act_batch"] = fake_batch_pipe

    client = TestClient(isolated_env.app)

    res1 = client.delete("/api/history/task_act_single", params={"delete_files": "true"})
    assert res1.status_code == 200
    fake_single.cancel.assert_called_once()

    res2 = client.delete("/api/history/task_act_batch", params={"delete_files": "true"})
    assert res2.status_code == 200
    fake_batch_pipe.cancel.assert_called_once()
    assert bm.get_task("task_act_batch") is None


# ---------------------------------------------------------------------------
# 3. Unified POST /api/pipeline/cancel & POST /api/batch/task/{task_id}/cancel
# ---------------------------------------------------------------------------

def test_pipeline_cancel_handles_single_batch_and_none(isolated_env):
    hs = isolated_env.hs_mod
    hs.create_task_entry("task_s1", "s1.mp4")
    hs.create_task_entry("task_b1", "b1.mp4")

    fake_single = MagicMock()
    isolated_env.app_module.active_pipelines["task_s1"] = fake_single

    bm = isolated_env.batch_manager
    fake_batch_pipe = MagicMock()
    bm._tasks["task_b1"] = {"task_id": "task_b1", "filename": "b1.mp4", "status": "processing"}
    bm._active_pipelines["task_b1"] = fake_batch_pipe

    client = TestClient(isolated_env.app)

    # Single
    res_s = client.post("/api/pipeline/cancel", json={"task_id": "task_s1"})
    assert res_s.status_code == 200
    assert res_s.json()["cancelled"] is True
    assert res_s.json()["source"] == "single"
    fake_single.cancel.assert_called_once()

    # Batch
    res_b = client.post("/api/pipeline/cancel", json={"task_id": "task_b1"})
    assert res_b.status_code == 200
    assert res_b.json()["cancelled"] is True
    assert res_b.json()["source"] == "batch"
    fake_batch_pipe.cancel.assert_called_once()
    assert bm.get_task("task_b1")["status"] == "cancelled"

    # None
    res_n = client.post("/api/pipeline/cancel", json={"task_id": "task_unknown"})
    assert res_n.status_code == 200
    assert res_n.json()["cancelled"] is False
    assert res_n.json()["source"] == "none"

    # History reflects cancelled for both
    hist = {i["task_id"]: i for i in hs.load_history()}
    assert hist["task_s1"]["status"] == "cancelled"
    assert hist["task_b1"]["status"] == "cancelled"


def test_batch_cancel_endpoint_and_process_queue_does_not_overwrite_cancelled(isolated_env, monkeypatch):
    bm = isolated_env.batch_manager
    out_dir = isolated_env.out_dir

    # Test REST endpoint for pending & already-done tasks
    bm._tasks["task_pend"] = {"task_id": "task_pend", "filename": "p.mp4", "status": "pending"}
    bm._tasks["task_fin"] = {"task_id": "task_fin", "filename": "f.mp4", "status": "done"}

    client = TestClient(isolated_env.app)
    r1 = client.post("/api/batch/task/task_pend/cancel")
    assert r1.status_code == 200
    assert r1.json()["cancelled"] is True
    assert bm.get_task("task_pend")["status"] == "cancelled"

    r2 = client.post("/api/batch/task/task_fin/cancel")
    assert r2.status_code == 200
    assert r2.json()["cancelled"] is False
    assert bm.get_task("task_fin")["status"] == "done"

    # Bugfix test: cancel mid-Phase-1 must NOT be overwritten to waiting_review by _process_queue
    (out_dir / "task_midcancel").mkdir(parents=True, exist_ok=True)
    (out_dir / "task_midcancel" / "video_goc.mp4").write_bytes(b"mp4")

    started_evt = asyncio.Event()
    release_evt = asyncio.Event()

    async def fake_run_phase_1(self):
        started_evt.set()
        await release_evt.wait()
        # Simulate real VideoRepurposePipeline returning "" when cancelled (without raising)
        return ""

    monkeypatch.setattr(isolated_env.bm_mod.VideoRepurposePipeline, "run_phase_1", fake_run_phase_1)

    async def run_scenario():
        await bm.add_task("task_midcancel", "mid.mp4")
        await asyncio.wait_for(started_evt.wait(), timeout=2.0)
        assert bm.cancel_task("task_midcancel") is True
        release_evt.set()
        await asyncio.wait_for(bm._queue.join(), timeout=2.0)
        if bm._worker_task:
            bm._worker_task.cancel()
            try:
                await bm._worker_task
            except asyncio.CancelledError:
                pass

    asyncio.run(run_scenario())
    assert bm.get_task("task_midcancel")["status"] == "cancelled"
    assert "task_midcancel" not in bm._active_pipelines


def test_batch_render_task_cancel_kills_proc_and_marks_cancelled(isolated_env, monkeypatch):
    bm = isolated_env.batch_manager
    out_dir = isolated_env.out_dir
    task_dir = out_dir / "task_rendcancel"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "video_goc.mp4").write_bytes(b"mp4")
    (task_dir / "sub_viet.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")

    bm._tasks["task_rendcancel"] = {
        "task_id": "task_rendcancel",
        "filename": "r.mp4",
        "status": "waiting_review",
    }

    fake_proc = MagicMock()

    def fake_burn(**kwargs):
        assert callable(kwargs.get("cancel_check"))
        assert callable(kwargs.get("on_process_started"))
        kwargs["on_process_started"](fake_proc)
        assert bm.cancel_task("task_rendcancel") is True
        assert kwargs["cancel_check"]() is True
        raise RuntimeError("Tác vụ nhúng phụ đề đã bị người dùng hủy bỏ.")

    monkeypatch.setattr(isolated_env.bm_mod, "burn_subtitles_to_video", fake_burn)

    res = asyncio.run(bm.render_task("task_rendcancel"))
    assert res["status"] == "cancelled"
    fake_proc.kill.assert_called_once()
    assert "task_rendcancel" not in bm._active_render_procs
    hist = {i["task_id"]: i for i in isolated_env.hs_mod.load_history()}
    assert hist["task_rendcancel"]["status"] == "cancelled"


# ---------------------------------------------------------------------------
# 4. Per-Run Overrides (normalize_run_options, transcribe, pipeline, WS, Batch)
# ---------------------------------------------------------------------------

def test_normalize_run_options_valid_omitted_and_invalid():
    from backend.workflows.video_pipeline import normalize_run_options

    assert normalize_run_options(None) == {}
    assert normalize_run_options({}) == {}
    assert normalize_run_options({"whisper_model": None, "language": "", "translation_engine": "  "}) == {}

    valid = normalize_run_options({
        "whisper_model": "small",
        "language": "auto",
        "translation_engine": "openai",
    })
    assert valid == {
        "whisper_model": "small",
        "language": "auto",
        "translation_engine": "openai",
    }

    with pytest.raises(ValueError):
        normalize_run_options({"whisper_model": "nonexistent-model"})
    with pytest.raises(ValueError):
        normalize_run_options({"language": "fr"})
    with pytest.raises(ValueError):
        normalize_run_options({"translation_engine": "deepl"})
    with pytest.raises(ValueError):
        normalize_run_options({"unknown_key": "value"})
    with pytest.raises(ValueError):
        normalize_run_options("not-a-dict")  # type: ignore[arg-type]


def test_transcribe_audio_honors_model_and_language_overrides_without_mutating_settings(isolated_env, monkeypatch):
    import backend.tasks.transcribe_task as tt

    monkeypatch.setattr(tt, "settings_manager", isolated_env.settings_manager)
    isolated_env.settings_manager.save_settings({"ai": {"whisper_model": "base", "language": "zh"}})

    audio_file = isolated_env.tmp_path / "sample.mp3"
    audio_file.write_bytes(b"fake-audio")

    captured = {}

    class FakeModel:
        def transcribe(self, path, language=None):
            captured["language"] = language
            seg = SimpleNamespace(start=0.0, end=1.2, text="你好")
            info = SimpleNamespace(duration=1.2)
            return [seg], info

    def fake_get_model(force_cpu=False, model_name_override=None):
        captured["model_name_override"] = model_name_override
        return FakeModel()

    monkeypatch.setattr(tt, "get_whisper_model", fake_get_model)

    srt, dur = tt.transcribe_audio(
        audio_path=str(audio_file),
        model_name="medium",
        language="auto",
    )

    assert "你好" in srt
    assert dur == pytest.approx(1.2)
    assert captured["model_name_override"] == "medium"
    assert captured["language"] is None  # "auto" normalized to None

    # settings.json MUST NOT be mutated
    saved = isolated_env.settings_manager.get_settings()
    assert saved["ai"]["whisper_model"] == "base"
    assert saved["ai"]["language"] == "zh"


def test_pipeline_forwards_run_options_and_syncs_history_statuses(isolated_env, monkeypatch):
    import backend.workflows.video_pipeline as vp_mod

    monkeypatch.setattr(vp_mod, "settings_manager", isolated_env.settings_manager)
    isolated_env.settings_manager.save_settings({
        "ai": {"whisper_model": "base", "language": "zh"},
        "translation": {"engine": "google_gtx"},
    })

    task_dir = isolated_env.out_dir / "task_override01"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "video_goc.mp4").write_bytes(b"video")
    isolated_env.hs_mod.create_task_entry("task_override01", "override.mp4")

    captured = {}

    def fake_extract(video_path, audio_path, **kwargs):
        Path(audio_path).write_bytes(b"audio")

    def fake_transcribe(**kwargs):
        captured["transcribe"] = kwargs
        return "1\n00:00:00,000 --> 00:00:01,000\n你好\n", 1.0

    def fake_translate(**kwargs):
        captured["translate"] = kwargs
        return "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n"

    monkeypatch.setattr(vp_mod, "extract_audio_from_video", fake_extract)
    monkeypatch.setattr(vp_mod, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(vp_mod, "translate_srt_to_vietnamese", fake_translate)

    pipe = vp_mod.VideoRepurposePipeline(
        task_id="task_override01",
        run_options={
            "whisper_model": "small",
            "language": "auto",
            "translation_engine": "openai",
        },
    )
    res = asyncio.run(pipe.run_phase_1())
    assert "Xin chào" in res
    assert captured["transcribe"]["model_name"] == "small"
    assert captured["transcribe"]["language"] == "auto"
    assert captured["translate"]["engine_override"] == "openai"

    # settings.json unchanged
    cfg = isolated_env.settings_manager.get_settings()
    assert cfg["ai"]["whisper_model"] == "base"
    assert cfg["ai"]["language"] == "zh"
    assert cfg["translation"]["engine"] == "google_gtx"

    # History status synced to waiting_review
    hist = {i["task_id"]: i for i in isolated_env.hs_mod.load_history()}
    assert hist["task_override01"]["status"] == "waiting_review"


def test_ws_process_accepts_and_rejects_run_options_without_mutating_settings(isolated_env, monkeypatch):
    captured_opts = []

    orig_init = isolated_env.app_module.VideoRepurposePipeline.__init__

    def spy_init(self, task_id, emitter=None, run_options=None):
        captured_opts.append(run_options)
        orig_init(self, task_id=task_id, emitter=emitter, run_options=run_options)

    async def fake_phase_1(self):
        await self.emit({"status": "ACTION_REQUIRED", "task_id": self.task_id, "srt_content": ""})
        return ""

    monkeypatch.setattr(isolated_env.app_module.VideoRepurposePipeline, "__init__", spy_init)
    monkeypatch.setattr(isolated_env.app_module.VideoRepurposePipeline, "run_phase_1", fake_phase_1)

    before_settings = copy.deepcopy(isolated_env.settings_manager.get_settings())
    client = TestClient(isolated_env.app)

    # Valid run_options
    with client.websocket_connect("/ws/process") as ws:
        ws.send_json({
            "task_id": "task_ws_ok",
            "run_options": {"whisper_model": "small", "language": "auto", "translation_engine": "openai"},
        })
        msg = ws.receive_json()
        assert msg["status"] == "ACTION_REQUIRED"

    assert captured_opts == [{"whisper_model": "small", "language": "auto", "translation_engine": "openai"}]
    assert isolated_env.settings_manager.get_settings() == before_settings

    # Invalid run_options -> WS ERROR
    with client.websocket_connect("/ws/process") as ws:
        ws.send_json({
            "task_id": "task_ws_bad",
            "run_options": {"whisper_model": "ultra-fake"},
        })
        err_msg = ws.receive_json()
        assert err_msg["status"] == "ERROR"


def test_batch_upload_accepts_run_options_and_rejects_invalid_without_mutating_settings(isolated_env, monkeypatch):
    # Prevent worker from actually running ffmpeg/whisper during upload test
    monkeypatch.setattr(isolated_env.batch_manager, "start_worker", lambda: None)

    before_settings = copy.deepcopy(isolated_env.settings_manager.get_settings())
    client = TestClient(isolated_env.app)

    # Valid run_options
    opts_json = json.dumps({"whisper_model": "tiny", "language": "auto", "translation_engine": "openai"})
    res_ok = client.post(
        "/api/batch/upload",
        files=[("files", ("demo.mp4", b"fake-video-bytes", "video/mp4"))],
        data={"run_options": opts_json},
    )
    assert res_ok.status_code == 200
    body = res_ok.json()
    assert body["enqueued_count"] == 1
    task = body["tasks"][0]
    assert task["run_options"] == {"whisper_model": "tiny", "language": "auto", "translation_engine": "openai"}
    assert isolated_env.settings_manager.get_settings() == before_settings

    # Invalid JSON -> 400
    res_bad_json = client.post(
        "/api/batch/upload",
        files=[("files", ("demo.mp4", b"fake-video-bytes", "video/mp4"))],
        data={"run_options": "{not-valid-json"},
    )
    assert res_bad_json.status_code == 400

    # Invalid option value -> 400
    res_bad_val = client.post(
        "/api/batch/upload",
        files=[("files", ("demo.mp4", b"fake-video-bytes", "video/mp4"))],
        data={"run_options": json.dumps({"translation_engine": "invalid_engine"})},
    )
    assert res_bad_val.status_code == 400


# ---------------------------------------------------------------------------
# 5. POST /api/tasks/{task_id}/retranslate
# ---------------------------------------------------------------------------

def test_retranslate_all_and_cues_and_error_cases(isolated_env, monkeypatch):
    from backend.tasks import translate_task

    out_dir = isolated_env.out_dir
    task_dir = out_dir / "task_retrans01"
    task_dir.mkdir(parents=True, exist_ok=True)
    chinese_srt = (
        "1\n00:00:00,000 --> 00:00:02,000\n你好\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\n世界\n"
    )
    (task_dir / "sub_chinese.srt").write_text(chinese_srt, encoding="utf-8")

    captured_calls = []

    def fake_retranslate_srt(
        source_srt,
        current_srt=None,
        mode="all",
        cue_indices=None,
        api_key=None,
        engine_override=None,
        glossary=None,
    ):
        captured_calls.append({
            "source_srt": source_srt,
            "current_srt": current_srt,
            "mode": mode,
            "cue_indices": cue_indices,
            "engine_override": engine_override,
            "glossary": glossary,
        })
        if mode == "all":
            return {
                "srt_content": "1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n2\n00:00:02,000 --> 00:00:04,000\nThế giới\n",
                "retranslated_indices": [1, 2],
                "cjk_remaining": 0,
                "total_cues": 2,
            }
        return {
            "srt_content": "1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n2\n00:00:02,000 --> 00:00:04,000\nThế giới mới\n",
            "retranslated_indices": [2],
            "cjk_remaining": 0,
            "total_cues": 2,
        }

    monkeypatch.setattr(translate_task, "retranslate_srt", fake_retranslate_srt, raising=False)

    client = TestClient(isolated_env.app)

    # mode="all"
    res_all = client.post(
        "/api/tasks/task_retrans01/retranslate",
        json={"mode": "all", "engine": "google_gtx", "glossary": {"世界": "Thế giới"}},
    )
    assert res_all.status_code == 200
    body_all = res_all.json()
    assert body_all["status"] == "success"
    assert body_all["task_id"] == "task_retrans01"
    assert body_all["mode"] == "all"
    assert body_all["retranslated_indices"] == [1, 2]
    assert body_all["cjk_remaining"] == 0
    assert body_all["total_cues"] == 2
    assert "Xin chào" in body_all["srt_content"]
    assert (task_dir / "sub_viet.srt").read_text(encoding="utf-8") == body_all["srt_content"]
    assert captured_calls[-1]["engine_override"] == "google_gtx"
    assert captured_calls[-1]["glossary"] == {"世界": "Thế giới"}

    # mode="cues" using fallback sub_viet.srt
    res_cues = client.post(
        "/api/tasks/task_retrans01/retranslate",
        json={"mode": "cues", "cue_indices": [2]},
    )
    assert res_cues.status_code == 200
    body_cues = res_cues.json()
    assert body_cues["mode"] == "cues"
    assert body_cues["retranslated_indices"] == [2]
    assert "Thế giới mới" in (task_dir / "sub_viet.srt").read_text(encoding="utf-8")

    # mode="all" missing sub_chinese.srt -> 404
    (out_dir / "task_nochinese").mkdir(parents=True, exist_ok=True)
    res_404_all = client.post("/api/tasks/task_nochinese/retranslate", json={"mode": "all"})
    assert res_404_all.status_code == 404

    # mode="cues" invalid cue_indices -> 400
    res_400_empty = client.post("/api/tasks/task_retrans01/retranslate", json={"mode": "cues", "cue_indices": []})
    assert res_400_empty.status_code == 400

    res_400_bad = client.post("/api/tasks/task_retrans01/retranslate", json={"mode": "cues", "cue_indices": ["bad"]})
    assert res_400_bad.status_code == 400

    # mode="cues" with no SRT files at all -> 404
    res_404_cues = client.post("/api/tasks/task_nochinese/retranslate", json={"mode": "cues", "cue_indices": [1]})
    assert res_404_cues.status_code == 404

    # Path traversal -> 400
    res_400_path = client.post("/api/tasks/%2e%2e/retranslate", json={"mode": "all"})
    assert res_400_path.status_code == 400

    # Invalid mode / engine / glossary -> 400
    assert client.post("/api/tasks/task_retrans01/retranslate", json={"mode": "invalid"}).status_code == 400
    assert client.post("/api/tasks/task_retrans01/retranslate", json={"mode": "all", "engine": "deepl"}).status_code == 400
    assert client.post("/api/tasks/task_retrans01/retranslate", json={"mode": "all", "glossary": ["not", "dict"]}).status_code == 400

    # mode="cues" with explicit current_srt in payload (no file needed on disk)
    (out_dir / "task_explicit_srt").mkdir(parents=True, exist_ok=True)
    res_explicit = client.post(
        "/api/tasks/task_explicit_srt/retranslate",
        json={
            "mode": "cues",
            "cue_indices": [2],
            "current_srt": "1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n2\n00:00:02,000 --> 00:00:04,000\n世界\n",
        },
    )
    assert res_explicit.status_code == 200
    assert (out_dir / "task_explicit_srt" / "sub_viet.srt").exists()


def test_get_whisper_model_override_and_pipeline_error_cancel_history_sync(isolated_env, monkeypatch):
    import backend.tasks.transcribe_task as tt
    import backend.workflows.video_pipeline as vp_mod

    monkeypatch.setattr(tt, "settings_manager", isolated_env.settings_manager)
    monkeypatch.setattr(vp_mod, "settings_manager", isolated_env.settings_manager)
    isolated_env.settings_manager.save_settings({"ai": {"whisper_model": "base", "language": "zh"}})

    # Reset model cache and spy WhisperModel instantiation
    monkeypatch.setattr(tt, "_cached_model", None)
    monkeypatch.setattr(tt, "_cached_model_key", None)
    monkeypatch.setattr(tt, "_resolve_model_source", lambda name: f"/fake/models/{name}")
    monkeypatch.setattr(isolated_env.settings_manager, "get_resolved_device", lambda: "cpu")

    created_models = []

    class FakeWhisperModel:
        def __init__(self, source, device, compute_type):
            created_models.append((source, device, compute_type))

    monkeypatch.setattr(tt, "WhisperModel", FakeWhisperModel)

    tt.get_whisper_model(model_name_override="small")
    assert created_models == [("/fake/models/small", "cpu", "int8")]
    assert isolated_env.settings_manager.get_settings()["ai"]["whisper_model"] == "base"

    # Pipeline error -> history status = error
    err_dir = isolated_env.out_dir / "task_err01"
    err_dir.mkdir(parents=True, exist_ok=True)
    (err_dir / "video_goc.mp4").write_bytes(b"video")
    isolated_env.hs_mod.create_task_entry("task_err01", "err.mp4")

    monkeypatch.setattr(vp_mod, "extract_audio_from_video", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    err_pipe = vp_mod.VideoRepurposePipeline(task_id="task_err01")
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(err_pipe.run_phase_1())
    hist = {i["task_id"]: i for i in isolated_env.hs_mod.load_history()}
    assert hist["task_err01"]["status"] == "error"

    # Pipeline cancel -> history status = cancelled
    can_dir = isolated_env.out_dir / "task_can02"
    can_dir.mkdir(parents=True, exist_ok=True)
    (can_dir / "video_goc.mp4").write_bytes(b"video")
    isolated_env.hs_mod.create_task_entry("task_can02", "can.mp4")

    can_pipe = vp_mod.VideoRepurposePipeline(task_id="task_can02")
    can_pipe.cancel()
    res = asyncio.run(can_pipe.run_phase_1())
    assert res == ""
    hist2 = {i["task_id"]: i for i in isolated_env.hs_mod.load_history()}
    assert hist2["task_can02"]["status"] == "cancelled"


# ---------------------------------------------------------------------------
# 6. Regression Tests for v2.2 QA Audit Fixes (P0 / P1 / P2)
# ---------------------------------------------------------------------------

def test_delete_history_rejects_non_task_folder_and_regular_file(isolated_env):
    out_dir = isolated_env.out_dir
    unrelated_dir = out_dir / "ClientWork"
    unrelated_dir.mkdir(parents=True, exist_ok=True)
    (unrelated_dir / "important.txt").write_text("keep", encoding="utf-8")

    # Seed history.json so it exists as a regular file inside outputs_dir
    isolated_env.hs_mod.create_task_entry("task_legit01", "legit.mp4")
    history_file = out_dir / "history.json"
    assert history_file.is_file()

    client = TestClient(isolated_env.app)

    # Non-task subfolder must be rejected and left intact
    res_dir = client.delete("/api/history/ClientWork", params={"delete_files": "true"})
    assert res_dir.status_code == 400
    assert unrelated_dir.exists()
    assert (unrelated_dir / "important.txt").exists()

    # Regular file inside outputs_dir must be rejected (400), never 500 or deleted
    res_file = client.delete("/api/history/history.json", params={"delete_files": "true"})
    assert res_file.status_code == 400
    assert history_file.exists()


def test_delete_active_task_with_files_does_not_resurrect_stub_or_break_render_cancel(isolated_env, monkeypatch):
    hs = isolated_env.hs_mod
    bm = isolated_env.batch_manager
    out_dir = isolated_env.out_dir

    # Subcase A: delete_files=true followed by unwinding mark_task_cancelled / mark_task_error
    zombie_dir = out_dir / "task_zombie01"
    zombie_dir.mkdir(parents=True, exist_ok=True)
    (zombie_dir / "video_goc.mp4").write_bytes(b"mp4")
    hs.create_task_entry("task_zombie01", "zombie.mp4")

    client = TestClient(isolated_env.app)
    res_del = client.delete("/api/history/task_zombie01", params={"delete_files": "true"})
    assert res_del.status_code == 200
    assert not zombie_dir.exists()

    hs.mark_task_cancelled("task_zombie01")
    hs.mark_task_error("task_zombie01")
    assert all(i["task_id"] != "task_zombie01" for i in hs.load_history())

    # Subcase B: cancel_task + remove_task mid-render must keep cancel_check True
    render_dir = out_dir / "task_delrender"
    render_dir.mkdir(parents=True, exist_ok=True)
    (render_dir / "video_goc.mp4").write_bytes(b"mp4")
    (render_dir / "sub_viet.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    hs.create_task_entry("task_delrender", "delrender.mp4")

    bm._tasks["task_delrender"] = {
        "task_id": "task_delrender",
        "filename": "delrender.mp4",
        "status": "rendering",
    }

    cancel_states = []

    def fake_burn(**kwargs):
        bm.cancel_task("task_delrender")
        bm.remove_task("task_delrender")
        hs.delete_history_entry("task_delrender", delete_files=True)
        cancel_states.append(kwargs["cancel_check"]())
        raise RuntimeError("FFmpeg killed")

    monkeypatch.setattr(isolated_env.bm_mod, "burn_subtitles_to_video", fake_burn)
    res = asyncio.run(bm.render_task("task_delrender"))
    assert cancel_states == [True]
    assert res["status"] == "cancelled"
    assert all(i["task_id"] != "task_delrender" for i in hs.load_history())


def test_static_js_css_responses_include_no_cache_header(isolated_env):
    client = TestClient(isolated_env.app)
    res_js = client.get("/js/app.js")
    assert res_js.status_code == 200
    assert "no-cache" in (res_js.headers.get("cache-control") or "").lower()

    res_css = client.get("/css/studio.css")
    assert res_css.status_code == 200
    assert "no-cache" in (res_css.headers.get("cache-control") or "").lower()


def test_history_and_cancel_ignore_idle_completed_single_pipeline(isolated_env):
    import backend.workflows.video_pipeline as vp_mod

    hs = isolated_env.hs_mod
    hs.create_task_entry("task_done_ws", "done.mp4")
    hs.mark_task_done("task_done_ws")

    hs.create_task_entry("task_wait_ws", "wait.mp4")
    hs.mark_task_waiting_review("task_wait_ws")

    hs.create_task_entry("task_run_ws", "run.mp4")

    done_pipe = vp_mod.VideoRepurposePipeline(task_id="task_done_ws")
    done_pipe.state = vp_mod.PipelineState.SUCCESS
    wait_pipe = vp_mod.VideoRepurposePipeline(task_id="task_wait_ws")
    wait_pipe.state = vp_mod.PipelineState.WAITING_FOR_EDIT
    run_pipe = vp_mod.VideoRepurposePipeline(task_id="task_run_ws")
    run_pipe.state = vp_mod.PipelineState.TRANSCRIBING

    isolated_env.app_module.active_pipelines["task_done_ws"] = done_pipe
    isolated_env.app_module.active_pipelines["task_wait_ws"] = wait_pipe
    isolated_env.app_module.active_pipelines["task_run_ws"] = run_pipe

    client = TestClient(isolated_env.app)
    items = {i["task_id"]: i for i in client.get("/api/history").json()}

    assert items["task_done_ws"]["is_active"] is False
    assert items["task_done_ws"]["status"] == "done"
    assert items["task_wait_ws"]["is_active"] is False
    assert items["task_wait_ws"]["status"] == "waiting_review"
    assert items["task_run_ws"]["is_active"] is True
    assert items["task_run_ws"]["status"] == "processing"

    # Cancelling an already-completed Single pipeline must NOT overwrite done -> cancelled
    cancel_done = client.post("/api/pipeline/cancel", json={"task_id": "task_done_ws"})
    assert cancel_done.status_code == 200
    assert cancel_done.json()["cancelled"] is False
    hist_after = {i["task_id"]: i for i in hs.load_history()}
    assert hist_after["task_done_ws"]["status"] == "done"


def test_batch_cancelled_task_can_be_rerendered_and_missing_files_set_error(isolated_env, monkeypatch):
    bm = isolated_env.batch_manager
    out_dir = isolated_env.out_dir

    # Subcase A: Cancelled task can be re-rendered after trigger_render_task
    task_dir = out_dir / "task_rerend01"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "video_goc.mp4").write_bytes(b"mp4")
    (task_dir / "sub_viet.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    isolated_env.hs_mod.create_task_entry("task_rerend01", "rerend.mp4")

    bm._tasks["task_rerend01"] = {
        "task_id": "task_rerend01",
        "filename": "rerend.mp4",
        "status": "rendering",
    }
    assert bm.cancel_task("task_rerend01") is True
    assert bm.get_task("task_rerend01")["status"] == "cancelled"

    def fake_burn_ok(**kwargs):
        assert kwargs["cancel_check"]() is False
        Path(kwargs["output_path"]).write_bytes(b"final")
        return kwargs["output_path"]

    monkeypatch.setattr(isolated_env.bm_mod, "burn_subtitles_to_video", fake_burn_ok)

    async def run_rerender():
        bm.trigger_render_task("task_rerend01")
        await asyncio.sleep(0.05)

    asyncio.run(run_rerender())
    assert bm.get_task("task_rerend01")["status"] == "done"

    # Subcase B: Missing video/srt during _safe_render_task must transition to 'error', not stick at 'rendering'
    missing_dir = out_dir / "task_missing02"
    missing_dir.mkdir(parents=True, exist_ok=True)
    isolated_env.hs_mod.create_task_entry("task_missing02", "missing.mp4")

    async def run_missing_render():
        bm.trigger_render_task("task_missing02")
        await asyncio.sleep(0.05)

    asyncio.run(run_missing_render())
    assert bm.get_task("task_missing02")["status"] == "error"
    assert "task_missing02" not in bm.get_active_task_ids()


def test_settings_diagnostics_exposes_has_openai_key_and_retranslate_reports_engine_used(isolated_env, monkeypatch):
    from backend.tasks import translate_task

    monkeypatch.setattr(isolated_env.app_module, "OPENAI_API_KEY", "")
    isolated_env.settings_manager.save_settings({"translation": {"api_key": "", "engine": "google_gtx"}})

    client = TestClient(isolated_env.app)
    res_no_key = client.get("/api/settings")
    assert res_no_key.status_code == 200
    assert res_no_key.json()["diagnostics"]["has_openai_key"] is False

    # Retranslate with openai when no key -> reports engine_used="google_gtx" and fallback_used=True
    task_dir = isolated_env.out_dir / "task_engcheck"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "sub_chinese.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\n你好\n", encoding="utf-8")

    monkeypatch.setattr(
        translate_task,
        "retranslate_srt",
        lambda **kw: {
            "srt_content": "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n",
            "retranslated_indices": [1],
            "cjk_remaining": 0,
            "total_cues": 1,
        },
        raising=False,
    )

    res_rt = client.post("/api/tasks/task_engcheck/retranslate", json={"mode": "all", "engine": "openai"})
    assert res_rt.status_code == 200
    body_rt = res_rt.json()
    assert body_rt["engine_used"] == "google_gtx"
    assert body_rt["fallback_used"] is True

    # Now set valid key -> has_openai_key True and engine_used="openai"
    isolated_env.settings_manager.save_settings({"translation": {"api_key": "sk-test-valid-key"}})
    res_has_key = client.get("/api/settings")
    assert res_has_key.status_code == 200
    assert res_has_key.json()["diagnostics"]["has_openai_key"] is True

    res_rt2 = client.post("/api/tasks/task_engcheck/retranslate", json={"mode": "all", "engine": "openai"})
    assert res_rt2.status_code == 200
    assert res_rt2.json()["engine_used"] == "openai"
    assert res_rt2.json()["fallback_used"] is False


def test_history_reconcile_falls_back_srt_url_to_sub_viet_raw(isolated_env):
    out_dir = isolated_env.out_dir
    hs = isolated_env.hs_mod

    task_dir = out_dir / "task_rawonly01"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "sub_viet_raw.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nXin chào\n", encoding="utf-8")
    hs.create_task_entry("task_rawonly01", "rawonly.mp4")

    client = TestClient(isolated_env.app)
    items = {i["task_id"]: i for i in client.get("/api/history").json()}
    assert items["task_rawonly01"]["has_srt"] is True
    assert items["task_rawonly01"]["srt_url"] == "/outputs/task_rawonly01/sub_viet_raw.srt"


