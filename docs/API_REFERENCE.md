# SubFlow AI — Đặc Tả Giao Thức API & WebSocket (API Reference)

Tài liệu này cung cấp chi tiết toàn bộ các điểm cuối **REST API** và giao thức **WebSocket thời gian thực** khớp với mã nguồn `backend/app.py` (v2.2.0).

---

## 1. REST Endpoints

### 1.1. Upload Video Đơn Lẻ
Tiếp nhận tệp video từ máy tính của người dùng và lưu trữ vào thư mục tác vụ mới (`video_goc.mp4`), đồng thời ghi nhận vào `history.json`.

- **URL**: `/api/upload`
- **Phương thức**: `POST`
- **Content-Type**: `multipart/form-data`
- **Tham số Request**:
  - `file`: Tệp video cục bộ.
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "task_id": "task_a1b2c3d4",
    "video_path": "D:\\DVRT\\outputs\\task_a1b2c3d4\\video_goc.mp4",
    "filename": "video_sample.mp4"
  }
  ```

---

### 1.2. Upload Video Hàng Loạt (Batch Upload)
Tiếp nhận nhiều tệp video cùng lúc và tự động đưa vào hàng đợi xử lý bóc tách & dịch thuật AI tuần tự (`BatchManager`).

- **URL**: `/api/batch/upload`
- **Phương thức**: `POST`
- **Content-Type**: `multipart/form-data`
- **Tham số Request**:
  - `files`: Danh sách các tệp video.
  - `run_options` *(tùy chọn, Form field dạng chuỗi JSON)*: Ghi đè cấu hình tạm thời cho riêng lần chạy này (không ghi đè `settings.json`). Hỗ trợ các khóa tùy chọn: `whisper_model` (`tiny|base|small|medium|large-v1|large-v2|large-v3`), `language` (`zh|auto`), `translation_engine` (`google_gtx|openai`). Trả lỗi `400 Bad Request` nếu JSON lỗi hoặc giá trị không hợp lệ.
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "enqueued_count": 2,
    "tasks": [
      {
        "task_id": "task_1a2b3c4d",
        "filename": "video_01.mp4",
        "status": "pending",
        "percent": 0,
        "message": "Đang xếp hàng chờ xử lý AI...",
        "video_url": "/outputs/task_1a2b3c4d/video_goc.mp4",
        "srt_url": null,
        "final_video_url": null,
        "error": null
      }
    ]
  }
  ```

---

### 1.3. Lấy Trạng Thái Hàng Đợi (Batch Status)
Truy vấn trạng thái và tiến độ xử lý của toàn bộ các video trong hàng đợi.

- **URL**: `/api/batch/status`
- **Phương thức**: `GET`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  [
    {
      "task_id": "task_1a2b3c4d",
      "filename": "video_01.mp4",
      "status": "waiting_review",
      "percent": 80,
      "message": "Đã dịch xong. Chờ duyệt kịch bản!",
      "video_url": "/outputs/task_1a2b3c4d/video_goc.mp4",
      "srt_url": "/outputs/task_1a2b3c4d/sub_viet.srt",
      "final_video_url": null,
      "error": null
    },
    {
      "task_id": "task_2e3f4g5h",
      "filename": "video_02.mp4",
      "status": "rendering",
      "percent": 88,
      "message": "Đang nhúng phụ đề: 42% (155.2 FPS)",
      "video_url": "/outputs/task_2e3f4g5h/video_goc.mp4",
      "srt_url": "/outputs/task_2e3f4g5h/sub_viet.srt",
      "final_video_url": null,
      "error": null
    }
  ]
  ```

*(Giá trị hợp lệ của `status`: `"pending" | "processing" | "waiting_review" | "rendering" | "done" | "cancelled" | "error"`).*

---

### 1.3b. Hủy Tác Vụ Trong Hàng Đợi (Batch Cancel)
Hủy một tác vụ đang ở trạng thái `pending`, `processing` hoặc `rendering` trong `BatchManager`. Nếu đang chạy FFmpeg render sẽ gọi `kill()` tiến trình con ngay lập tức và giữ nguyên trạng thái `"cancelled"` (không bị ghi đè sang `waiting_review` hay `error`).

- **URL**: `/api/batch/task/{task_id}/cancel`
- **Phương thức**: `POST`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "task_id": "task_1a2b3c4d",
    "cancelled": true,
    "message": "Đã hủy tác vụ hàng loạt theo yêu cầu."
  }
  ```

