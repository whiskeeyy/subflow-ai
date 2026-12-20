# SubFlow AI — Phân Quyền, Bảo Mật Cơ Bản & Cấu Hình Môi Trường

Tài liệu này quy định mô hình phân quyền trên máy tính cục bộ, các biện pháp bảo mật cơ bản khi phát triển/đóng gói, và chi tiết cấu hình môi trường vận hành của **SubFlow AI (v2.2 Desktop)**.

> **Giao diện offline**: Frontend không gọi CDN nào (đã bỏ `cdn.tailwindcss.com` và Google Fonts); toàn bộ CSS nằm trong `frontend/css/`, font dùng font hệ thống Windows.

---

## 1. Phân Quyền & Mô Hình Tin Cậy (Permissions & Trust Model)

### 1.1. Đặc thù Ứng dụng Cục bộ (Local Single-User Desktop)
- **Không có hệ thống xác thực tài khoản / RBAC phía server**: SubFlow AI chạy hoàn toàn cục bộ trên máy cá nhân của người dùng (`127.0.0.1`), không lưu trữ dữ liệu nhiều người dùng trên cloud.
- **Ranh giới mạng (Network Binding)**:
  - Ở **Desktop Mode** (`main_desktop.py`): Máy chủ FastAPI/Uvicorn chỉ bind vào loopback nội bộ **`127.0.0.1`** với cổng ngẫu nhiên do hệ điều hành cấp phát (`socket.bind(("127.0.0.1", 0))`). Không mở cổng ra mạng LAN/Internet.
  - Ở **Dev Web Mode** (`run.bat` / `run.ps1`): Chạy `uvicorn --host 0.0.0.0 --port 8000` phục vụ phát triển và kiểm thử trên trình duyệt nội bộ.

