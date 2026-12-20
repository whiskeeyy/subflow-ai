import copy
import io
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """
    Isolates APPDATA and storage.output_dir inside tmp_path before importing
    backend modules so tests never touch real %APPDATA% or real outputs/.
    """
    appdata_dir = tmp_path / "appdata"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    out_dir = tmp_path / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APPDATA", str(appdata_dir))

    import backend.settings_manager as sm
    import backend.app as app_module

    settings_file = appdata_dir / "SubFlowAI" / "settings.json"
    fresh_settings = copy.deepcopy(sm.DEFAULT_SETTINGS)
    fresh_settings["storage"]["output_dir"] = str(out_dir)

    monkeypatch.setattr(sm.settings_manager, "file_path", settings_file)
    monkeypatch.setattr(sm.settings_manager, "_settings", fresh_settings)
    sm.settings_manager._write_file(fresh_settings)

    return SimpleNamespace(
        app=app_module.app,
        app_module=app_module,
        settings_manager=sm.settings_manager,
        out_dir=out_dir,
        appdata_dir=appdata_dir,
        tmp_path=tmp_path,
    )


# ---------------------------------------------------------------------------
# 1. Dynamic /outputs/{task_id}/{file_path:path}
# ---------------------------------------------------------------------------
def test_outputs_serves_file_and_supports_http_range(isolated_env):
    task_dir = isolated_env.out_dir / "task_demo"
    task_dir.mkdir(parents=True, exist_ok=True)
    video_file = task_dir / "final_video.mp4"
    payload = b"0123456789abcdefghij"
    video_file.write_bytes(payload)

    client = TestClient(isolated_env.app)

    res_full = client.get("/outputs/task_demo/final_video.mp4")
    assert res_full.status_code == 200
    assert res_full.content == payload

    res_range = client.get(
        "/outputs/task_demo/final_video.mp4",
        headers={"Range": "bytes=0-9"},
    )
    assert res_range.status_code == 206
    assert res_range.content == b"0123456789"
    assert res_range.headers.get("content-range", "").startswith("bytes 0-9/20")


def test_outputs_reflects_dynamic_output_dir_switch_via_settings(isolated_env):
    out_dir_1 = isolated_env.out_dir
    out_dir_2 = isolated_env.tmp_path / "outputs_switched"
    out_dir_2.mkdir(parents=True, exist_ok=True)

    (out_dir_1 / "task_one").mkdir(parents=True, exist_ok=True)
    (out_dir_1 / "task_one" / "sub_viet.srt").write_text("SRT_V1", encoding="utf-8")

    (out_dir_2 / "task_two").mkdir(parents=True, exist_ok=True)
    (out_dir_2 / "task_two" / "sub_viet.srt").write_text("SRT_V2", encoding="utf-8")

    client = TestClient(isolated_env.app)

    res1 = client.get("/outputs/task_one/sub_viet.srt")
    assert res1.status_code == 200
    assert res1.text == "SRT_V1"

    update_res = client.post(
        "/api/settings",
        json={"storage": {"output_dir": str(out_dir_2)}},
    )
    assert update_res.status_code == 200

    res2 = client.get("/outputs/task_two/sub_viet.srt")
    assert res2.status_code == 200
    assert res2.text == "SRT_V2"

    res_old = client.get("/outputs/task_one/sub_viet.srt")
    assert res_old.status_code == 404


def test_outputs_blocks_path_traversal_and_missing_files(isolated_env):
    secret_file = isolated_env.tmp_path / "secret.txt"
    secret_file.write_text("TOP_SECRET_VALUE", encoding="utf-8")
    (isolated_env.out_dir / "task_safe").mkdir(parents=True, exist_ok=True)

    client = TestClient(isolated_env.app)

    res_traversal = client.get("/outputs/task_safe/%2e%2e/%2e%2e/secret.txt")
    assert res_traversal.status_code == 403
    assert "TOP_SECRET_VALUE" not in res_traversal.text

    res_traversal_root = client.get("/outputs/%2e%2e/secret.txt")
    assert res_traversal_root.status_code == 403
    assert "TOP_SECRET_VALUE" not in res_traversal_root.text

    res_missing = client.get("/outputs/task_safe/does_not_exist.mp4")
    assert res_missing.status_code == 404