---

### 1.4. Lấy Chi Tiết Kịch Bản Tác Vụ
Nạp nội dung phụ đề SRT và URL video của một tác vụ trong hàng đợi (hoặc từ Lịch sử) để hiển thị lên trình biên tập.

- **URL**: `/api/batch/task/{task_id}`
- **Phương thức**: `GET`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "task": {
      "task_id": "task_1a2b3c4d",
      "filename": "video_01.mp4",
      "status": "waiting_review",
      "percent": 80
    },
    "srt_content": "1\n00:00:00,000 --> 00:00:01,200\nTên tôi là YT\n\n...",
    "video_url": "/outputs/task_1a2b3c4d/video_goc.mp4",
    "final_video_url": null
  }
  ```

---

### 1.5. Lưu Kịch Bản Đã Hiệu Đính (Batch)
Lưu nội dung phụ đề đã chỉnh sửa vào `sub_viet.srt` của tác vụ trong hàng đợi.

- **URL**: `/api/batch/task/{task_id}/save-srt`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**:
  ```json
  {
    "srt_content": "1\n00:00:00,000 --> 00:00:01,200\nNội dung đã chỉnh sửa..."
  }
  ```
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message": "Đã lưu phụ đề thành công."
  }
  ```
*(Ghi chú kỹ thuật: `BatchManager.update_task_srt()` lấy đường dẫn động từ `settings_manager.get_output_dir()` và xác thực `task_id` bằng `Path.is_relative_to()` để chống path traversal).*

---

### 1.6. Kích Hoạt Nhúng Phụ Đề Đơn Lẻ (Non-blocking Batch Render)
Khởi chạy tiến trình FFmpeg nhúng phụ đề cho một video trong hàng đợi dưới dạng `asyncio.create_task` chạy ngầm không chặn phản hồi HTTP.

- **URL**: `/api/batch/render-task`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**:
  ```json
  {
    "task_id": "task_1a2b3c4d",
    "sub_style": {
      "color_bgr": "&H0000FFFF&",
      "font_size": 20,
      "margin_v": 86,
      "play_res_y": 1080
    }
  }
  ```
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message": "Đã bắt đầu nhúng phụ đề vào video.",
    "task": {
      "task_id": "task_1a2b3c4d",
      "status": "rendering",
      "percent": 80,
      "message": "Đang chuẩn bị nhúng phụ đề..."
    }
  }
  ```

---

### 1.7. Kích Hoạt Nhúng Hàng Loạt (Batch Render All)
Nhúng phụ đề **tuần tự qua `_render_lock`** cho toàn bộ các video đang ở trạng thái `waiting_review`. Endpoint này đợi tới khi các video được xử lý xong mới trả phản hồi.

- **URL**: `/api/batch/render-all`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**:
  ```json
  {
    "sub_style": {
      "color_bgr": "&H0000FFFF&",
      "font_size": 20,
      "margin_v": 86,
      "play_res_y": 1080
    }
  }
  ```
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "rendered_count": 2,
    "tasks": [ ... ]
  }
  ```

---

### 1.8. Nhúng Lại Phụ Đề Nhanh (REST Fallback Re-render)
Dùng để nhúng lại phụ đề sau khi chỉnh sửa trên Editor mà không chạy lại Phase 1 (tách audio / Whisper / dịch). Tự động được frontend gọi khi WebSocket đã đóng hoặc khi mở lại dự án từ Lịch sử.

