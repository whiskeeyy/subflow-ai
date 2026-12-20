# SubFlow AI — User Flows & Wireframe Giao Diện

Tài liệu trực quan hóa các luồng tương tác chính của người dùng (User Flows) và bản phác thảo bố cục màn hình thực tế (Wireframes) tương ứng với `frontend/index.html`.

---

## Phần 1: Các Luồng Người Dùng Chính (User Flows)

### Flow 1: Khởi chạy Lần đầu & Onboarding Wizard

```mermaid
flowchart TD
    Start["Mở SubFlowAI.exe / Web App"] --> CheckModels["GET /api/models & /api/settings"]
    CheckModels --> HasModel{"Đã có ít nhất 1 model Whisper?"}
    HasModel -- "Có" --> Ready["Cập nhật GPU Pill -> Vào thẳng Workspace"]
    HasModel -- "Chưa có" --> ShowWizard["Mở First-Run Wizard Modal"]
    ShowWizard --> Choice{"Người dùng chọn"}
    Choice -- "Tải Base (~145 MB)" --> Download["POST /api/models/download (model_id: base)"]
    Download --> Poll["Poll GET /api/models/progress (MB/s, %, ETA)"]
    Poll -- "COMPLETED" --> ReloadSettings["Reload Settings & Đóng Wizard"] --> Ready
    Poll -- "FAILED" --> ErrorModal["Hiện StudioErrorModal (Kiểm tra mạng/hf-mirror)"]
    Choice -- "Để sau" --> Ready
```

### Flow 2: Xử lý Video Đơn lẻ (2-Phase Human-in-the-Loop)

```mermaid
flowchart TD
    Upload["Kéo thả / Chọn video (.mp4, .mov, .mkv) + tùy chọn Quick Run Bar (run_options)"] --> PostUp["POST /api/upload -> Nhận task_id"]
    PostUp --> OpenWS["Mở WebSocket /ws/process & gửi {task_id, run_options?}"]
    OpenWS --> P1["Phase 1: Tách Audio (5%) -> Whisper STT (15-59%) -> Dịch Việt v2.2 (60-79%)"]
    P1 -- "Tạm dừng ở 80%" --> ActionReq["Nhận ACTION_REQUIRED {srt_content, video_url}"]
    ActionReq --> Studio["Mở Interactive Subtitle Editor + Studio Quality Bar (CJK/CPS) + Live Preview"]
    Studio --> Edit["Nghe/xem preview, nhảy lỗi CJK/CPS, Dịch lại câu/toàn bộ, sửa chữ/time ±0.1s, Thêm/Tách/Gộp/Xóa, chỉnh Màu/Cỡ chữ/Lề đáy"]
    Edit --> ExportOpt{"Tải file mềm hoặc Nhúng?"}
    ExportOpt -- "Tải .SRT / .VTT" --> SaveSoft["Tải trực tiếp tệp phụ đề về máy"]
    ExportOpt -- "Xác nhận & Nhúng" --> SendP2["Gửi RESUME_WITH_SCRIPT qua WS (hoặc fallback POST /api/re-render)"]
    SendP2 --> P2["Phase 2: FFmpeg Burn Hardsub (80-99% kèm FPS/Speed/ETA)"]
    P2 --> Success["Nhận SUCCESS (100%) -> Mở thẻ Kết quả"]
    Success --> PostAction{"Hành động tiếp theo"}
    PostAction -- "Quay lại chỉnh sửa" --> Studio
    PostAction -- "Tải video / Mở thư mục" --> Done["Hoàn tất xuất bản"]
```

### Flow 3: Hủy Tác Vụ Tức Thì & Tự Động Fallback Phần Cứng

```mermaid
flowchart LR
    Running["Đang chạy Phase 1 hoặc Phase 2"] --> UserCancel["Nhấn nút 'Hủy bỏ'"]
    UserCancel --> DualSignal["Gửi WS {action: CANCEL} + POST /api/pipeline/cancel"]
    DualSignal --> Kill["Đặt _cancelled=True & gọi _active_proc.kill() (FFmpeg)"]
    Kill --> Cancelled["Nhận CANCELLED -> Reset thanh tiến trình & mở khóa Upload"]

    Running --> CudaErr{"Thiếu cublas64 / Lỗi CUDA?"}
    CudaErr -- "Có" --> FallbackCPU["Tự động chuyển sang CPU (int8) hoặc libx264 -> Tiếp tục chạy không gián đoạn"]
```

