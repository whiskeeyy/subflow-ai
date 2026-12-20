# SubFlow AI — Kiến Trúc Hệ Thống Phân Lớp & Cấu Trúc Module

Tài liệu mô tả kiến trúc kỹ thuật thực tế của **SubFlow AI (v2.2 Desktop)** theo mô hình phân lớp 5 tầng, cấu trúc thư mục/module và cơ chế xử lý cốt lõi.

---

## 1. Kiến Trúc Phân Lớp (5-Layer Desktop Architecture)

```mermaid
flowchart TB
    subgraph L1 ["Layer 1: Presentation & Native Desktop Shell"]
        Shell["main_desktop.py (PyWebView EdgeChromium 1420x920 + WebView2 Registry Check)"]
        UI["frontend/index.html + css/app.css"]
        JS["9 ES6 Modules: app, pipeline, editor, player, batch, history, settings, wizard, ui_dialog"]
        Shell --> UI --> JS
    end

    subgraph L2 ["Layer 2: Interface & Transport Layer (FastAPI v2.2.0)"]
        REST["REST Endpoints (/api/upload, /api/batch/*, /api/settings*, /api/models*, /api/history*, /api/tasks/*/retranslate, /api/re-render, /api/pipeline/cancel)"]
        WS["WebSocket Duplex (/ws/process + run_options)"]
        Static["Dynamic /outputs FileResponse + Static / -> frontend/ (Cache-Control: no-cache cho /js/ & /css/)"]
    end

    subgraph L3 ["Layer 3: Application & Orchestration Layer"]
        FSM["VideoRepurposePipeline (2-Phase Human-in-the-Loop FSM + run_options + Instant Cancel)"]
        BM["BatchManager (asyncio.Queue + _render_lock + Per-task Cancel Events + run_options)"]
        MD["ModelDownloader (HuggingFace / hf-mirror + HTTP Range Resume)"]
        SM["SettingsManager (Atomic JSON + Glossary Merge + Hardware/cuBLAS Diagnostics)"]
        HS["HistoryStore (Thread-safe Atomic history.json động, .history_dismissed.json tombstone, tối đa 50 dự án)"]
    end

    subgraph L4 ["Layer 4: Domain Processing Tasks Layer"]
        T1["extract_task.py (FFmpeg 16kHz Mono MP3 + CREATE_NO_WINDOW)"]
        T2["transcribe_task.py (faster-whisper Lazy Cache + run_options + CUDA->CPU Runtime Fallback)"]
        T3["translate_task.py (Free Engine v2.2: Context Group + Proportional Split + Glossary + Post-process + Retranslate / OpenAI)"]
        T4["merge_task.py (FFmpeg Hardsub ASS + cwd=task_dir + ffprobe Audio Codec Check + NVENC->libx264)"]
    end

    subgraph L5 ["Layer 5: Infrastructure, Storage & External Services"]
        AppData["%APPDATA%/SubFlowAI/ (settings.json + models/whisper-*)"]
        DiskOut["outputs/task_<id>/ (video_goc.mp4, sub_chinese.srt, sub_viet_raw.srt, sub_viet.srt, final_video.mp4)"]
        FFmpeg["Bundled ffmpeg_bin/ (ffmpeg.exe, ffprobe.exe)"]
        Ext["External Endpoints (HuggingFace, hf-mirror, clients5.google, googleapis GTX, MyMemory, OpenAI)"]
    end

    JS -- "HTTP Fetch / WS JSON" --> REST & WS
    REST --> BM & MD & SM & HS
    WS --> FSM
    FSM --> T1 & T2 & T3 & T4
    BM --> T1 & T2 & T3 & T4
    SM --> AppData
    MD --> AppData & Ext
    T1 & T4 --> FFmpeg & DiskOut
    T2 --> AppData
    T3 --> Ext
```

### Trách nhiệm từng lớp
1. **Layer 1 — Presentation Layer**:
   - `main_desktop.py` kiểm tra Microsoft Edge WebView2 Runtime qua Windows Registry, cấp phát cổng loopback ngẫu nhiên qua OS (`127.0.0.1:0`), khởi chạy FastAPI/Uvicorn trên daemon thread và mở cửa sổ desktop gốc (`1420x920`, tối thiểu `1024x700`).
   - Frontend thuần Vanilla ES6 Modules (không cần bước build Node.js/Webpack) giao tiếp với backend qua `fetch` và `WebSocket`.