- **URL**: `/api/re-render`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**:
  ```json
  {
    "task_id": "task_a1b2c3d4",
    "edited_srt": "1\n00:00:00,000 --> 00:00:01,200\nNội dung mới...",
    "sub_style": {
      "color_bgr": "&H0000FFFF&",
      "font_size": 22,
      "margin_v": 86,
      "font_name": "Arial Black",
      "play_res_y": 1080
    }
  }
  ```
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "SUCCESS",
    "task_id": "task_a1b2c3d4",
    "video_url": "/outputs/task_a1b2c3d4/final_video.mp4",
    "output_dir": "D:\\DVRT\\outputs\\task_a1b2c3d4",
    "message": "Cập nhật và nhúng lại phụ đề vào video thành công!"
  }
  ```

---

### 1.9. Lịch Sử Dự Án (Project History)
Lấy danh sách tối đa **50 dự án gần nhất** từ `history.json` để hiển thị trên History Drawer. Endpoint tự động đối chiếu với các tác vụ đang chạy thực tế trên Single (`active_pipelines`) và Batch (`batch_manager.get_active_task_ids()`):
- Các mục đang có `status: "processing"` nhưng không còn chạy thực tế sẽ được trả về dưới trạng thái `"status": "interrupted"` (`"Bị gián đoạn"`).
- Mỗi mục trả về bổ sung cờ `"is_active": bool` và `"has_srt": bool` (cho phép mở nút *Chỉnh sửa* khi `done || has_srt`).

- **URL**: `/api/history`
- **Phương thức**: `GET`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  [
    {
      "task_id": "task_1a2b3c4d",
      "filename": "video_sample.mp4",
      "status": "done",
      "is_active": false,
      "has_srt": true,
      "created_date": "2026-12-20",
      "date": "Hôm nay",
      "time": "14:32",
      "video_url": "/outputs/task_1a2b3c4d/video_goc.mp4",
      "srt_url": "/outputs/task_1a2b3c4d/sub_viet.srt",
      "final_video_url": "/outputs/task_1a2b3c4d/final_video.mp4"
    }
  ]
  ```

---

### 1.9b. Xóa Dự Án Khỏi Lịch Sử (Delete History Item)
Xóa một dự án khỏi `history.json`, hỗ trợ tùy chọn xóa luôn thư mục video & phụ đề trên ổ đĩa.
- **Bảo vệ an toàn**: Kiểm tra chặt chẽ `task_id` theo biểu thức chính quy `^task_[A-Za-z0-9_-]+$`, xác thực chống path traversal bằng `Path.is_relative_to()` và kiểm tra `task_dir.is_dir()` trước khi xóa (trả `400 Bad Request` nếu `task_id` không hợp lệ, `404 Not Found` nếu không tồn tại, và `409 Conflict` nếu gặp `PermissionError` do tệp đang bị khóa trên Windows sau khi thử lại).
- Nếu tác vụ đang chạy, hệ thống tự động hủy tác vụ trước khi xóa.
- Khi `delete_files=false`: ghi `task_id` vào tệp tombstone `outputs_dir/.history_dismissed.json` để cơ chế auto-discovery không khôi phục lại mục đã xóa.
- Khi `delete_files=true`: xóa an toàn thư mục tác vụ trên ổ đĩa qua `shutil.rmtree()` (có retry ngắn cho Windows).

- **URL**: `/api/history/{task_id}`
- **Phương thức**: `DELETE`
- **Query Parameters**:
  - `delete_files`: `true | false` (mặc định `false`).
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "deleted",
    "task_id": "task_1a2b3c4d",
    "delete_files": true,
    "message": "Đã xóa dự án khỏi lịch sử."
  }
  ```

---

### 1.10. Mở Thư Mục Cục Bộ
Mở trình quản lý tệp gốc của hệ điều hành (Windows Explorer, macOS Finder, Linux `xdg-open`) tại thư mục xuất. Đường dẫn mục tiêu được chuẩn hóa và xác thực bằng `target.is_relative_to(base_outputs)` (với `base_outputs = settings_manager.get_output_dir().resolve()`); trả lỗi `400` nếu nằm ngoài thư mục xuất hoặc không tồn tại.

- **URL**: `/api/open-folder`
- **Phương thức**: `GET`
- **Query Parameters**:
  - `path`: Đường dẫn tuyệt đối đến thư mục cần mở.
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message": "Đã mở thư mục: D:\\DVRT\\outputs\\task_1a2b3c4d"
  }
  ```

---

