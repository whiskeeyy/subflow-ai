<div align="center">

<img src="frontend/assets/logo.svg" width="72" height="72" alt="SubFlow AI Logo" />

# SubFlow AI

**Offline-First Windows Desktop Subtitle & Hardsub Studio**

Bóc tách phụ đề ngoại tuyến bằng `faster-whisper`, chuyển ngữ theo lô chống chặn 3 tầng, hiệu đính trực quan theo khung hình và nhúng Hardsub giữ nguyên 100% âm thanh gốc.

<p>
  <img src="https://img.shields.io/badge/Version-v2.1.1-14B8A6?style=flat-square&labelColor=181A1F" alt="Version v2.1.1" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20(x64)-ECEEF2?style=flat-square&labelColor=181A1F&logo=windows" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&labelColor=181A1F&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%202.1.1-009688?style=flat-square&labelColor=181A1F&logo=fastapi&logoColor=white" alt="FastAPI 2.1.1" />
  <img src="https://img.shields.io/badge/Media-FFmpeg%20NVENC%20%2B%20Libass-22C58B?style=flat-square&labelColor=181A1F&logo=ffmpeg&logoColor=white" alt="FFmpeg NVENC + Libass" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-969DAB?style=flat-square&labelColor=181A1F" alt="MIT License" /></a>
</p>

<p>
  <a href="#giới-thiệu">Giới thiệu</a> &nbsp;&bull;&nbsp;
  <a href="#năng-lực-kỹ-thuật-cốt-lõi">Năng lực cốt lõi</a> &nbsp;&bull;&nbsp;
  <a href="#kiến-trúc--luồng-xử-lý">Kiến trúc</a> &nbsp;&bull;&nbsp;
  <a href="#bắt-đầu-nhanh">Bắt đầu nhanh</a> &nbsp;&bull;&nbsp;
  <a href="#cấu-trúc-dự-án">Cấu trúc dự án</a> &nbsp;&bull;&nbsp;
  <a href="#đóng-gói-ứng-dụng-windows">Đóng gói</a> &nbsp;&bull;&nbsp;
  <a href="#hệ-thống-tài-liệu">Tài liệu</a>
</p>

</div>

---

## Giới thiệu

**SubFlow AI** là ứng dụng Desktop cục bộ dành cho Video Editor, Content Creator và đội ngũ sản xuất video ngắn (**Douyin, TikTok, Reels, YouTube Shorts**). Thay vì phải chuyển tệp qua 4–5 công cụ rời rạc, SubFlow AI gom toàn bộ quy trình hậu kỳ phụ đề vào một bàn dựng **Human-in-the-Loop** duy nhất: AI tự động gánh 80% khối lượng bóc băng & dịch thô, con người tinh chỉnh câu chữ và mốc mili-giây trực tiếp trên khung hình tham chiếu trước khi xuất bản.

| Khâu xử lý | Quy trình thủ công rời rạc | SubFlow AI Studio (`v2.1.1`) |
| :--- | :--- | :--- |
| **1. Bóc tách giọng nói** | Xuất audio, tải lên dịch vụ cloud giới hạn phút hoặc tốn phí API | Chạy **100% ngoại tuyến** qua `faster-whisper` tại máy, không giới hạn thời lượng |
| **2. Dịch phụ đề** | Copy/paste từng đoạn dễ lệch timestamp hoặc dính lỗi chặn `HTTP 429` | **Bracket-Tagged Batching** (25 câu/lô) + dự phòng 3 tầng, giữ nguyên 100% mốc thời gian |
| **3. Căn chỉnh & Xem trước** | Mở phần mềm biên tập nặng chỉ để soi khẩu hình và sửa vài từ | **Interactive Subtitle Studio**: nhấp thẻ nhảy khung hình, chỉnh `±0.1s`, xem overlay tức thì |
| **4. Xuất video thành phẩm** | Render lại cả luồng âm thanh gây giảm chất lượng gốc | FFmpeg `libass` nhúng cứng sắc nét (`NVENC` / `libx264`), giữ nguyên âm thanh gốc (`-c:a copy`) |

---

