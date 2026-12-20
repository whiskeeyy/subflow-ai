# SubFlow AI — Phạm Vi Dự Án & Định Nghĩa MVP (Scope & MVP)

Tài liệu này xác định rõ bài toán sản phẩm, phạm vi chức năng thực tế của phiên bản **MVP v2.2 Desktop**, các hạng mục đã cắt bỏ (Out-of-Scope), và lộ trình mở rộng sau khi ổn định hệ thống.

---

## 1. Tầm Nhìn & Bài Toán Sản Phẩm

- **Đối tượng người dùng**: Content Creator, Video Editor, và Publisher sản xuất video ngắn (TikTok, Douyin, Facebook Reels, YouTube Shorts).
- **Bài toán giải quyết**: Rút gọn quy trình thủ công 4–5 công cụ rời rạc (tách âm thanh $\rightarrow$ bóc phụ đề $\rightarrow$ dịch thuật $\rightarrow$ canh timestamp $\rightarrow$ ghép chữ trên CapCut/Premiere) thành **1 ứng dụng Desktop Windows duy nhất** theo cơ chế **Human-in-the-Loop** (AI xử lý tự động 80%, con người hiệu đính chuẩn xác trước khi xuất bản).
- **Giá trị cốt lõi**:
  1. **Chi phí bằng 0 cho lõi AI**: Bóc phụ đề ngoại tuyến bằng `faster-whisper` và dịch thuật miễn phí 3 tầng không cần thẻ tín dụng/API Key.
  2. **Kiểm soát chính xác 100%**: Xem trước phụ đề nhảy theo từng khung hình (WYSIWYG) và chỉnh sửa từng câu/mốc thời gian trước khi nhúng cứng (Hardsub).
  3. **Tương thích phần cứng linh hoạt**: Tự động khai thác GPU NVIDIA (`CUDA` + `h264_nvenc`), tự động lùi về `CPU (int8)` và `libx264` khi máy thiếu `cublas64_12.dll` hoặc không có card đồ họa rời.

---

## 2. Phạm Vi MVP v2.2 (In-Scope — Đang Hoạt Động Thật)

### 2.1. Luồng xử lý Video Đơn lẻ (Single Video 2-Phase Pipeline)
- Kéo/thả hoặc chọn tệp video cục bộ từ máy tính (`POST /api/upload`).
- **Phase 1 (AI Processing)**:
  - Trích xuất âm thanh `16kHz Mono MP3` qua FFmpeg (`extract_task.py`).
  - Nhận diện giọng nói (`faster-whisper`) xuất `sub_chinese.srt`, hỗ trợ chỉ định tiếng Trung (`zh`) hoặc tự nhận diện (`auto`) (`transcribe_task.py`).
  - Tự động xóa file `audio_goc.mp3` tạm thời sau khi bóc text (cấu hình qua `auto_cleanup_audio`).
  - Dịch phụ đề tiếng Trung $\rightarrow$ tiếng Việt (`translate_task.py`) bằng **Free Translation Engine v2.2**: gom ngữ cảnh câu (`group_cues_by_context`) $\rightarrow$ bảo vệ Glossary (`ZXGLOSS{n}XZ`) $\rightarrow$ **Bracket-Tagged Batching** $\rightarrow$ tách tỷ lệ về đúng mốc thời gian gốc (`split_translation_to_cues`) $\rightarrow$ hậu xử lý tiếng Việt (`postprocess_vietnamese_subtitle`) + hậu kiểm `has_cjk` & fallback 3 tầng (`clients5.google.com` $\rightarrow$ `googleapis GTX` $\rightarrow$ `MyMemory`). Tùy chọn `OpenAI GPT-4o mini` nếu cấu hình khóa `sk-...`.
- **Quick Run Bar (Per-Run Overrides)**: Chọn nhanh `whisper_model`, `language`, `translation_engine` ngay tại khu vực nạp video (Single & Batch) cho riêng lần chạy đó mà không làm thay đổi `settings.json`.
- **Pause & Review (Human-in-the-Loop ở 80%)**: Trả quyền cho người dùng biên tập kịch bản & style trên Studio Editor.
- **Phase 2 (Hardsub Rendering)**:
  - Nhúng phụ đề ASS lên video (`merge_task.py`), giữ nguyên 100% âm thanh gốc (`-c:a copy`), tự động dùng `h264_nvenc` hoặc fallback `libx264`.
  - Cho phép **Quay lại chỉnh sửa & Re-render** nhanh (`POST /api/re-render` hoặc WebSocket) mà không cần chạy lại Phase 1.