### 1.11. Lấy Cấu Hình & Chẩn Đoán Phần Cứng
Truy vấn toàn bộ cấu hình hiện tại kết hợp kết quả tự động chẩn đoán GPU NVIDIA, VRAM, khả năng nạp `cublas64` DLL, encoder NVENC và danh sách model đã tải.

- **URL**: `/api/settings`
- **Phương thức**: `GET`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "settings": {
      "storage": {
        "output_dir": "D:\\DVRT\\outputs",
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
        "glossary": {
          "大佬": "cao thủ"
        }
      },
      "subtitle_preset": {
        "color_bgr": "&H0000FFFF&",
        "font_size": 20,
        "margin_v": 140,
        "font_name": "Arial Black"
      }
    },
    "diagnostics": {
      "has_nvidia_gpu": true,
      "gpu_name": "NVIDIA GeForce RTX 3050",
      "vram_gb": 6.0,
      "cuda_usable": true,
      "has_nvenc": true,
      "resolved_device": "cuda",
      "resolved_encoder": "h264_nvenc",
      "installed_models": ["base"],
      "has_openai_key": false
    }
  }
  ```

---

### 1.12. Cập Nhật Cấu Hình Hệ Thống
Lưu cấu hình vào `%APPDATA%\SubFlowAI\settings.json` theo cơ chế nguyên tử (atomic write), đồng thời kiểm tra quyền ghi của thư mục xuất mới.

- **URL**: `/api/settings`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Body**: Đối tượng JSON cấu hình từng phần hoặc toàn bộ.
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message": "Đã lưu cài đặt thành công.",
    "settings": { ... }
  }
  ```

---

### 1.13. Mở Hộp Thoại Chọn Thư Mục Windows (Browse Folder)
Mở Windows Shell Folder Picker qua PowerShell (`CREATE_NO_WINDOW`, timeout 60s) để người dùng chọn thư mục lưu trữ.

- **URL**: `/api/settings/browse-folder`
- **Phương thức**: `POST`
- **Phản hồi thành công (`200 OK`)**:
  - Khi chọn thành công: `{ "path": "D:\\MyVideos\\ExportSubFlow" }`
  - Khi người dùng bấm Hủy hoặc quá thời gian: `{ "path": null }`

---

### 1.14. Khôi Phục Cài Đặt Gốc (Reset Settings)
Đặt lại toàn bộ cấu hình về giá trị mặc định trong `DEFAULT_SETTINGS`.

- **URL**: `/api/settings/reset`
- **Phương thức**: `POST`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "message": "Đã khôi phục cài đặt gốc.",
    "settings": { ... }
  }
  ```

---

### 1.15. Quản Lý Mô Hình AI Cục Bộ (Offline Models API)

#### A. Danh Sách Mô Hình (`GET /api/models`)
Trả về catalog 4 mô hình Faster-Whisper (`tiny`, `base`, `small`, `medium`) kèm trạng thái cài đặt trên `%APPDATA%\SubFlowAI\models\`.
```json
[
  {
    "id": "base",
    "name": "Base (Cân bằng, ~145 MB) ⭐ Khuyên dùng",
    "desc": "Tốc độ nhanh, độ chính xác tốt cho hội thoại phổ thông. Tối ưu cho đa số video.",
    "size_mb": 145.3,
    "vram_req": "1.5 GB VRAM / CPU",
    "installed": true,
    "path": "C:\\Users\\admin\\AppData\\Roaming\\SubFlowAI\\models\\whisper-base",
    "is_default": true
  }
]
```

#### B. Kích Hoạt Tải Mô Hình Ngầm (`POST /api/models/download`)
Bắt đầu tải mô hình từ HuggingFace (fallback `hf-mirror.com`) trên daemon thread.
- **Request Body**: `{ "model_id": "base" }`
- **Phản hồi (`200 OK`)**: `{ "status": "started", "model_id": "base" }` (hoặc `"already_downloading"`, trả lỗi `409` nếu đang tải mô hình khác).

#### C. Lấy Tiến Độ Tải (`GET /api/models/progress`)
- **Phản hồi (`200 OK`)**:
  ```json
  {
    "model_id": "base",
    "status": "DOWNLOADING",
    "percent": 45.2,
    "downloaded_mb": 65.7,
    "total_mb": 145.3,
    "speed_mbps": 4.8,
    "eta_seconds": 16,
    "error": null
  }
  ```
  *(Giá trị hợp lệ của `status`: `"IDLE" | "DOWNLOADING" | "COMPLETED" | "FAILED"`)*

#### D. Xóa Mô Hình Khỏi Ổ Đĩa (`DELETE /api/models/{model_id}`)
- **Query Params**: `?force=true` (bắt buộc nếu xóa model đang đặt làm mặc định).
- **Phản hồi (`200 OK`)**: `{ "status": "deleted", "model_id": "base" }`

---

### 1.16. Hủy Tác Vụ Tức Thì Hợp Nhất (Unified Instant Cancel)
Gửi tín hiệu dừng ngay lập tức cho tác vụ đang chạy trên **Single pipeline** (`active_pipelines`) hoặc **Batch queue** (`BatchManager`), đồng thời cập nhật trạng thái trong `history.json` sang `"cancelled"`.

- **URL**: `/api/pipeline/cancel`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**: `{ "task_id": "task_a1b2c3d4" }`
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "task_id": "task_a1b2c3d4",
    "cancelled": true,
    "source": "single",
    "message": "Đã gửi tín hiệu hủy tác vụ."
  }
  ```