### Flow 4: Hàng Đợi Xử Lý Nhiều Video (Batch Queue)

```mermaid
flowchart TD
    TabBatch["Chuyển Tab 'Hàng đợi'"] --> MultiDrop["Kéo thả 5-20 video (+ Quick Run Bar run_options) -> POST /api/batch/upload"]
    MultiDrop --> QueueRun["BatchManager chạy tuần tự Audio + Whisper + Dịch cho từng video"]
    QueueRun --> PollBatch["UI poll GET /api/batch/status hiển thị badge từng video (kèm nút Hủy)"]
    PollBatch --> CancelBatch["Bấm 'Hủy' -> POST /api/batch/task/{task_id}/cancel (giữ trạng thái cancelled)"]
    PollBatch --> PickVideo["Click 'Duyệt / Sửa sub' trên 1 video waiting_review"]
    PickVideo --> EditBatch["Mở Editor (có thể xem & sửa từng câu)"]
    EditBatch --> RenderOne["Bấm 'Nhúng' -> Lưu SRT + POST /api/batch/render-task (Non-blocking)"]
    RenderOne --> NextOrAll["Tiếp tục duyệt video khác trong lúc video trước đang render NGẦM"]
    PollBatch --> RenderAll["Hoặc bấm 'Nhúng hàng loạt' -> POST /api/batch/render-all"]
```

### Flow 5: Mở Lại Dự Án Từ Lịch Sử (History Drawer)

```mermaid
flowchart LR
    BtnHist["Bấm Tab 'Lịch sử'"] --> GetHist["GET /api/history (đối chiếu active -> gắn interrupted/is_active/has_srt)"]
    GetHist --> SearchHist["Gõ tìm kiếm theo tên file / task_id"]
    SearchHist --> ActionHist{"Chọn thao tác"}
    ActionHist -- "Xem lại" --> OpenResult["Nạp final_video.mp4 vào thẻ Kết quả"]
    ActionHist -- "Chỉnh sửa (done || has_srt)" --> OpenEditor["Nạp video_goc.mp4 + sub_viet.srt vào Editor -> Re-render qua /api/re-render"]
    ActionHist -- "Hủy (active processing)" --> CancelHist["POST /api/pipeline/cancel -> Cập nhật trạng thái cancelled"]
    ActionHist -- "Xóa" --> DeleteHist["showConfirmWithOption (tùy chọn xóa thư mục đĩa) -> DELETE /api/history/{task_id}?delete_files=..."]
```

### Flow 6: Quản Trị Cài Đặt & Tải Model (Settings Center 6 Tabs)

```mermaid
flowchart LR
    OpenSet["Bấm nút 'Cài đặt'"] --> GetSet["GET /api/settings + GET /api/models"]
    GetSet --> Tabs["Chuyển qua 6 Tabs: Lưu trữ | Mô hình AI | Phần cứng | Dịch thuật | Phụ đề mặc định | Hệ thống"]
    Tabs --> ModelAct["Tải thêm / Chọn mặc định / Xóa model AI cục bộ"]
    Tabs --> BrowseDir["Bấm 'Thay đổi...' -> POST /api/settings/browse-folder (Windows Picker)"]
    Tabs --> GlossaryAct["Tab 4 Dịch thuật: chỉnh Glossary 'Từ gốc = Từ đích' (#settingTransGlossary)"]
    Tabs --> SaveSet["Bấm 'Lưu Cài Đặt' -> POST /api/settings (Atomic JSON + cập nhật Hardware Pill & Quick Run Bar)"]
```

---

## Phần 2: Wireframes Giao Diện Chính (Bám sát `frontend/index.html`)

### 2.1. Thanh Điều Hướng Trên Cùng & Workspace Video Đơn Lẻ (Upload + Tiến độ)

> Navbar docked cao 52px, lưới 3 cột (`minmax(0,1fr) auto minmax(0,1fr)`): trái = logo + phiên bản + pill phần cứng GPU/CPU; giữa = tab workspace (Video đơn lẻ / Hàng đợi) + nút Lịch sử; phải = trạng thái kết nối + Thư mục xuất + Cài đặt. Tab đang chọn có chỉ báo Playhead Teal `#14B8A6`.