### 1.2. Phân Tách Đặc Quyền Hệ Điều Hành (Windows Privileges)
| Giai đoạn | Quyền thực thi | Vị trí ghi dữ liệu | Ghi chú |
| :--- | :--- | :--- | :--- |
| **Cài đặt (`SubFlowAI_Setup_v2.1.exe`)** | `PrivilegesRequired=admin` (`installer.iss`) | `{autopf}\SubFlow AI` (`C:\Program Files\SubFlow AI`) | Chỉ cần quyền Admin khi cài/gỡ phần mềm vào `Program Files`. `installer.iss` đã bỏ xóa `{app}\*` trong `[UninstallDelete]` nên dữ liệu cấu hình/model (`%APPDATA%\SubFlowAI`) và video đã xuất (`%USERPROFILE%\Videos\SubFlowAI`) được giữ nguyên khi cài đè hoặc gỡ cài đặt. |
| **Vận hành (`SubFlowAI.exe`)** | Standard User (Không cần Admin) | `%APPDATA%\SubFlowAI\` (`settings.json`, `models\`) | Mọi dữ liệu cấu hình và mô hình AI đều ghi trong vùng hồ sơ người dùng. |
| **Thư mục xuất Video (`output_dir`)** | Quyền ghi của User hiện tại | Mặc định `%USERPROFILE%\Videos\SubFlowAI` (có thể đổi trong Settings Tab Lưu trữ) | `DEFAULT_OUTPUTS_DIR` tách biệt khỏi thư mục cài đặt để tránh lỗi `Access Denied` khi chạy trong `Program Files`. Nếu hệ thống hạn chế quyền tạo thư mục (`OSError`), `SettingsManager.get_output_dir()` tự động fallback về `settings_file.parent / "outputs"` rồi `PROJECT_ROOT / "outputs"`. |

---

## 2. Bảo Mật Cơ Bản (Basic Security Controls)

### 2.1. Quản Lý Bí Mật & API Key (Secret Hygiene)
1. **Không đóng gói `.env` vào bản phát hành**:
   - Tệp `.env` chứa khóa cá nhân được khai báo trong `.gitignore` để không bao giờ đẩy lên Git.
   - Cấu hình `SubFlowAI.spec` **không thu thập tệp `.env`** vào gói PyInstaller nhằm ngăn chặn rò rỉ khóa API khi phân phối file `.exe`.
   - Tài liệu `.env.example` chỉ lưu giá trị mẫu giữ chỗ (`your_openai_api_key_here`).
2. **Lưu trữ & Độ ưu tiên API Key phía người dùng**:
   - API Key (tùy chọn khi dùng OpenAI GPT-4o mini) do người dùng tự nhập trong Tab *Dịch thuật* được ẩn dưới input `type="password"` và lưu cục bộ tại `%APPDATA%\SubFlowAI\settings.json`.
   - Trong `backend/tasks/translate_task.py`, khóa `settings.translation.api_key` (sau khi `.strip()`) được **ưu tiên cao hơn** biến môi trường `OPENAI_API_KEY` trong `.env`.
   - Khóa chỉ được gửi qua HTTPS trực tiếp tới `api.openai.com` khi người dùng chọn engine `openai`.

### 2.2. Phòng Chống Path Traversal & Thực Thi Lệnh An Toàn
- **Kiểm soát đường dẫn bằng `Path.is_relative_to()`**:
  - `GET /api/open-folder`: `backend/app.py` chuẩn hóa `Path(path).resolve()` và xác thực `target.is_relative_to(base_outputs)` (với `base_outputs = settings_manager.get_output_dir().resolve()`) trước khi gọi `os.startfile()` / `open` / `xdg-open`.
  - `GET /outputs/{task_id}/{file_path:path}`: xác thực đường dẫn tệp sau khi `resolve()` phải nằm trong thư mục `output_dir` hiện hành bằng `is_relative_to()` (trả `403 Forbidden` nếu phát hiện path traversal, `404 Not Found` nếu tệp không tồn tại).
  - `BatchManager.update_task_srt()`: kiểm tra `task_dir.is_relative_to(outputs_root)` và `task_dir != outputs_root` để chặn `task_id` rỗng hoặc chứa ký tự leo thư mục (`..`).
  - `DELETE /api/history/{task_id}?delete_files=true|false`: kiểm tra chặt chẽ `task_id` khớp biểu thức chính quy `^task_[A-Za-z0-9_-]+$`, xác thực đường dẫn thư mục tác vụ bằng `Path.is_relative_to()` và `task_dir.is_dir()` trước khi xóa qua `shutil.rmtree()` (trả `400 Bad Request` nếu không an toàn, `409 Conflict` nếu tệp đang bị khóa trên Windows); khi `delete_files=false` chỉ ghi `task_id` vào tệp tombstone `outputs_dir/.history_dismissed.json`.
  - `POST /api/batch/upload` (`run_options`): kiểm tra định dạng JSON và whitelist giá trị hợp lệ (`whisper_model`, `language`, `translation_engine`), trả `400 Bad Request` nếu dữ liệu không hợp lệ.
- **Kiểm soát Cache Tài Nguyên Desktop (`/js/` & `/css/`)**:
  - Middleware trong `backend/app.py` tự động gắn header `Cache-Control: no-cache` cho mọi tệp dưới `/js/` và `/css/` nhằm ngăn WebView2/trình duyệt tải lẫn ES module cũ từ bộ nhớ đệm sau khi nâng cấp phiên bản ứng dụng.
- **Thực thi Subprocess không qua Shell (`shell=False`)**:
  - Toàn bộ tiến trình con (`ffmpeg`, `ffprobe`, `nvidia-smi`, `powershell.exe` hộp thoại chọn thư mục) được gọi bằng mảng đối số `list[str]` (không nối chuỗi shell) kèm cờ `subprocess.CREATE_NO_WINDOW` trên Windows.
- **Ghi tệp cấu hình nguyên tử (Atomic Write)**:
  - `SettingsManager.save_settings()` ghi ra tệp tạm `settings.json.tmp` trước khi dùng `os.replace()` thay thế `settings.json`, phòng tránh hỏng cấu hình khi mất điện hoặc tắt app đột ngột.

### 2.3. Trạng Thái Gia Cố Bảo Mật (`v2.2`)
- **Đã hoàn tất**:
  - Chặn path traversal bằng `Path.is_relative_to()` trên `/api/open-folder`, `/outputs/{task_id}/{file_path:path}`, `BatchManager.update_task_srt()`, và bảo vệ chặt chẽ `DELETE /api/history/{task_id}` bằng `^task_[A-Za-z0-9_-]+$` + `is_dir()` (kèm tombstone `.history_dismissed.json` và `409 Conflict` khi khóa tệp Windows).
  - Bổ sung middleware `Cache-Control: no-cache` cho `/js/` và `/css/` để tránh lỗi lệch phiên bản ES module khi nâng cấp Desktop.
  - Kiểm tra chặt chẽ `run_options` đầu vào trên `/api/batch/upload` và `/ws/process` (chỉ áp dụng per-run, không ghi đè `settings.json`).
  - Tách `DEFAULT_OUTPUTS_DIR` sang `%USERPROFILE%\Videos\SubFlowAI` (có fallback khi `OSError`) và bảo toàn dữ liệu người dùng khi gỡ cài đặt trong `installer.iss`.
  - Ưu tiên `settings.translation.api_key` (đã `.strip()`) hơn `OPENAI_API_KEY` trong `.env`.
  - Render DOM chống XSS (escape HTML / dùng `.textContent`, `.value`) trong `editor.js`, `batch.js`, `history.js`, `settings.js`, `ui_dialog.js`.
- **Còn mở cho đợt kế tiếp**:
  - Thu hẹp `CORSMiddleware(allow_origins=["*"])` trong `backend/app.py` về danh sách loopback `http://127.0.0.1:*` / `http://localhost:*` ở chế độ Desktop.