*(Giá trị hợp lệ của `source`: `"single" | "batch" | "none"`).*

---

### 1.16b. Dịch Lại Phụ Đề Toàn Bộ Hoặc Theo Câu (Retranslate SRT)
Dịch lại toàn bộ kịch bản (`mode="all"`) hoặc các câu cụ thể (`mode="cues"`) trực tiếp từ Studio Editor mà không cần chạy lại Whisper. Giữ nguyên 100% mốc thời gian gốc, ưu tiên đối chiếu ngữ cảnh từ `sub_chinese.srt` theo timestamp overlap (fallback theo chỉ số câu, rồi fallback văn bản hiện tại), áp dụng Glossary & hậu xử lý tiếng Việt v2.2, và lưu đè vào `sub_viet.srt`.

- **URL**: `/api/tasks/{task_id}/retranslate`
- **Phương thức**: `POST`
- **Content-Type**: `application/json`
- **Request Body**:
  ```json
  {
    "mode": "cues",
    "cue_indices": [2, 5],
    "current_srt": "1\n00:00:00,000 --> 00:00:01,200\n...",
    "engine": "google_gtx",
    "glossary": {
      "大佬": "cao thủ"
    }
  }
  ```
  *(Lưu ý: `cue_indices` là **bắt buộc** và phải là danh sách số nguyên 1-based không rỗng (`int >= 1`) khi `mode="cues"`; các trường `current_srt`, `engine`, `glossary` là tùy chọn).*
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "status": "success",
    "task_id": "task_a1b2c3d4",
    "mode": "cues",
    "retranslated_indices": [2, 5],
    "srt_content": "1\n00:00:00,000 --> 00:00:01,200\n...",
    "cjk_remaining": 0,
    "total_cues": 42,
    "engine_used": "google_gtx",
    "fallback_used": false,
    "message": "Đã dịch lại 2/42 câu phụ đề thành công."
  }
  ```
  *(Trong đó `engine_used` cho biết engine thực tế được sử dụng (`"google_gtx"` hoặc `"openai"`), `fallback_used` là `true` nếu yêu cầu `openai` nhưng thiếu API Key nên tự chuyển về `google_gtx`; mẫu `message` theo định dạng `"Đã dịch lại {n}/{total} câu phụ đề thành công."`).*

---

### 1.17. Phục Vụ Tệp Xuất Động (Dynamic Outputs Serving)
Phục vụ các tệp video/phụ đề trong thư mục xuất (`video_goc.mp4`, `sub_viet.srt`, `final_video.mp4`, ...) động qua FastAPI `FileResponse` thay cho static mount cố định:

- **URL**: `/outputs/{task_id}/{file_path:path}`
- **Phương thức**: `GET`
- **Hành vi**:
  - Đọc đường dẫn gốc động từ `settings_manager.get_output_dir()`, phản ánh ngay lập tức khi người dùng thay đổi `output_dir` trong phiên chạy mà không cần khởi động lại server.
  - Hỗ trợ `HTTP Range` (`206 Partial Content`) cho trình phát video `<video>` tua mượt.
  - Xác thực chống path traversal bằng `Path.is_relative_to()`: trả `403 Forbidden` nếu đường dẫn vượt ra ngoài thư mục xuất, và `404 Not Found` nếu tệp không tồn tại.
- **Lưu ý Cache tài nguyên Frontend (`/js/` & `/css/`)**: Middleware của `backend/app.py` tự động gắn header `Cache-Control: no-cache` cho mọi phản hồi dưới `/js/` và `/css/` nhằm tránh trình duyệt/WebView2 giữ bản cache cũ của các ES module khi cập nhật phiên bản Desktop.

---

## 2. Giao Thức WebSocket (`/ws/process`)

Quy trình xử lý tương tác thời gian thực (Human-in-the-Loop) cho luồng video đơn lẻ.

- **URL**: `ws://<host>:<port>/ws/process`