### 2.2. Trình Biên Tập Phụ Đề Tương Tác (Interactive Subtitle Studio)
- Hiển thị chia đôi màn hình: Video Player Live Overlay (bên trái) & Danh sách Cue Cards (bên phải).
- Tự động nhận diện tỷ lệ video dọc (`9:16`) / ngang (`16:9`) không viền đen.
- Click thẻ câu $\rightarrow$ Video nhảy đúng mốc đầu câu và **tự động tạm dừng (Pause)**.
- Thao tác thẻ: Play đoạn riêng, tăng/giảm mốc thời gian `±0.1s` (nút & phím `↑`/`↓`), `➕ Thêm` (tự động lấp khoảng trống và tịnh tiến câu sau nếu gap `< 0.8s`), `➕ Thêm ở đầu`, `✂️ Tách`, `🔗 Gộp`, `🗑️ Xóa`.
- Thanh kiểm tra chất lượng **Studio Quality Bar** (`#studioQualityBar`) với chip nhảy nhanh đến câu còn sót chữ Hán (`Sót chữ Hán`) hoặc tốc độ đọc cao (`>20 ch/s`), kèm badge inline trên từng Cue Card (`CJK` danger, `XX.X ch/s` warn `>20` / danger `>26`).
- Hỗ trợ **Dịch lại** từng câu hoặc **Dịch lại toàn bộ** ngay trong Editor (`POST /api/tasks/{task_id}/retranslate`).
- Chuyển đổi qua lại giữa **Cue Cards Mode** và **Raw SRT Mode**.
- Tùy biến hiển thị WYSIWYG: Màu chữ (Hex/ASS BGR), Cỡ chữ (`14px–36px`), Lề đáy (`4%–35%`).
- Xuất phụ đề mềm `.SRT` và `.VTT` về máy.

### 2.3. Hàng Đợi Xử Lý Nhiều Video (Batch Processing Queue)
- Upload nhiều video cùng lúc (`POST /api/batch/upload`) và chạy Phase 1 tuần tự trong nền (`BatchManager`).
- Giám sát trạng thái từng video (`pending`, `processing`, `waiting_review`, `rendering`, `done`, `cancelled`, `error`) và hỗ trợ **Hủy** từng tác vụ đang chờ/đang chạy/đang render (`POST /api/batch/task/{task_id}/cancel`).
- Render đơn lẻ non-blocking (`POST /api/batch/render-task`) hoặc render toàn bộ các video đã duyệt (`POST /api/batch/render-all`).

