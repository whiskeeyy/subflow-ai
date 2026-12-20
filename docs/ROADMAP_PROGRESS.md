# SubFlow AI — Theo Dõi Tiến Độ Phát Triển (Roadmap Progress)

Tài liệu tổng hợp trạng thái thực tế của toàn bộ các giai đoạn phát triển **SubFlow AI Desktop**, phục vụ rà soát tiến độ, bàn giao và kiểm tra chất lượng trước khi phát hành.

---

## 1. Tổng Quan Tiến Độ

| Giai đoạn | Phạm vi | Trạng thái | Tiến độ |
| :--- | :--- | :--- | :---: |
| **Giai đoạn 1** | Lõi AI, Vệ sinh Dead Code, Tài liệu & Agent Skills | ✅ Hoàn tất | **100%** |
| **Giai đoạn 2** | Nâng cấp Giao diện Offline Studio (5 chặng) | ✅ Hoàn tất | **100%** |
| **Giai đoạn 3** | Hardening Backend `v2.1.1` & Bộ kiểm thử `pytest` | ✅ Hoàn tất | **100%** |
| **Giai đoạn 4** | Đóng gói & Phát hành `v2.1.1` (PyInstaller / Inno Setup) | ✅ Hoàn tất | **100%** |
| **Giai đoạn 5** | `v2.2` — Cải thiện Dịch Free Engine, Quick Run Bar & Quản lý History | ⬜ Kế tiếp | **0%** |
| **Giai đoạn 6** | `v3.0` — Mở rộng Đa ngôn ngữ & Đa Engine AI | ⬜ Dự kiến | **0%** |

### Chỉ số chất lượng hiện tại
- **Automated Test Suite (`pytest tests/ -v`)**: `29/29 passed` (cô lập hoàn toàn `APPDATA` & `output_dir`).
- **Release Preflight (`preflight_check.py`)**: `0 FAIL, 0 WARN` (`8/8 [PASS]`).
- **Offline UI**: 100% tài nguyên CSS cục bộ, không gọi CDN ngoài.
- **Secret Hygiene**: `.env` được loại trừ khỏi `.gitignore` và `SubFlowAI.spec`.

---

## 2. Chi Tiết Từng Giai Đoạn

### Giai đoạn 1 — Lõi AI, Vệ sinh Dead Code, Tài liệu & Agent Skills (`100% ✅`)
- [x] **Dịch thuật chống chặn 3 tầng (`translate_task.py`)**: Bracket-Tagged Batching (`25 câu/lô`), hậu kiểm chữ Hán `has_cjk()`, fallback 3 tầng (`clients5.google.com` → `googleapis GTX` → `MyMemory`) và tùy chọn OpenAI `gpt-4o-mini`.
- [x] **Nhận diện giọng nói & Phần cứng (`transcribe_task.py`, `settings_manager.py`)**: Kiểm tra nạp `cublas64_12.dll`/`cublas64_11.dll` qua `ctypes.CDLL`, tự động fallback `CUDA` → `CPU (int8)` ở runtime, chuẩn hóa `language="auto"` → `None` cho `faster-whisper`.
- [x] **Vệ sinh Dead Code & Chống Tính năng Ảo**: Loại bỏ `edge-tts`/`tts_task.py`, `download_task.py`, các tùy chọn ảo (Gemini, DeepL, đa ngôn ngữ chưa hỗ trợ, `auto_cleanup_source_video`).
- [x] **Bảo vệ Secret & Phụ thuộc**: Loại `.env` khỏi `SubFlowAI.spec`; đồng bộ `requirements.txt` (`deep-translator`, `huggingface-hub`; bỏ `edge-tts`, `aiofiles`).
- [x] **Hệ thống Tài liệu & Skills**: Hoàn thiện 5 tài liệu chuẩn trong `docs/`, quy tắc workspace `AGENTS.md`, và 8 skills trong `.agents/skills/` (5 skill `subflow-*` + 3 community skills).

---