# ---------------------------------------------------------------------------
# 2. /api/open-folder path traversal hardening
# ---------------------------------------------------------------------------
def test_open_folder_accepts_valid_dir_and_rejects_sibling_prefix_bypass(isolated_env, monkeypatch):
    valid_dir = isolated_env.out_dir / "task_valid"
    valid_dir.mkdir(parents=True, exist_ok=True)

    evil_sibling_dir = isolated_env.tmp_path / f"{isolated_env.out_dir.name}_evil"
    evil_sibling_dir.mkdir(parents=True, exist_ok=True)

    opened_paths = []
    monkeypatch.setattr(os, "startfile", lambda p: opened_paths.append(p), raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: opened_paths.append(a))

    client = TestClient(isolated_env.app)

    res_ok = client.get("/api/open-folder", params={"path": str(valid_dir)})
    assert res_ok.status_code == 200
    assert len(opened_paths) == 1
    assert Path(opened_paths[0]).resolve() == valid_dir.resolve()

    opened_paths.clear()

    res_evil = client.get("/api/open-folder", params={"path": str(evil_sibling_dir)})
    assert res_evil.status_code == 400
    assert len(opened_paths) == 0


# ---------------------------------------------------------------------------
# 3. WebSocket /ws/process RESUME_WITH_SCRIPT task_id binding
# ---------------------------------------------------------------------------
def test_ws_resume_with_script_rejects_mismatched_task_id(isolated_env, monkeypatch):
    phase2_calls = []

    async def fake_run_phase_1(self):
        await self.emit({
            "status": "ACTION_REQUIRED",
            "action": "EDIT_SCRIPT",
            "task_id": self.task_id,
            "srt_content": "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n",
        })
        return "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n"

    async def fake_run_phase_2(self, edited_srt, sub_style=None):
        phase2_calls.append((self.task_id, edited_srt, sub_style))
        await self.emit({"status": "SUCCESS", "task_id": self.task_id})
        return {"status": "SUCCESS"}

    monkeypatch.setattr(
        isolated_env.app_module.VideoRepurposePipeline,
        "run_phase_1",
        fake_run_phase_1,
    )
    monkeypatch.setattr(
        isolated_env.app_module.VideoRepurposePipeline,
        "run_phase_2",
        fake_run_phase_2,
    )

    client = TestClient(isolated_env.app)
    with client.websocket_connect("/ws/process") as ws:
        ws.send_json({"task_id": "task_alpha"})
        first_msg = ws.receive_json()
        assert first_msg["status"] == "ACTION_REQUIRED"
        assert first_msg["task_id"] == "task_alpha"

        ws.send_json({
            "action": "RESUME_WITH_SCRIPT",
            "task_id": "task_beta",
            "edited_srt": "1\n00:00:00,000 --> 00:00:01,000\nSai task\n",
            "sub_style": {},
        })
        err_msg = ws.receive_json()
        assert err_msg["status"] == "ERROR"
        assert "task_beta" in err_msg["message"]
        assert "task_alpha" in err_msg["message"]
        assert len(phase2_calls) == 0

        # Valid matching task_id on the same session still succeeds
        ws.send_json({
            "action": "RESUME_WITH_SCRIPT",
            "task_id": "task_alpha",
            "edited_srt": "1\n00:00:00,000 --> 00:00:01,000\nĐúng task\n",
            "sub_style": {"font_size": 48},
        })
        ok_msg = ws.receive_json()
        assert ok_msg["status"] == "SUCCESS"
        assert len(phase2_calls) == 1
        assert phase2_calls[0][0] == "task_alpha"


# ---------------------------------------------------------------------------
# 4. translate_task.py: API key priority & helper unit tests
# ---------------------------------------------------------------------------
def test_translate_prefers_settings_api_key_over_env_argument(isolated_env, monkeypatch):
    import backend.tasks.translate_task as translate_task

    isolated_env.settings_manager.save_settings({
        "translation": {
            "engine": "openai",
            "api_key": "  sk-ui-settings-key-123  ",
        }
    })

    captured = {}

    def fake_openai(chinese_srt, api_key, output_srt_path=None):
        captured["api_key"] = api_key
        return "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n"

    monkeypatch.setattr(translate_task, "translate_srt_openai", fake_openai)

    result = translate_task.translate_srt_to_vietnamese(
        "1\n00:00:00,000 --> 00:00:01,000\n你好\n",
        api_key="sk-env-fallback-key-999",
    )

    assert "Xin chào" in result
    assert captured["api_key"] == "sk-ui-settings-key-123"


