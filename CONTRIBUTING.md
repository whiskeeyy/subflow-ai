# Hướng Dẫn Đóng Góp (Contributing Guide)

Cảm ơn bạn đã quan tâm đến việc phát triển **SubFlow AI**! Chúng tôi hoan nghênh mọi đóng góp giúp cải thiện công cụ tự động hóa phụ đề cục bộ này.

---

## 📌 Quy Trình Đóng Góp

1. **Fork** repository này về tài khoản GitHub của bạn.
2. Tạo nhánh mới (`git checkout -b feature/tinh-nang-moi` hoặc `fix/sua-loi`).
3. Thực hiện các chỉnh sửa, kiểm tra kỹ lưỡng các module:
   - **Backend**: FastAPI, WebSocket `/ws/process`, `faster-whisper`, FFmpeg filter (`backend/tasks/`)
   - **Frontend**: ES Modules trong `frontend/js/`, giao diện Tailwind CSS (`frontend/index.html`)
4. Viết commit message rõ ràng theo chuẩn [Conventional Commits](https://www.conventionalcommits.org/):
   - `feat(editor): thêm tùy chọn căn lề phụ đề`
   - `fix(translate): xử lý fallback khi gặp HTTP 429`
   - `docs: cập nhật tài liệu kiến trúc và API`
5. Push nhánh lên fork của bạn (`git push origin feature/tinh-nang-moi`).
6. Tạo một **Pull Request (PR)** mới với mô tả chi tiết về các thay đổi.

---

## 💻 Chuẩn Bị Môi Trường Phát Triển

1. **Clone repository**:
   ```powershell
   git clone https://github.com/whiskeeyy/subflow-ai.git
   cd subflow-ai
   ```

2. **Cài đặt môi trường ảo**:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1   # PowerShell (hoặc .\venv\Scripts\activate.bat trên CMD)
   pip install -r requirements.txt
   ```

3. **Cài đặt FFmpeg**:
   - Đảm bảo `ffmpeg.exe` và `ffprobe.exe` đã có trong `PATH` hệ thống hoặc đặt sẵn trong thư mục `ffmpeg_bin/`.

4. **Khởi chạy ứng dụng phát triển**:
   - **Chế độ Desktop Native (PyWebView)**:
     ```powershell
     .\venv\Scripts\python.exe main_desktop.py
     ```
   - **Chế độ Web Server (Auto-reload)**:
     ```powershell
     .\venv\Scripts\uvicorn.exe backend.app:app --host 0.0.0.0 --port 8000 --reload
     ```

5. **Kiểm tra đóng gói (Chỉ khi chuẩn bị phát hành)**:
   - Cần cài thêm `pyinstaller` trong `venv` và `Inno Setup 6` nếu chạy `build_app.bat`.

---

## 🛡️ Báo Cáo Sự Cố & Yêu Cầu Tính Năng

Nếu bạn phát hiện lỗi hoặc có đề xuất cải tiến:
- Mở một **Issue** trên GitHub theo các mẫu tại `.github/ISSUE_TEMPLATE/`.
- Đính kèm thông tin hệ điều hành, phiên bản Python, GPU/CPU và log hiển thị trong Console nếu có.