```text
+---------------------------------------------------------------------------------------------------+
| [S] SubFlow AI  v2.1 | (o RTX 4060 (NVENC))   [Video don le] [Hang doi] | [Lich su]   (o San sang) | [Thu muc xuat] [Cai dat] |
|                                               ══════════════                                                                  |
+---------------------------------------------------------------------------------------------------+
|                                                                                                   |
|  +---------------------------------------------------------------------------------------------+  |
|  | [Film] Nhap video nguon                                                      MP4 / MOV / MKV |  |
|  +---------------------------------------------------------------------------------------------+  |
|  |  + - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - +  |  |
|  |  |                                    [ Icon Upload ]                                    |  |  |
|  |  |                Keo tha tep video vao day hoac nhap de chon                            |  |  |
|  |  |        Tu dong tach am thanh, nhan dien giong noi va dich phu de tieng Viet           |  |  |
|  |  |                        [ video_sample.mp4  24.5 MB ]                                  |  |  |
|  |  + - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - +  |  |
|  |  Keo nhieu tep cung luc de tu dong chuyen sang Hang doi.   [ Bat dau chuyen doi & boc phu de ]|  |
|  +---------------------------------------------------------------------------------------------+  |
|                                                                                                   |
|  +---------------------------------------------------------------------------------------------+  |
|  | (o) [Whisper AI] Dang nhan dien: 00:18 / 00:45 (40%)       33%  [ Huy bo ]    [ Dat lai ]   |  |
|  | [===========..............................................................................] |  |
|  | Toi nghi mon nay rat ngon...                                     00:18 / 00:45  |  40%      |  |
|  +---------------------------------------------------------------------------------------------+  |
|                                                                                                   |
|  +---------------------------------------------------------------------------------------------+  |
|  | (v) Xuat video hoan tat                     [ Quay lai chinh sua ]   [ Tai video thanh pham ]|  |
|  | +-----------------------------------------------------------------------------------------+ |  |
|  | |                              [ FINAL VIDEO PLAYER ]                                     | |  |
|  | +-----------------------------------------------------------------------------------------+ |  |
|  | Thu muc luu: D:\DVRT\outputs\...                                          [ Mo thu muc ]    |  |
|  +---------------------------------------------------------------------------------------------+  |
|                                                                                                   |
|  +---------------------------------------------------------------------------------------------+  |
|  | [>_] Nhat ky hoat dong (WebSocket stream)                                       [ Xoa log ] |  |
|  | [HE THONG] Da khoi tao bang dieu khien. San sang xu ly video...                             |  |
|  +---------------------------------------------------------------------------------------------+  |
+---------------------------------------------------------------------------------------------------+
```

> **Ghi chú Workspace Video Đơn Lẻ**:
> - **Media Ingest Deck** (`#singleWorkflowSection`): Dropzone hỗ trợ kéo-thả và bàn phím (`Enter`/`Space`), hiển thị chip tệp đã chọn (`#fileSelectedBadge`), thanh **Quick Run Bar** gọn 1 hàng (chọn `Whisper Model` — model chưa tải đánh dấu `(chưa tải)` disabled, `Ngôn ngữ`, `Engine dịch`, nhãn `"Chỉ áp dụng lần chạy này"` / `"Đã tùy chỉnh lần chạy"` và nút `"Mặc định"`), cùng nút CTA chính nền Playhead Teal `#14B8A6` chữ đậm tương phản cao (`#081312`).
> - **Live Telemetry Progress** (`#progressSection`): Thanh tiến độ phẳng màu Playhead Teal, ticker phụ đề live và chỉ số thời gian/tốc độ dạng chữ số thẳng hàng (`tabular-nums`).
> - **Completed Export Card** (`#resultCard`): Hiện khi hoàn tất (`SUCCESS`) hoặc mở từ Lịch sử, có viền nhấn emerald trên cùng, trình phát video thành phẩm, nút quay lại chỉnh sửa/tải xuống và thanh đường dẫn đầu ra tích hợp nút **Mở thư mục** (`/api/open-folder`).
> - **Studio Activity Log** (`#terminalLogs`): Bảng log kỹ thuật tối giản (không dùng chấm traffic-light kiểu macOS), render từng dòng log bằng DOM `createElement`/`textContent` an toàn chống XSS.

### 2.2. Interactive Subtitle Studio (Khi dừng tại 80% `ACTION_REQUIRED`)