def test_translate_falls_back_to_env_api_key_when_settings_key_empty(isolated_env, monkeypatch):
    import backend.tasks.translate_task as translate_task

    isolated_env.settings_manager.save_settings({
        "translation": {
            "engine": "openai",
            "api_key": "   ",
        }
    })

    captured = {}

    def fake_openai(chinese_srt, api_key, output_srt_path=None):
        captured["api_key"] = api_key
        return "1\n00:00:00,000 --> 00:00:01,000\nXin chào\n"

    monkeypatch.setattr(translate_task, "translate_srt_openai", fake_openai)

    translate_task.translate_srt_to_vietnamese(
        "1\n00:00:00,000 --> 00:00:01,000\n你好\n",
        api_key="  sk-env-fallback-key-999  ",
    )

    assert captured["api_key"] == "sk-env-fallback-key-999"


def test_translate_helpers_clean_markdown_fences_and_has_cjk(isolated_env):
    from backend.tasks.translate_task import clean_markdown_fences, has_cjk

    fenced = "```srt\n1\n00:00:00,000 --> 00:00:01,000\nXin chào\n```"
    assert clean_markdown_fences(fenced) == "1\n00:00:00,000 --> 00:00:01,000\nXin chào"

    plain_fenced = "```\nHello\n```"
    assert clean_markdown_fences(plain_fenced) == "Hello"

    unfenced = "  Plain subtitle text  "
    assert clean_markdown_fences(unfenced) == "Plain subtitle text"

    assert has_cjk("你好世界") is True
    assert has_cjk("Xin chào 你好") is True
    assert has_cjk("Xin chào thế giới") is False
    assert has_cjk("") is False


# ---------------------------------------------------------------------------
# 5. merge_task.py: helpers, audio codec check, and cwd=task_dir
# ---------------------------------------------------------------------------
def test_merge_task_helpers(isolated_env):
    from backend.tasks.merge_task import (
        _parse_time_str,
        format_ffmpeg_sub_path,
        hex_rgb_to_ass_bgr,
    )

    formatted = format_ffmpeg_sub_path(r"D:\DVRT\outputs\task_1\sub_viet.srt")
    assert "\\" not in formatted.replace("\\:", "")
    assert formatted.startswith("D\\:/")
    assert formatted.endswith("/sub_viet.srt")

    assert hex_rgb_to_ass_bgr("#FFFF00") == "&H0000FFFF&"
    assert hex_rgb_to_ass_bgr("#FF0000") == "&H000000FF&"
    assert hex_rgb_to_ass_bgr("#00FF00") == "&H0000FF00&"
    assert hex_rgb_to_ass_bgr("&H00ABCDEF&") == "&H00ABCDEF&"
    assert hex_rgb_to_ass_bgr("invalid") == "&H0000FFFF&"

    assert _parse_time_str("01:02:03.50") == pytest.approx(3723.5)
    assert _parse_time_str("00:00:10") == pytest.approx(10.0)
    assert _parse_time_str("invalid") == 0.0


def test_get_audio_codec_args_mp4_compatibility(isolated_env, monkeypatch):
    import backend.tasks.merge_task as merge_task

    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "aac")
    assert merge_task.get_audio_codec_args("in.mp4", "out.mp4") == ["-c:a", "copy"]

    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "opus")
    assert merge_task.get_audio_codec_args("in.mkv", "out.mp4") == ["-c:a", "aac", "-b:a", "192k"]

    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "pcm_s16le")
    assert merge_task.get_audio_codec_args("in.mov", "out.mov") == ["-c:a", "aac", "-b:a", "192k"]

    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "opus")
    assert merge_task.get_audio_codec_args("in.mkv", "out.mkv") == ["-c:a", "copy"]

    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: None)
    assert merge_task.get_audio_codec_args("in.mp4", "out.mp4") == ["-c:a", "copy"]


