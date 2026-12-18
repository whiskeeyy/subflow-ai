---
name: subflow-fastapi-pytest
description: >-
  Standards for developing and testing FastAPI endpoints, WebSocket /ws/process,
  BatchManager, SettingsManager, and HistoryStore with isolated APPDATA fixtures.
  Use when editing backend/app.py, backend/batch_manager.py, backend/settings_manager.py,
  backend/history_store.py, or writing automated pytest suites.
---

# SubFlow FastAPI & Pytest Guidelines

## Quy trình phát triển & sửa lỗi
1. **TDD cho các lỗi Backend**:
   - Viết test tái hiện lỗi trước (Red), sửa code cho pass (Green), sau đó tinh gọn (Refactor).
   - Ưu tiên `pytest` + `fastapi.testclient.TestClient` (hoặc `httpx.AsyncClient`).

2. **Cô lập `APPDATA` & Thư mục xuất khi kiểm thử (Bắt buộc)**:
   - Không để test ghi vào `C:\Users\...\AppData\Roaming\SubFlowAI` hoặc `d:\DVRT\outputs`.
   - Trong `pytest`, dùng `monkeypatch.setenv("APPDATA", str(tmp_path))` trước khi khởi tạo `SettingsManager` mới; với lệnh terminal đơn lẻ, gán `$env:APPDATA` sang thư mục tạm trước khi chạy `python -c`.

3. **Bất đồng bộ & Routing trong FastAPI (`backend/app.py`)**:
   - Bọc các tác vụ CPU/IO nặng (`faster-whisper`, HTTP requests, FFmpeg, file copy lớn) trong `asyncio.to_thread(...)`.
   - Khi phục vụ `/outputs/{task_id}/{file_path:path}`, dùng route động đọc trực tiếp `settings_manager.get_output_dir()` (thay vì gọi `app.mount("/outputs", ...)` sau catch-all `app.mount("/", ...)`).
   - Mọi thao tác lưu SRT trong `BatchManager` phải đọc `settings_manager.get_output_dir()` chứ không dùng biến tĩnh chưa import.
   - Dùng `Path.is_relative_to()` khi kiểm tra an toàn đường dẫn trong `/api/open-folder`.
   - Ràng buộc rõ `task_id` khi nhận `RESUME_WITH_SCRIPT` trên WebSocket `/ws/process` để tránh ghi đè chéo khi mở dự án từ History.

4. **Đồng bộ tài liệu**:
   - Mọi thay đổi URL, method, payload hoặc WebSocket telemetry phải được cập nhật ngay vào `docs/API_REFERENCE.md`.

## Kiểm chứng
```powershell
$tmp = "$env:TEMP\subflow_verify_appdata"; New-Item -ItemType Directory -Force -Path $tmp | Out-Null; $env:APPDATA = $tmp; d:\DVRT\venv\Scripts\python.exe -c "import backend.app; print('APP OK:', backend.app.app.version)"
```
