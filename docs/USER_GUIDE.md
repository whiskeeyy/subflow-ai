# SubFlow AI — Hướng Dẫn Cài Đặt, Sử Dụng & Đóng Gói (`USER_GUIDE.md`)

Tài liệu hướng dẫn đầy đủ từ thiết lập môi trường phát triển trên Windows, chạy thử, sử dụng các tính năng Studio, kiểm thử tự động cho đến đóng gói bản `.exe` / bộ cài đặt cho **SubFlow AI Desktop**.

> **Lưu ý cú pháp Shell**: Mọi lệnh mẫu trong tài liệu này tuân thủ **Windows PowerShell 5.1** (dùng dấu `;` để nối lệnh, không dùng `&&` hay `||`).

---

## 1. Tổng Quan & Yêu Cầu Hệ Thống

### 1.1. Yêu cầu phần cứng & phần mềm
| Thành phần | Yêu cầu tối thiểu / Khuyến nghị | Ghi chú |
| :--- | :--- | :--- |
| **Hệ điều hành** | Windows 10 / Windows 11 (64-bit) | Ứng dụng Desktop gốc dùng PyWebView |
| **WebView2 Runtime** | Microsoft Edge WebView2 Runtime | Có sẵn trên Windows 11; Windows 10 cần cài nếu thiếu |
| **Python (Dev Mode)** | Python 3.10+ (**khuyên dùng 3.11**) | Không cần khi chạy bản đóng gói `.exe` |
| **FFmpeg & FFprobe** | `ffmpeg.exe` + `ffprobe.exe` | Đặt trong `ffmpeg_bin/` hoặc cài vào `PATH` (`winget install Gyan.FFmpeg`) |
| **GPU NVIDIA (Tùy chọn)** | CUDA + `cublas64_12.dll`/`cublas64_11.dll` + `h264_nvenc` | Nếu không có GPU hoặc thiếu DLL, app tự động fallback sang `CPU (int8)` và `libx264` |

### 1.2. Vị trí lưu trữ dữ liệu trên Windows
- **Cấu hình & Mô hình AI**: `%APPDATA%\SubFlowAI\`
  - `settings.json`: Cấu hình lưu trữ, AI, phần cứng, dịch thuật và style phụ đề.
  - `models\whisper-<id>\`: Các mô hình `faster-whisper` tải ngoại tuyến (`tiny`, `base`, `small`, `medium`).
- **Thư mục xuất Video mặc định**: `%USERPROFILE%\Videos\SubFlowAI\`
  - Mỗi tác vụ nằm trong thư mục con `task_<uuid8>\` gồm `video_goc.mp4`, `sub_chinese.srt`, `sub_viet.srt`, `final_video.mp4`.
  - Lịch sử dự án (`history.json`) được đọc/ghi động theo thư mục `output_dir` hiện hành.

---

## 2. Lệnh Cài Đặt Môi Trường Phát Triển (PowerShell 5.1)

### Bước 1: Clone mã nguồn & tạo môi trường ảo
```powershell
git clone <repository-url> DVRT; cd DVRT
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### Bước 2: Cài đặt thư viện Python
```powershell
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\pip.exe install -r requirements.txt
```

### Bước 3: Chuẩn bị FFmpeg & FFprobe
SubFlow AI ưu tiên tìm `ffmpeg.exe` và `ffprobe.exe` trong thư mục `ffmpeg_bin/` tại gốc dự án trước khi tìm trong `PATH`:
```powershell
# Nếu máy chưa có FFmpeg, có thể cài nhanh qua winget:
winget install Gyan.FFmpeg

# Kiểm tra FFmpeg/FFprobe đã sẵn sàng trong PATH:
ffmpeg -version; ffprobe -version
```
Nếu muốn đóng gói bản `.exe` độc lập, hãy copy `ffmpeg.exe` và `ffprobe.exe` vào thư mục `d:\DVRT\ffmpeg_bin\`.

### Bước 4: Cấu hình OpenAI API Key (Tùy chọn)
SubFlow AI chạy **miễn phí 100%** với `faster-whisper` offline + Google Translate 3 tầng. Nếu bạn muốn dùng thêm **OpenAI GPT-4o mini**:
- **Cách khuyên dùng**: Mở mục **Cài đặt → Dịch thuật** trong ứng dụng và nhập API Key (`sk-...`). Khóa được lưu cục bộ tại `%APPDATA%\SubFlowAI\settings.json` và **được ưu tiên cao hơn** biến `OPENAI_API_KEY` trong `.env`.
- **Môi trường Dev**: Có thể tạo tệp `.env` từ `.env.example` (`OPENAI_API_KEY=sk-...`) làm khóa dự phòng.

> **Cảnh báo bảo mật**: Tuyệt đối không commit tệp `.env` lên Git và không thêm `.env` vào `SubFlowAI.spec` khi đóng gói.

---

## 3. Cách Chạy Thử Ứng Dụng & Kiểm Thử Tự Động

### 3.1. Chạy Desktop Native (Khuyên dùng)
Khởi chạy cửa sổ Desktop gốc (`1420×920`), tự động cấp phát cổng loopback động trên `127.0.0.1`:
```powershell
.\venv\Scripts\python.exe main_desktop.py
```

### 3.2. Chạy Web Server Dev (cổng `8000`)
Dùng một trong các cách sau rồi mở trình duyệt tại `http://localhost:8000`:
```powershell
# Cách 1: Script PowerShell
.\run.ps1

# Cách 2: Script Batch
.\run.bat

# Cách 3: Chạy trực tiếp Uvicorn với hot-reload
.\venv\Scripts\uvicorn.exe backend.app:app --host 0.0.0.0 --port 8000 --reload
```