2. **Layer 2 — Interface & Transport Layer**:
   - `backend/app.py` (FastAPI `v2.2.0`) điều phối toàn bộ 22 REST endpoints, static stream video `/outputs`, middleware `Cache-Control: no-cache` cho `/js/` & `/css/`, và WebSocket `/ws/process` chạy đồng thời luồng xử lý + luồng lắng nghe tín hiệu `CANCEL`.
3. **Layer 3 — Application & Orchestration Layer**:
   - **State Machine (`VideoRepurposePipeline`)**: Quản lý vòng đời tác vụ đơn lẻ theo 2 pha với điểm dừng kiểm duyệt ở `80%`.
   - **Hàng đợi (`BatchManager`)**: Tách biệt hàng đợi bóc tách/dịch (`asyncio.Queue`) với hàng đợi render (`asyncio.Lock` `_render_lock`) để không làm nghẽn trình duyệt khi đang xem/sửa video khác.
   - **Cấu hình & Model (`SettingsManager`, `ModelDownloader`)**: Quản lý lưu trữ an toàn tại `%APPDATA%\SubFlowAI`.
4. **Layer 4 — Domain Processing Tasks Layer**:
   - Mỗi tác vụ (`extract`, `transcribe`, `translate`, `merge`) độc lập, nhận `progress_callback` và `cancel_check` để báo tiến độ chi tiết và ngắt tức thì.
5. **Layer 5 — Infrastructure & External Services**:
   - Tệp cài đặt và model AI nằm tách biệt ở `%APPDATA%\SubFlowAI`; tệp đầu ra nằm ở thư mục xuất theo từng `task_<uuid8>`; bộ FFmpeg đóng gói sẵn trong `ffmpeg_bin/`.

---

## 2. Cấu Trúc Thư Mục & Module Thực Tế

