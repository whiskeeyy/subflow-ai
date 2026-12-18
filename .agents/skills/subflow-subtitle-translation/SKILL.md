---
name: subflow-subtitle-translation
description: >-
  Guidelines for faster-whisper local STT, cuBLAS/CPU runtime fallback, offline model
  downloading, SRT timestamp integrity, and resilient batched subtitle translation.
  Use when modifying backend/tasks/transcribe_task.py, backend/tasks/translate_task.py,
  or backend/model_downloader.py.
---

# SubFlow Subtitle STT & Translation Guidelines

## 1. Faster-Whisper & Model Cục bộ (`transcribe_task.py`, `model_downloader.py`)
- Duy trì cache động theo khóa `(model_name, device, compute_type)`.
- **Chuẩn hóa ngôn ngữ**: Luôn chuyển `language == "auto"` (hoặc rỗng) thành `None` trước khi gọi `WhisperModel.transcribe()`.
- **An toàn phần cứng**: Kiểm tra thực tế `cublas64_12.dll` / `cublas64_11.dll` bằng `ctypes.CDLL`; giữ fallback runtime từ `cuda` sang `cpu (int8)` nếu gặp ngoại lệ `cublas`/`cuda`/`cudnn`.
- Cân nhắc bật `vad_filter=True` để giảm lặp câu ở đoạn nhạc nền không lời.
- Mọi tiến độ và `cancel_check` phải phản hồi trong vòng lặp `for segment in segments`.

## 2. Dịch thuật & Bảo toàn SRT (`translate_task.py`)
- Bảo toàn 100% số thứ tự block và mốc thời gian `HH:MM:SS,mmm`.
- **Bracket-Tagged Batching**: Giữ nguyên cơ chế đánh số `[0] text\n[1] text` (`chunk_size=25`) để tránh Google gộp câu ngắn và tránh `HTTP 429`.
- **Kiểm soát sót ngôn ngữ gốc & Fallback 3 tầng**:
  - Hậu kiểm từng câu sau batch trước khi chấp nhận kết quả; kích hoạt dịch lại đơn lẻ qua `clients5` $\rightarrow$ `GTX` $\rightarrow$ `MyMemory` khi sót chữ gốc.
  - Nếu mở rộng thêm ngôn ngữ nguồn ngoài `zh` (`en`, `ja`, `ko`), phải cập nhật bộ phát hiện chữ nguồn thay cho `has_cjk()` và tham số `source` của `MyMemoryTranslator`.
- **Thứ tự ưu tiên API Key**: Luôn ưu tiên `settings["translation"]["api_key"]` từ người dùng nhập trên UI trước biến môi trường `OPENAI_API_KEY`; mọi engine trả phí (`openai` hoặc mở rộng sau này) phải hỗ trợ `progress_callback` và `cancel_check`.

## Kiểm chứng
```powershell
$env:PYTHONIOENCODING="utf-8"; d:\DVRT\venv\Scripts\python.exe -c "from backend.tasks.translate_task import has_cjk; assert has_cjk('你好'); assert not has_cjk('Xin chào'); print('TRANSLATE HELPERS OK')"
```