---

## 3. Môi Trường Vận Hành & Cấu Hình (Environment & Configuration)

### 3.1. So Sánh 3 Chế Độ Vận Hành
| Thuộc tính | Dev Web Mode (`run.bat` / `run.ps1`) | Dev Desktop Mode (`main_desktop.py`) | Packaged Desktop (`.exe` / Installer) |
| :--- | :--- | :--- | :--- |
| **Entrypoint** | `uvicorn backend.app:app` | `python main_desktop.py` | `SubFlowAI.exe` (PyInstaller `--onedir`) |
| **Giao diện hiển thị** | Trình duyệt Web (`http://localhost:8000`) | Cửa sổ PyWebView (Edge WebView2) | Cửa sổ PyWebView (Edge WebView2) |
| **Host & Port** | `0.0.0.0:8000` (có `--reload`) | `127.0.0.1:<OS ephemeral port>` | `127.0.0.1:<OS ephemeral port>` |
| **FFmpeg** | Tìm trong `ffmpeg_bin/` hoặc `PATH` | Tự động ưu tiên `ffmpeg_bin/` | Đóng gói sẵn bên trong `_internal/ffmpeg_bin/` |
| **Yêu cầu Runtime** | Python 3.10+, `venv`, FFmpeg | Windows 10/11 + Edge WebView2 Runtime | Windows 10/11 (64-bit) + Edge WebView2 Runtime |

### 3.2. Cấu Trúc Tệp Cấu Hình Chính (`%APPDATA%\SubFlowAI\settings.json`)

Khi thiếu tệp hoặc thiếu khóa, `SettingsManager` tự động hợp nhất với schema mặc định (`DEFAULT_SETTINGS`):

```json
{
  "storage": {
    "output_dir": "C:\\Users\\<User>\\Videos\\SubFlowAI",
    "auto_cleanup_audio": true
  },
  "ai": {
    "whisper_model": "base",
    "device": "auto",
    "language": "zh"
  },
  "hardware": {
    "encoder": "auto",
    "gpu_device_id": 0
  },
  "translation": {
    "engine": "google_gtx",
    "api_key": "",
    "glossary": {}
  },
  "subtitle_preset": {
    "color_bgr": "&H0000FFFF&",
    "font_size": 20,
    "margin_v": 140,
    "font_name": "Arial Black"
  }
}
```

#### Diễn giải các giá trị hợp lệ:
- `storage.auto_cleanup_audio`: `true` (khuyên dùng) sẽ xóa `audio_goc.mp3` ngay sau khi `faster-whisper` hoàn tất.
- `ai.whisper_model`: `"tiny"` | `"base"` (mặc định) | `"small"` | `"medium"`.
- `ai.device`: `"auto"` (ưu tiên CUDA nếu nạp được `cublas64`, ngược lại CPU `int8`) | `"cuda"` | `"cpu"`.
- `ai.language`: `"zh"` (mặc định tiếng Trung) | `"auto"` (tự nhận diện — truyền `None` cho Whisper).
- `hardware.encoder`: `"auto"` (ưu tiên `h264_nvenc` nếu phát hiện hỗ trợ, ngược lại `libx264`) | `"h264_nvenc"` | `"libx264"`.
- `translation.engine`: `"google_gtx"` (Engine miễn phí v2.2 gom ngữ cảnh + 3 tầng Google/MyMemory) | `"openai"` (`gpt-4o-mini`, yêu cầu `api_key` bắt đầu bằng `sk-`).
- `translation.glossary`: Từ điển ánh xạ `{ "từ_gốc": "từ_đích" }` (thay thế nguyên tử trong `SettingsManager._deep_merge`, cho phép xóa sạch hoặc cập nhật toàn bộ bảng thuật ngữ từ Settings Tab 4).
- `subtitle_preset`: Lưu kiểu chữ mặc định theo chuẩn ASS (`&H00BBGGRR&`).
- **Ghi đè theo phiên chạy (`run_options`)**: Các tham số tùy chọn `whisper_model`, `language`, `translation_engine` gửi từ Quick Run Bar qua `/ws/process` hoặc `/api/batch/upload` chỉ có hiệu lực cho tác vụ đó và **không bao giờ ghi đè** `settings.json`.

### 3.3. Biến Môi Trường Tùy Chọn (`.env`)
Tệp `.env` tại thư mục gốc là **tùy chọn** cho môi trường lập trình (không bắt buộc để chạy app):
- `OPENAI_API_KEY`: Khóa OpenAI dự phòng trên môi trường dev (chỉ dùng nếu engine là `openai` và `settings.translation.api_key` đang để trống).
- `HOST`, `PORT`, `DEBUG`: Biến cấu hình tham khảo trong `backend/config.py` (mặc định `0.0.0.0`, `8000`, `False`).