```text
d:\DVRT/
├── backend/
│   ├── __init__.py
│   ├── app.py                  # FastAPI v2.2.0 entrypoint, REST APIs, WebSocket /ws/process & static mounts
│   ├── config.py               # Resolver đường dẫn bundle (dev/PyInstaller), tự thêm ffmpeg_bin vào PATH, đọc .env
│   ├── settings_manager.py     # Đọc/ghi %APPDATA%\SubFlowAI\settings.json (atomic glossary merge), chẩn đoán GPU/cuBLAS/NVENC
│   ├── model_downloader.py     # Quản lý catalog model Whisper, tải chunked có HTTP Range resume & hf-mirror
│   ├── batch_manager.py        # Hàng đợi Batch (asyncio.Queue), _render_lock, per-task cancel events & run_options
│   ├── history_store.py        # Quản lý metadata lịch sử dự án (thread-safe atomic history.json, .history_dismissed.json tombstone, tối đa 50 mục)
│   ├── workflows/
│   │   ├── __init__.py
│   │   └── video_pipeline.py   # State Machine 2 pha (Phase 1 -> ACTION_REQUIRED -> Phase 2), run_options & proc.kill()
│   └── tasks/
│       ├── __init__.py
│       ├── extract_task.py     # FFmpeg tách audio 16kHz Mono MP3 (CREATE_NO_WINDOW)
│       ├── transcribe_task.py  # faster-whisper lazy cache, run_options, phát quote live & runtime CUDA->CPU fallback
│       ├── translate_task.py   # Free Engine v2.2: gom ngữ cảnh, tách tỷ lệ, hậu xử lý VI, Glossary, Retranslate & OpenAI
│       └── merge_task.py       # FFmpeg burn hardsub ASS (cwd=task_dir + relative sub name), kiểm tra codec âm thanh qua ffprobe, NVENC/libx264 fallback
├── frontend/
│   ├── index.html              # Shell HTML (cache-buster ?v=3.5), Navbar, Quick Run Bar, 2 Workspaces, Editor, Settings, Wizard, Modals
│   ├── css/
│   │   ├── tokens.css          # Design tokens (charcoal + Playhead Teal #14B8A6, font Segoe UI / Cascadia Mono)
│   │   ├── utilities.css       # Utility class cục bộ thay Tailwind CDN (100% offline)
│   │   ├── studio.css          # Toàn bộ hệ thống giao diện Broadcast Charcoal + Playhead Teal (Navbar, Single/Batch, Studio, Drawer, Modals, Toasts)
│   │   └── app.css             # Custom scrollbar, History Drawer, Settings/Wizard animations & Cue Card active state
│   ├── assets/
│   │   ├── logo.svg            # Logo vector SubFlow AI
│   │   ├── logo.png            # Logo raster
│   │   └── logo.ico            # Icon ứng dụng Windows & bộ cài
│   └── js/
│       ├── app.js              # Entry script, khởi tạo app, gắn DOM events cho Single/Batch/Editor/Result
│       ├── pipeline.js         # Quản lý WebSocket /ws/process, thanh tiến trình, live metrics & Cancel/Re-render
│       ├── editor.js           # Interactive Cue Cards (timecode ±0.1s, thêm/tách/gộp/xóa, gán .value chống XSS), Raw SRT, Export
│       ├── player.js           # Đồng bộ HTML5 Video Player với subtitle overlay (#subOverlay) thời gian thực
│       ├── batch.js            # Upload hàng loạt, polling /api/batch/status, chuyển đổi video đang duyệt, render DOM chống XSS
│       ├── history.js          # Project History Drawer (trượt phải 360px, tìm kiếm, phím Escape, render DOM chống XSS)
│       ├── settings.js         # Settings Center 6 Tabs (render DOM chống XSS), quản lý model AI, hardware diagnostics, dùng chung showToast từ ui_dialog.js
│       ├── wizard.js           # First-Run Onboarding Wizard tự động bật khi máy chưa có model Whisper, hỗ trợ Escape & dùng chung showToast
│       ├── ui_dialog.js        # Studio Error/Confirm Modals (phân lớp phím Escape) & hệ thống Toast thống nhất duy nhất (#toastContainer, chống XSS)
│       └── utils.js            # Parse/serialize SRT, convert sang WebVTT, chuyển màu Hex <-> ASS BGR
├── tests/                      # Bộ kiểm thử tự động pytest (73 tests cô lập APPDATA & output_dir)
│   ├── test_storage_and_batch.py   # 16 tests: SettingsManager, DEFAULT_OUTPUTS_DIR, HistoryStore động, BatchManager.update_task_srt
│   ├── test_api_and_tasks.py       # 13 tests: /outputs FileResponse, /api/open-folder, WS task_id, API key priority, merge_task ffprobe/cwd
│   ├── test_translate_v22.py       # 22 tests: Context grouping, empty-cue isolation, proportional split, VI post-processing, single-pass Glossary, byte-budget batching, retranslate_srt
│   └── test_history_and_runopts.py # 22 tests: History reconcile/interrupted/delete+tombstone, atomic history, per-task batch cancel, run_options validation, Cache-Control
├── .agents/
│   └── skills/                 # 5 skill nội bộ subflow-* + 3 community skills (frontend-design, test-driven-development, systematic-debugging)
├── ffmpeg_bin/                 # FFmpeg & FFprobe bundled cho bản Desktop độc lập
├── docs/                       # Bộ tài liệu kỹ thuật dự án
│   ├── SCOPE_AND_MVP.md        # Phạm vi MVP v2.1, hạng mục cắt bỏ & lộ trình sau MVP
│   ├── ARCHITECTURE.md         # Kiến trúc phân lớp 5 tầng & chi tiết module (tài liệu này)
│   ├── SECURITY_AND_CONFIG.md  # Phân quyền Windows, bảo mật cục bộ & cấu hình môi trường
│   ├── USER_FLOW_AND_WIREFRAME.md # 6 User Flows & Wireframe các màn hình chính
│   └── API_REFERENCE.md        # Đặc tả chi tiết 22 REST APIs & WebSocket /ws/process
├── .github/ISSUE_TEMPLATE/     # Biểu mẫu bug_report.md & feature_request.md
├── AGENTS.md                   # Quy tắc làm việc cốt lõi cho AI coding agents trong repo
├── main_desktop.py             # Entrypoint Desktop Native Window (PyWebView EdgeChromium + cổng động)
├── SubFlowAI.spec              # Cấu hình PyInstaller --onedir windowed (không bundle .env)
├── installer.iss               # Kịch bản Inno Setup 6 tạo SubFlowAI_Setup_v2.1.exe
├── build_app.bat               # Script đóng gói 2 bước PyInstaller + Inno Setup
├── run.bat / run.ps1           # Script khởi chạy Web Mode (uvicorn cổng 8000)
├── requirements.txt            # Thư viện Python phụ thuộc
├── .env.example                # Mẫu biến môi trường tùy chọn cho dev
├── CONTRIBUTING.md             # Hướng dẫn đóng góp & quy ước Git
├── LICENSE                     # Giấy phép MIT License
└── README.md                   # Tài liệu tổng quan & hướng dẫn cài đặt chính
```