### 3.3. Chạy Kiểm Thử Tự Động & Pre-flight Check
```powershell
# Chạy toàn bộ 29 unit/integration tests (cô lập APPDATA & output_dir)
.\venv\Scripts\python.exe -m pytest tests/ -v

# Chạy kiểm tra sẵn sàng phát hành (mục tiêu: 0 FAIL, 0 WARN)
.\venv\Scripts\python.exe .agents\skills\subflow-release-guard\scripts\preflight_check.py
```

---

## 4. Hướng Dẫn Sử Dụng Ứng Dụng

### 4.1. Khởi chạy lần đầu (First-Run Onboarding Wizard)
- Khi máy chưa có mô hình Whisper nào trong `%APPDATA%\SubFlowAI\models\`, **First-Run Onboarding Wizard** sẽ tự động hiện lên.
- Chọn tải mô hình **Base (~145 MB, khuyên dùng)** ngay trong ứng dụng. Trình tải hỗ trợ nối tiếp tải dở (**HTTP Range resume**) và tự động chuyển sang **`hf-mirror.com`** nếu kết nối HuggingFace chậm/lỗi.

### 4.2. Luồng Video Đơn Lẻ (2-Phase Human-in-the-Loop)
1. **Upload Video**: Kéo/thả hoặc chọn tệp `.mp4`, `.mkv`, `.mov` từ máy tính.
2. **Phase 1 — Xử lý AI Tự động (0% → 80%)**:
   - FFmpeg trích xuất âm thanh `16kHz Mono MP3`.
   - `faster-whisper` nhận diện giọng nói (hỗ trợ tiếng Trung `zh` hoặc tự nhận diện `auto`).
   - Dịch phụ đề tiếng Việt qua engine 3 tầng miễn phí (`clients5.google.com` → `googleapis GTX` → `MyMemory`) hoặc OpenAI GPT-4o mini.
3. **Interactive Subtitle Studio (Tạm dừng duyệt ở 80%)**:
   - **Live Video Overlay**: Xem trước phụ đề khớp từng khung hình ngay trên trình phát video.
   - **Cue Cards**: Click thẻ câu để nhảy video tới đúng mốc và tự tạm dừng; chỉnh mốc thời gian `±0.1s` (bấm nút hoặc phím mũi tên `↑`/`↓`); hỗ trợ **Thêm** (tự lấp khoảng trống), **Tách**, **Gộp**, **Xóa**.
   - **Raw SRT & Xuất mềm**: Chuyển đổi sang chế độ **Raw SRT** khi cần sửa nhanh, hoặc xuất tệp `.SRT` / `.VTT`.
   - **Tùy biến WYSIWYG**: Chỉnh màu chữ (Hex / ASS BGR), cỡ chữ (`14px–36px`), lề đáy (`4%–35%`).
4. **Phase 2 — Nhúng Phụ Đề Cứng (80% → 100%)**:
   - Bấm **Nhúng phụ đề vào video**: FFmpeg chạy với `h264_nvenc` (nếu có GPU) hoặc tự fallback `libx264`.
   - **Âm thanh tối ưu**: Giữ nguyên âm thanh gốc (`-c:a copy`) với codec tương thích MP4; nếu video nguồn (`.mkv`/`.mov`) dùng codec không tương thích MP4 như `opus` hoặc `pcm_s16le`, hệ thống tự động chuyển mã sang **AAC 192k**.
5. **Hoàn tất & Điều khiển nhanh**:
   - Bấm **Mở thư mục** để mở Windows Explorer ngay tại thư mục chứa `final_video.mp4`.
   - Có thể quay lại chỉnh sửa & **Re-render nhanh** (không cần chạy lại Phase 1) hoặc bấm **Hủy bỏ** tức thì ở bất kỳ bước nào.

### 4.3. Hàng Đợi Nhiều Video (Batch Queue)
- Chuyển sang tab **Xử lý hàng loạt**, chọn nhiều video cùng lúc để đưa vào hàng đợi nền tuần tự (`BatchManager`).
- Theo dõi tiến độ từng video (`pending` → `processing` → `waiting_review` → `rendering` → `done`).
- Click vào từng video ở trạng thái `waiting_review` để duyệt/chỉnh sửa SRT trên Studio, sau đó chọn **Render video này** (non-blocking) hoặc **Render tất cả**.

### 4.4. Lịch Sử Dự Án & Trung Tâm Cài Đặt
- **History Drawer**: Mở ngăn kéo bên phải (`360px`) để tìm kiếm và mở lại tối đa **50 dự án gần nhất** (hỗ trợ đóng nhanh bằng phím `Escape`).
- **Trung tâm Cài đặt (6 Tabs)**: Quản lý thư mục xuất (`output_dir`), tự dọn file audio tạm, chọn/tải/xóa model AI, chẩn đoán phần cứng GPU/cuBLAS/NVENC, chọn engine dịch thuật & API key, và lưu preset kiểu chữ mặc định.

---

## 5. Cách Đóng Gói & Sử Dụng Bản `.exe`

### 5.1. Chuẩn bị trước khi đóng gói
1. Chạy pre-flight check và đảm bảo đạt **`0 FAIL, 0 WARN`**:
   ```powershell
   .\venv\Scripts\python.exe .agents\skills\subflow-release-guard\scripts\preflight_check.py
   ```
2. Xác nhận tệp `.env` **không** nằm trong `datas` của `SubFlowAI.spec`.
3. Xác nhận có đủ `ffmpeg_bin\ffmpeg.exe` và `ffmpeg_bin\ffprobe.exe`.
4. Cài đặt **PyInstaller** trong `venv` và **Inno Setup 6** (`ISCC.exe`) trên Windows:
   ```powershell
   .\venv\Scripts\pip.exe install pyinstaller
   ```

### 5.2. Đóng gói bản Desktop & Bộ cài đặt

**Cách 1 — Đóng gói 1-Click (`build_app.bat`)**:
```powershell
.\build_app.bat
```
Kết quả đầu ra:
- Bản Portable: `dist\SubFlowAI\SubFlowAI.exe`
- Bộ cài đặt Windows: `dist_installer\SubFlowAI_Setup_v2.1.1.exe`

**Cách 2 — Đóng gói thủ công từng bước (PowerShell 5.1)**:
```powershell
# Bước 1: Build gói PyInstaller (--onedir)
.\venv\Scripts\pyinstaller.exe --clean SubFlowAI.spec --noconfirm

