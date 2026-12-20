// frontend/js/batch.js — Batch Processing & Task Queue (XSS-Safe Studio UI)
import { hexToAssBgr } from './utils.js';
import { showToast, showErrorModal, showConfirmModal } from './ui_dialog.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

function sanitizeUrl(url) {
  if (typeof url !== 'string') return '#';
  const trimmed = url.trim();
  if (!trimmed) return '#';
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) return trimmed;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return '#';
}

function createSvgIcon(paths, { className = '', strokeWidth = '1.75', viewBox = '0 0 24 24' } = {}) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', strokeWidth);
  svg.setAttribute('viewBox', viewBox);
  svg.setAttribute('aria-hidden', 'true');
  if (className) svg.setAttribute('class', className);

  paths.forEach(item => {
    const el = document.createElementNS(SVG_NS, item.tag || 'path');
    Object.entries(item.attrs).forEach(([k, v]) => el.setAttribute(k, v));
    svg.appendChild(el);
  });
  return svg;
}

function createSpinnerSvg(className) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', className);

  const circle = document.createElementNS(SVG_NS, 'circle');
  circle.setAttribute('class', 'opacity-25');
  circle.setAttribute('cx', '12');
  circle.setAttribute('cy', '12');
  circle.setAttribute('r', '10');
  circle.setAttribute('stroke', 'currentColor');
  circle.setAttribute('stroke-width', '4');

  const path = document.createElementNS(SVG_NS, 'path');
  path.setAttribute('class', 'opacity-75');
  path.setAttribute('fill', 'currentColor');
  path.setAttribute('d', 'M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z');

  svg.append(circle, path);
  return svg;
}

function createQueueEmptyState() {
  const wrap = document.createElement('div');
  wrap.className = 'sf-queue-empty';

  const iconBox = document.createElement('div');
  iconBox.className = 'sf-empty-icon';
  iconBox.setAttribute('aria-hidden', 'true');
  iconBox.appendChild(createSvgIcon([
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M4 7.5h16M4 12h16M4 16.5h10.5' } },
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M17.5 15v4m-2-2h4' } }
  ]));

  const title = document.createElement('div');
  title.className = 'sf-empty-title';
  title.textContent = 'Chưa có video nào trong hàng đợi';

  const desc = document.createElement('div');
  desc.className = 'sf-empty-desc';
  desc.textContent = 'Kéo thả nhiều tệp vào khung phía trên để bắt đầu xử lý tự động.';

  wrap.append(iconBox, title, desc);
  return wrap;
}

function createStatusPill(status, isActive) {
  const pill = document.createElement('span');
  let modifier = 'sf-status-pill--pending';
  let labelText = 'Chờ xếp hàng';
  let useSpinner = false;

  if (status === 'processing' || status === 'processing_phase1') {
    modifier = 'sf-status-pill--processing';
    labelText = 'Đang xử lý AI';
  } else if (status === 'waiting_review') {
    if (isActive) {
      modifier = 'sf-status-pill--editing';
      labelText = 'Đang biên tập';
    } else {
      modifier = 'sf-status-pill--review';
      labelText = 'Chờ duyệt phụ đề';
    }
  } else if (status === 'rendering') {
    modifier = 'sf-status-pill--rendering';
    labelText = 'Đang nhúng video';
    useSpinner = true;
  } else if (status === 'done') {
    modifier = 'sf-status-pill--done';
    labelText = 'Hoàn thành';
  } else if (status === 'cancelled') {
    modifier = 'sf-status-pill--cancelled';
    labelText = 'Đã hủy';
  } else if (status === 'error') {
    modifier = 'sf-status-pill--error';
    labelText = 'Lỗi xử lý';
  }

  pill.className = `sf-status-pill ${modifier}`;

  if (useSpinner) {
    pill.appendChild(createSpinnerSvg('sf-status-pill-spinner animate-spin'));
  } else {
    const dot = document.createElement('span');
    dot.className = 'sf-status-pill-dot';
    dot.setAttribute('aria-hidden', 'true');
    pill.appendChild(dot);
  }

  const label = document.createElement('span');
  label.textContent = labelText;
  pill.appendChild(label);

  return pill;
}