---

## 3. State Machine & Luồng Dữ Liệu Xử Lý (`VideoRepurposePipeline`)

Vòng đời xử lý của một tác vụ đơn lẻ trong `backend/workflows/video_pipeline.py` đi qua các trạng thái `PipelineState`:

```mermaid
stateDiagram-v2
    [*] --> INIT: Nhận task_id
    INIT --> EXTRACTING: Bắt đầu Phase 1 (5%)
    EXTRACTING --> TRANSCRIBING: Xong audio_goc.mp3 (15% -> 59%)
    TRANSCRIBING --> TRANSLATING: Xong sub_chinese.srt & Auto-clean mp3 (60% -> 79%)
    TRANSLATING --> WAITING_FOR_EDIT: Xong sub_viet.srt -> Emit ACTION_REQUIRED (80%)
    WAITING_FOR_EDIT --> BURNING_SUB: Nhận RESUME_WITH_SCRIPT (80% -> 99%)
    BURNING_SUB --> SUCCESS: Xuất final_video.mp4 (100%)
    SUCCESS --> BURNING_SUB: Quay lại chỉnh sửa & Nhúng lại (WS hoặc /api/re-render)

    EXTRACTING --> CANCELLED: Người dùng bấm Hủy bỏ
    TRANSCRIBING --> CANCELLED: Người dùng bấm Hủy bỏ
    TRANSLATING --> CANCELLED: Người dùng bấm Hủy bỏ
    WAITING_FOR_EDIT --> CANCELLED: Người dùng bấm Hủy bỏ
    BURNING_SUB --> CANCELLED: Người dùng bấm Hủy bỏ (proc.kill)

    EXTRACTING --> ERROR: Lỗi FFmpeg
    TRANSCRIBING --> ERROR: Thiếu model / Lỗi Audio
    TRANSLATING --> ERROR: Lỗi dịch thuật
    BURNING_SUB --> ERROR: Lỗi Render
```

---

## 4. Chi Tiết Thiết Kế Các Module Kỹ Thuật Cốt Lõi

### 4.1. Speech-to-Text Offline (`backend/tasks/transcribe_task.py`)
- **Lazy-Loading & Dynamic Model Cache**: Model chỉ được nạp vào RAM/VRAM ở lần nhận diện đầu tiên và lưu cache theo khóa `(model_name, device, compute_type)`. Khi người dùng đổi model hoặc thiết bị trong Settings, instance mới tự nạp lại.
- **Định vị Model Cục bộ**: Ưu tiên nạp từ `%APPDATA%\SubFlowAI\models\whisper-<model_id>`; nếu chưa tải sẽ ném `ModelNotFoundError` để UI dẫn tới Wizard/Settings.
- **Chuẩn hóa Ngôn ngữ**: Nếu người dùng chọn `auto` (hoặc chuỗi rỗng), `transcribe_task.py` chuyển thành `language=None` khi gọi `WhisperModel.transcribe()` để `faster-whisper` tự nhận diện chính xác.
- **Runtime CUDA $\rightarrow$ CPU Fallback**: Trong quá trình `transcribe()`, nếu bắt gặp ngoại lệ liên quan đến `cublas`, `cuda`, hoặc `cudnn`, hàm `_execute_transcribe` tự động giải phóng model CUDA, khởi tạo lại trên `cpu` (`compute_type="int8"`) và chạy lại ngay lập tức không làm gián đoạn tác vụ.
- **Định dạng SRT**: Xuất mốc `HH:MM:SS,mmm` với làm tròn millisecond chuẩn xác (`round()`).

