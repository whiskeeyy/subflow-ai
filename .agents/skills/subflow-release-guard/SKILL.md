---
name: subflow-release-guard
description: >-
  Release readiness checklist and safety guardrails for PyInstaller, Inno Setup,
  desktop runtime, secret hygiene, and version consistency.
  Use ONLY when auditing release readiness, bumping versions, modifying SubFlowAI.spec,
  installer.iss, build_app.bat, or main_desktop.py, or packaging when explicitly requested.
---

# SubFlow Release Guard & Pre-flight Checklist

## Nguyên tắc tuyệt đối
- **CHỈ đóng gói (`build_app.bat`, `pyinstaller`, `ISCC.exe`) khi người dùng yêu cầu trực tiếp.** Nếu người dùng không yêu cầu đóng gói, chỉ chạy kiểm tra `scripts/preflight_check.py`.
- Không bao giờ để `SubFlowAI.spec` đóng gói tệp `.env` hoặc dữ liệu trong `outputs/` / `models/`.

## Quy trình kiểm tra trước khi phát hành (Pre-flight)
1. Chạy script kiểm tra tự động:
   ```powershell
   d:\DVRT\venv\Scripts\python.exe d:\DVRT\.agents\skills\subflow-release-guard\scripts\preflight_check.py
   ```
2. Xử lý toàn bộ mục `[FAIL]` trước khi đóng gói:
   - Không có `.env` trong `SubFlowAI.spec` và không còn hidden import hỏng.
   - `backend.app` và toàn bộ thư viện trong `requirements.txt` import thành công.
   - Không tồn tại dead code / tùy chọn ảo đã cắt bỏ (`tts_task`, `download_task`, `settingAutoCleanupSource`).
3. Rà soát các mục `[WARN]` (hạng mục hardening `v2.1.1`):
   - Khớp chuỗi phiên bản giữa `backend/app.py`, `installer.iss`, `frontend/index.html`, `README.md`.
   - Kiểm tra `DEFAULT_OUTPUTS_DIR` có an toàn quyền ghi (tránh ghi vào `C:\Program Files\SubFlow AI`).
   - Kiểm tra giao diện `frontend/index.html` đã loại bỏ phụ thuộc CDN bắt buộc khi offline hay chưa.
4. Nếu người dùng **đã yêu cầu rõ ràng** đóng gói release:
   - Chạy `build_app.bat` (hoặc `pyinstaller --clean SubFlowAI.spec --noconfirm` + `ISCC.exe installer.iss`).
   - Kiểm tra file đầu ra `dist_installer\SubFlowAI_Setup_v<version>.exe`.
