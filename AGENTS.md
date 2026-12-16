# SubFlow AI — Workspace Rules (`AGENTS.md`)

Tài liệu quy tắc cốt lõi áp dụng mặc định cho mọi agent khi làm việc trong repository `d:\DVRT`.

## 1. Quy tắc Đóng gói & Phát hành (Bắt buộc)
- **KHÔNG tự ý chạy đóng gói**: Tuyệt đối không chạy `pyinstaller`, `ISCC.exe`, hoặc `build_app.bat` trừ khi người dùng yêu cầu trực tiếp trong lượt hội thoại hiện tại.
- **Bảo vệ Secret**: Không bao giờ thêm `.env` vào `datas` của `SubFlowAI.spec`. Khi hướng dẫn người dùng hoặc kiểm tra build, phải bảo đảm `.env` nằm ngoài gói phân phối.

## 2. Chống Tính năng Ảo & Đồng bộ Tài liệu
- Mọi tùy chọn, nút bấm hoặc trường cấu hình trên `frontend/` phải có logic xử lý thật ở `backend/`. Không tạo UI hoặc trường JSON "giữ chỗ" chưa có xử lý thực tế.
- Khi thay đổi REST endpoint, WebSocket payload, schema `settings.json`, hoặc kiến trúc module, phải cập nhật đồng bộ bộ tài liệu trong `docs/`:
  - `docs/SCOPE_AND_MVP.md`
  - `docs/ARCHITECTURE.md`
  - `docs/SECURITY_AND_CONFIG.md`
  - `docs/USER_FLOW_AND_WIREFRAME.md`
  - `docs/API_REFERENCE.md`

## 3. Quy chuẩn Windows, Subprocess & Sandbox
- Shell mặc định là **Windows PowerShell 5.1**: dùng dấu `;` để nối lệnh (không dùng `&&` hoặc `||`), dùng `d:\DVRT\venv\Scripts\python.exe` để chạy kiểm thử.
- Mọi lời gọi tiến trình con trên Windows (`ffmpeg`, `ffprobe`, `nvidia-smi`, `powershell`) trong `backend/` phải dùng danh sách tham số (`shell=False`) và truyền cờ `subprocess.CREATE_NO_WINDOW`.
- **Cô lập dữ liệu khi chạy kiểm tra**: Khi import `backend.app` hoặc `backend.settings_manager` trong môi trường kiểm thử/sandbox, phải gán `APPDATA` sang thư mục tạm để tránh đụng hoặc gặp lỗi quyền truy cập `%APPDATA%\SubFlowAI`.

## 4. Quy chuẩn Git
- Chia nhỏ thay đổi thành các commit độc lập, rõ nghĩa theo chuẩn Conventional Commits (`feat`, `fix`, `refactor`, `docs`, `chore`, `test`).
- Chỉ `git push` hoặc tạo/cập nhật Git tag khi người dùng yêu cầu.

## 5. Bản đồ Workspace Skills (`.agents/skills/`)
Nạp đúng skill chuyên biệt trước khi thực hiện tác vụ thuộc phạm vi tương ứng:
- `subflow-ffmpeg-windows`: Tách audio, burn hardsub ASS, codec `.mp4`/`.mkv`/`.mov`, NVENC/libx264 fallback, đường dẫn Windows.
- `subflow-fastapi-pytest`: REST APIs, WebSocket `/ws/process`, `BatchManager`, `SettingsManager`, `HistoryStore`, viết & chạy `pytest`.
- `subflow-subtitle-translation`: `faster-whisper`, cuBLAS/CPU fallback, `model_downloader`, dịch Bracket-Tagged Batching & `has_cjk()`.
- `subflow-frontend-studio`: `frontend/index.html`, ES6 modules (`frontend/js/*.js`), Cue Cards, live preview, Tailwind offline, Studio Modals.
- `subflow-release-guard`: Kiểm tra sẵn sàng phát hành (`scripts/preflight_check.py`), đồng bộ version, `SubFlowAI.spec` & `installer.iss`.

### Community skills (vendored, xem `.agents/skills/THIRD_PARTY_SKILLS.md`)
- `frontend-design`: Dùng cùng `subflow-frontend-studio` khi thiết kế/tinh chỉnh UI.
- `test-driven-development`: Dùng cùng `subflow-fastapi-pytest` khi sửa bug hoặc thêm tính năng backend.
- `systematic-debugging`: Dùng khi điều tra lỗi khó (WebSocket, `BatchManager`, FFmpeg subprocess, Whisper).