### 4.2. Công Cụ Dịch Thuật Miễn Phí v2.2, Glossary & Dịch Lại (`backend/tasks/translate_task.py`)
Engine dịch thuật v2.2 nâng cấp chất lượng bản dịch tự nhiên trong khi bảo toàn **100% số thứ tự và mốc thời gian SRT** (`parse_srt_blocks` / `serialize_srt_blocks`):
1. **Gom Ngữ Cảnh Câu (`group_cues_by_context`) & Cô Lập Cue Rỗng**:
   - Trước khi dịch, gom các cue liền kề bị Whisper cắt mảnh dựa trên dấu kết thúc câu (`。`, `！`, `？`, `!`, `?`, `；`, `;`, `…`), khoảng nghỉ giữa hai cue (`<= 0.8s`), giới hạn tối đa `4` cue và `120` ký tự mỗi nhóm.
   - Các cue rỗng hoặc chỉ chứa dấu câu được cô lập thành nhóm đơn 1-cue riêng biệt (empty-cue isolation) để tránh chiếm từ dịch của các câu liền kề.
2. **Bảo Vệ Thuật Ngữ (Glossary — `settings.translation.glossary`)**:
   - Người dùng cấu hình từ điển `{ "từ_gốc": "từ_đích" }` tại Settings Tab 4 (`#settingTransGlossary`, thay thế nguyên tử trong `SettingsManager._deep_merge`).
   - Sử dụng biểu thức chính quy một lượt (single-pass regex masking, dài nhất trước, kèm ranh giới từ `\b` cho khóa ASCII) để thay thế bằng placeholder `ZXGLOSS{n}XZ` chỉ trên nội dung văn bản của cue (tránh tự va chạm placeholder và không làm hỏng mốc thời gian SRT), sau đó khôi phục một lượt không phân biệt hoa thường.
3. **Bracket-Tagged Batching (HTTP GET Byte-Budget), Tách Tỷ Lệ & Fallback 3 Tầng**:
   - Gửi các nhóm câu qua `clients5.google.com/translate_a/t?client=dict-chrome-ex` với thẻ `[idx]`, tự động chia batch theo ngân sách byte URL (HTTP GET byte-budget batching) để tránh vượt giới hạn độ dài URI (HTTP 414).
   - `split_translation_to_cues()` tách bản dịch của nhóm về đúng từng cue gốc theo tỷ lệ độ dài văn bản nguồn, ưu tiên ngắt tại dấu mệnh đề; nếu số từ `<` số cue hoặc còn cue rỗng/sót chữ Hán (`has_cjk()`), tự động fallback sang dịch đơn lẻ từng cue qua `translate_single_google()` 3 tầng (`clients5.google.com` $\rightarrow$ `googleapis GTX` $\rightarrow$ `MyMemoryTranslator`).
4. **Hậu Xử Lý Tiếng Việt (`postprocess_vietnamese_subtitle`)**:
   - Chuyển dấu câu CJK sang Latin tương đương, chuẩn hóa khoảng trắng (bảo toàn số thập phân, mốc giờ, dấu `...`), dọn dấu câu/ngoặc thừa và chỉ viết hoa đầu câu khi là đầu nhóm (`is_group_start`).
5. **Dịch Lại Linh Hoạt (`retranslate_srt`) & Tùy Chọn OpenAI**:
   - Hỗ trợ `mode="all"` và `mode="cues"` (đối chiếu ngữ cảnh từ `sub_chinese.srt` theo timestamp overlap, fallback theo chỉ số câu rồi văn bản hiện tại).
   - Nếu cấu hình `translation.engine == "openai"` và có API Key bắt đầu bằng `sk-`, gọi `gpt-4o-mini` và tự động fallback về engine miễn phí nếu gặp lỗi API.