```text
Client                                      Server
  │                                           │
  ├─── 1. Kết nối & Gửi Init Payload ────────►│
  │    { "task_id": "task_..." }              │
  │                                           ├─── Tách audio (5%) -> Whisper (15-59%) -> Dịch (60-79%)
  │◄── 2. Phát PROGRESS (5% -> 79%) ──────────┤    (live_text, step, metrics)
  │                                           │
  │◄── 3. Phát ACTION_REQUIRED (80%) ─────────┤ (Tạm dừng chờ người dùng hiệu đính)
  │    { action: "EDIT_SCRIPT", srt_content } │
  │                                           │
  │─── [Tuỳ chọn: Gửi { "action": "CANCEL" }]►│ ──► Dừng ngay + proc.kill()
  │◄── Phát CANCELLED ────────────────────────┤
  │                                           │
  ├─── 4. Gửi RESUME_WITH_SCRIPT ────────────►│
  │    { edited_srt, sub_style }              │
  │                                           ├─── FFmpeg Burn Hardsub (80% -> 99%)
  │◄── 5. Phát PROGRESS (80% -> 99%) ─────────┤    (render_percent, speed, fps, eta_seconds)
  │                                           │
  │◄── 6. Phát SUCCESS (100%) ────────────────┤
  │    { video_url, files, relative_paths }   ▼
```

### 2.1. Thông Điệp từ Client gửi lên Server

#### A. Khởi tạo quy trình (Init)
```json
{
  "task_id": "task_a1b2c3d4",
  "run_options": {
    "whisper_model": "small",
    "language": "zh",
    "translation_engine": "google_gtx"
  }
}
```
*(Trường `run_options` là tùy chọn — chỉ áp dụng ghi đè cho lần chạy hiện tại và không làm thay đổi `settings.json`).*

#### B. Xác nhận & Nhúng Phụ Đề (Resume With Script)
```json
{
  "action": "RESUME_WITH_SCRIPT",
  "task_id": "task_a1b2c3d4",
  "edited_srt": "1\n00:00:00,000 --> 00:00:01,200\nTên tôi là YT\n\n...",
  "sub_style": {
    "color_bgr": "&H0000FFFF&",
    "font_size": 20,
    "margin_v": 86,
    "font_name": "Arial Black",
    "play_res_y": 1080
  }
}
```
- Trường `task_id` (tùy chọn) giúp ràng buộc phiên WebSocket với đúng tác vụ đang hiển thị trên Editor:
  - **Backend (`backend/app.py`)**: Nếu client gửi `task_id` khác với `task_id` của phiên WebSocket hiện tại, server phát thông điệp `{"status": "ERROR", ...}` và bỏ qua `run_phase_2()`.
  - **Frontend (`frontend/js/pipeline.js`)**: Theo dõi `socketTaskId` theo kết nối WebSocket đang mở; chỉ gửi `RESUME_WITH_SCRIPT` kèm `task_id` khi `socket.readyState === WebSocket.OPEN && socketTaskId === currentTaskId`, ngược lại (ví dụ khi mở lại dự án từ Lịch sử) sẽ tự động fallback sang `POST /api/re-render`.