### Giai đoạn 2 — Nâng cấp Giao diện Offline Studio (`100% ✅`)
- [x] **Chặng 2.1 — Design System Offline**: Hệ giao diện Broadcast Charcoal + màu nhấn Playhead Teal (`#14B8A6`), 4 tệp CSS cục bộ (`tokens.css`, `utilities.css`, `studio.css`, `app.css`), font hệ thống Windows (`Segoe UI Variable` / `Cascadia Mono`), gỡ bỏ hoàn toàn `cdn.tailwindcss.com` và Google Fonts.
- [x] **Chặng 2.2 — Navbar 52px & Single Video Workspace**: Thanh điều hướng gọn 52px, luồng Upload → Progress + Live Metrics → Result rõ ràng, hỗ trợ hủy tức thì (`CANCEL`).
- [x] **Chặng 2.3 — Interactive Subtitle Studio**: Chia đôi màn hình Video Player Live Overlay & Cue Cards, click-to-pause, chỉnh mốc thời gian `±0.1s`, thêm/tách/gộp/xóa câu, Raw SRT Mode, xuất `.SRT`/`.VTT`, chống XSS khi render DOM.
- [x] **Chặng 2.4 — Batch Queue & History Drawer 360px**: Upload hàng loạt, giám sát tiến độ theo từng video, render đơn lẻ non-blocking hoặc render toàn bộ; History Drawer trượt phải 360px (tối đa 50 dự án, tìm kiếm, phím `Escape`).
- [x] **Chặng 2.5 — Settings Center 6 Tabs, Onboarding Wizard, Modals & Unified Toast**: Trung tâm cài đặt 6 tab, First-Run Wizard tải model offline, `StudioErrorModal`/`StudioConfirmModal` và hệ thống Toast thống nhất (`#toastContainer`).

---

### Giai đoạn 3 — Hardening Backend `v2.1.1` & Bộ Test `pytest` (`100% ✅`)
- [x] **3.1 — `BatchManager.update_task_srt()` & Chống Path Traversal**: Lấy đường dẫn động từ `settings_manager.get_output_dir()`, chặn `task_id` rỗng hoặc leo thư mục (`..`) bằng `Path.is_relative_to()`.
- [x] **3.2 — Tách Thư mục Xuất, Lịch sử Động & Installer An toàn**:
  - Đổi `DEFAULT_OUTPUTS_DIR` sang `%USERPROFILE%\Videos\SubFlowAI` (có `OSError` fallback trong `get_output_dir()`).
  - Cập nhật `history_store.py` đọc/ghi `history.json` động theo `settings_manager.get_output_dir()`.
  - Bỏ xóa `{app}\*` trong `[UninstallDelete]` của `installer.iss` để bảo toàn `%APPDATA%\SubFlowAI` và `%USERPROFILE%\Videos\SubFlowAI`.
- [x] **3.3 — Hardening API, WebSocket, Dịch thuật & FFmpeg**:
  - Phục vụ `/outputs/{task_id}/{file_path:path}` động qua `FileResponse` (hỗ trợ HTTP Range `206`, phản ánh ngay khi đổi `output_dir`, trả `403`/`404`).
  - Gia cố `GET /api/open-folder` bằng `target.is_relative_to(base_outputs)` (trả `400` nếu không hợp lệ).
  - Ràng buộc `task_id` cho `RESUME_WITH_SCRIPT` trên `/ws/process` (`backend/app.py`) và đồng bộ `socketTaskId` trong `frontend/js/pipeline.js` (tự fallback `POST /api/re-render` khi mở từ History).
  - Ưu tiên `settings.translation.api_key` (đã `.strip()`) hơn `OPENAI_API_KEY` trong `.env` (`translate_task.py`).
  - Chạy FFmpeg với `cwd=task_dir` + tên phụ đề tương đối đã escape, bổ sung `find_ffprobe()` / `probe_audio_codec()` / `get_audio_codec_args()` trong `merge_task.py` (giữ `-c:a copy` cho codec tương thích MP4, transcode sang `aac` 192k với `opus`/`pcm_s16le` từ `.mkv`/`.mov`).
- [x] **3.4 — Bộ Kiểm thử Tự động `pytest`**: Bổ sung `tests/test_storage_and_batch.py` (16 tests) và `tests/test_api_and_tasks.py` (13 tests) — tổng `29 passed`, cô lập hoàn toàn `APPDATA` và `output_dir`.
- [x] **3.5 — Đồng bộ Tài liệu & Preflight**: Cập nhật đồng bộ 4 tài liệu trong `docs/` (`SECURITY_AND_CONFIG.md`, `API_REFERENCE.md`, `ARCHITECTURE.md`, `SCOPE_AND_MVP.md`), xác minh `preflight_check.py` đạt `0 FAIL, 0 WARN`.

---

### Giai đoạn 4 — Đóng gói & Phát hành `v2.1.1` (`100% ✅`)
> **Lưu ý quy tắc**: Đóng gói đã được thực hiện theo lệnh trực tiếp từ người dùng. Không tự ý chạy lại `pyinstaller`, `ISCC.exe`, hoặc `build_app.bat` khi không có yêu cầu mới.