## Năng lực kỹ thuật cốt lõi

### 1. AI Ngoại tuyến & Tự động Thích ứng Phần cứng
- **Local Speech-to-Text (`faster-whisper`)**: Hỗ trợ 4 cấp mô hình (`tiny`, `base`, `small`, `medium`) lưu trữ tách biệt tại `%APPDATA%\SubFlowAI\models\`.
- **Chẩn đoán `cuBLAS` & Phục hồi Runtime**: Kiểm tra thực tế khả năng nạp `cublas64_12.dll` / `cublas64_11.dll` qua `ctypes.CDLL`. Nếu máy thiếu thư viện CUDA hoặc không có GPU rời, hệ thống tự động lùi AI về `CPU (int8)` ngay trong phiên chạy mà vẫn tận dụng `h264_nvenc` (nếu có) để tăng tốc xuất video.
- **First-Run Model Downloader**: Tải mô hình trực tiếp trong ứng dụng từ HuggingFace (tự động chuyển gương `hf-mirror.com` khi nghẽn mạng), hỗ trợ nối tiếp tải dở qua HTTP `Range` và đổi tên thư mục nguyên tử.

### 2. Dịch thuật Gom lô Chống chặn & Dự phòng 3 Tầng
- **Bracket-Tagged Batching**: Gom phụ đề thành từng khối 25 câu có định danh `[0] ... [24]`, giảm hơn 95% số lượng truy vấn mạng và ngăn triệt để hiện tượng Google tự gộp các câu thoại ngắn.
- **Kiểm soát Ký tự Nguồn (`has_cjk`)**: Tự động quét từng câu sau mỗi lô dịch; bất kỳ câu nào còn sót chữ Hán hoặc rỗng sẽ được kích hoạt dịch bù qua chuỗi 3 tầng độc lập: `clients5.google.com` $\rightarrow$ `googleapis GTX` $\rightarrow$ `MyMemory API` (kèm tùy chọn `OpenAI gpt-4o-mini` theo ngữ cảnh).

### 3. Bàn dựng Interactive Subtitle Studio (100% Offline UI)
- **Giao diện Broadcast Charcoal & Playhead Teal**: Hệ thống CSS cục bộ (`tokens.css`, `utilities.css`, `studio.css`) kết hợp phông chữ gốc Windows (`Segoe UI Variable Text`, `Cascadia Mono` `tabular-nums`), hoạt động 100% khi máy ngắt Internet, không phụ thuộc bất kỳ CDN bên ngoài nào.
- **Màn hình Tham chiếu Chuẩn Tỷ lệ**: Tự động khớp khung hình dọc `9:16` hoặc ngang `16:9` không viền đen, đồng bộ kích thước chữ và lề đáy (`%`) theo đúng công thức render `PlayResY` của ASS.
- **Thẻ Phụ đề Mili-giây (Cue Cards)**: Nhấp thẻ để nhảy mốc và tự động tạm dừng video; chỉnh `MM:SS.mmm` bằng nút bước nhảy `±0.1s` hoặc phím mũi tên `↑`/`↓`; chèn câu thông minh (tự động lấp khoảng trống hoặc tịnh tiến các câu sau khi khe hở `< 0.8s`), tách/gộp câu, chuyển đổi chế độ **Mã nguồn Raw SRT**, và tải ngay tệp mềm `.SRT` / `.VTT`.

### 4. Thiết kế Chuẩn Ứng dụng Windows Desktop
- **Native Shell (`PyWebView` + Edge WebView2)**: Khởi chạy trong cửa sổ phần mềm Windows độc lập (`1420×920`), tự động xin cổng loopback ngẫu nhiên (`127.0.0.1:0`) không xung đột cổng hệ thống.
- **Zero CMD Popup & Hủy Tức thì**: Toàn bộ tiến trình con (`ffmpeg`, `ffprobe`, `nvidia-smi`) thực thi ngầm với cờ `CREATE_NO_WINDOW`; nút **Hủy bỏ** ngắt vòng lặp AI và giải phóng tiến trình FFmpeg (`proc.kill()`) ngay lập tức.
- **Hàng đợi Batch & Thư viện Lịch sử**: Xử lý nền tuần tự nhiều video qua `BatchManager` (`asyncio.Queue` + `_render_lock`) và lưu trữ 50 dự án gần nhất trong ngăn kéo Lịch sử để mở lại hoặc nhúng lại (`Re-render`) bất kỳ lúc nào.

---

## Kiến trúc & Luồng xử lý

```mermaid
flowchart LR
    subgraph Desktop ["Windows Desktop Shell (PyWebView + Offline Studio UI)"]
        Ingest["Media Ingest\n(Single / Batch)"]
        Studio["Interactive Subtitle Studio\n(Video Monitor + Cue Cards + Style)"]
        Export["Export Deck\n(Hardsub MP4 + .SRT/.VTT)"]
    end

    subgraph Core ["Local FastAPI Engine (127.0.0.1)"]
        WS["2-Phase Pipeline FSM\n(/ws/process + Instant Cancel)"]
        Queue["BatchManager\n(asyncio.Queue + Render Lock)"]
    end

    subgraph Workers ["Processing Tasks"]
        Audio["1. FFmpeg Extract\n(16kHz Mono MP3)"]
        STT["2. Faster-Whisper STT\n(CUDA float16 / CPU int8)"]
        Trans["3. Bracket Batch Translate\n(3-Tier Free / OpenAI)"]
        Burn["4. FFmpeg Libass Burn\n(NVENC / libx264 + -c:a copy)"]
    end

    Ingest --> WS & Queue
    WS & Queue --> Audio --> STT --> Trans
    Trans -- "80% ACTION_REQUIRED" --> Studio
    Studio -- "RESUME_WITH_SCRIPT / Re-render" --> Burn
    Burn -- "100% SUCCESS" --> Export