# Bước 2: Tạo bộ cài đặt Windows bằng Inno Setup 6
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
```

### 5.3. Cách sử dụng bản đóng gói
- **Bản Portable (`dist\SubFlowAI\SubFlowAI.exe`)**: Chạy trực tiếp `SubFlowAI.exe`. **Lưu ý**: Giữ nguyên toàn bộ thư mục `dist\SubFlowAI\` (bao gồm `_internal\`), không tách rời file `.exe` ra chỗ khác.
- **Bản Installer (`dist_installer\SubFlowAI_Setup_v2.1.1.exe`)**: Chạy với quyền Administrator để cài vào `C:\Program Files\SubFlow AI`. Khi cài đè hoặc gỡ cài đặt, toàn bộ cấu hình/model (`%APPDATA%\SubFlowAI`) và video đã xuất (`%USERPROFILE%\Videos\SubFlowAI`) đều được **bảo toàn**.

---

## 6. Xử Lý Sự Cố Thường Gặp (Troubleshooting)

| Sự cố | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| **Không mở được cửa sổ Desktop / báo thiếu WebView2** | Windows 10 chưa cài Microsoft Edge WebView2 Runtime | Tải và cài đặt *Microsoft Edge WebView2 Runtime (Evergreen Standalone Installer)* từ trang chủ Microsoft, sau đó mở lại app. |
| **Có GPU NVIDIA nhưng Whisper vẫn chạy CPU** | Thiếu thư viện `cublas64_12.dll` / `cublas64_11.dll` trong môi trường | Ứng dụng đã tự động fallback sang `CPU (int8)` để không bị crash, đồng thời vẫn dùng `h264_nvenc` cho FFmpeg render. Kiểm tra chi tiết trong **Cài đặt → Phần cứng**. |
| **Windows SmartScreen cảnh báo khi mở `.exe`** | Bản build nội bộ chưa ký chứng chỉ số (Code Signing Certificate) | Nhấn **More info (Thông tin thêm)** → **Run anyway (Vẫn chạy)**. |
| **Đổi thư mục xuất video (`output_dir`) trong phiên chạy** | Muốn lưu video sang ổ đĩa khác ngay lập tức | Đổi đường dẫn trong **Cài đặt → Lưu trữ** và bấm **Lưu**. Endpoint `/outputs` và `HistoryStore` cập nhật động ngay lập tức, **không cần khởi động lại ứng dụng**. |
