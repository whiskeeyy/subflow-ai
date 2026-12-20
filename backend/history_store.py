"""
Shared project history storage module.
Keeps a history.json in the outputs directory.
Used by app.py (upload/re-render) and video_pipeline.py (on SUCCESS).
"""
import json
import re
import shutil
import threading
import time
import datetime
from pathlib import Path
from typing import Set

from backend.settings_manager import settings_manager

_TASK_ID_PATTERN = re.compile(r"^task_[A-Za-z0-9_-]+$")
_history_lock = threading.RLock()


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    try:
        tmp_path.write_text(content, encoding="utf-8")
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _get_outputs_dir() -> Path:
    return settings_manager.get_output_dir()


def _get_history_file() -> Path:
    return _get_outputs_dir() / "history.json"


def _get_dismissed_file() -> Path:
    return _get_outputs_dir() / ".history_dismissed.json"


def _load_dismissed_ids() -> Set[str]:
    dismissed_file = _get_dismissed_file()
    if not dismissed_file.exists():
        return set()
    try:
        data = json.loads(dismissed_file.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {str(x) for x in data if isinstance(x, str) and x.strip()}
    except Exception:
        pass
    return set()


def _save_dismissed_ids(dismissed_ids: Set[str]) -> None:
    with _history_lock:
        _atomic_write_text(
            _get_dismissed_file(),
            json.dumps(sorted(dismissed_ids), ensure_ascii=False, indent=2),
        )


def _validate_task_id(task_id: str) -> Path:
    """Validates task_id strictly as a SubFlow task_* identifier inside outputs_dir."""
    if not task_id or not isinstance(task_id, str):
        raise ValueError("task_id không được để trống.")
    cleaned = task_id.strip()
    if (
        not cleaned
        or cleaned != task_id
        or not _TASK_ID_PATTERN.fullmatch(cleaned)
    ):
        raise ValueError(f"task_id không hợp lệ: {task_id}")

    outputs_root = _get_outputs_dir().resolve()
    try:
        task_dir = (outputs_root / cleaned).resolve()
    except Exception as exc:
        raise ValueError(f"task_id không hợp lệ: {task_id}") from exc

    if not task_dir.is_relative_to(outputs_root) or task_dir == outputs_root:
        raise ValueError(f"task_id vượt ngoài phạm vi thư mục lưu trữ: {task_id}")

    return task_dir


def _rmtree_with_retry(target_dir: Path, attempts: int = 5, delay_sec: float = 0.1) -> None:
    """Removes a directory tree, retrying briefly on transient Windows file locks."""
    for attempt in range(attempts):
        try:
            shutil.rmtree(target_dir)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_sec)


