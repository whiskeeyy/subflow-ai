"""
Batch Processing & Task Queue Manager for SubFlow AI.
Processes Phase 1 (transcription + translation) sequentially in the background.
Allows reviewing scripts and batch rendering Phase 2.
"""
import asyncio
import logging
import threading
from pathlib import Path
from typing import Dict, Any, Optional, List

from backend.settings_manager import settings_manager
from backend.workflows.video_pipeline import VideoRepurposePipeline, normalize_run_options
from backend.tasks.merge_task import burn_subtitles_to_video
from backend.history_store import (
    mark_task_done,
    mark_task_cancelled,
    mark_task_error,
    create_task_entry,
)

logger = logging.getLogger("batch_manager")


class BatchManager:
    _instance: Optional["BatchManager"] = None

    def __init__(self):
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._tasks: Dict[str, Dict[str, Any]] = {}
        self._worker_task: Optional[asyncio.Task] = None
        self._render_lock = asyncio.Lock()
        self._active_pipelines: Dict[str, VideoRepurposePipeline] = {}
        self._cancelled_tasks: set = set()
        self._active_render_procs: Dict[str, Any] = {}
        self._cancel_events: Dict[str, threading.Event] = {}

    @classmethod
    def get_instance(cls) -> "BatchManager":
        if cls._instance is None:
            cls._instance = BatchManager()
        return cls._instance

    def start_worker(self):
        """Starts the background worker task if not running."""
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._process_queue())
            logger.info("Batch background worker started.")

    async def add_task(
        self,
        task_id: str,
        filename: str,
        run_options: Optional[dict] = None,
    ) -> Dict[str, Any]:
        """Registers a new task and pushes it into the background queue."""
        normalized_opts = normalize_run_options(run_options)
        self._cancelled_tasks.discard(task_id)
        task_info = {
            "task_id": task_id,
            "filename": filename,
            "status": "pending",
            "percent": 0,
            "message": "Đang xếp hàng chờ xử lý AI...",
            "video_url": f"/outputs/{task_id}/video_goc.mp4",
            "srt_url": f"/outputs/{task_id}/sub_viet.srt",
            "final_video_url": f"/outputs/{task_id}/final_video.mp4",
            "run_options": normalized_opts,
            "error": None
        }
        self._tasks[task_id] = task_info
        create_task_entry(task_id, filename)
        await self._queue.put(task_id)
        self.start_worker()
        return task_info

    def get_all_tasks(self) -> List[Dict[str, Any]]:
        return list(self._tasks.values())

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self._tasks.get(task_id)

    def get_active_task_ids(self) -> set:
        """Returns task_ids currently active (pending, processing, or rendering)."""
        return {
            tid
            for tid, t in self._tasks.items()
            if t.get("status") in ("pending", "processing", "processing_phase1", "rendering")
        }

    def cancel_task(self, task_id: str) -> bool:
        """Cancels a pending, processing, waiting_review, or rendering batch task."""
        task = self._tasks.get(task_id)
        if not task:
            return False
        if task.get("status") in ("done", "cancelled", "error"):
            return False

        self._cancelled_tasks.add(task_id)
        cancel_evt = self._cancel_events.get(task_id)
        if cancel_evt is not None:
            cancel_evt.set()
        task["status"] = "cancelled"
        task["message"] = "Đã hủy tác vụ theo yêu cầu."

        pipeline = self._active_pipelines.get(task_id)
        if pipeline is not None:
            try:
                pipeline.cancel()
            except Exception as e:
                logger.warning(f"Error cancelling pipeline for {task_id}: {e}")

        proc = self._active_render_procs.get(task_id)
        if proc is not None:
            try:
                proc.kill()
            except Exception as e:
                logger.warning(f"Error killing render subprocess for {task_id}: {e}")

        try:
            mark_task_cancelled(task_id)
        except Exception as e:
            logger.warning(f"History: Không thể cập nhật trạng thái cancelled cho {task_id}: {e}")

        return True

    def remove_task(self, task_id: str) -> None:
        """Removes all tracking state for a task from BatchManager while keeping in-flight cancel tokens signalled."""
        cancel_evt = self._cancel_events.pop(task_id, None)
        if cancel_evt is not None:
            cancel_evt.set()
        self._tasks.pop(task_id, None)
        self._active_pipelines.pop(task_id, None)
        self._active_render_procs.pop(task_id, None)
        self._cancelled_tasks.discard(task_id)

    def update_task_srt(self, task_id: str, srt_content: str) -> bool:
        """Saves edited SRT content for a task in the queue."""
        if not task_id or not isinstance(task_id, str):
            logger.warning("Rejected empty or invalid task_id when saving SRT.")
            return False

        outputs_dir = settings_manager.get_output_dir()
        outputs_root = outputs_dir.resolve()
        try:
            task_dir = (outputs_root / task_id).resolve()
        except Exception as e:
            logger.error(f"Invalid task_id path '{task_id}': {e}")
            return False

        if not task_dir.is_relative_to(outputs_root) or task_dir == outputs_root:
            logger.warning(f"Rejected unsafe task_id path traversal attempt: {task_id}")
            return False

        try:
            task_dir.mkdir(parents=True, exist_ok=True)
            srt_file = task_dir / "sub_viet.srt"
            srt_file.write_text(srt_content, encoding="utf-8")
            return True
        except Exception as e:
            logger.error(f"Error saving SRT for {task_id}: {e}")
            return False

    async def _process_queue(self):
        """Continuously pulls tasks from queue and executes audio extraction & translation sequentially."""
        logger.info("Batch Queue processor is running...")
        while True:
            try:
                task_id = await self._queue.get()
                task = self._tasks.get(task_id)
                if not task:
                    self._queue.task_done()
                    continue

                if task_id in self._cancelled_tasks or task.get("status") == "cancelled":
                    task["status"] = "cancelled"
                    task["message"] = "Đã hủy tác vụ."
                    self._queue.task_done()
                    continue

                task["status"] = "processing"
                task["percent"] = 10
                task["message"] = "Bắt đầu bóc tách & dịch thuật AI..."

                async def emitter(event: dict):
                    if task_id in self._cancelled_tasks or task.get("status") == "cancelled":
                        return
                    status = event.get("status")
                    if status == "PROGRESS":
                        task["percent"] = event.get("percent", task["percent"])
                        task["message"] = event.get("message", task["message"])
                    elif status == "ACTION_REQUIRED":
                        task["status"] = "waiting_review"
                        task["percent"] = 75
                        task["message"] = "Đã dịch xong. Chờ duyệt kịch bản!"
                    elif status == "CANCELLED":
                        task["status"] = "cancelled"
                        task["message"] = event.get("message", "Đã hủy tác vụ.")
                    elif status == "ERROR":
                        task["status"] = "error"
                        task["error"] = event.get("message", "Lỗi không xác định")

                pipeline = VideoRepurposePipeline(
                    task_id=task_id,
                    emitter=emitter,
                    run_options=task.get("run_options"),
                )
                self._active_pipelines[task_id] = pipeline
                try:
                    await pipeline.run_phase_1()
                    if task_id in self._cancelled_tasks or pipeline._cancelled:
                        task["status"] = "cancelled"
                        task["message"] = "Đã hủy tác vụ."
                    else:
                        task["status"] = "waiting_review"
                        task["percent"] = 75
                        task["message"] = "Đã dịch xong. Chờ duyệt kịch bản!"
                except Exception as exc:
                    if task_id in self._cancelled_tasks or pipeline._cancelled:
                        task["status"] = "cancelled"
                        task["message"] = "Đã hủy tác vụ."
                    else:
                        logger.error(f"Batch task {task_id} failed during transcription/translation: {exc}", exc_info=True)
                        task["status"] = "error"
                        task["error"] = str(exc)
                        task["message"] = f"Lỗi: {str(exc)}"
                finally:
                    self._active_pipelines.pop(task_id, None)

                self._queue.task_done()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Unexpected error in batch queue worker: {e}", exc_info=True)
                await asyncio.sleep(1)

    def trigger_render_task(self, task_id: str, sub_style: Optional[dict] = None) -> Dict[str, Any]:
        """Kích hoạt nhúng phụ đề cho 1 tác vụ chạy bất đồng bộ (non-blocking)."""
        if not task_id or not isinstance(task_id, str) or "/" in task_id or "\\" in task_id or ".." in task_id:
            raise ValueError(f"task_id không hợp lệ: {task_id}")
        outputs_dir = settings_manager.get_output_dir()
        outputs_root = outputs_dir.resolve()
        task_dir = (outputs_root / task_id).resolve()
        if not task_dir.is_relative_to(outputs_root) or task_dir == outputs_root:
            raise ValueError(f"task_id vượt ngoài phạm vi thư mục lưu trữ: {task_id}")

        task = self._tasks.get(task_id)
        if not task:
            if task_dir.exists() and task_dir.is_dir():
                task = {
                    "task_id": task_id,
                    "filename": task_id,
                    "status": "waiting_review",
                    "percent": 75,
                    "message": "Sẵn sàng duyệt",
                    "video_url": f"/outputs/{task_id}/video_goc.mp4",
                    "srt_url": f"/outputs/{task_id}/sub_viet.srt",
                    "final_video_url": f"/outputs/{task_id}/final_video.mp4",
                    "error": None
                }
                self._tasks[task_id] = task
            else:
                raise ValueError(f"Task {task_id} không tồn tại trong hàng đợi.")

        self._cancelled_tasks.discard(task_id)
        self._cancel_events[task_id] = threading.Event()
        task["status"] = "rendering"
        task["error"] = None
        task["percent"] = 80
        task["message"] = "Đang chuẩn bị nhúng phụ đề..."
        asyncio.create_task(self._safe_render_task(task_id, sub_style))
        return task

    async def _safe_render_task(self, task_id: str, sub_style: Optional[dict] = None):
        """Thực thi nhúng phụ đề tuần tự qua render_lock để bảo vệ tài nguyên GPU/CPU."""
        async with self._render_lock:
            try:
                await self.render_task(task_id, sub_style)
            except Exception as e:
                logger.error(f"Render failed for {task_id}: {e}", exc_info=True)
                task = self._tasks.get(task_id)
                if task and task.get("status") == "rendering":
                    task["status"] = "error"
                    task["error"] = str(e)
                    task["message"] = f"Lỗi render: {str(e)}"
                    try:
                        mark_task_error(task_id)
                    except Exception:
                        pass

    async def render_task(self, task_id: str, sub_style: Optional[dict] = None) -> Dict[str, Any]:
        """Renders hardsubs for a single task."""
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} không tồn tại trong hàng đợi.")

        cancel_evt = self._cancel_events.get(task_id)
        if cancel_evt is None:
            cancel_evt = threading.Event()
            if task_id in self._cancelled_tasks or task.get("status") == "cancelled":
                cancel_evt.set()
            self._cancel_events[task_id] = cancel_evt

        def is_cancelled() -> bool:
            return cancel_evt.is_set() or task_id in self._cancelled_tasks

        if is_cancelled() or task.get("status") == "cancelled":
            task["status"] = "cancelled"
            task["message"] = "Đã hủy tác vụ."
            try:
                mark_task_cancelled(task_id)
            except Exception:
                pass
            return task

        try:
            outputs_dir = settings_manager.get_output_dir()
            task_dir = outputs_dir / task_id
            video_path = task_dir / "video_goc.mp4"
            srt_path = task_dir / "sub_viet.srt"
            final_video_path = task_dir / "final_video.mp4"

            if not video_path.exists() or not srt_path.exists():
                raise FileNotFoundError("Không tìm thấy file video hoặc srt của task.")

            style = sub_style or {}
            primary_color = style.get("color_bgr", "&H0000FFFF&")
            font_size = int(style.get("font_size", 54))
            margin_v = int(style.get("margin_v", 90))
            play_res_y = int(style.get("play_res_y", 1080))

            task["status"] = "rendering"
            task["percent"] = 85
            task["message"] = "Đang nhúng phụ đề bằng FFmpeg..."

            await asyncio.to_thread(
                burn_subtitles_to_video,
                video_path=str(video_path),
                srt_path=str(srt_path),
                output_path=str(final_video_path),
                primary_color=primary_color,
                font_size=font_size,
                margin_v=margin_v,
                play_res_y=play_res_y,
                use_gpu=True,
                cancel_check=is_cancelled,
                on_process_started=lambda proc: self._active_render_procs.__setitem__(task_id, proc),
            )
            if is_cancelled():
                task["status"] = "cancelled"
                task["message"] = "Đã hủy tác vụ."
                try:
                    mark_task_cancelled(task_id)
                except Exception:
                    pass
                return task

            task["status"] = "done"
            task["percent"] = 100
            task["message"] = "Nhúng phụ đề hoàn tất!"
            mark_task_done(task_id)
            return task
        except Exception as exc:
            if is_cancelled():
                task["status"] = "cancelled"
                task["message"] = "Đã hủy tác vụ."
                try:
                    mark_task_cancelled(task_id)
                except Exception:
                    pass
                return task

            logger.error(f"Error rendering task {task_id}: {exc}", exc_info=True)
            task["status"] = "error"
            task["error"] = str(exc)
            task["message"] = f"Lỗi render: {str(exc)}"
            try:
                mark_task_error(task_id)
            except Exception:
                pass
            raise
        finally:
            self._active_render_procs.pop(task_id, None)
            if self._cancel_events.get(task_id) is cancel_evt:
                self._cancel_events.pop(task_id, None)

    async def render_all_reviewed(self, sub_style: Optional[dict] = None) -> List[Dict[str, Any]]:
        """Renders all tasks currently in 'waiting_review' state."""
        async with self._render_lock:
            tasks_to_render = [
                tid for tid, t in self._tasks.items()
                if t.get("status") == "waiting_review"
            ]
            results = []
            for tid in tasks_to_render:
                try:
                    res = await self.render_task(tid, sub_style)
                    results.append(res)
                except Exception as e:
                    logger.error(f"Batch render failed for {tid}: {e}")
            return results


# Global singleton
batch_manager = BatchManager.get_instance()
