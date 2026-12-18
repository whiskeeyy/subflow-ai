# SubFlow AI 🎬✨

<div align="center">

![SubFlow AI Banner](https://img.shields.io/badge/SubFlow%20AI-v2.1-indigo?style=for-the-badge&logo=fastapi)
![Python Version](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109%2B-009688?style=for-the-badge&logo=fastapi)
![FFmpeg](https://img.shields.io/badge/FFmpeg-Hardware%20Accelerated-green?style=for-the-badge&logo=ffmpeg)
![License](https://img.shields.io/badge/License-MIT-slate?style=for-the-badge)

**Ứng dụng Desktop Windows tự động hóa bóc tách phụ đề ngoại tuyến, chuyển ngữ & nhúng Hardsub video 1-Click**  
*Tích hợp trình xem trước tương tác Video & Phụ đề thời gian thực (Real-time Live Sync Preview)*

[Tổng Quan](#-tổng-quan) • [Tính Năng](#-tính-năng-nổi-bật) • [Kiến Trúc](#-kiến-trúc-hệ-thống) • [Cài Đặt](#-hướng-dẫn-cài-đặt) • [Quy Trình](#-quy-trình-vận-hành-human-in-the-loop) • [Tài Liệu](#-hệ-thống-tài-liệu-dự-án)

</div>

---

## 🌟 Tổng Quan

**SubFlow AI** là phần mềm Desktop cục bộ (hỗ trợ cả chế độ Web dev) được thiết kế chuyên biệt cho Content Creator, Video Editor và Publisher sản xuất video ngắn (**TikTok, Douyin, Facebook Reels, YouTube Shorts**).

Hệ thống hợp nhất toàn bộ quy trình bóc phụ đề $\rightarrow$ dịch sang tiếng Việt $\rightarrow$ kiểm duyệt & căn chỉnh thời gian $\rightarrow$ xuất bản Hardsub/Softsub vào **một giao diện Studio duy nhất**, giúp bạn xem trước phụ đề nhảy theo từng khung hình và giữ nguyên 100% âm thanh gốc của video (`-c:a copy`).

---

## ⚡ Tính Năng Nổi Bật

| Tính năng | Chi tiết kỹ thuật thực tế | Lợi ích |
| :--- | :--- | :--- |
| **Bóc Sub Ngoại Tuyến (Local STT)** | `faster-whisper` (`tiny`/`base`/`small`/`medium`) nạp từ `%APPDATA%\SubFlowAI\models\`, tự fallback `CUDA` $\rightarrow$ `CPU int8` khi thiếu `cublas64_12.dll`. | **100% Miễn phí**, chạy cục bộ không cần API Key, tự động phục hồi khi không có GPU. |
| **First-Run Onboarding Wizard** | Tự động bật khi chưa có model, tải từ HuggingFace (fallback `hf-mirror.com`), hỗ trợ HTTP `Range` resume. | Người dùng mới cài đặt xong có thể tải model `Base (~145 MB)` ngay trong app. |
| **Dịch Thuật Chống Chặn (3 Tầng)** | **Bracket-Tagged Batching** (25 câu/lô đánh số `[idx]`) + hậu kiểm `has_cjk()` + fallback `clients5` $\rightarrow$ `GTX` $\rightarrow$ `MyMemory` (và tùy chọn OpenAI `gpt-4o-mini`). | Tránh lỗi `HTTP 429` của Google, bảo toàn 100% timestamp và thứ tự câu. |
| **Tự Động Thích Ứng Phần Cứng** | Tự động phân tách: Render GPU `h264_nvenc` + AI CPU `int8` (hoặc CPU thuần `libx264 veryfast`). | Máy không card rời vẫn chạy ổn định; máy có GPU xuất video siêu tốc. |
| **Thực Thi Êm Ái (Zero CMD Popup)** | Mọi lời gọi `ffmpeg`, `ffprobe`, `nvidia-smi` dùng cờ `CREATE_NO_WINDOW`. | Không còn cửa sổ dòng lệnh đen nhấp nháy trên Windows. |
| **Interactive Live Subtitle Preview** | Video Player HTML5 đồng bộ với parser SRT qua `timeupdate`; tự nhận khung hình dọc `9:16` / ngang `16:9`. | Xem trước chuẩn xác cỡ chữ, màu sắc, vị trí `%` trước khi bấm nhúng. |
| **Bộ Thẻ Biên Tập (Cue Cards)** | `➕ Thêm` (tự lấp gap & tịnh tiến câu), `➕ Thêm ở đầu`, `✂️ Tách`, `🔗 Gộp`, `🗑️ Xóa`, chỉnh time `↑`/`↓` (`±0.1s`), Raw SRT & tải `.SRT`/`.VTT`. | Click thẻ nhảy mốc và **tạm dừng video** để soi khẩu hình chuẩn xác. |
| **Đo Lường & Hủy Tác Vụ Tức Thì** | Live metrics (FPS, Speed, ETA, quote thoại trực tiếp); nút `[✕ Hủy bỏ]` dừng ngầm & `proc.kill()` ngay lập tức. | Kiểm soát tiến trình theo thời gian thực, giải phóng CPU/GPU tức thì. |
| **Hàng Đợi & Lịch Sử Dự Án** | `BatchManager` xử lý nền + `History Drawer` lưu tối đa 50 dự án gần nhất + `Settings Center` 6 Tabs. | Xử lý nhiều video nối tiếp nhau và mở lại dự án cũ để chỉnh sửa nhanh. |

---

## 🏗️ Kiến Trúc Hệ Thống

```mermaid
flowchart TD
    subgraph Client ["Presentation Layer (PyWebView Desktop + ES6 Modules)"]
        UI_Upload["Tai len Video (Don le hoac Hang loat)"]
        UI_Preview["Live Preview: Video Player + Subtitle Overlay"]
        UI_Editor["Interactive Cue Cards (Sua time, Them, Tach, Gop, Xoa)"]
        UI_Result["Video Thanh Pham + Tai .SRT/.VTT + Mo thu muc"]
    end

    subgraph Server ["Backend Layer (FastAPI v2.1.0)"]
        API_Upload["POST /api/upload & /api/batch/upload"]
        WS["WebSocket /ws/process (2-Phase + Cancel)"]
        BM["BatchManager (asyncio.Queue + _render_lock)"]
    end

    subgraph Tasks ["Core Tasks Layer"]
        T_Extract["extract_task.py (FFmpeg 16kHz Mono MP3)"]
        T_STT["transcribe_task.py (faster-whisper + CUDA->CPU Fallback)"]
        T_Trans["translate_task.py (Bracket Batch 25 cues + 3-Tier Fallback)"]
        T_Burn["merge_task.py (FFmpeg Hardsub ASS + -c:a copy)"]
    end

    UI_Upload --> API_Upload --> WS & BM
    WS & BM --> T_Extract --> T_STT --> T_Trans
    T_Trans -- "80% ACTION_REQUIRED" --> UI_Preview & UI_Editor
    UI_Editor -- "RESUME_WITH_SCRIPT / Re-render" --> T_Burn
    T_Burn -- "100% final_video.mp4" --> UI_Result
```

---

## 📂 Cấu Trúc Thư Mục Chuẩn

```text
d:\DVRT/
├── backend/
│   ├── app.py                  # FastAPI v2.1.0 entrypoint, REST APIs, WebSocket & Static Mounts
│   ├── config.py               # Resolver đường dẫn dev/PyInstaller & tự thêm ffmpeg_bin vào PATH
│   ├── settings_manager.py     # Quản lý %APPDATA%\SubFlowAI\settings.json & chẩn đoán GPU/cuBLAS
│   ├── model_downloader.py     # Tải model Whisper offline (HuggingFace/hf-mirror, Range resume)
│   ├── batch_manager.py        # Hàng đợi Batch (asyncio.Queue) & khóa render (_render_lock)
│   ├── history_store.py        # Lưu trữ lịch sử dự án (history.json, tối đa 50 dự án)
│   ├── tasks/
│   │   ├── extract_task.py     # Trích xuất âm thanh MP3 16kHz bằng FFmpeg
│   │   ├── transcribe_task.py  # faster-whisper STT cục bộ, runtime CUDA->CPU fallback
│   │   ├── translate_task.py   # Dịch thuật Bracket-Tagged Batching + MyMemory/OpenAI fallback
│   │   └── merge_task.py       # Burn hardsub ASS, escape đường dẫn Windows & NVENC/libx264
│   └── workflows/
│       └── video_pipeline.py   # State Machine 2 pha (Phase 1 -> ACTION_REQUIRED -> Phase 2)
├── frontend/
│   ├── index.html              # Shell HTML chính, Navbar, Single/Batch Workspaces, Settings & Modals
│   ├── css/                    # tokens.css, utilities.css, studio.css, app.css (CSS cục bộ 100% offline, không CDN/Google Fonts)
│   ├── assets/                 # logo.svg, logo.png, logo.ico
│   └── js/
│       ├── app.js              # Entry script, điều phối DOM & các workspace
│       ├── pipeline.js         # WebSocket hai chiều, live metrics, Cancel & Re-render fallback
│       ├── editor.js           # Interactive Cue Cards, Raw SRT & xuất .SRT/.VTT
│       ├── player.js           # Đồng bộ Video Player & subtitle overlay WYSIWYG
│       ├── batch.js            # Upload hàng loạt & theo dõi trạng thái hàng đợi
│       ├── history.js          # Project History Drawer (trượt phải)
│       ├── settings.js         # Settings Center 6 Tabs & quản lý model AI
│       ├── wizard.js           # First-Run Onboarding Wizard tải model lần đầu
│       ├── ui_dialog.js        # Studio Error/Confirm Modals & Toast notifications
│       └── utils.js            # Parser/serializer SRT, WebVTT & chuyển đổi màu ASS BGR
├── .agents/skills/             # 5 skill nội bộ subflow-* + 3 community skills (frontend-design, test-driven-development, systematic-debugging)
├── docs/                       # Toàn bộ tài liệu kiến trúc, scope, bảo mật, flow & API
├── ffmpeg_bin/                 # FFmpeg & FFprobe bundled cho bản Desktop .EXE
├── outputs/                    # Thư mục đầu ra cục bộ mặc định trên môi trường dev
├── AGENTS.md                   # Quy tắc làm việc cốt lõi cho AI coding agents trong repo
├── main_desktop.py             # Entrypoint Desktop Native Window (PyWebView EdgeChromium)
├── SubFlowAI.spec              # Cấu hình PyInstaller (--onedir windowed)
├── installer.iss               # Kịch bản Inno Setup 6 tạo bộ cài SubFlowAI_Setup_v2.1.exe
├── build_app.bat               # Script đóng gói 2 bước PyInstaller + Inno Setup
├── run.bat / run.ps1           # Script khởi chạy Web Mode (uvicorn cổng 8000)
├── requirements.txt            # Thư viện Python phụ thuộc
├── .env.example                # Mẫu biến môi trường tùy chọn cho dev
├── CONTRIBUTING.md             # Hướng dẫn đóng góp mã nguồn
├── LICENSE                     # Giấy phép MIT License
└── README.md                   # Tài liệu hướng dẫn chính
```

---

## 🛠️ Hướng Dẫn Cài Đặt

### 1. Yêu Cầu Tiên Quyết
- **Chế độ Desktop Native (`main_desktop.py` / `.exe`)**: **Windows 10/11 (64-bit)** có sẵn **Microsoft Edge WebView2 Runtime** (ứng dụng tự kiểm tra khi khởi chạy).
- **Chế độ Web Browser (`uvicorn`)**: Windows 10/11, macOS, hoặc Linux.
- **Python**: Phiên bản `>= 3.10` (khuyên dùng Python 3.11).
- **FFmpeg**: Có sẵn trong `ffmpeg_bin/` hoặc trong biến môi trường `PATH` (`winget install Gyan.FFmpeg`).

### 2. Thiết Lập Môi Trường & Thư Viện
```powershell
cd d:\DVRT
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## 🚀 Khởi Chạy Ứng Dụng

### Chế độ 1: Ứng Dụng Desktop Cục Bộ (Native Window — Khuyên Dùng)
```powershell
.\venv\Scripts\python.exe main_desktop.py
```
*Hệ thống tự xin hệ điều hành cấp một cổng loopback trống (`127.0.0.1:0`), khởi chạy FastAPI trên luồng nền và mở ngay cửa sổ ứng dụng PyWebView (`1420x920`).*

### Chế độ 2: Trình Duyệt Web (Dev / Đa nền tảng)
- **Windows CMD**: Nhấp đúp `run.bat`
- **PowerShell**: `.\run.ps1`
- **Lệnh trực tiếp**:
  ```powershell
  .\venv\Scripts\uvicorn.exe backend.app:app --host 0.0.0.0 --port 8000 --reload
  ```
  Truy cập trình duyệt tại: `http://localhost:8000`

---

## 🔄 Quy Trình Vận Hành (Human-in-the-Loop)

1. **Bóc Tách & Dịch Tự Động (Phase 1)**:
   - Tải video lên $\rightarrow$ Tách âm thanh (`5%`) $\rightarrow$ Bóc phụ đề AI cục bộ (`15%–59%`) $\rightarrow$ Dịch sang tiếng Việt theo lô (`60%–79%`) $\rightarrow$ Dừng ở `80%` (`ACTION_REQUIRED`).
2. **Xem Trước & Hiệu Đính (Interactive Cue Cards)**:
   - Click vào thẻ câu để nhảy video và tự tạm dừng; chỉnh thời gian `±0.1s` bằng phím `↑`/`↓`; sử dụng `➕ Thêm`, `✂️ Tách`, `🔗 Gộp`, `🗑️ Xóa`, hoặc chuyển sang Raw SRT.
   - Tùy biến hiển thị WYSIWYG: **Màu chữ** (mặc định `#FFFF00`), **Cỡ chữ** (`14px–36px`, mặc định `20px`), **Lề đáy** (`4%–35%`, mặc định `8%`).
   - Có thể tải ngay phụ đề mềm `.SRT` / `.VTT` hoặc bấm **"🎬 Xác nhận & Nhúng phụ đề vào Video"**.
3. **Nhúng Hardsub & Xuất Bản (Phase 2: `80%–99%` $\rightarrow$ `100%`)**:
   - FFmpeg burn phụ đề giữ nguyên 100% âm thanh gốc (`-c:a copy`), hiển thị FPS/Speed/ETA thực tế và cho phép **"↩ Quay lại chỉnh sửa"** để nhúng lại ngay lập tức.

---

## 📦 Đóng Gói Thành Ứng Dụng Desktop Windows

- **Đóng gói tự động**: Chạy `build_app.bat` (gồm Bước 1: PyInstaller `SubFlowAI.spec` $\rightarrow$ `dist\SubFlowAI\SubFlowAI.exe`, và Bước 2: Inno Setup `installer.iss` $\rightarrow$ `dist_installer\SubFlowAI_Setup_v2.1.exe`).
- **Hành vi bản `.EXE`**: Khi chạy `SubFlowAI.exe`, ứng dụng khởi chạy server cục bộ và **mở cửa sổ Desktop độc lập bằng Edge WebView2** (không mở trình duyệt web, không hiện cửa sổ CMD).

---

## 📚 Hệ Thống Tài Liệu Dự Án

| Tài liệu | Nội dung trọng tâm |
| :--- | :--- |
| 🎯 [Phạm vi & MVP (`SCOPE_AND_MVP.md`)](docs/SCOPE_AND_MVP.md) | Định nghĩa bài toán, phạm vi MVP v2.1, tính năng đã cắt bỏ & lộ trình `v2.1.1` / `v2.2`. |
| 🏗️ [Kiến trúc Phân lớp & Module (`ARCHITECTURE.md`)](docs/ARCHITECTURE.md) | Sơ đồ 5 tầng, cấu trúc thư mục/module, FSM, engine dịch & cuBLAS fallback. |
| 🛡️ [Phân quyền, Bảo mật & Cấu hình (`SECURITY_AND_CONFIG.md`)](docs/SECURITY_AND_CONFIG.md) | Đặc quyền Windows, bảo mật khóa API/đường dẫn, 3 chế độ môi trường & schema `settings.json`. |
| 🧭 [User Flow & Wireframe (`USER_FLOW_AND_WIREFRAME.md`)](docs/USER_FLOW_AND_WIREFRAME.md) | 6 luồng người dùng Mermaid & wireframe giao diện các màn hình chính. |
| 🔌 [Đặc tả API & WebSocket (`API_REFERENCE.md`)](docs/API_REFERENCE.md) | Tài liệu 16 REST endpoints & thông điệp WebSocket `/ws/process`. |
| 🤝 [Hướng dẫn Đóng góp (`CONTRIBUTING.md`)](CONTRIBUTING.md) | Quy chuẩn Git branch, Conventional Commits & dựng môi trường dev. |

---

## 🛡️ Giấy Phép

Phát hành theo giấy phép **MIT License** — xem chi tiết tại tệp [LICENSE](LICENSE). Copyright © 2026 **SubFlow AI Studio**.