```text
+---------------------------------------------------------------------------------------------------+
| [CC] Hieu dinh phu de & Xem truoc (Interactive Subtitle Studio)               [Xem truoc truc tiep]|
+-------------------------------------------------+-------------------------------------------------+
| Man hinh xem truoc                      [9:16]  | [12 cau] [+ Them o dau] [Che do Raw]            |
| +---------------------------------------------+ |                     [Tai .SRT] [Tai .VTT] [Goc] |
| |                                             | | +=============================================+ |
| |               [ KHUNG VIDEO ]               | | |#01 [00:00.800][-][+] -> [00:02.400][-][+]   | |
| |            (#0A0B0D zero-padding)           | | |    [Play] [+ Them] [Tach] [Gop] [Xoa]       | |
| |        "Day la phu de tieng Viet"           | | |    +-------------------------------------+  | |
| |   [> ||  00:01 / 00:45   ====o======= ]     | | |    | Ten toi la YT                       |  | |
| +---------------------------------------------+ | +=============================================+ |
| Bam the phu de de nhay moc video    1080x1920   | +---------------------------------------------+ |
|                                                 | |#02 [00:03.600][-][+] -> [00:05.200][-][+]   | |
|                                                 | |    [Play] [+ Them] [Tach] [Gop] [Xoa]       | |
|                                                 | |    +-------------------------------------+  | |
|                                                 | |    | Den dia diem                        |  | |
|                                                 | +---------------------------------------------+ |
|                                                 |                                                 |
|                                                 | Tuy bien hien thi phu de (WYSIWYG)              |
|                                                 | +-------------+ +-------------+ +-------------+ |
|                                                 | | Mau #FFFF00 | | Co chu 20px | | Le day  8%  | |
|                                                 | | [   Mau   ] | | [--o------] | | [-o-------] | |
|                                                 | +-------------+ +-------------+ +-------------+ |
|                                                 | [==== Xac nhan & Nhung phu de vao Video ======] |
+-------------------------------------------------+-------------------------------------------------+
```

> **Ghi chú Interactive Subtitle Studio (`#srtEditorSection`)**:
> - **Reference Video Monitor** (`#previewVideoWrapper`, `#previewPlayer`, `#subOverlay`): Nền tối `#0A0B0D` không padding (zero-letterboxing) giúp giữ chính xác tỷ lệ `bottom: %` và `fontSize` WYSIWYG so với đầu ra FFmpeg ASS.
> - **Interactive Cue Cards & Studio Quality Bar** (`#studioQualityBar`, `#cueCardsContainer`, `editor.js`, `player.js`):
>   - **Studio Quality Bar** hiển thị chip nhảy nhanh đến các câu còn sót chữ Hán (`Sót chữ Hán`) và tốc độ đọc cao (`>20 ch/s`); trên từng Cue Card có badge inline `CJK` (đỏ) và `XX.X ch/s` (vàng `>20`, đỏ `>26`).
>   - Hỗ trợ nút **Dịch lại** trên từng thẻ câu và nút **Dịch lại toàn bộ** trên thanh công cụ gọi `POST /api/tasks/{task_id}/retranslate`.
>   - Hỗ trợ chỉnh timecode `MM:SS.mmm` đầy đủ không cắt chữ (`72px`), nút `±0.1s` và phím mũi tên `↑`/`↓`.
>   - Thẻ đang phát được đánh dấu bằng thanh rail trái **Playhead Teal** (`.sf-cue-card.is-active`, `3px inset #14B8A6`) đồng bộ tự động với `#subOverlay`.
>   - **An toàn DOM/XSS**: Nội dung phụ đề trong `<textarea class="cue-text">` được gán bằng thuộc tính `.value` (không nội suy trực tiếp vào `innerHTML`), đảm bảo chuỗi chứa `</textarea>` hoặc thẻ HTML không bao giờ phá vỡ DOM hay thực thi mã độc.
> - **Raw SRT & WYSIWYG Deck**: Nút `#btnToggleEditorMode` chuyển đổi mượt giữa Cue Cards và Raw SRT (`#srtTextarea`), thanh trượt WYSIWYG đồng bộ màu Playhead Teal (`#14B8A6`) cùng nút CTA chính `#btnConfirmSrt` độ tương phản cao (`#081312` trên `#14B8A6`).

### 2.3. Workspace Hàng Đợi (Batch Tab) & Ngăn Kéo Lịch Sử (History Drawer)