- [x] Đồng bộ phiên bản `2.1.1` trên `backend/app.py`, `installer.iss`, `main_desktop.py`, `frontend/index.html`, `build_app.bat`, `README.md`, `docs/USER_GUIDE.md` và `tests/test_storage_and_batch.py`.
- [x] Chạy `pytest tests/ -v` (`29/29 passed`) và `preflight_check.py` (`0 FAIL, 0 WARN`, `Version strings aligned across backend/installer/UI/README (2.1.1 / 2.1.1)`) trước khi đóng gói.
- [x] Đóng gói bản Desktop và bộ cài đặt `v2.1.1` qua PyInstaller (`SubFlowAI.spec`) + Inno Setup 6 (`installer.iss`), kiểm tra sạch secret (`0` tệp `.env*` trong `dist\SubFlowAI`):
  - **Portable Executable**: `dist\SubFlowAI\SubFlowAI.exe` (`19,891,126` bytes / `18.97 MB`, SHA256: `0A3006308F4CD119B8059AE2D7ED91F65F90CB49E31BF77CE4A66F924E432B2F`)
  - **Windows Installer**: `dist_installer\SubFlowAI_Setup_v2.1.1.exe` (`192,762,656` bytes / `183.83 MB`, SHA256: `41D08EFE616AFF65E7DBA40981B9F54517A2F0544E3D347A1E8A05938C21E5E6`)

---

### Giai đoạn 5 — `v2.2` Cải thiện Dịch Free Engine, Quick Run Bar & Quản lý History (`⬜ Kế tiếp`)
- [ ] **5.1 — Nâng cấp chất lượng dịch 1 Free Engine cho MVP (giữ 100% timing)**:
  - Nghiên cứu & triển khai gom ngữ cảnh câu bị Whisper cắt mảnh trước khi dịch (sentence grouping theo dấu câu & khe hở thời gian) rồi tách ngược đúng timestamp gốc.
  - Hậu xử lý tiếng Việt tự nhiên & hỗ trợ Glossary cơ bản.
  - Bổ sung nút dịch lại câu/toàn bộ và cảnh báo câu còn CJK / tốc độ đọc cao trong Studio.
- [ ] **5.2 — Thư viện Dự án (History Drawer — Hủy & Xóa)**:
  - Thêm nút **Hủy** cho dự án đang chạy (Single + Batch) và phát hiện dự án kẹt `processing` (*"Bị gián đoạn"*).
  - Thêm nút **Xóa** dự án (`DELETE /api/history/{task_id}?delete_files=true|false` bảo vệ bằng `Path.is_relative_to()`, hộp thoại chọn chỉ xóa lịch sử hoặc xóa cả thư mục ổ cứng).
- [ ] **5.3 — Thanh tùy chọn nhanh (Quick Run Bar) tại khu vực thả video raw**:
  - Cho phép chọn nhanh mô hình Whisper, ngôn ngữ nguồn, công cụ dịch ngay tại Dropzone (Single & Batch).
  - Áp dụng **per-run override** chỉ cho lần chạy đó; giữ nguyên cấu hình sâu mặc định trong Cài đặt (`settings.json`).

---

### Giai đoạn 6 — `v3.0` Mở rộng Nâng cao (`⬜ Dự kiến`)
- [ ] Hỗ trợ đầy đủ đa ngôn ngữ nguồn (`en`, `ja`, `ko`) với lớp hậu kiểm dịch thuật không phụ thuộc riêng CJK.
- [ ] Tích hợp đa nhà cung cấp AI (**Google Gemini AI**, **DeepL API**, **OpenAI-Compatible / Local LLM Ollama**).
- [ ] Tùy chọn tự dọn video nguồn sau render và thu hẹp `CORSMiddleware` về danh sách loopback `127.0.0.1` / `localhost` ở chế độ Desktop.

---

## 3. Lệnh Kiểm Tra Nhanh & Quy Tắc Cập Nhật

### Lệnh kiểm tra nhanh (Windows PowerShell 5.1)
```powershell
# Chạy toàn bộ bộ test tự động (29 tests cô lập)
d:\DVRT\venv\Scripts\python.exe -m pytest tests/ -v

# Kiểm tra sẵn sàng phát hành (mục tiêu: 0 FAIL, 0 WARN)
d:\DVRT\venv\Scripts\python.exe .agents\skills\subflow-release-guard\scripts\preflight_check.py
```

### Quy tắc duy trì tài liệu
- Sau khi hoàn thành mỗi chặng hoặc giai đoạn, cập nhật lại bảng **Tổng Quan Tiến Độ**, đánh dấu `[x]` các hạng mục đã hoàn tất và ghi nhận lại chỉ số `pytest` + `preflight_check.py`.
- Không đánh dấu hoàn tất cho hạng mục chưa có mã nguồn thực tế và chưa được kiểm chứng.