function createActionButton({ className, label, iconPaths, title, taskId, onClick }) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = className;
  if (taskId !== undefined) btn.dataset.taskId = String(taskId);
  if (title) btn.title = title;

  btn.appendChild(createSvgIcon(iconPaths, { strokeWidth: '1.85' }));
  const span = document.createElement('span');
  span.textContent = label;
  btn.appendChild(span);

  if (onClick) btn.addEventListener('click', onClick);
  return btn;
}

function createActionLink({ className, label, iconPaths, href, target, rel, download }) {
  const link = document.createElement('a');
  link.className = className;
  link.href = sanitizeUrl(href);
  if (target) link.target = target;
  if (rel) link.rel = rel;
  if (download) link.setAttribute('download', '');

  link.appendChild(createSvgIcon(iconPaths, { strokeWidth: '1.85' }));
  const span = document.createElement('span');
  span.textContent = label;
  link.appendChild(span);

  return link;
}

export function initBatchQueue({
  appendLog,
  loadTaskIntoEditor,
  subColorPicker,
  subFontSizeSlider,
  subMarginVSlider,
  previewVideoWrapper
}) {
  const batchSection = document.getElementById('batchSection');
  const batchQueueList = document.getElementById('batchQueueList');
  const batchCountBadge = document.getElementById('batchCountBadge');
  const btnBatchRenderAll = document.getElementById('btnBatchRenderAll');

  let pollInterval = null;
  let currentTasks = [];
  let activeEditorTaskId = null;
  let isSubmittingBatch = false;
  const completedTaskIds = new Set();

  function setRenderAllButtonState({ readyCount = 0, submitting = false }) {
    if (!btnBatchRenderAll) return;
    const iconEl = btnBatchRenderAll.querySelector('.sf-btn-icon');
    const spinnerEl = btnBatchRenderAll.querySelector('.sf-btn-spinner');
    const labelEl = btnBatchRenderAll.querySelector('.sf-btn-label');

    if (submitting) {
      btnBatchRenderAll.disabled = true;
      iconEl?.classList.add('hidden');
      spinnerEl?.classList.remove('hidden');
      if (labelEl) labelEl.textContent = 'Đang khởi tạo nhúng...';
      return;
    }

    iconEl?.classList.remove('hidden');
    spinnerEl?.classList.add('hidden');
    btnBatchRenderAll.disabled = readyCount === 0;
    if (labelEl) {
      labelEl.textContent = `Nhúng hàng loạt (${readyCount} sẵn sàng)`;
    }
  }

  function startPolling() {
    if (pollInterval) return;
    pollInterval = setInterval(fetchBatchStatus, 2500);
    fetchBatchStatus();
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  async function fetchBatchStatus() {
    try {
      const res = await fetch('/api/batch/status');
      if (!res.ok) return;
      const data = await res.json();
      currentTasks = Array.isArray(data) ? data : [];

      currentTasks.forEach(t => {
        if (t.status === 'done' && !completedTaskIds.has(t.task_id)) {
          completedTaskIds.add(t.task_id);
          appendLog(`Video "${String(t.filename ?? '')}" đã nhúng phụ đề hoàn tất!`, 'success');
          if (window.refreshHistory) window.refreshHistory();
        }
      });

      renderQueue(currentTasks);
    } catch (e) {
      console.error('Error fetching batch status:', e);
    }
  }

  function renderQueue(tasks) {
    const safeTasks = Array.isArray(tasks) ? tasks : [];

    // Visibility invariant: keep #batchSection visible inside #batchWorkflowSection
    batchSection?.classList.remove('hidden');

    if (batchCountBadge) {
      batchCountBadge.textContent = `${safeTasks.length} video`;
      batchCountBadge.classList.toggle('sf-mono-chip--accent', safeTasks.length > 0);
    }

    const readyCount = safeTasks.filter(t => t.status === 'waiting_review').length;
    if (!isSubmittingBatch) {
      setRenderAllButtonState({ readyCount, submitting: false });
    }

    if (!batchQueueList) return;
    batchQueueList.replaceChildren();

    if (safeTasks.length === 0) {
      batchQueueList.appendChild(createQueueEmptyState());
      return;
    }

    const fragment = document.createDocumentFragment();

    safeTasks.forEach(task => {
      const taskId = String(task.task_id ?? '');
      const filename = String(task.filename ?? '');
      const status = String(task.status ?? 'pending');
      const isActive = taskId !== '' && taskId === activeEditorTaskId;
      const isRunning = status === 'processing' || status === 'processing_phase1' || status === 'rendering';
      const clampedPct = Math.max(0, Math.min(100, Math.round(Number(task.percent) || 0)));

      const card = document.createElement('div');
      card.className = 'batch-card sf-queue-item';
      if (status === 'error') card.classList.add('sf-queue-item--error');
      if (isActive) card.classList.add('is-editing');
      card.dataset.taskId = taskId;

      // Top row: file identity + status pill
      const topRow = document.createElement('div');
      topRow.className = 'sf-queue-top';

      const fileGroup = document.createElement('div');
      fileGroup.className = 'sf-queue-file';

      const thumb = document.createElement('div');
      thumb.className = 'sf-queue-thumb';
      thumb.setAttribute('aria-hidden', 'true');
      thumb.appendChild(createSvgIcon([
        { tag: 'rect', attrs: { x: '2.75', y: '4.75', width: '18.5', height: '14.5', rx: '2.25' } },
        { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M10.25 9.25L15 12l-4.75 2.75V9.25z' } }
      ]));

      const identity = document.createElement('div');
      identity.className = 'sf-queue-identity';

      const filenameEl = document.createElement('div');
      filenameEl.className = 'sf-queue-filename';
      filenameEl.textContent = filename;
      filenameEl.title = filename;

      const idEl = document.createElement('div');
      idEl.className = 'sf-queue-id';
      idEl.textContent = taskId;

      identity.append(filenameEl, idEl);
      fileGroup.append(thumb, identity);

      const statusPill = createStatusPill(status, isActive);
      topRow.append(fileGroup, statusPill);
      card.appendChild(topRow);

      // Middle row: flat Teal progress track ONLY when running
      if (isRunning) {
        const progressRow = document.createElement('div');
        progressRow.className = 'sf-queue-progress';

        const track = document.createElement('div');
        track.className = 'sf-progress-track sf-progress-track--slim';

        const fill = document.createElement('div');
        fill.className = 'sf-progress-fill';
        fill.style.width = `${clampedPct}%`;

        track.appendChild(fill);

        const pctEl = document.createElement('span');
        pctEl.className = 'sf-queue-percent';
        pctEl.textContent = `${clampedPct}%`;

        progressRow.append(track, pctEl);
        card.appendChild(progressRow);
      }

      // Bottom row: message/error + actions
      const footRow = document.createElement('div');
      footRow.className = 'sf-queue-foot';

      const msgEl = document.createElement('span');
      msgEl.className = 'sf-queue-msg';
      const displayMsg = status === 'error'
        ? String(task.error || task.message || 'Đã xảy ra lỗi xử lý.')
        : String(task.message || '');
      if (status === 'error') {
        msgEl.classList.add('sf-queue-msg--error');
      }
      msgEl.textContent = displayMsg;
      if (displayMsg) msgEl.title = displayMsg;

      const actionsEl = document.createElement('div');
      actionsEl.className = 'sf-queue-actions';

      const canCancel = status === 'pending' || status === 'processing' || status === 'processing_phase1' || status === 'rendering';

      if (status === 'waiting_review') {
        if (isActive) {
          const indicator = document.createElement('span');
          indicator.className = 'sf-editing-indicator';
          indicator.textContent = 'Đang mở biên tập';
          actionsEl.appendChild(indicator);
        } else {
          actionsEl.appendChild(createActionButton({
            className: 'btn-review-task sf-qbtn sf-qbtn--accent',
            label: 'Duyệt phụ đề',
            taskId,
            iconPaths: [
              { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M16.862 3.487a2.1 2.1 0 112.97 2.97L7.5 18.79l-4 1 1-4L16.862 3.487z' } }
            ],
            onClick: () => openTaskInEditor(taskId)
          }));
        }
      } else if (status === 'rendering') {
        actionsEl.appendChild(createActionButton({
          className: 'btn-review-task sf-qbtn',
          label: 'Xem kịch bản',
          title: 'Xem kịch bản trong khi đang nhúng',
          taskId,
          iconPaths: [
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M7.5 3.75h6.75L18.75 8.25v11.25a1.5 1.5 0 01-1.5 1.5h-9.75a1.5 1.5 0 01-1.5-1.5V5.25a1.5 1.5 0 011.5-1.5z' } },
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M14.25 3.75v4.5h4.5M9.75 12h4.5m-4.5 3.5h4.5' } }
          ],
          onClick: () => openTaskInEditor(taskId)
        }));
      } else if (status === 'done') {
        actionsEl.appendChild(createActionLink({
          className: 'sf-qbtn sf-qbtn--ok',
          label: 'Xem',
          href: task.final_video_url,
          target: '_blank',
          rel: 'noopener noreferrer',
          iconPaths: [
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M8 5.75L18 12 8 18.25V5.75z' } }
          ]
        }));
        actionsEl.appendChild(createActionLink({
          className: 'sf-qbtn',
          label: 'Tải',
          href: task.final_video_url,
          download: true,
          iconPaths: [
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M12 4v11m0 0l-4-4m4 4l4-4M4.75 17.25v1.5A1.25 1.25 0 006 20h12a1.25 1.25 0 001.25-1.25v-1.5' } }
          ]
        }));
        actionsEl.appendChild(createActionButton({
          className: 'btn-review-task sf-qbtn',
          label: 'Sửa',
          title: 'Mở lại để chỉnh sửa phụ đề',
          taskId,
          iconPaths: [
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M16.862 3.487a2.1 2.1 0 112.97 2.97L7.5 18.79l-4 1 1-4L16.862 3.487z' } }
          ],
          onClick: () => openTaskInEditor(taskId)
        }));
      }

      if (canCancel) {
        actionsEl.appendChild(createActionButton({
          className: 'btn-cancel-batch-task sf-qbtn sf-qbtn--danger',
          label: 'Hủy',
          title: 'Hủy tác vụ này trong hàng đợi',
          taskId,
          iconPaths: [
            { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M6 18L18 6M6 6l12 12' } }
          ],
          onClick: () => cancelBatchTask(taskId, filename)
        }));
      }

      footRow.append(msgEl, actionsEl);
      card.appendChild(footRow);

      fragment.appendChild(card);
    });

    batchQueueList.appendChild(fragment);
  }

  async function cancelBatchTask(taskId, filename) {
    const confirmed = await showConfirmModal({
      title: 'Hủy tác vụ hàng đợi',
      message: `Bạn có chắc muốn hủy xử lý video "${filename || taskId}" không?`,
      confirmText: 'Hủy tác vụ',
      cancelText: 'Giữ lại',
      isDanger: true
    });
    if (!confirmed) return;

    try {
      const res = await fetch(`/api/batch/task/${encodeURIComponent(taskId)}/cancel`, {
        method: 'POST'
      });
      if (!res.ok) {
        let detail = `Không thể hủy tác vụ (${res.status})`;
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      appendLog(data.message || `Đã hủy tác vụ "${filename || taskId}".`, 'warn');
      showToast(data.message || 'Đã hủy tác vụ thành công.', 'info');
      await fetchBatchStatus();
      if (window.refreshHistory) window.refreshHistory();
    } catch (e) {
      appendLog(`Lỗi hủy tác vụ: ${e.message}`, 'error');
      showErrorModal({ title: 'Không thể hủy tác vụ', message: e.message });
    }
  }

  async function openTaskInEditor(taskId) {
    try {
      appendLog(`Đang tải dữ liệu kịch bản: ${taskId}...`, 'system');
      const res = await fetch(`/api/batch/task/${encodeURIComponent(taskId)}`);
      if (!res.ok) {
        let detail = 'Không thể tải thông tin tác vụ';
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      activeEditorTaskId = taskId;
      renderQueue(currentTasks);

      const safeName = data.task?.filename || taskId;
      loadTaskIntoEditor({
        taskId,
        srtContent: data.srt_content || '',
        videoUrl: data.video_url,
        filename: safeName
      });
      appendLog(`Đã nạp video "${safeName}" vào trình biên tập.`, 'success');
      showToast(`Đã nạp "${safeName}" vào trình sửa!`, 'info');
    } catch (e) {
      appendLog(`Lỗi mở tác vụ: ${e.message}`, 'error');
      showErrorModal({ title: 'Không thể mở tác vụ', message: e.message });
    }
  }

  // Batch render all reviewed
  btnBatchRenderAll?.addEventListener('click', async () => {
    const readyTasks = currentTasks.filter(t => t.status === 'waiting_review');
    if (!readyTasks.length) {
      showToast('Không có video nào ở trạng thái chờ duyệt kịch bản.', 'warning');
      return;
    }

    const confirmed = await showConfirmModal({
      title: 'Nhúng hàng loạt',
      message: `Bạn có chắc muốn bắt đầu nhúng phụ đề hàng loạt cho ${readyTasks.length} video đã duyệt kịch bản không?`,
      confirmText: 'Bắt đầu nhúng',
      cancelText: 'Xem lại',
      isDanger: false
    });

    if (!confirmed) return;

    isSubmittingBatch = true;
    setRenderAllButtonState({ readyCount: readyTasks.length, submitting: true });
    appendLog(`Bắt đầu nhúng hàng loạt cho ${readyTasks.length} video...`, 'system');

    const previewHeight = previewVideoWrapper.clientHeight || 400;
    const fontPx = parseInt(subFontSizeSlider.value, 10);
    const marginPercent = parseInt(subMarginVSlider.value, 10);
    const assFontSize = Math.max(16, Math.round(fontPx * (1080 / previewHeight)));
    const assMarginV = Math.round(1080 * (marginPercent / 100));
    const subStyle = {
      color_bgr: hexToAssBgr(subColorPicker.value),
      font_size: assFontSize,
      margin_v: assMarginV,
      play_res_y: 1080
    };

    try {
      const res = await fetch('/api/batch/render-all', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sub_style: subStyle })
      });
      if (!res.ok) {
        let detail = `Lỗi nhúng hàng loạt (${res.status})`;
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      appendLog(`Lệnh nhúng hàng loạt đã được gửi: ${data.rendered_count} video đang được xử lý!`, 'success');
      showToast(`Đã khởi chạy nhúng cho ${data.rendered_count} video!`, 'success');
      await fetchBatchStatus();
      if (window.refreshHistory) window.refreshHistory();
    } catch (e) {
      appendLog(`Lỗi nhúng hàng loạt: ${e.message}`, 'error');
      showErrorModal({ title: 'Lỗi nhúng hàng loạt', message: e.message });
    } finally {
      isSubmittingBatch = false;
      renderQueue(currentTasks);
    }
  });

  async function uploadBatchFiles(files, runOptions = null) {
    if (!files || !files.length) return;
    appendLog(`Bắt đầu tải lên ${files.length} video vào hàng đợi...`, 'system');
    batchSection?.classList.remove('hidden');

    const formData = new FormData();
    for (let i = 0; i < files.length; i++) {
      formData.append('files', files[i]);
    }
    if (runOptions && typeof runOptions === 'object') {
      const cleaned = {};
      if (runOptions.whisper_model) cleaned.whisper_model = String(runOptions.whisper_model);
      if (runOptions.language) cleaned.language = String(runOptions.language);
      if (runOptions.translation_engine) cleaned.translation_engine = String(runOptions.translation_engine);
      if (Object.keys(cleaned).length > 0) {
        formData.append('run_options', JSON.stringify(cleaned));
      }
    }

    try {
      const res = await fetch('/api/batch/upload', {
        method: 'POST',
        body: formData
      });
      if (!res.ok) {
        let detail = 'Lỗi tải lên hàng loạt';
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      appendLog(`Đã tải lên & xếp hàng thành công ${data.enqueued_count} video!`, 'success');
      showToast(`Đã thêm ${data.enqueued_count} video vào hàng đợi!`, 'success');
      startPolling();
      await fetchBatchStatus();
    } catch (e) {
      appendLog(`Lỗi tải lên hàng loạt: ${e.message}`, 'error');
      showErrorModal({ title: 'Lỗi tải lên hàng loạt', message: e.message });
    }
  }

  // Render initial empty state immediately
  renderQueue(currentTasks);

  window.refreshBatchStatus = fetchBatchStatus;
  window.addEventListener('batch:refresh', fetchBatchStatus);

  return {
    uploadBatchFiles,
    startPolling,
    stopPolling,
    fetchBatchStatus,
    setActiveEditorTaskId: (id) => {
      activeEditorTaskId = id;
      renderQueue(currentTasks);
    },
    getActiveEditorTaskId: () => activeEditorTaskId,
    getCurrentTasks: () => currentTasks
  };
}