```text
+--- TAB HANG DOI (BATCH WORKFLOW) ---------------------------+  +--- HISTORY DRAWER (360px) --------+
| [Layers] Nhap nhieu video vao hang doi      MP4 / MOV / MKV |  | Thu vien du an               [ X ]  |
| + - - - - - - - - - - - - - - - - - - - - - - - - - - - - + |  +-------------------------------------+
| |     Keo tha nhieu tep video vao day hoac nhap de chon   | |  | [Q] Tim kiem du an...               |
| | Tu dong boc tach va dich tuan tu; duyet tung video...   | |  +-------------------------------------+
| + - - - - - - - - - - - - - - - - - - - - - - - - - - - - + |  | Hom nay                             |
|                                                             |  | (o) video_douyin_01.mp4       14:32 |
| [Queue] Danh sach hang doi [3 video]                        |  |     [Xem] [Chinh sua]               |
|                              [ Nhung hang loat (1 san sang) ]  | (o) review_sanpham.mp4        11:05 |
| +=========================================================+ |  |     [Xem] [Chinh sua]               |
| || video_01.mp4 | Cho duyet | Dang bien tap | [Duyet phu de] | |                                     |
| +=========================================================+ |  | Hom qua                             |
| | video_02.mp4  | Dang nhung (63%)  [========....]        | |  | (o) clip_ngan_03.mp4          20:14 |
| +---------------------------------------------------------+ |  |     [Xem] [Chinh sua]               |
| | video_03.mp4  | Hoan tat 100%     [Xem] [Tai] [Sua]     | |  +-------------------------------------+
+-------------------------------------------------------------+  | SubFlow AI — Toi da 50 du an gan nhat|
                                                                 +-------------------------------------+
```

> **Ghi chú Workspace Hàng Đợi & Ngăn Kéo Lịch Sử**:
> - **Batch Multi-File Ingest & Queue** (`#batchWorkflowSection`, `#batchDropzone`, `#batchSection`, `#batchQueueList`): Dropzone hỗ trợ kéo-thả (`.is-dragover`), bàn phím (`Enter`/`Space`) và thanh **Quick Run Bar** (đồng bộ với `settings.json` & `/api/models`, gửi `run_options` kèm `/api/batch/upload`). Bảng `#batchSection` luôn hiển thị (kèm trạng thái trống khi 0 video), badge đếm dạng `tabular-nums`, nút chính `#btnBatchRenderAll` màu Playhead Teal tự bật/tắt theo số video sẵn sàng. Mỗi hàng hiển thị nhãn trạng thái (`pending`, `processing`, `waiting_review`, `rendering`, `done`, `cancelled`, `error`), nút **Hủy** trên các thẻ `pending`/`processing`/`rendering`, thanh tiến độ phẳng Playhead Teal, và rail trái Playhead Teal (`.is-editing` + `"Đang biên tập"`) khi video đang mở trong Subtitle Editor.
> - **Project History Drawer** (`#historyOverlay`, `#historyDrawer`, `#historySearch`, `#historyList`): Ngăn kéo trượt phải rộng `360px` (`role="dialog" aria-modal="true"`), hỗ trợ đóng bằng phím `Escape`, click nền scrim hoặc nút đóng kèm đồng bộ focus. Hỗ trợ tìm kiếm trực tiếp, nhóm theo ngày (`Hôm nay`, `Hôm qua`, ...), hiển thị đầy đủ 6 trạng thái (`done`, `processing`, `interrupted` / *"Bị gián đoạn"*, `waiting_review`, `cancelled`, `error`), các nút `Xem`, `Chỉnh sửa` (`done || has_srt`), `Hủy` (khi đang chạy `processing`), `Xóa` (mở `showConfirmWithOption` kèm checkbox `"Xóa luôn thư mục video & phụ đề trên ổ đĩa"`) và chân trang `"SubFlow AI — Tối đa 50 dự án gần nhất"`.
> - **An toàn DOM/XSS & `fetch()`**: Toàn bộ hàng đợi (`batch.js`) và danh sách lịch sử (`history.js`) được dựng thuần bằng `document.createElement` + `textContent`/`.title`/`.dataset` (không nội suy `innerHTML`), `sanitizeUrl()` chặn liên kết không an toàn, và các yêu cầu `fetch()` kiểm tra `res.ok` để báo lỗi qua `#studioErrorModal`.

### 2.4. Trung Tâm Cài Đặt 6 Tabs (`#settingsModal`), Onboarding Wizard (`#wizardModal`) & Studio Dialogs

