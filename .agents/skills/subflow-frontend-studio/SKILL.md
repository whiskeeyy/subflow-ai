---
name: subflow-frontend-studio
description: >-
  Guidelines for SubFlow AI Studio frontend (Vanilla ES6 modules, Tailwind styling,
  interactive Cue Cards, live video overlay sync, HTML escaping, and Studio modals).
  Use when modifying frontend/index.html, frontend/css/app.css, or frontend/js/*.js.
---

# SubFlow Frontend Studio Guidelines

## Quy chuẩn kiến trúc & UX
1. **Zero-Build ES6 Modules**:
   - Giữ cấu trúc module tách biệt trong `frontend/js/` (`app.js`, `pipeline.js`, `editor.js`, `player.js`, `batch.js`, `history.js`, `settings.js`, `wizard.js`, `ui_dialog.js`, `utils.js`).
   - Tăng tham số cache-buster (`?v=...`) trong `frontend/index.html` mỗi khi chỉnh sửa tệp CSS hoặc JS tĩnh.

2. **Tương thích Offline cho Desktop (`PyWebView`)**:
   - Tránh phụ thuộc cứng vào CDN ngoài (`cdn.tailwindcss.com`, Google Fonts) cho bản phát hành Desktop; ưu tiên stylesheet/font cục bộ trong `frontend/css/` và `frontend/assets/` để giao diện không vỡ khi mất mạng.

3. **An toàn DOM & Xử lý lỗi `fetch()` (Bắt buộc)**:
   - Luôn thoát ký tự HTML (`&`, `<`, `>`, `"`, `'`) trước khi chèn văn bản phụ đề, tên file hoặc log vào `innerHTML` (tránh vỡ `<textarea>` khi phụ đề chứa `</textarea>` và phòng DOM XSS).
   - Mọi lệnh `fetch()` ghi dữ liệu (như `/api/batch/task/{id}/save-srt`, `/api/settings`) phải kiểm tra `if (!res.ok)` và hiển thị lỗi qua Studio Modal/Toast trước khi đi tiếp.

4. **Hộp thoại Studio & Live Preview**:
   - Tuyệt đối không dùng `window.alert()` hay `window.confirm()`; dùng `showErrorModal`, `showConfirmModal`, `showToast` trong `frontend/js/ui_dialog.js`.
   - Khi cập nhật kết quả render xong, luôn gán biến đường dẫn thư mục cho nút *"Mở thư mục"* (`#btnOpenFolder`).
   - Giữ tỷ lệ `%` lề đáy và cỡ chữ đồng nhất giữa `#subOverlay` và tham số `play_res_y` gửi xuống backend.

## Kiểm chứng
- Mở `frontend/index.html` kiểm tra khớp ID phần tử giữa HTML và các file `frontend/js/*.js`, không còn hàm `alert(`/`confirm(` trực tiếp trong `frontend/js/`.