```

---

## Bắt đầu nhanh

### 1. Yêu cầu môi trường

| Thành phần | Chế độ Desktop Native *(Khuyên dùng)* | Chế độ Web Browser *(Phát triển / Đa nền tảng)* |
| :--- | :--- | :--- |
| **Hệ điều hành** | Windows 10 / 11 (64-bit) | Windows 10/11, macOS, Linux |
| **WebView Runtime** | Microsoft Edge WebView2 *(có sẵn trên Win 10/11)* | Trình duyệt Chromium / Firefox / Safari bất kỳ |
| **Python** | Python `3.10+` *(khuyên dùng `3.11`)* | Python `3.10+` |
| **FFmpeg** | Đặt trong `ffmpeg_bin/` hoặc cài trong `PATH` | Cài đặt trong `PATH` hệ thống |

> [!TIP]
> Nếu máy chưa có FFmpeg trong `PATH`, có thể cài nhanh trên Windows qua WinGet: `winget install Gyan.FFmpeg`.

### 2. Cài đặt môi trường phát triển

```powershell
git clone https://github.com/whiskeeyy/subflow-ai.git
cd subflow-ai

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Khởi chạy ứng dụng

**Chế độ 1 — Cửa sổ Ứng dụng Desktop Windows (Khuyên dùng):**
```powershell
.\venv\Scripts\python.exe main_desktop.py
```
*Tự động kiểm tra WebView2, khởi chạy máy chủ nội bộ trên cổng động `127.0.0.1` và mở cửa sổ Studio `1420×920`.*

**Chế độ 2 — Máy chủ Web Phát triển (Auto-reload cổng `8000`):**
```powershell
# Chạy nhanh qua script có sẵn:
.\run.ps1          # hoặc nhấp đúp run.bat

# Hoặc gọi trực tiếp uvicorn:
.\venv\Scripts\uvicorn.exe backend.app:app --host 0.0.0.0 --port 8000 --reload
```
Sau đó mở trình duyệt tại `http://localhost:8000`.

---

## Cấu trúc dự án