def load_history() -> list:
    outputs_dir = _get_outputs_dir()
    history_file = _get_history_file()
    items = []
    if history_file.exists():
        try:
            loaded = json.loads(history_file.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except Exception:
            items = []

    dismissed_ids = _load_dismissed_ids()

    # Auto-discover task folders in outputs_dir that might not be recorded
    known_ids = {h.get("task_id") for h in items}
    modified = False

    if outputs_dir.exists():
        for task_path in outputs_dir.glob("task_*"):
            if (
                task_path.is_dir()
                and task_path.name not in known_ids
                and task_path.name not in dismissed_ids
            ):
                has_final = (task_path / "final_video.mp4").exists()
                has_video = (task_path / "video_goc.mp4").exists()
                if has_final or has_video:
                    stat = task_path.stat()
                    dt = datetime.datetime.fromtimestamp(stat.st_mtime)
                    items.append({
                        "task_id": task_path.name,
                        "filename": f"{task_path.name}.mp4",
                        "status": "done" if has_final else "processing",
                        "created_date": dt.date().isoformat(),
                        "time": dt.strftime("%H:%M"),
                        "video_url": f"/outputs/{task_path.name}/video_goc.mp4",
                        "srt_url": f"/outputs/{task_path.name}/sub_viet.srt",
                        "final_video_url": f"/outputs/{task_path.name}/final_video.mp4",
                    })
                    known_ids.add(task_path.name)
                    modified = True

    if modified:
        # Sort by creation time desc
        items.sort(key=lambda x: (x.get("created_date", ""), x.get("time", "")), reverse=True)
        save_history(items[:50])

    return items


def save_history(items: list) -> None:
    with _history_lock:
        _atomic_write_text(
            _get_history_file(),
            json.dumps(items, ensure_ascii=False, indent=2),
        )


def upsert_history(entry: dict) -> None:
    """Insert or update a history entry keyed by task_id. Keeps last 50."""
    with _history_lock:
        items = load_history()
        idx = next(
            (i for i, h in enumerate(items) if h.get("task_id") == entry["task_id"]), -1
        )
        if idx >= 0:
            items[idx].update(entry)
        else:
            items.insert(0, entry)
        save_history(items[:50])


def update_task_status(task_id: str, status: str) -> None:
    """
    Updates status for an existing task in history.
    Skips dismissed tombstoned tasks and never inserts partial stub entries for deleted tasks.
    """
    if not task_id:
        return
    with _history_lock:
        if task_id in _load_dismissed_ids():
            return
        items = load_history()
        idx = next(
            (i for i, h in enumerate(items) if h.get("task_id") == task_id), -1
        )
        if idx < 0:
            return
        items[idx]["status"] = status
        save_history(items[:50])


def mark_task_done(task_id: str) -> None:
    """Mark a task as completed in history."""
    update_task_status(task_id, "done")


def mark_task_waiting_review(task_id: str) -> None:
    """Mark a task as waiting for human subtitle review."""
    update_task_status(task_id, "waiting_review")


def mark_task_cancelled(task_id: str) -> None:
    """Mark a task as cancelled by the user."""
    update_task_status(task_id, "cancelled")


def mark_task_error(task_id: str) -> None:
    """Mark a task as failed with an error."""
    update_task_status(task_id, "error")


def create_task_entry(task_id: str, filename: str) -> None:
    """Create initial 'processing' entry when upload starts."""
    dismissed_ids = _load_dismissed_ids()
    if task_id in dismissed_ids:
        dismissed_ids.discard(task_id)
        _save_dismissed_ids(dismissed_ids)

    now = datetime.datetime.now()
    upsert_history({
        "task_id": task_id,
        "filename": filename,
        "status": "processing",
        "created_date": now.date().isoformat(),
        "time": now.strftime("%H:%M"),
        "video_url": f"/outputs/{task_id}/video_goc.mp4",
        "srt_url": f"/outputs/{task_id}/sub_viet.srt",
        "final_video_url": f"/outputs/{task_id}/final_video.mp4",
    })


def reconcile_history_statuses(items: list, active_task_ids: set) -> list:
    """
    Returns shallow-copied history entries with live runtime status reconciliation:
    - Any entry with status == 'processing' NOT in active_task_ids becomes 'interrupted'.
    - Attaches 'is_active' and 'has_srt' flags.
    """
    outputs_dir = _get_outputs_dir()
    active_set = set(active_task_ids or ())
    reconciled = []

    for item in items:
        copy_item = dict(item)
        tid = copy_item.get("task_id", "")
        is_active = tid in active_set

        if copy_item.get("status") == "processing" and not is_active:
            copy_item["status"] = "interrupted"

        copy_item["is_active"] = is_active

        has_srt = False
        if tid and isinstance(tid, str) and _TASK_ID_PATTERN.fullmatch(tid):
            task_dir = outputs_dir / tid
            has_viet = (task_dir / "sub_viet.srt").exists()
            has_raw = (task_dir / "sub_viet_raw.srt").exists()
            has_srt = bool(has_viet or has_raw)
            if not has_viet and has_raw:
                copy_item["srt_url"] = f"/outputs/{tid}/sub_viet_raw.srt"
        copy_item["has_srt"] = has_srt
        reconciled.append(copy_item)

    return reconciled


def delete_history_entry(task_id: str, delete_files: bool = False) -> dict:
    """
    Deletes a project from history.json and optionally deletes its task folder on disk.
    - When delete_files=False: records task_id in .history_dismissed.json to prevent auto-discovery resurrection.
    - When delete_files=True: deletes outputs/<task_id> safely via shutil.rmtree and cleans tombstone.
    """
    task_dir = _validate_task_id(task_id)

    with _history_lock:
        history_file = _get_history_file()
        items = []
        if history_file.exists():
            try:
                loaded = json.loads(history_file.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    items = loaded
            except Exception:
                items = []

        remaining = [h for h in items if h.get("task_id") != task_id]
        found_in_history = len(remaining) != len(items)
        dir_exists = task_dir.exists() and task_dir.is_dir()

        if not found_in_history and not dir_exists:
            raise FileNotFoundError(f"Không tìm thấy dự án '{task_id}' trong lịch sử hoặc thư mục lưu trữ.")

        if found_in_history:
            save_history(remaining)

        deleted_files = False
        dismissed_ids = _load_dismissed_ids()

        if delete_files:
            # Temporarily guard against concurrent status updates while removing directory
            had_tombstone = task_id in dismissed_ids
            if not had_tombstone:
                dismissed_ids.add(task_id)
                _save_dismissed_ids(dismissed_ids)

            if dir_exists:
                _rmtree_with_retry(task_dir)
                deleted_files = True

            dismissed_ids.discard(task_id)
            _save_dismissed_ids(dismissed_ids)
        else:
            dismissed_ids.add(task_id)
            _save_dismissed_ids(dismissed_ids)

    return {
        "status": "deleted",
        "task_id": task_id,
        "delete_files": bool(delete_files),
        "deleted_files": deleted_files,
        "message": (
            "Đã xóa dự án khỏi lịch sử và xóa toàn bộ tệp trên ổ đĩa."
            if deleted_files
            else "Đã xóa dự án khỏi lịch sử (giữ nguyên tệp trên ổ đĩa)."
        ),
    }
