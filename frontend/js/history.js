// frontend/js/history.js — Project History Slide-Over Drawer (XSS-Safe Studio UI)
import { showToast, showErrorModal, showConfirmModal, showConfirmWithOption } from './ui_dialog.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

function createSvgIcon(paths, { strokeWidth = '1.75', viewBox = '0 0 24 24' } = {}) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', strokeWidth);
  svg.setAttribute('viewBox', viewBox);
  svg.setAttribute('aria-hidden', 'true');

  paths.forEach(item => {
    const el = document.createElementNS(SVG_NS, item.tag || 'path');
    Object.entries(item.attrs).forEach(([k, v]) => el.setAttribute(k, v));
    svg.appendChild(el);
  });
  return svg;
}

function createEmptyBox(titleText, descText = '', iconPaths = null) {
  const wrap = document.createElement('div');
  wrap.className = 'sf-drawer-empty';

  if (iconPaths) {
    const iconBox = document.createElement('div');
    iconBox.className = 'sf-drawer-empty-icon';
    iconBox.setAttribute('aria-hidden', 'true');
    iconBox.appendChild(createSvgIcon(iconPaths));
    wrap.appendChild(iconBox);
  }

  const title = document.createElement('div');
  title.className = 'sf-drawer-empty-title';
  title.textContent = titleText;
  wrap.appendChild(title);

  if (descText) {
    const desc = document.createElement('div');
    desc.className = 'sf-drawer-empty-desc';
    desc.textContent = descText;
    wrap.appendChild(desc);
  }

  return wrap;
}

const ARCHIVE_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M3.75 7.5h16.5v11.25a1.5 1.5 0 01-1.5 1.5H5.25a1.5 1.5 0 01-1.5-1.5V7.5z' } },
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M2.75 4.5h18.5v3H2.75v-3zM9.75 12h4.5' } }
];

const PLAY_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M8 5.75L18 12 8 18.25V5.75z' } }
];

const EDIT_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M16.862 3.487a2.1 2.1 0 112.97 2.97L7.5 18.79l-4 1 1-4L16.862 3.487z' } }
];

const CANCEL_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M6 18L18 6M6 6l12 12' } }
];

const TRASH_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M4.75 7h14.5M9.5 7V5a1.25 1.25 0 011.25-1.25h2.5A1.25 1.25 0 0114.5 5v2m-7.5 0l.75 11.75A1.5 1.5 0 009.25 20h5.5a1.5 1.5 0 001.5-1.25L17 7m-6.5 3.75v5.5m3-5.5v5.5' } }
];

const STATUS_META = {
  done: {
    dotClass: 'sf-history-dot--done',
    statusClass: 'sf-history-status--done',
    label: 'Hoàn thành'
  },
  processing: {
    dotClass: 'sf-history-dot--processing',
    statusClass: 'sf-history-status--processing',
    label: 'Đang xử lý'
  },
  interrupted: {
    dotClass: 'sf-history-dot--interrupted',
    statusClass: 'sf-history-status--interrupted',
    label: 'Bị gián đoạn'
  },
  waiting_review: {
    dotClass: 'sf-history-dot--review',
    statusClass: 'sf-history-status--review',
    label: 'Chờ duyệt phụ đề'
  },
  cancelled: {
    dotClass: 'sf-history-dot--cancelled',
    statusClass: 'sf-history-status--cancelled',
    label: 'Đã hủy'
  },
  error: {
    dotClass: 'sf-history-dot--error',
    statusClass: 'sf-history-status--error',
    label: 'Lỗi xử lý'
  }
};

function getHistoryStatusMeta(status) {
  return STATUS_META[status] || {
    dotClass: 'sf-history-dot--idle',
    statusClass: '',
    label: 'Chờ xử lý'
  };
}

