# FastAPI entrypoint - Upload & Two-Phase Pipeline
import os
import re
import sys
import uuid
import json
import logging
import subprocess
import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query, UploadFile, File, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

import asyncio
from backend.config import (
    FRONTEND_DIR,
    OPENAI_API_KEY,
)
from backend.settings_manager import settings_manager, diagnose_system
from backend.workflows.video_pipeline import VideoRepurposePipeline, PipelineState, normalize_run_options
from backend.tasks.merge_task import burn_subtitles_to_video
from backend.tasks import translate_task
from backend.batch_manager import batch_manager
from backend.model_downloader import model_downloader

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("backend.app")

app = FastAPI(title="SubFlow AI", version="2.1.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_frontend_assets(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/js/") or path.startswith("/css/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


from backend.history_store import (
    load_history,
    upsert_history,
    create_task_entry,
    mark_task_done,
    mark_task_cancelled,
    delete_history_entry,
    reconcile_history_statuses,
)

active_pipelines: Dict[str, VideoRepurposePipeline] = {}

_TASK_ID_PATTERN = re.compile(r"^task_[A-Za-z0-9_-]+$")
_INACTIVE_SINGLE_STATES = {
    PipelineState.WAITING_FOR_EDIT,
    PipelineState.SUCCESS,
    PipelineState.ERROR,
    PipelineState.CANCELLED,
}


def _is_single_pipeline_active(pipeline: Any) -> bool:
    """Returns True only when a Single pipeline is actively running (not waiting_review/done/cancelled/error)."""
    if getattr(pipeline, "_cancelled", False) is True:
        return False
    state = getattr(pipeline, "state", None)
    if isinstance(state, str):
        return state not in _INACTIVE_SINGLE_STATES
    return True


def _is_safe_task_id(task_id: str) -> bool:
    """Validates task_id strictly as a SubFlow task_* identifier inside outputs_dir."""
    if not task_id or not isinstance(task_id, str):
        return False
    cleaned = task_id.strip()
    if (
        not cleaned
        or cleaned != task_id
        or not _TASK_ID_PATTERN.fullmatch(cleaned)
    ):
        return False
    outputs_root = settings_manager.get_output_dir().resolve()
    try:
        task_dir = (outputs_root / cleaned).resolve()
    except Exception:
        return False
    return task_dir.is_relative_to(outputs_root) and task_dir != outputs_root


@app.get("/api/history")
async def get_history():
    """Returns list of processed projects for the history drawer with live status reconciliation."""
    raw_items = load_history()
    active_single_ids = {
        tid for tid, pipe in active_pipelines.items() if _is_single_pipeline_active(pipe)
    }
    active_task_ids = active_single_ids | batch_manager.get_active_task_ids()
    items = reconcile_history_statuses(raw_items, active_task_ids)
    now = datetime.date.today()

    def friendly_date(iso_str: str) -> str:
        try:
            d = datetime.date.fromisoformat(iso_str)
            if d == now:
                return "Hôm nay"
            elif d == now - datetime.timedelta(days=1):
                return "Hôm qua"
            else:
                return d.strftime("%d/%m/%Y")
        except Exception:
            return iso_str or "Không rõ"

    for item in items:
        item["date"] = friendly_date(item.get("created_date", ""))

    return items


@app.delete("/api/history/{task_id}")
async def delete_history_endpoint(
    task_id: str,
    delete_files: bool = Query(False),
):
    """
    Removes a project from history.json and optionally deletes its task folder on disk.
    Cancels any running Single or Batch pipeline for this task_id first.
    """
    if not _is_safe_task_id(task_id):
        raise HTTPException(status_code=400, detail="task_id không hợp lệ.")

    if task_id in active_pipelines:
        try:
            active_pipelines[task_id].cancel()
        except Exception as e:
            logger.warning(f"Error cancelling active single pipeline {task_id} before delete: {e}")

    batch_manager.cancel_task(task_id)
    batch_manager.remove_task(task_id)

    try:
        res = delete_history_entry(task_id, delete_files=delete_files)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Thư mục dự án đang được sử dụng bởi tiến trình khác, vui lòng thử lại sau: {exc}",
        )

    return {
        "status": "deleted",
        "task_id": task_id,
        "delete_files": delete_files,
        "deleted_files": res["deleted_files"],
        "message": res["message"],
    }


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    """
    Receives local video upload, generates unique task_id,
    and stores video as outputs/task_<task_id>/video_goc.mp4.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Tệp tải lên không hợp lệ.")

    # Generate a clean short unique task ID
    short_uuid = uuid.uuid4().hex[:8]
    task_id = f"task_{short_uuid}"
    outputs_dir = settings_manager.get_output_dir()
    task_dir = outputs_dir / task_id
    task_dir.mkdir(parents=True, exist_ok=True)

    video_dest = task_dir / "video_goc.mp4"

    try:
        # Stream file to disk in 1MB chunks
        with open(video_dest, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                buffer.write(chunk)
    except Exception as exc:
        logger.error(f"Lỗi khi lưu tệp video tải lên: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Không thể lưu video: {str(exc)}")
    finally:
        await file.close()

    logger.info(f"Video uploaded successfully. Task ID: {task_id}, Path: {video_dest}")

    # Log to project history
    now = datetime.datetime.now()
    create_task_entry(task_id=task_id, filename=file.filename)

    return {
        "task_id": task_id,
        "video_path": str(video_dest.resolve()),
        "filename": file.filename,
    }


# ---------------------------------------------------------------------------
# Batch Processing Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/batch/upload")
async def upload_batch_videos(
    files: List[UploadFile] = File(...),
    run_options: Optional[str] = Form(default=None),
):
    """
    Receives multiple uploaded videos, creates a task directory for each,
    and automatically registers & enqueues them in the background task queue.
    Accepts optional JSON string `run_options` for per-run overrides without mutating settings.json.
    """
    if not files:
        raise HTTPException(status_code=400, detail="Không có tệp nào được tải lên.")

    parsed_opts: dict = {}
    if run_options is not None and run_options.strip() != "":
        try:
            raw_opts = json.loads(run_options)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"run_options JSON không hợp lệ: {exc}")
        try:
            parsed_opts = normalize_run_options(raw_opts)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    outputs_dir = settings_manager.get_output_dir()
    results = []
    for file in files:
        if not file.filename:
            continue

        short_uuid = uuid.uuid4().hex[:8]
        task_id = f"task_{short_uuid}"
        task_dir = outputs_dir / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        video_dest = task_dir / "video_goc.mp4"

        try:
            with open(video_dest, "wb") as buffer:
                while chunk := await file.read(1024 * 1024):
                    buffer.write(chunk)

            task_info = await batch_manager.add_task(
                task_id=task_id,
                filename=file.filename,
                run_options=parsed_opts,
            )
            results.append(task_info)
            logger.info(f"Batch task enqueued: {task_id} ({file.filename})")
        except Exception as exc:
            logger.error(f"Error saving batch file {file.filename}: {exc}")
        finally:
            await file.close()

    return {
        "status": "success",
        "enqueued_count": len(results),
        "tasks": results
    }


@app.get("/api/batch/status")
async def get_batch_status():
    """Returns the live status of all tasks in the batch queue."""
    return batch_manager.get_all_tasks()


@app.get("/api/batch/task/{task_id}")
async def get_batch_task_details(task_id: str):
    """Returns task info and current SRT content for review/editing."""
    task = batch_manager.get_task(task_id)
    outputs_dir = settings_manager.get_output_dir()
    task_dir = outputs_dir / task_id
    srt_file = task_dir / "sub_viet.srt"
    srt_content = ""
    if srt_file.exists():
        srt_content = srt_file.read_text(encoding="utf-8")
    elif (task_dir / "sub_viet_raw.srt").exists():
        srt_content = (task_dir / "sub_viet_raw.srt").read_text(encoding="utf-8")

    return {
        "task": task,
        "srt_content": srt_content,
        "video_url": f"/outputs/{task_id}/video_goc.mp4",
        "final_video_url": f"/outputs/{task_id}/final_video.mp4" if (task_dir / "final_video.mp4").exists() else None
    }


@app.post("/api/batch/task/{task_id}/save-srt")
async def save_batch_task_srt(task_id: str, payload: dict):
    """Saves updated SRT content for a specific batch task."""
    srt_content = payload.get("srt_content", "")
    ok = batch_manager.update_task_srt(task_id, srt_content)
    if not ok:
        raise HTTPException(status_code=500, detail="Không thể lưu file phụ đề.")
    return {"status": "success", "message": "Đã lưu phụ đề thành công."}


@app.post("/api/batch/task/{task_id}/cancel")
async def cancel_batch_task_endpoint(task_id: str):
    """Cancels a specific task in the batch queue."""
    if not _is_safe_task_id(task_id):
        raise HTTPException(status_code=400, detail="task_id không hợp lệ.")
    cancelled = batch_manager.cancel_task(task_id)
    return {
        "status": "success",
        "task_id": task_id,
        "cancelled": cancelled,
        "message": (
            "Đã hủy tác vụ hàng loạt theo yêu cầu."
            if cancelled
            else "Không thể hủy tác vụ (không tồn tại hoặc đã hoàn tất/hủy)."
        ),
    }


@app.post("/api/tasks/{task_id}/retranslate")
async def retranslate_task_subtitles(task_id: str, payload: dict):
    """
    Re-translates subtitles for a task in either 'all' (full source SRT) or 'cues' (selected cues) mode.
    Saves the updated SRT directly to outputs/<task_id>/sub_viet.srt.
    """
    if not _is_safe_task_id(task_id):
        raise HTTPException(status_code=400, detail="task_id không hợp lệ.")

    mode = (payload.get("mode") or "all").strip().lower()
    if mode not in ("all", "cues"):
        raise HTTPException(status_code=400, detail="mode phải là 'all' hoặc 'cues'.")

    cue_indices = payload.get("cue_indices")
    current_srt = payload.get("current_srt")
    engine = payload.get("engine")
    glossary = payload.get("glossary")

    if engine is not None:
        try:
            normalized_engine = normalize_run_options({"translation_engine": engine})
            engine = normalized_engine.get("translation_engine")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    if glossary is not None and not isinstance(glossary, dict):
        raise HTTPException(status_code=400, detail="glossary phải là đối tượng key-value hợp lệ.")

    outputs_dir = settings_manager.get_output_dir()
    task_dir = outputs_dir / task_id
    chinese_srt_path = task_dir / "sub_chinese.srt"
    viet_srt_path = task_dir / "sub_viet.srt"
    viet_raw_srt_path = task_dir / "sub_viet_raw.srt"

    if mode == "all":
        if not chinese_srt_path.exists():
            raise HTTPException(
                status_code=404,
                detail="Không tìm thấy tệp phụ đề gốc sub_chinese.srt để dịch lại toàn bộ.",
            )
        source_srt = chinese_srt_path.read_text(encoding="utf-8")
        if current_srt is None:
            if viet_srt_path.exists():
                current_srt = viet_srt_path.read_text(encoding="utf-8")
            elif viet_raw_srt_path.exists():
                current_srt = viet_raw_srt_path.read_text(encoding="utf-8")
    else:
        if (
            not isinstance(cue_indices, list)
            or len(cue_indices) == 0
            or not all(not isinstance(i, bool) and isinstance(i, int) and i >= 1 for i in cue_indices)
        ):
            raise HTTPException(
                status_code=400,
                detail="cue_indices phải là danh sách số nguyên dương (>= 1) không rỗng.",
            )

        if not current_srt or not isinstance(current_srt, str) or not current_srt.strip():
            if viet_srt_path.exists():
                current_srt = viet_srt_path.read_text(encoding="utf-8")
            elif viet_raw_srt_path.exists():
                current_srt = viet_raw_srt_path.read_text(encoding="utf-8")
            elif chinese_srt_path.exists():
                current_srt = chinese_srt_path.read_text(encoding="utf-8")
            else:
                raise HTTPException(
                    status_code=404,
                    detail="Không tìm thấy tệp phụ đề SRT của tác vụ để dịch lại.",
                )

        if chinese_srt_path.exists():
            source_srt = chinese_srt_path.read_text(encoding="utf-8")
        else:
            source_srt = current_srt

    retranslate_fn = getattr(translate_task, "retranslate_srt", None)
    if retranslate_fn is None:
        raise HTTPException(status_code=501, detail="Chức năng dịch lại phụ đề chưa sẵn sàng.")

    try:
        result = await asyncio.to_thread(
            retranslate_fn,
            source_srt=source_srt,
            current_srt=current_srt,
            mode=mode,
            cue_indices=cue_indices,
            api_key=OPENAI_API_KEY,
            engine_override=engine,
            glossary=glossary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error(f"Lỗi khi dịch lại phụ đề cho {task_id}: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Lỗi khi dịch lại phụ đề: {str(exc)}")

    task_dir.mkdir(parents=True, exist_ok=True)
    viet_srt_path.write_text(result["srt_content"], encoding="utf-8")

    trans_cfg = settings_manager.get_settings().get("translation", {})
    requested_engine = engine or trans_cfg.get("engine") or "google_gtx"
    effective_key = (trans_cfg.get("api_key", "") or "").strip() or (OPENAI_API_KEY or "").strip()
    has_valid_key = bool(effective_key and effective_key.startswith("sk-"))
    engine_used = "openai" if (requested_engine == "openai" and has_valid_key) else "google_gtx"
    fallback_used = requested_engine == "openai" and not has_valid_key

    return {
        "status": "success",
        "task_id": task_id,
        "mode": mode,
        "engine_used": engine_used,
        "fallback_used": fallback_used,
        "retranslated_indices": result["retranslated_indices"],
        "srt_content": result["srt_content"],
        "cjk_remaining": result["cjk_remaining"],
        "total_cues": result["total_cues"],
        "message": f"Đã dịch lại {len(result['retranslated_indices'])}/{result['total_cues']} câu phụ đề thành công.",
    }


@app.post("/api/batch/render-task")
async def render_single_batch_task(payload: dict):
    """Kích hoạt nhúng phụ đề cho 1 tác vụ (non-blocking)."""
    task_id = payload.get("task_id")
    sub_style = payload.get("sub_style", {})
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id không được để trống.")
    try:
        task = batch_manager.trigger_render_task(task_id, sub_style)
        return {"status": "success", "task": task, "message": "Đã bắt đầu nhúng phụ đề vào video."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/batch/render-all")
async def render_all_batch_tasks(payload: dict):
    """Renders all tasks currently in waiting_review state."""
    sub_style = payload.get("sub_style", {})
    results = await batch_manager.render_all_reviewed(sub_style)
    return {"status": "success", "rendered_count": len(results), "tasks": results}


# ---------------------------------------------------------------------------
# Settings & Hardware Diagnostics Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/settings")
async def get_settings_endpoint():
    """
    Returns current configuration combined with hardware and system diagnostics.
    """
    settings = settings_manager.get_settings()
    diagnostics = dict(await asyncio.to_thread(diagnose_system))
    settings_key = (settings.get("translation", {}).get("api_key", "") or "").strip()
    env_key = (OPENAI_API_KEY or "").strip()
    effective_key = settings_key or env_key
    diagnostics["has_openai_key"] = bool(effective_key and effective_key.startswith("sk-"))
    return {
        "settings": settings,
        "diagnostics": diagnostics
    }


@app.post("/api/settings")
async def update_settings_endpoint(payload: dict):
    """
    Accepts partial or complete settings.
    Validates output directory path and write permissions.
    Writes to settings.json atomically.
    """
    try:
        updated = settings_manager.save_settings(payload)
        return {
            "status": "success",
            "message": "Đã lưu cài đặt thành công.",
            "settings": updated
        }
    except Exception as e:
        logger.error(f"Error saving settings: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/settings/browse-folder")
async def browse_folder_endpoint():
    """
    Opens native Windows folder picker without external GUI dependencies:
    powershell -NoProfile -Command "(New-Object -ComObject Shell.Application).BrowseForFolder(0, 'Chọn thư mục lưu trữ video thành phẩm', 0, 0).Self.Path"
    Executes in a thread with a 60s timeout so the server doesn't hang.
    """
    if sys.platform != "win32":
        return {"path": None, "message": "Chức năng chọn thư mục chỉ hỗ trợ trên hệ điều hành Windows."}

    cmd = '(New-Object -ComObject Shell.Application).BrowseForFolder(0, "Chọn thư mục lưu trữ video thành phẩm", 0, 0).Self.Path'

    sub_kwargs = {}
    if sys.platform == "win32":
        sub_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    def run_picker() -> Optional[str]:
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", cmd],
                capture_output=True,
                text=True,
                timeout=60,
                **sub_kwargs
            )
            out = res.stdout.strip()
            return out if out else None
        except subprocess.TimeoutExpired:
            logger.warning("Folder picker timed out (60s).")
            return None
        except Exception as err:
            logger.error(f"Error running folder picker: {err}")
            return None

    selected_path = await asyncio.to_thread(run_picker)
    return {"path": selected_path}


@app.post("/api/settings/reset")
async def reset_settings_endpoint():
    """
    Resets settings.json to factory defaults and returns the refreshed configuration.
    """
    try:
        defaults = settings_manager.reset_settings()
        return {
            "status": "success",
            "message": "Đã khôi phục cài đặt gốc.",
            "settings": defaults
        }
    except Exception as e:
        logger.error(f"Error resetting settings: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Offline Model Downloader & Management Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/models")
async def get_models():
    """
    Returns the list of supported Faster-Whisper models, their sizes,
    local installation status, and active default flag.
    """
    return model_downloader.get_all_models()


@app.post("/api/models/download")
async def download_model(payload: dict):
    """
    Triggers downloading a Faster-Whisper model in a background daemon thread.
    Payload: {"model_id": "base"}
    """
    model_id = payload.get("model_id", "").strip().lower()
    if not model_id:
        raise HTTPException(status_code=400, detail="model_id không được để trống.")
    try:
        res = model_downloader.start_download(model_id)
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except RuntimeError as re:
        raise HTTPException(status_code=409, detail=str(re))
    except Exception as e:
        logger.error(f"Lỗi khi bắt đầu tải mô hình: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/models/progress")
async def get_model_progress():
    """
    Returns the live progress snapshot of the active model download.
    """
    return model_downloader.get_progress()


@app.delete("/api/models/{model_id}")
async def delete_model(model_id: str, force: bool = False):
    """
    Safely removes a downloaded model folder from disk.
    Rejects deletion if model is the current default unless force=True.
    """
    try:
        model_downloader.delete_model(model_id, force=force)
        return {"status": "deleted", "model_id": model_id}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except FileNotFoundError as fe:
        raise HTTPException(status_code=404, detail=str(fe))
    except Exception as e:
        logger.error(f"Lỗi khi xóa mô hình {model_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/open-folder")
async def open_folder(path: str = Query(..., description="Target directory path to open")):
    """
    Opens the output folder in native file explorer (Windows Explorer, macOS Finder, Linux).
    Includes path traversal validation.
    """
    target = Path(path).resolve()
    base_outputs = settings_manager.get_output_dir().resolve()

    if not target.is_relative_to(base_outputs) or not target.exists():
        raise HTTPException(status_code=400, detail="Đường dẫn không hợp lệ hoặc không tồn tại.")

    try:
        if sys.platform == "win32":
            os.startfile(str(target))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(target)], check=True)
        else:
            subprocess.run(["xdg-open", str(target)], check=True)
        return {"status": "success", "message": f"Đã mở thư mục: {str(target)}"}
    except Exception as e:
        logger.error(f"Không thể mở thư mục {target}: {e}")
        raise HTTPException(status_code=500, detail=f"Không thể mở thư mục: {str(e)}")


@app.post("/api/re-render")
async def re_render_subtitles(payload: dict):
    """
    Re-burns subtitles with modified text and styling without re-running Phase 1.
    Useful for quick iterations or fallback if WebSocket was closed.
    Payload: { "task_id": str, "edited_srt": str, "sub_style": dict }
    """
    task_id = payload.get("task_id", "").strip()
    edited_srt = payload.get("edited_srt", "").strip()
    sub_style = payload.get("sub_style", {})

    if not task_id or not edited_srt:
        raise HTTPException(status_code=400, detail="task_id và edited_srt không được để trống.")

    outputs_dir = settings_manager.get_output_dir()
    task_dir = outputs_dir / task_id
    video_path = task_dir / "video_goc.mp4"
    final_srt_path = task_dir / "sub_viet.srt"
    final_video_path = task_dir / "final_video.mp4"

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp video gốc của tác vụ.")

    # Save updated SRT
    final_srt_path.write_text(edited_srt, encoding="utf-8")

    # Unpack styling with settings fallback
    preset = settings_manager.get_settings().get("subtitle_preset", {})
    primary_color = sub_style.get("color_bgr") or preset.get("color_bgr", "&H0000FFFF&")
    font_size = int(sub_style.get("font_size") or preset.get("font_size", 54))
    margin_v = int(sub_style.get("margin_v") or preset.get("margin_v", 90))
    font_name = sub_style.get("font_name") or preset.get("font_name", "Arial Black")
    play_res_y = int(sub_style.get("play_res_y", 1080))

    try:
        await asyncio.to_thread(
            burn_subtitles_to_video,
            video_path=str(video_path),
            srt_path=str(final_srt_path),
            output_path=str(final_video_path),
            primary_color=primary_color,
            font_size=font_size,
            margin_v=margin_v,
            font_name=font_name,
            play_res_y=play_res_y,
            use_gpu=True
        )
    except Exception as exc:
        logger.error(f"Lỗi khi re-render phụ đề: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Lỗi khi render phụ đề: {str(exc)}")

    try:
        mark_task_done(task_id)
    except Exception as e:
        logger.warning(f"History: Không thể cập nhật trạng thái done: {e}")

    return {
        "status": "SUCCESS",
        "task_id": task_id,
        "video_url": f"/outputs/{task_id}/final_video.mp4",
        "output_dir": str(task_dir.resolve()),
        "message": "Cập nhật và nhúng lại phụ đề vào video thành công!"
    }


@app.post("/api/pipeline/cancel")
async def cancel_pipeline_endpoint(payload: dict):
    """
    Cancels an actively running single video or batch pipeline task.
    """
    task_id = (payload.get("task_id") or "").strip()
    if not task_id:
        raise HTTPException(status_code=400, detail="task_id không được để trống.")

    cancelled = False
    source = "none"
    if task_id in active_pipelines and _is_single_pipeline_active(active_pipelines[task_id]):
        active_pipelines[task_id].cancel()
        cancelled = True
        source = "single"
    elif batch_manager.cancel_task(task_id):
        cancelled = True
        source = "batch"

    if cancelled:
        try:
            mark_task_cancelled(task_id)
        except Exception as e:
            logger.warning(f"History: Không thể cập nhật trạng thái cancelled: {e}")

    return {
        "status": "success",
        "task_id": task_id,
        "cancelled": cancelled,
        "source": source,
        "message": "Đã gửi tín hiệu hủy tác vụ." if cancelled else "Không có tác vụ nào đang chạy với task_id này."
    }


@app.websocket("/ws/process")
async def websocket_process_endpoint(websocket: WebSocket):
    """
    Two-Phase Human-in-the-loop WebSocket handler for local uploaded files:
    1. Client sends { "task_id": str }
    2. Server runs Phase 1 (FFmpeg Audio Extraction -> Whisper STT -> Translation)
       and emits ACTION_REQUIRED with srt_content.
    3. Client sends { "action": "RESUME_WITH_SCRIPT", "edited_srt": str, "sub_style": dict }
    4. Server runs Phase 2 (FFmpeg Hardsub Video Burn) and emits SUCCESS.
    Supports real-time cancellation during both Phase 1 and Phase 2.
    """
    await websocket.accept()
    logger.info("WebSocket connection established.")

    async def ws_emitter(data: dict):
        try:
            await websocket.send_text(json.dumps(data, ensure_ascii=False))
        except Exception as err:
            logger.warning(f"Error sending message over WebSocket: {err}")

    task_id = ""

    try:
        # Phase 1: Wait for initial message with task_id
        init_raw = await websocket.receive_text()
        init_data = json.loads(init_raw)

        task_id = init_data.get("task_id", "").strip()

        if not task_id:
            await ws_emitter({"status": "ERROR", "message": "task_id không hợp lệ hoặc chưa tải video lên."})
            await websocket.close()
            return

        raw_run_options = init_data.get("run_options")
        try:
            parsed_opts = normalize_run_options(raw_run_options)
        except ValueError as exc:
            await ws_emitter({"status": "ERROR", "message": str(exc)})
            await websocket.close()
            return

        pipeline = VideoRepurposePipeline(
            task_id=task_id,
            emitter=ws_emitter,
            run_options=parsed_opts,
        )
        active_pipelines[task_id] = pipeline

        # Run Phase 1 with concurrent cancellation listener
        phase1_task = asyncio.create_task(pipeline.run_phase_1())

        while not phase1_task.done():
            recv_task = asyncio.create_task(websocket.receive_text())
            done, pending = await asyncio.wait(
                [phase1_task, recv_task],
                return_when=asyncio.FIRST_COMPLETED
            )

            if recv_task in done:
                try:
                    client_msg_raw = recv_task.result()
                    client_msg = json.loads(client_msg_raw)
                    if client_msg.get("action") == "CANCEL":
                        pipeline.cancel()
                        phase1_task.cancel()
                        break
                except Exception:
                    pass
            else:
                recv_task.cancel()

        if pipeline._cancelled:
            try:
                mark_task_cancelled(pipeline.task_id)
            except Exception as hist_err:
                logger.warning(f"History: Không thể cập nhật trạng thái cancelled: {hist_err}")
            await ws_emitter({"status": "CANCELLED", "message": "Đã hủy tiến trình theo yêu cầu người dùng."})
            return

        if phase1_task.done() and not phase1_task.cancelled() and phase1_task.exception():
            raise phase1_task.exception()

        # Phase 2: Await user review/script confirmation (allows re-rendering)
        while True:
            client_msg_raw = await websocket.receive_text()
            client_msg = json.loads(client_msg_raw)

            action = client_msg.get("action")
            if action == "RESUME_WITH_SCRIPT":
                req_task_id = (client_msg.get("task_id") or "").strip()
                if req_task_id and req_task_id not in (task_id, pipeline.task_id):
                    await ws_emitter({
                        "status": "ERROR",
                        "message": f"task_id không khớp với phiên xử lý hiện tại ({req_task_id} != {pipeline.task_id})."
                    })
                    continue

                edited_srt = client_msg.get("edited_srt", "")
                sub_style = client_msg.get("sub_style", {})

                phase2_task = asyncio.create_task(pipeline.run_phase_2(edited_srt=edited_srt, sub_style=sub_style))
                while not phase2_task.done():
                    recv_task = asyncio.create_task(websocket.receive_text())
                    done, pending = await asyncio.wait(
                        [phase2_task, recv_task],
                        return_when=asyncio.FIRST_COMPLETED
                    )
                    if recv_task in done:
                        try:
                            msg_raw = recv_task.result()
                            msg_data = json.loads(msg_raw)
                            if msg_data.get("action") == "CANCEL":
                                pipeline.cancel()
                                phase2_task.cancel()
                                break
                        except Exception:
                            pass
                    else:
                        recv_task.cancel()

                if pipeline._cancelled:
                    try:
                        mark_task_cancelled(pipeline.task_id)
                    except Exception as hist_err:
                        logger.warning(f"History: Không thể cập nhật trạng thái cancelled: {hist_err}")
                    await ws_emitter({"status": "CANCELLED", "message": "Đã hủy tiến trình theo yêu cầu người dùng."})
                    break

            elif action == "CANCEL":
                pipeline.cancel()
                try:
                    mark_task_cancelled(pipeline.task_id)
                except Exception as hist_err:
                    logger.warning(f"History: Không thể cập nhật trạng thái cancelled: {hist_err}")
                await ws_emitter({"status": "CANCELLED", "message": "Đã hủy tiến trình theo yêu cầu người dùng."})
                break
            else:
                await ws_emitter({"status": "WARNING", "message": f"Hành động không xác định: {action}"})

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected.")
    except Exception as exc:
        logger.error(f"WebSocket execution error: {exc}", exc_info=True)
        try:
            await ws_emitter({"status": "ERROR", "message": str(exc)})
        except Exception:
            pass
    finally:
        if task_id and task_id in active_pipelines:
            active_pipelines.pop(task_id, None)
        try:
            await websocket.close()
        except Exception:
            pass


@app.get("/outputs/{task_id}/{file_path:path}")
async def serve_output_file(task_id: str, file_path: str):
    """
    Dynamically serves generated task files from the active configured output_dir.
    Supports HTTP Range requests via FileResponse and enforces directory containment.
    """
    base_dir = settings_manager.get_output_dir().resolve()
    target = (base_dir / task_id / file_path).resolve()
    if not target.is_relative_to(base_dir):
        raise HTTPException(status_code=403, detail="Đường dẫn không hợp lệ.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp.")
    return FileResponse(path=str(target))


# Serve index.html directly at root URL
@app.get("/")
async def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(status_code=404, content={"message": "Frontend index.html not found."})
    return FileResponse(index_file)

# Mount remaining static frontend assets
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