```text
subflow-ai/
├── backend/
│   ├── app.py                  # FastAPI v2.1.1 entrypoint, 16 REST APIs, WebSocket & Static Mounts
│   ├── config.py               # Bộ giải quyết đường dẫn dev/PyInstaller & tự nạp ffmpeg_bin vào PATH
│   ├── settings_manager.py     # Quản lý %APPDATA%\SubFlowAI\settings.json & chẩn đoán GPU/cuBLAS
│   ├── model_downloader.py     # Tải model Whisper ngoại tuyến (HuggingFace / hf-mirror, Range resume)
│   ├── batch_manager.py        # Hàng đợi xử lý nền (asyncio.Queue) & khóa xuất video (_render_lock)
│   ├── history_store.py        # Lưu trữ lịch sử 50 dự án gần nhất (history.json)
│   ├── workflows/
│   │   └── video_pipeline.py   # State Machine 2 pha (Phase 1 -> ACTION_REQUIRED -> Phase 2)
│   └── tasks/
│       ├── extract_task.py     # FFmpeg tách âm thanh 16kHz Mono MP3 (CREATE_NO_WINDOW)
│       ├── transcribe_task.py  # faster-whisper STT cục bộ & tự động fallback CUDA -> CPU int8
│       ├── translate_task.py   # Bracket-Tagged Batching (25 câu) + dự phòng 3 tầng & OpenAI
│       └── merge_task.py       # FFmpeg burn hardsub ASS, chuẩn hóa màu BGR & NVENC/libx264
├── frontend/
│   ├── index.html              # Giao diện Studio chính (Navbar 52px, Ingest, Subtitle Studio, Modals)
│   ├── css/
│   │   ├── tokens.css          # Hệ thống biến thiết kế Broadcast Charcoal & Playhead Teal
│   │   ├── utilities.css       # Lớp utility CSS cục bộ 100% offline (thay thế hoàn toàn CDN)
│   │   ├── studio.css          # Thành phần giao diện bàn dựng NLE, Telemetry, Cue Cards & Sliders
│   │   └── app.css             # Hoạt ảnh ngăn kéo Lịch sử, Modal & thanh cuộn tùy chỉnh
│   ├── assets/                 # Biểu tượng thương hiệu (logo.svg, logo.png, logo.ico)
│   └── js/                     # 10 module Vanilla ES6 độc lập (zero-build)
│       ├── app.js              # Điều phối sự kiện workspace, upload, export & nhật ký hệ thống
│       ├── pipeline.js         # Giao thức WebSocket /ws/process, live telemetry & hủy tức thì
│       ├── editor.js           # Bộ thẻ Cue Cards, bước nhảy ±0.1s, Raw SRT & xuất .SRT/.VTT
│       ├── player.js           # Đồng bộ HTML5 Video Player & lớp phủ phụ đề WYSIWYG
│       ├── batch.js            # Quản lý giao diện hàng đợi xử lý nhiều video
│       ├── history.js          # Ngăn kéo Lịch sử dự án trượt phải & tìm kiếm nhanh
│       ├── settings.js         # Trung tâm Cài đặt 6 Tabs & trình quản lý model AI
│       ├── wizard.js           # Hộp thoại hướng dẫn tải model lần đầu (First-Run Wizard)
│       ├── ui_dialog.js        # Hộp thoại báo lỗi/xác nhận chuẩn Studio & thông báo Toast
│       └── utils.js            # Bộ phân tích SRT/WebVTT & quy đổi mã màu Hex <-> ASS BGR
├── docs/                       # Bộ 5 tài liệu đặc tả kỹ thuật, kiến trúc, bảo mật, luồng & API
├── .agents/skills/             # 5 workspace skills nội bộ subflow-* + 3 community skills
├── ffmpeg_bin/                 # Thư mục đặt ffmpeg.exe & ffprobe.exe khi đóng gói bản độc lập
├── main_desktop.py             # Entrypoint ứng dụng Windows Desktop (PyWebView + cổng động)
├── SubFlowAI.spec              # Cấu hình đóng gói PyInstaller (--onedir windowed, không kèm .env)
├── installer.iss               # Kịch bản Inno Setup 6 tạo bộ cài SubFlowAI_Setup_v2.1.1.exe
├── build_app.bat               # Script tự động hóa đóng gói 2 bước (PyInstaller + Inno Setup)
├── run.bat / run.ps1           # Script khởi chạy nhanh chế độ Web Server cục bộ
├── AGENTS.md                   # Quy tắc vận hành cốt lõi cho AI coding agents
├── CONTRIBUTING.md             # Quy chuẩn nhánh Git, Conventional Commits & đóng góp mã nguồn
├── requirements.txt            # Danh sách thư viện Python phụ thuộc
└── LICENSE                     # Giấy phép nguồn mở MIT
```