### 2.4. Onboarding, Quản Lý Model Offline & Phần Cứng
- **First-Run Wizard**: Tự động bật khi máy chưa cài model Whisper, cho phép tải `Base` (~145 MB) ngay trong app.
- **Model Downloader Offline**: Tải các mô hình `tiny`, `base`, `small`, `medium` từ HuggingFace (tự fallback `hf-mirror.com`), hỗ trợ HTTP `Range` resume, đo tốc độ `MB/s` & `ETA`, lưu tại `%APPDATA%\SubFlowAI\models\`.
- **Chẩn đoán & Cấu hình 6 Tabs**: Kiểm tra GPU, VRAM, NVENC và khả năng nạp thực tế `cublas64_12.dll`/`cublas64_11.dll` bằng `ctypes.CDLL`; quản lý cài đặt lưu tại `%APPDATA%\SubFlowAI\settings.json`.
- **Lịch sử Dự án (History Drawer)**: Lưu và mở lại tối đa **50 dự án gần nhất**, tự động nhận diện dự án kẹt `processing` thành `interrupted` (*"Bị gián đoạn"*), hỗ trợ nút **Xem**, **Chỉnh sửa** (`done || has_srt`), **Hủy** (tác vụ đang chạy) và **Xóa** (`DELETE /api/history/{task_id}?delete_files=true|false` kèm tùy chọn xóa thư mục trên ổ đĩa).
- **Điều khiển Tiến trình**: Hủy tác vụ tức thì hợp nhất Single + Batch (`CANCEL` / `POST /api/pipeline/cancel` + `proc.kill()`) và đặt lại không gian làm việc.

---

## 3. Ngoài Phạm Vi MVP (Out-of-Scope — Đã Loại Bỏ)

Các thành phần sau đã được xác định **nằm ngoài phạm vi MVP** và đã được dọn sạch khỏi mã nguồn/UI để tránh tính năng ảo:

1. **Lồng tiếng / Thuyết minh AI (Text-to-Speech)**: Loại bỏ module `edge-tts` (`tts_task.py` cũ và endpoint `/api/config`). Dự án tập trung 100% vào giữ nguyên âm thanh gốc (`-c:a copy`) + phụ đề Hardsub/Softsub.
2. **Tải video trực tiếp từ URL TikTok/Douyin**: Loại bỏ `download_task.py` (TikWM scraper) để tránh đứt gãy do cơ chế chống bot của nền tảng, chuyển hẳn sang nạp tệp video cục bộ.
3. **Engine dịch thuật chưa triển khai**: Loại bỏ lựa chọn ảo **Google Gemini AI** và **DeepL API** khỏi giao diện Cài đặt (chỉ giữ Google+MyMemory và OpenAI GPT-4o mini).
4. **Đa ngôn ngữ nguồn chưa tương thích engine dịch**: Tạm gỡ lựa chọn `en`, `ja`, `ko` khỏi UI do lớp kiểm tra `has_cjk()` và `MyMemoryTranslator` hiện tối ưu cho nguồn `zh` / `auto`.
5. **Tự động xóa video nguồn sau render (`auto_cleanup_source_video`)**: Gỡ checkbox chưa có xử lý backend khỏi Tab Lưu trữ để đảm bảo trung thực với chức năng thực tế.
6. **Xác thực người dùng đa tài khoản / Cloud SaaS**: SubFlow AI là ứng dụng Desktop đơn người dùng cục bộ.

---

## 4. Trạng Thái Hiện Tại & Lộ Trình Sau MVP

### 4.1. Đánh giá hiện trạng (`v2.1`)
- **Mức độ hoàn thiện tính năng MVP**: ~80% (luồng video đơn lẻ `zh → vi` chạy hoàn chỉnh E2E; Batch Mode & một số điểm cấu hình cần hardening trước khi phát hành rộng rãi).
- **Các điểm đã vá trong đợt rà soát `v2.1` (16/12/2026)**:
  - Sửa lỗi `faster-whisper` khi chọn ngôn ngữ `"auto"` (`transcribe_task.py` truyền `None` thay vì `"auto"`).
  - Loại bỏ việc đóng gói nhầm `.env` chứa secret key trong `SubFlowAI.spec`.
  - Đồng bộ `requirements.txt` (bổ sung `deep-translator`, `huggingface-hub`; gỡ `edge-tts`, `aiofiles`).
  - Dọn sạch các tùy chọn ảo trên UI và dead code v1.

### 4.2. Lộ trình tiếp theo
- **Giai đoạn `v2.1.1` — Hardening & Ổn định Production (Đã hoàn tất)**:
  - Đã hoàn tất: sửa `BatchManager.update_task_srt()` dùng `settings_manager.get_output_dir()` kèm xác thực chống path traversal `Path.is_relative_to()`.
  - Đã hoàn tất: chuyển `DEFAULT_OUTPUTS_DIR` sang `%USERPROFILE%\Videos\SubFlowAI` (có fallback khi `OSError` trong `get_output_dir()`), đồng bộ `history_store.py` đọc `history.json` động, và bỏ xóa `{app}\*` trong `[UninstallDelete]` của `installer.iss` để bảo toàn dữ liệu người dùng.
  - Đã hoàn tất: giao diện dùng bộ CSS cục bộ (`tokens.css`, `utilities.css`, `studio.css`, `app.css`) và font hệ thống Windows (Segoe UI Variable / Cascadia Mono); đã loại bỏ `cdn.tailwindcss.com` và Google Fonts nên chạy 100% khi không có Internet. Design system: nền charcoal trung tính + màu nhấn Playhead Teal `#14B8A6`.
  - Đã hoàn tất: phục vụ `/outputs/{task_id}/{file_path:path}` động qua `FileResponse` (hỗ trợ HTTP Range, phản ánh ngay khi đổi `output_dir`), gia cố `Path.is_relative_to()` trên `/api/open-folder` và `/outputs`, ràng buộc `task_id` cho `RESUME_WITH_SCRIPT` trên `/ws/process` (frontend tự fallback `POST /api/re-render` khi mở từ History), và ưu tiên `settings.translation.api_key` hơn `.env`.
  - Đã hoàn tất: chạy FFmpeg với `cwd=task_dir` + tên phụ đề tương đối đã escape trong `merge_task.py`, bổ sung `ffprobe` kiểm tra codec âm thanh (giữ `-c:a copy` cho codec tương thích MP4 và tự động transcode sang `aac` 192k với `opus`/`pcm_s16le` từ `.mkv`/`.mov`).
  - Đã hoàn tất: bổ sung bộ kiểm thử tự động `pytest` gồm 29 tests cô lập (`tests/test_storage_and_batch.py` và `tests/test_api_and_tasks.py`).