export function initHistoryDrawer() {
  const drawer = document.getElementById('historyDrawer');
  const overlay = document.getElementById('historyOverlay');
  const btnToggle = document.getElementById('btnToggleHistory');
  const btnClose = document.getElementById('btnCloseHistory');
  const historyList = document.getElementById('historyList');
  const historySearch = document.getElementById('historySearch');

  let allItems = [];

  function isDrawerOpen() {
    return Boolean(drawer?.classList.contains('open'));
  }

  function openDrawer() {
    if (!drawer || !overlay) return;
    drawer.classList.add('open');
    overlay.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    overlay.setAttribute('aria-hidden', 'false');
    btnToggle?.setAttribute('aria-expanded', 'true');
    btnToggle?.classList.add('is-active');
    loadHistory();
    requestAnimationFrame(() => {
      historySearch?.focus();
    });
  }

  function closeDrawer({ restoreFocus = false } = {}) {
    if (!drawer || !overlay) return;
    drawer.classList.remove('open');
    overlay.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    overlay.setAttribute('aria-hidden', 'true');
    btnToggle?.setAttribute('aria-expanded', 'false');
    btnToggle?.classList.remove('is-active');
    if (restoreFocus) {
      btnToggle?.focus();
    }
  }

  btnToggle?.addEventListener('click', () => {
    if (isDrawerOpen()) {
      closeDrawer({ restoreFocus: false });
    } else {
      openDrawer();
    }
  });
  btnClose?.addEventListener('click', () => closeDrawer({ restoreFocus: true }));
  overlay?.addEventListener('click', () => closeDrawer({ restoreFocus: false }));

  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.key !== 'Escape' || !isDrawerOpen()) return;
    const errorOpen = !document.getElementById('studioErrorModal')?.classList.contains('hidden');
    const confirmOpen = !document.getElementById('studioConfirmModal')?.classList.contains('hidden');
    if (errorOpen || confirmOpen) return;
    e.preventDefault();
    closeDrawer({ restoreFocus: true });
  });

  function applyFilter() {
    const q = (historySearch?.value || '').trim().toLowerCase();
    if (!q) {
      renderHistoryItems(allItems, false);
      return;
    }
    const filtered = allItems.filter(i => String(i.filename || '').toLowerCase().includes(q));
    renderHistoryItems(filtered, true);
  }

  historySearch?.addEventListener('input', applyFilter);

  async function loadHistory() {
    if (!historyList) return;
    const loadingEl = document.createElement('div');
    loadingEl.className = 'sf-drawer-state';
    loadingEl.textContent = 'Đang tải lịch sử...';
    historyList.replaceChildren(loadingEl);

    try {
      const res = await fetch('/api/history');
      if (!res.ok) throw new Error('Failed to load history');
      const data = await res.json();
      allItems = Array.isArray(data) ? data : [];
      applyFilter();
    } catch (e) {
      historyList.replaceChildren(createEmptyBox('Không thể tải lịch sử dự án'));
    }
  }

  async function handleCancelHistoryTask(taskId, filename) {
    const confirmed = await showConfirmModal({
      title: 'Hủy tác vụ đang chạy',
      message: `Bạn có chắc muốn dừng tiến trình đang xử lý cho "${filename || taskId}" không?`,
      confirmText: 'Hủy tác vụ',
      cancelText: 'Tiếp tục chạy',
      isDanger: true
    });
    if (!confirmed) return;

    try {
      const res = await fetch('/api/pipeline/cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId })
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
      showToast(data.message || 'Đã gửi lệnh hủy tác vụ.', 'info');
      await loadHistory();
      window.dispatchEvent(new CustomEvent('batch:refresh'));
      if (window.refreshBatchStatus) window.refreshBatchStatus();
    } catch (err) {
      showErrorModal({
        title: 'Không thể hủy tác vụ',
        message: err.message
      });
    }
  }

  async function handleDeleteHistoryItem(taskId, filename) {
    const { confirmed, optionChecked } = await showConfirmWithOption({
      title: 'Xóa dự án khỏi lịch sử',
      message: `Bạn có chắc muốn xóa dự án "${filename || taskId}" khỏi thư viện lịch sử không?`,
      optionLabel: 'Xóa luôn thư mục video & phụ đề trên ổ đĩa',
      optionChecked: false,
      confirmText: 'Xóa dự án',
      cancelText: 'Hủy bỏ',
      isDanger: true
    });
    if (!confirmed) return;

    try {
      const deleteFilesParam = optionChecked ? 'true' : 'false';
      const res = await fetch(`/api/history/${encodeURIComponent(taskId)}?delete_files=${deleteFilesParam}`, {
        method: 'DELETE'
      });
      if (!res.ok) {
        let detail = `Không thể xóa dự án (${res.status})`;
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      showToast(data.message || 'Đã xóa dự án khỏi lịch sử.', 'success');
      await loadHistory();
      window.dispatchEvent(new CustomEvent('batch:refresh'));
      if (window.refreshBatchStatus) window.refreshBatchStatus();
    } catch (err) {
      showErrorModal({
        title: 'Không thể xóa dự án',
        message: err.message
      });
    }
  }

  function renderHistoryItems(items, isFiltered = false) {
    if (!historyList) return;
    historyList.replaceChildren();

    if (!items.length) {
      if (isFiltered && allItems.length > 0) {
        historyList.appendChild(createEmptyBox('Không tìm thấy dự án phù hợp'));
      } else {
        historyList.appendChild(
          createEmptyBox(
            'Chưa có dự án nào',
            'Các video đã xử lý sẽ tự động hiển thị tại đây.',
            ARCHIVE_ICON_PATHS
          )
        );
      }
      return;
    }

    // Group by date
    const grouped = new Map();
    items.forEach(item => {
      const date = String(item.date || 'Hôm nay');
      if (!grouped.has(date)) grouped.set(date, []);
      grouped.get(date).push(item);
    });

    const fragment = document.createDocumentFragment();

    for (const [date, dateItems] of grouped.entries()) {
      const groupEl = document.createElement('div');
      groupEl.className = 'sf-history-group';

      const dateHeader = document.createElement('div');
      dateHeader.className = 'sf-history-date';
      dateHeader.textContent = date;
      groupEl.appendChild(dateHeader);

      const itemsContainer = document.createElement('div');
      itemsContainer.className = 'sf-history-items';

      dateItems.forEach(item => {
        const filename = String(item.filename || '');
        const status = String(item.status || 'pending');
        const taskId = String(item.task_id || '');
        const finalVideoUrl = String(item.final_video_url || '');
        const srtUrl = String(item.srt_url || '');
        const videoUrl = String(item.video_url || '');
        const timeStr = String(item.time || '');

        const row = document.createElement('div');
        row.className = 'history-item sf-history-item';

        // Top line: status dot + filename + time
        const rowTop = document.createElement('div');
        rowTop.className = 'sf-history-row-top';

        const titleWrap = document.createElement('div');
        titleWrap.className = 'sf-history-title-wrap';

        const dot = document.createElement('span');
        const statusMeta = getHistoryStatusMeta(status);
        dot.className = `sf-history-dot ${statusMeta.dotClass}`;
        dot.setAttribute('aria-hidden', 'true');

        const nameEl = document.createElement('span');
        nameEl.className = 'sf-history-name';
        nameEl.textContent = filename;
        nameEl.title = filename;

        titleWrap.append(dot, nameEl);

        const timeEl = document.createElement('span');
        timeEl.className = 'sf-history-time';
        timeEl.textContent = timeStr;

        rowTop.append(titleWrap, timeEl);

        // Footer line: status label + actions
        const rowFoot = document.createElement('div');
        rowFoot.className = 'sf-history-row-foot';

        const statusEl = document.createElement('span');
        statusEl.className = statusMeta.statusClass
          ? `sf-history-status ${statusMeta.statusClass}`
          : 'sf-history-status';
        statusEl.textContent = statusMeta.label;

        const actionsEl = document.createElement('div');
        actionsEl.className = 'sf-history-actions';

        if (status === 'done') {
          const btnView = document.createElement('button');
          btnView.type = 'button';
          btnView.className = 'btn-view-history sf-hbtn sf-hbtn--accent';
          btnView.dataset.taskId = taskId;
          btnView.dataset.videoUrl = finalVideoUrl;
          btnView.appendChild(createSvgIcon(PLAY_ICON_PATHS, { strokeWidth: '1.85' }));
          const viewSpan = document.createElement('span');
          viewSpan.textContent = 'Xem';
          btnView.appendChild(viewSpan);

          btnView.addEventListener('click', (e) => {
            e.stopPropagation();
            const target = e.currentTarget;
            closeDrawer({ restoreFocus: false });
            window.dispatchEvent(new CustomEvent('history:view', {
              detail: { videoUrl: target.dataset.videoUrl, taskId: target.dataset.taskId }
            }));
          });
          actionsEl.appendChild(btnView);
        }

        if (status === 'done' || item.has_srt === true) {
          const btnEdit = document.createElement('button');
          btnEdit.type = 'button';
          btnEdit.className = 'btn-edit-history sf-hbtn';
          btnEdit.dataset.taskId = taskId;
          btnEdit.dataset.srtUrl = srtUrl;
          btnEdit.dataset.videoUrl = videoUrl;
          btnEdit.appendChild(createSvgIcon(EDIT_ICON_PATHS, { strokeWidth: '1.85' }));
          const editSpan = document.createElement('span');
          editSpan.textContent = 'Chỉnh sửa';
          btnEdit.appendChild(editSpan);

          btnEdit.addEventListener('click', (e) => {
            e.stopPropagation();
            const target = e.currentTarget;
            closeDrawer({ restoreFocus: false });
            window.dispatchEvent(new CustomEvent('history:edit', {
              detail: {
                taskId: target.dataset.taskId,
                srtUrl: target.dataset.srtUrl,
                videoUrl: target.dataset.videoUrl
              }
            }));
          });
          actionsEl.appendChild(btnEdit);
        }

        if (item.is_active === true || status === 'processing') {
          const btnCancel = document.createElement('button');
          btnCancel.type = 'button';
          btnCancel.className = 'btn-cancel-history sf-hbtn sf-hbtn--warn';
          btnCancel.dataset.taskId = taskId;
          btnCancel.title = 'Hủy tác vụ đang chạy';
          btnCancel.appendChild(createSvgIcon(CANCEL_ICON_PATHS, { strokeWidth: '1.85' }));
          const cancelSpan = document.createElement('span');
          cancelSpan.textContent = 'Hủy';
          btnCancel.appendChild(cancelSpan);

          btnCancel.addEventListener('click', (e) => {
            e.stopPropagation();
            handleCancelHistoryTask(taskId, filename);
          });
          actionsEl.appendChild(btnCancel);
        }

        const btnDelete = document.createElement('button');
        btnDelete.type = 'button';
        btnDelete.className = 'btn-delete-history sf-hbtn sf-hbtn--danger';
        btnDelete.dataset.taskId = taskId;
        btnDelete.title = 'Xóa dự án khỏi lịch sử';
        btnDelete.appendChild(createSvgIcon(TRASH_ICON_PATHS, { strokeWidth: '1.85' }));
        const deleteSpan = document.createElement('span');
        deleteSpan.textContent = 'Xóa';
        btnDelete.appendChild(deleteSpan);

        btnDelete.addEventListener('click', (e) => {
          e.stopPropagation();
          handleDeleteHistoryItem(taskId, filename);
        });
        actionsEl.appendChild(btnDelete);

        rowFoot.append(statusEl, actionsEl);
        row.append(rowTop, rowFoot);
        itemsContainer.appendChild(row);
      });

      groupEl.appendChild(itemsContainer);
      fragment.appendChild(groupEl);
    }

    historyList.appendChild(fragment);
  }

  // Refresh history from outside
  window.refreshHistory = loadHistory;
}