```text
+--- SETTINGS CENTER MODAL (Broadcast Charcoal, max-w 820px) ---------------------------------------+
| [Gear] Cai dat he thong                                                                      [X]  |
+-------------------+-------------------------------------------------------------------------------+
| || [Dir] Luu tru  | Thu muc xuat video & phu de mac dinh                                          |
|    [CPU] Mo hinh  | [ D:\DVRT\outputs                               ] [Thay doi...] [Mo thu muc]  |
|    [GPU] Phan cung| ----------------------------------------------------------------------------- |
|    [Net] Dich     | Tu dong don dep dung luong                                                    |
|    [CC]  Phu de   | [x] Tu dong xoa file am thanh tach tam (.mp3) sau khi boc text                |
|    [Inf] He thong |                                                                               |
|                   | (Cac tab khac: Model Manager .is-default Teal rail, Hardware GPU Card,        |
|                   |  Engine Google+MyMemory / OpenAI Key, Font/Mau/Co chu/Le V + #subPresetPreview|
|                   |  va bang chan doan He thong)                                                  |
+-------------------+-------------------------------------------------------------------------------+
| [Khoi phuc mac dinh]                                                    [ Huy ]  [ Luu cai dat ]  |
+---------------------------------------------------------------------------------------------------+

+--- FIRST-RUN WIZARD MODAL (2px Teal) ------------+  +--- STUDIO ERROR / CONFIRM MODAL -------------+
| [Spark] Chao mung den voi SubFlow AI         [X] |  | [!] Da xay ra su co                      [X] |
|     Khoi tao mo hinh AI boc tach phu de tu dong  |  |     Mo ta loi than thien cho nguoi dung      |
| +----------------------------------------------+ |  | +------------------------------------------+ |
| | Mo hinh Base [Khuyen dung]          ~145 MB  | |  | | Goi y xu ly: Huong dan khac phuc...      | |
| | Can bang toc do & do chuan xac (GPU & CPU)   | |  | +------------------------------------------+ |
| | [  Tai mo hinh Base (145 MB) & Bat dau   ]   | |  | [>] Chi tiet ky thuat (Logs / Traceback)     |
| +----------------------------------------------+ |  |                                              |
| | [=========>....] 58% | 12.4 MB/s | Con ~5s   | |  | [Sao chep ma loi]         [Dong] [Hanh dong] |
| +----------------------------------------------+ |  +----------------------------------------------+
| De sau (toi se tai trong phan Cai dat)   v2.1    |  (Confirm Modal: vien nhan vang/do .is-danger,  |
+--------------------------------------------------+   nut xac nhan .sf-btn-danger / .sf-btn-primary)
```

> **Ghi chú Settings Center, Onboarding Wizard & Studio Dialogs**:
> - **Settings Center (`#settingsModal`)**: Khung Broadcast Charcoal với thanh điều hướng trái 6 tab biểu tượng vector SVG (`.settings-tab-btn.is-active` + `aria-selected`), thẻ quản lý model (`.is-default` rail trái Playhead Teal), thẻ phần cứng `#gpuInfoCard`, Tab 4 *Dịch thuật* tích hợp ô nhập **Glossary** (`#settingTransGlossary`, định dạng `Từ gốc = Từ đích` mỗi dòng), màn hình xem trước `#subPresetPreview` (`#0A0B0D`) và bảng chẩn đoán hệ thống.
> - **First-Run Onboarding Wizard (`#wizardModal`)**: Giao diện Broadcast Charcoal tối giản với đường viền nhấn Playhead Teal `2px` phía trên, thanh tiến độ tải phẳng (`tabular-nums` tốc độ/ETA) và hỗ trợ đóng bằng phím `Escape` hoặc click nền.
> - **Studio Dialogs & Hệ thống Toast thống nhất (`#studioErrorModal`, `#studioConfirmModal`, `#toastContainer`, `ui_dialog.js`)**:
>   - Cả hai hộp thoại dùng `role="alertdialog"`, hỗ trợ `showConfirmWithOption` (checkbox tùy chọn khi xóa lịch sử), phân lớp sự kiện phím `Escape` theo pha capture (`stopImmediatePropagation`) để chỉ đóng lớp hộp thoại trên cùng mà không đóng nhầm `#settingsModal` hoặc `#wizardModal` phía sau.
>   - Toàn bộ thông báo nổi (4 mức `info` / `success` / `warning` / `error`) dùng chung một `showToast()` duy nhất từ `ui_dialog.js` gắn vào `#toastContainer` góc trên bên phải.
>   - **An toàn DOM/XSS**: Toàn bộ danh sách model (`settings.js`), thẻ GPU (`#gpuInfoCard`), và nội dung Toast/Dialog (`ui_dialog.js`) được dựng thuần bằng DOM `createElement`/`textContent` (không nội suy `innerHTML`).
