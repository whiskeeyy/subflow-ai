// frontend/js/history.js — Project History Slide-Over Drawer (XSS-Safe Studio UI)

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
    if (e.key === 'Escape' && isDrawerOpen()) {
      e.preventDefault();
      closeDrawer({ restoreFocus: true });
    }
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
        const dotMod = status === 'done'
          ? 'sf-history-dot--done'
          : status === 'processing'
            ? 'sf-history-dot--processing'
            : 'sf-history-dot--idle';
        dot.className = `sf-history-dot ${dotMod}`;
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
        statusEl.className = status === 'processing'
          ? 'sf-history-status sf-history-status--processing'
          : 'sf-history-status';
        statusEl.textContent = status === 'done'
          ? 'Hoàn thành'
          : status === 'processing'
            ? 'Đang xử lý'
            : 'Chờ xử lý';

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

          actionsEl.append(btnView, btnEdit);
        }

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