#### C. Hủy tác vụ đang chạy (Cancel)
```json
{ "action": "CANCEL" }
```

### 2.2. Thông Điệp từ Server phát xuống Client

#### A. Tiến độ chi tiết theo thời gian thực (`PROGRESS`)
Có 4 giá trị `step`: `"EXTRACT_AUDIO"` (5%), `"TRANSCRIBE"` (15–59%), `"TRANSLATE"` (60–79%), `"BURN_SUB"` (80–99%).

- **Ví dụ khi đang `TRANSCRIBE`**:
  ```json
  {
    "status": "PROGRESS",
    "percent": 33,
    "step": "TRANSCRIBE",
    "message": "[Whisper AI] Đang nhận diện: 00:18 / 00:45 (40%)",
    "live_text": "Tôi nghĩ món này rất ngon...",
    "metrics": {
      "time": "00:18 / 00:45",
      "current_sec": 18.2,
      "total_sec": 45.0,
      "ratio_percent": 40
    }
  }
  ```
- **Ví dụ khi đang `TRANSLATE`**:
  ```json
  {
    "status": "PROGRESS",
    "percent": 70,
    "step": "TRANSLATE",
    "message": "[Dịch thuật AI] Đang dịch câu 45/86 (52%)...",
    "metrics": {
      "completed_cues": 45,
      "total_cues": 86,
      "ratio_percent": 52
    }
  }
  ```
- **Ví dụ khi đang `BURN_SUB`**:
  ```json
  {
    "status": "PROGRESS",
    "percent": 89,
    "step": "BURN_SUB",
    "message": "[FFmpeg] Đang nhúng phụ đề: 48% (164.5 FPS • Tốc độ 3.8x) • Còn lại ~4s",
    "metrics": {
      "render_percent": 48,
      "speed": "3.8x",
      "fps": "164.5",
      "eta_seconds": 4.0
    }
  }
  ```

#### B. Hủy thành công (`CANCELLED`)
```json
{
  "status": "CANCELLED",
  "message": "Đã hủy tiến trình theo yêu cầu người dùng."
}
```

#### C. Yêu cầu duyệt kịch bản (`ACTION_REQUIRED`)
```json
{
  "status": "ACTION_REQUIRED",
  "action": "EDIT_SCRIPT",
  "task_id": "task_a1b2c3d4",
  "srt_content": "1\n00:00:00,000 --> 00:00:01,200\nTên tôi là YT\n\n...",
  "video_url": "/outputs/task_a1b2c3d4/video_goc.mp4",
  "duration": 45.0,
  "message": "Kịch bản phụ đề tiếng Việt đã sẵn sàng! Bạn có thể xem trước video và tùy chỉnh phụ đề trực tiếp."
}
```

#### D. Hoàn tất tác vụ (`SUCCESS`)
```json
{
  "status": "SUCCESS",
  "task_id": "task_a1b2c3d4",
  "output_dir": "D:\\DVRT\\outputs\\task_a1b2c3d4",
  "files": {
    "video_goc": "D:\\DVRT\\outputs\\task_a1b2c3d4\\video_goc.mp4",
    "sub_viet": "D:\\DVRT\\outputs\\task_a1b2c3d4\\sub_viet.srt",
    "final_video": "D:\\DVRT\\outputs\\task_a1b2c3d4\\final_video.mp4"
  },
  "relative_paths": {
    "final_video": "/outputs/task_a1b2c3d4/final_video.mp4",
    "video": "/outputs/task_a1b2c3d4/video_goc.mp4",
    "sub_viet": "/outputs/task_a1b2c3d4/sub_viet.srt"
  },
  "video_url": "/outputs/task_a1b2c3d4/final_video.mp4",
  "message": "Nhúng phụ đề vào video hoàn tất thành công! Đã giữ nguyên 100% âm thanh gốc."
}
```

#### E. Thông báo lỗi & cảnh báo (`ERROR` / `WARNING`)
```json
{ "status": "ERROR", "message": "Mô tả chi tiết lỗi xử lý..." }
```
```json
{ "status": "WARNING", "message": "Hành động không xác định: ..." }
```
