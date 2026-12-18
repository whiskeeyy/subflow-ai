---
name: subflow-ffmpeg-windows
description: >-
  Enforces safe Windows FFmpeg/FFprobe subprocess execution, ASS subtitle styling,
  lavfi path handling, audio codec compatibility, and GPU NVENC to libx264 fallback.
  Use when modifying backend/tasks/extract_task.py, backend/tasks/merge_task.py,
  or FFmpeg orchestration in backend/workflows/video_pipeline.py.
---

# SubFlow FFmpeg & Windows Subprocess Guidelines

## Quy trình bắt buộc
1. **Tìm binary & Chạy ngầm (Zero CMD Popup)**:
   - Luôn lấy đường dẫn qua `find_ffmpeg()` (ưu tiên `ffmpeg_bin/`).
   - Luôn truyền danh sách đối số (`shell=False`) kèm `creationflags=subprocess.CREATE_NO_WINDOW` trên `sys.platform == "win32"`.
   - Đọc `stderr` với `encoding="utf-8", errors="replace"` để không vỡ `UnicodeDecodeError` trên Windows.

2. **An toàn đường dẫn `lavfi` (`subtitles` filter)**:
   - Bộ lọc `subtitles=filename='...'` của FFmpeg dễ lỗi nếu đường dẫn Windows chứa `'`, `[`, `]`, `,`, `;`.
   - Ưu tiên đặt `cwd=str(task_dir)` trong `subprocess.Popen` và truyền đường dẫn tương đối `filename='sub_viet.srt'` (hoặc escape đầy đủ ký tự đặc biệt của `lavfi` nếu bắt buộc dùng đường dẫn tuyệt đối).

3. **ASS Styling & Màu sắc**:
   - Quy đổi màu Web Hex `#RRGGBB` sang ASS Little-Endian `&H00BBGGRR&` qua `hex_rgb_to_ass_bgr()`.
   - Đồng bộ `PlayResY` và `MarginV` theo kích thước video để hiển thị khớp với `#subOverlay` trên Editor.

4. **Tương thích Container MP4 (`.mkv` / `.mov` / `.mp4`)**:
   - Chỉ dùng `-c:a copy` khi stream âm thanh gốc tương thích MP4 (`aac`, `mp3`, `ac3`/`eac3` tùy thiết bị). Nếu phát hiện codec không mux được sang MP4 (`pcm_*`, `opus`, `vorbis`), chuyển âm thanh sang `-c:a aac -b:a 192k`.

5. **Encoder Fallback & Instant Cancel**:
   - Giữ cơ chế thử `h264_nvenc -preset p4 -cq 23` (khi được bật/tự động hỗ trợ) và tự động fallback sang `libx264 -preset veryfast -crf 22` nếu NVENC lỗi.
   - Luôn gọi callback `on_process_started(proc)` để `VideoRepurposePipeline.cancel()` có thể `proc.kill()` ngay lập tức.

## Kiểm chứng
```powershell
d:\DVRT\ffmpeg_bin\ffmpeg.exe -version
d:\DVRT\venv\Scripts\python.exe -c "from backend.tasks.merge_task import hex_rgb_to_ass_bgr; assert hex_rgb_to_ass_bgr('#FFFF00') == '&H0000FFFF&'; print('FFMPEG HELPERS OK')"
```