### 4.3. Interactive Cue Cards, Studio Quality Bar & Live Preview (`frontend/js/editor.js`, `player.js`)
- **Live Sync Overlay**: Lắng nghe sự kiện `timeupdate` của `<video id="previewPlayer">`, so khớp `currentTime` với mảng cue đã parse từ SRT và cập nhật chữ lên `#subOverlay` theo đúng phông, màu sắc, cỡ chữ và tỷ lệ lề đáy `%`.
- **Studio Quality Bar (`#studioQualityBar`) & Cue Badges**:
  - Thanh kiểm tra chất lượng đầu Editor hiển thị chip nhảy nhanh đến các câu còn sót chữ Hán (`Sót chữ Hán`) hoặc tốc độ đọc cao (`>20 ch/s`).
  - Từng Cue Card hiển thị badge inline: `CJK` (màu cảnh báo đỏ) và `XX.X ch/s` (cảnh báo vàng `>20`, đỏ `>26`).
  - Hỗ trợ nút **Dịch lại** trên từng thẻ câu và **Dịch lại toàn bộ** trên thanh công cụ gọi `POST /api/tasks/{task_id}/retranslate`.
- **Click-to-Pause**: Khi nhấp vào một thẻ câu hoặc bấm sửa nội dung, video nhảy đến `startSec + 0.05s` và tự động gọi `video.pause()` để người dùng đối chiếu khung hình.
- **Tăng/giảm Thời gian (`±0.1s`)**: Hỗ trợ nút bấm hoặc phím mũi tên `↑`/`↓` trực tiếp trên các ô `Start` / `End` (định dạng `MM:SS.d`).
- **Chèn câu Thông minh (`➕ Thêm`)**:
  - Đặt `newStart = currentCue.end + 0.05s`.
  - Nếu khoảng trống tới câu kế tiếp `>= 0.8s`: lấp vừa `newEnd = nextCue.start - 0.05s`.
  - Nếu khoảng trống `< 0.8s`: cấp mặc định `1.2s` cho câu mới và tự động tịnh tiến toàn bộ các câu phía sau thêm `shiftDelta = (newEnd + 0.05s) - nextCue.start` để tránh đè phụ đề.

### 4.4. Burn Hardsub FFmpeg, Tương Thích Codec Âm Thanh & Đường Dẫn (`backend/tasks/merge_task.py`)
- **Chạy FFmpeg tại thư mục tác vụ (`cwd=task_dir`) & Escape Đường dẫn**: `burn_subtitles_to_video()` chuẩn hóa đường dẫn tuyệt đối cho video nguồn/đích, chạy FFmpeg với `cwd=str(s_path.parent)` và truyền tên tệp phụ đề tương đối đã escape (`s_path.name`) vào bộ lọc `subtitles=filename='...':force_style='...'` để tránh lỗi ký tự đặc biệt/Unicode/dấu `:` trên đường dẫn Windows (`format_ffmpeg_sub_path()` vẫn được giữ để tương thích).
- **Kiểm tra Codec Âm thanh qua `ffprobe`**: `find_ffprobe()`, `probe_audio_codec()` (`shell=False`, `CREATE_NO_WINDOW`, `timeout=15`) và `get_audio_codec_args()` tự động kiểm tra codec âm thanh của video nguồn:
  - Giữ nguyên `-c:a copy` (không nén lại) với các codec tương thích container MP4 (như `aac`, `mp3`, ...).
  - Tự động chuyển mã sang `-c:a aac -b:a 192k` nếu nguồn (ví dụ `.mkv`, `.mov`) dùng codec không tương thích MP4 như `opus` hoặc `pcm_s16le`.
- **Chuyển đổi Hệ màu ASS**: `hex_rgb_to_ass_bgr()` chuyển mã màu RGB Web (`#RRGGBB`) sang chuẩn Little-Endian BGR của ASS (`&H00BBGGRR&`).
- **Mã hóa & Dự phòng Encoder**:
  - Nếu cấu hình GPU/Auto khả dụng `h264_nvenc`: chạy `-c:v h264_nvenc -preset p4 -cq 23` kèm tham số âm thanh động (`audio_args`).
  - Nếu NVENC lỗi hoặc cấu hình CPU: tự động chạy `libx264 -preset veryfast -crf 22` kèm `audio_args`.