def test_probe_audio_codec_uses_list_args_and_create_no_window(isolated_env, monkeypatch):
    import backend.tasks.merge_task as merge_task

    monkeypatch.setattr(merge_task, "find_ffprobe", lambda: r"C:\fake\ffprobe.exe")
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, 0, stdout="OPUS\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    codec = merge_task.probe_audio_codec("sample.mkv")
    assert codec == "opus"
    assert isinstance(captured["cmd"], list)
    assert captured["kwargs"].get("shell", False) is False
    if sys.platform == "win32":
        assert captured["kwargs"].get("creationflags") == subprocess.CREATE_NO_WINDOW


def test_burn_subtitles_passes_cwd_task_dir_relative_srt_and_audio_args(isolated_env, monkeypatch):
    import backend.tasks.merge_task as merge_task

    task_dir = isolated_env.out_dir / "task_special's [1],; dir"
    task_dir.mkdir(parents=True, exist_ok=True)
    video_path = task_dir / "video_goc.mp4"
    srt_path = task_dir / "sub_viet.srt"
    output_path = task_dir / "final_video.mp4"

    video_path.write_bytes(b"fake_video")
    srt_path.write_text("1\n00:00:00,000 --> 00:00:01,000\nXin chào\n", encoding="utf-8")

    monkeypatch.setattr(merge_task, "find_ffmpeg", lambda: r"C:\fake\ffmpeg.exe")
    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "opus")
    monkeypatch.setattr(isolated_env.settings_manager, "get_resolved_encoder", lambda: "libx264")

    captured = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            self.stdout = io.StringIO("progress=end\n")
            self.returncode = 0

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", FakePopen)

    res = merge_task.burn_subtitles_to_video(
        video_path=str(video_path),
        srt_path=str(srt_path),
        output_path=str(output_path),
        use_gpu=False,
    )

    assert Path(res) == output_path.resolve()
    assert captured["kwargs"].get("cwd") == str(task_dir.resolve())
    if sys.platform == "win32":
        assert captured["kwargs"].get("creationflags") == subprocess.CREATE_NO_WINDOW

    cmd = captured["cmd"]
    vf_idx = cmd.index("-vf")
    vf_arg = cmd[vf_idx + 1]
    assert "subtitles=filename='sub_viet.srt':force_style=" in vf_arg
    assert str(task_dir.name) not in vf_arg

    ca_idx = cmd.index("-c:a")
    assert cmd[ca_idx : ca_idx + 4] == ["-c:a", "aac", "-b:a", "192k"]


def test_burn_subtitles_gpu_path_uses_cwd_and_audio_codec_args(isolated_env, monkeypatch):
    import backend.tasks.merge_task as merge_task

    task_dir = isolated_env.out_dir / "task_gpu"
    task_dir.mkdir(parents=True, exist_ok=True)
    video_path = task_dir / "video_goc.mp4"
    srt_path = task_dir / "sub_viet.srt"
    output_path = task_dir / "final_video.mp4"

    video_path.write_bytes(b"fake_video")
    srt_path.write_text("1\n00:00:00,000 --> 00:00:01,000\nXin chào\n", encoding="utf-8")

    monkeypatch.setattr(merge_task, "find_ffmpeg", lambda: r"C:\fake\ffmpeg.exe")
    monkeypatch.setattr(merge_task, "probe_audio_codec", lambda _: "aac")
    monkeypatch.setattr(isolated_env.settings_manager, "get_resolved_encoder", lambda: "h264_nvenc")

    captured = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            self.stdout = io.StringIO("progress=end\n")
            self.returncode = 0

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", FakePopen)

    merge_task.burn_subtitles_to_video(
        video_path=str(video_path),
        srt_path=str(srt_path),
        output_path=str(output_path),
        use_gpu=True,
    )

    assert captured["kwargs"].get("cwd") == str(task_dir.resolve())
    cmd = captured["cmd"]
    assert "h264_nvenc" in cmd
    ca_idx = cmd.index("-c:a")
    assert cmd[ca_idx : ca_idx + 2] == ["-c:a", "copy"]