- **Giai đoạn `v2.2` — Cải thiện Chất lượng MVP & Trải nghiệm Điều khiển (Đã hoàn tất)**:
  - Đã hoàn tất: nâng cấp **Free Translation Engine v2.2** (giữ 100% timing qua `parse_srt_blocks`/`serialize_srt_blocks`): gom ngữ cảnh câu (`group_cues_by_context`), tách tỷ lệ ưu tiên dấu mệnh đề (`split_translation_to_cues`), hậu xử lý tiếng Việt (`postprocess_vietnamese_subtitle`), **Glossary** (`settings.translation.glossary` bảo vệ bằng `ZXGLOSS{n}XZ`, chỉnh sửa tại Settings Tab 4), **Retranslate** (`POST /api/tasks/{task_id}/retranslate` theo câu/toàn bộ) và **Studio Quality Bar** + inline CJK/CPS badges trong Editor.
  - Đã hoàn tất: **History Cancel/Delete/Interrupted & Batch Cancel**: `GET /api/history` đối chiếu tác vụ sống để gắn `interrupted` (*"Bị gián đoạn"*), `is_active`, `has_srt`; `DELETE /api/history/{task_id}?delete_files=true|false` có `Path.is_relative_to()` & tombstone `.history_dismissed.json`; `POST /api/pipeline/cancel` hợp nhất Single + Batch; `POST /api/batch/task/{task_id}/cancel`; UI History Drawer & Batch Queue cập nhật đầy đủ.
  - Đã hoàn tất: **Quick Run Bar** tại Single & Batch ingest decks hỗ trợ ghi đè theo lần chạy (`run_options`: `whisper_model`, `language`, `translation_engine`) qua `/ws/process` và `/api/batch/upload` (HTTP `400` khi không hợp lệ) mà không ghi đè `settings.json`.
  - Đã hoàn tất: mở rộng bộ kiểm thử tự động `pytest` lên **57 tests** cô lập trên 4 tệp (`test_api_and_tasks.py`: 13, `test_storage_and_batch.py`: 16, `test_translate_v22.py`: 13, `test_history_and_runopts.py`: 15).
- **Giai đoạn `v3.0` — Mở rộng Đa ngôn ngữ & Đa Engine AI**:
  - Hỗ trợ đầy đủ đa ngôn ngữ nguồn (`en`, `ja`, `ko`) kèm nhận diện ký tự không phụ thuộc riêng CJK.
  - Tích hợp đa nhà cung cấp AI (**Google Gemini AI**, **DeepL API**, **OpenAI-Compatible / Local LLM Ollama**).
  - Tùy chọn tự dọn video nguồn sau render và thu hẹp `CORSMiddleware` về loopback `127.0.0.1` / `localhost` ở chế độ Desktop.