- **Telemetry Real-time**: Đọc `stderr` của FFmpeg theo thời gian thực (giải mã UTF-8) để trích xuất `time=`, `fps=`, `speed=`, tính `%` và `ETA (giây)`.

### 4.5. Chẩn Đoán Phần Cứng & `cuBLAS` DLL (`backend/settings_manager.py`)
- Quét GPU NVIDIA qua `nvidia-smi`.
- Với máy có GPU NVIDIA, `check_cuda_libraries()` kiểm tra thực tế khả năng nạp `cublas64_12.dll` / `cublas64_11.dll` bằng `ctypes.CDLL` (kể cả trong đường dẫn `venv\Lib\site-packages\nvidia\cublas\bin` hoặc `_internal`). Nếu thiếu DLL, hệ thống tự giữ AI ở chế độ `cpu (int8)` trong khi vẫn bật `h264_nvenc` cho FFmpeg render video.

### 4.6. Tải Mô Hình AI Ngoại Tuyến (`backend/model_downloader.py`, `frontend/js/wizard.js`)
- Danh mục hỗ trợ 4 mô hình Faster-Whisper (`tiny` ~78.2 MB, `base` ~145.3 MB, `small` ~484.0 MB, `medium` ~1530.0 MB).
- Tải 4 tệp cốt lõi (`config.json`, `model.bin`, `tokenizer.json`, `vocabulary.txt`) từ `huggingface.co/Systran/faster-whisper-<id>`, tự động chuyển sang `hf-mirror.com` nếu lỗi kết nối.
- Hỗ trợ nối tiếp tải dở bằng header `Range: bytes=<offset>-`, tải theo chunk `128 KB`, ghi vào thư mục tạm `<model_dir>.downloading` và đổi tên nguyên tử sang `whisper-<id>` khi hoàn tất đủ các tệp.

### 4.7. Thực Thi Ngầm, Hủy Tức Thì Hợp Nhất, Per-Run Overrides & Studio Dialogs
- **Zero CMD Popup**: Mọi lời gọi `ffmpeg.exe`, `ffprobe.exe`, `nvidia-smi`, hay PowerShell Browse Folder trên Windows đều gắn cờ `subprocess.CREATE_NO_WINDOW`.
- **Unified Instant Cancel (Single + Batch)**: Frontend gửi `{"action": "CANCEL"}` qua WebSocket và/hoặc `POST /api/pipeline/cancel` (hoặc `POST /api/batch/task/{task_id}/cancel`). `BatchManager` quản lý sự kiện hủy riêng cho từng tác vụ (per-task cancel events `_cancel_events`), gọi `proc.kill()` với FFmpeg đang chạy và giữ nguyên trạng thái `"cancelled"` trong cả hàng đợi lẫn `history.json` (được ghi nguyên tử và bảo vệ bởi lock đa luồng).
- **Chống Cache Tài Nguyên Frontend**: Middleware trên `backend/app.py` gắn `Cache-Control: no-cache` cho `/js/` và `/css/` để bảo đảm các ES module luôn được cập nhật đồng bộ khi nâng cấp bản Desktop.
- **Per-Run Overrides (`run_options`)**: Quick Run Bar ở Single và Batch gửi `run_options` (`whisper_model`, `language`, `translation_engine`) kèm theo tác vụ mà không ghi đè `settings.json`.
- **Studio Dialogs (`frontend/js/ui_dialog.js`)**: Thay thế `alert`/`confirm` mặc định của trình duyệt bằng `StudioErrorModal` (kèm hộp gợi ý khắc phục và traceback đóng mở được), `StudioConfirmModal` (hỗ trợ `showConfirmWithOption` có checkbox tùy chọn như xóa thư mục trên ổ đĩa), và hệ thống Toast nổi tại góc trên bên phải (`#toastContainer`, `top-4 right-4`) hỗ trợ 4 mức `'info' | 'success' | 'warning' | 'error'`.