---

## Đóng gói ứng dụng Windows

Dự án hỗ trợ biên dịch thành ứng dụng Windows 64-bit độc lập (không yêu cầu máy người dùng cuối phải cài Python hay FFmpeg):

1. Đặt `ffmpeg.exe` và `ffprobe.exe` vào thư mục `ffmpeg_bin/`.
2. Đảm bảo môi trường `venv` đã cài `pyinstaller` và máy có **Inno Setup 6**.
3. Chạy script đóng gói tại thư mục gốc:
   ```powershell
   .\build_app.bat
   ```
   - **Bước 1 (PyInstaller)**: Xuất bản chạy trực tiếp tại `dist\SubFlowAI\SubFlowAI.exe` (chế độ cửa sổ gốc không hiện CMD, không đóng gói tệp `.env`).
   - **Bước 2 (Inno Setup)**: Đóng gói thành bộ cài đặt tiêu chuẩn tại `dist_installer\SubFlowAI_Setup_v2.1.1.exe`.
4. Toàn bộ cấu hình và mô hình AI tải về khi sử dụng được lưu tách biệt tại `%APPDATA%\SubFlowAI\`.

---

## Hệ thống tài liệu

Toàn bộ thiết kế hệ thống, mô hình bảo mật và giao thức API được duy trì đồng bộ với mã nguồn trong thư mục [`docs/`](docs/):

| Tài liệu | Nội dung chi tiết |
| :--- | :--- |
| **[Hướng dẫn Cài đặt, Sử dụng & Đóng gói](docs/USER_GUIDE.md)** | Hướng dẫn đầy đủ từ thiết lập môi trường PowerShell 5.1, chạy thử, sử dụng Studio, kiểm thử `pytest` đến đóng gói `.exe` & xử lý sự cố. |
| **[Theo dõi Tiến độ Phát triển](docs/ROADMAP_PROGRESS.md)** | Tổng hợp tiến độ các giai đoạn 1–5, chỉ số chất lượng (`pytest`, `preflight_check.py`) và các mốc hoàn thiện `v2.1.1` / `v2.2`. |
| **[Phạm vi & Định nghĩa MVP](docs/SCOPE_AND_MVP.md)** | Bài toán sản phẩm, danh mục chức năng `v2.1` đang vận hành, hạng mục đã lược bỏ & lộ trình `v2.1.1` / `v2.2`. |
| **[Kiến trúc Phân lớp & Module](docs/ARCHITECTURE.md)** | Sơ đồ kiến trúc 5 tầng, máy trạng thái `VideoRepurposePipeline`, giải thuật dịch lô & cơ chế dự phòng `cuBLAS`. |
| **[Phân quyền, Bảo mật & Cấu hình](docs/SECURITY_AND_CONFIG.md)** | Mô hình đặc quyền Windows, vệ sinh khóa bí mật, an toàn tiến trình con & đặc tả `settings.json`. |
| **[User Flows & Wireframes](docs/USER_FLOW_AND_WIREFRAME.md)** | 6 sơ đồ luồng tương tác người dùng và bản vẽ bố cục chi tiết từng màn hình Studio. |
| **[Đặc tả REST API & WebSocket](docs/API_REFERENCE.md)** | Tài liệu tham chiếu 16 điểm cuối HTTP và cấu trúc thông điệp thời gian thực `/ws/process`. |
| **[Hướng dẫn Đóng góp](CONTRIBUTING.md)** | Quy trình tạo nhánh, chuẩn thông điệp Conventional Commits và thiết lập môi trường kiểm thử. |

---

## Giấy phép

Phân phối dưới giấy phép **[MIT License](LICENSE)** &copy; 2026 **SubFlow AI Studio**.
