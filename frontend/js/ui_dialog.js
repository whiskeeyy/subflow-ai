// frontend/js/ui_dialog.js — Studio Dialog & Unified Toast System (XSS-Safe)

const SVG_NS = 'http://www.w3.org/2000/svg';

function createSvgIcon(paths, { className = '', strokeWidth = '1.85', viewBox = '0 0 24 24' } = {}) {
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

const TOAST_ICONS = {
  success: [
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M5 13l4 4L19 7' } }
  ],
  warning: [
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M12 9v3.5m0 3.5h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z' } }
  ],
  error: [
    { tag: 'circle', attrs: { cx: '12', cy: '12', r: '8.5' } },
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M12 8v4m0 4h.01' } }
  ],
  info: [
    { tag: 'circle', attrs: { cx: '12', cy: '12', r: '8.5' } },
    { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M12 11v5m0-8h.01' } }
  ]
};

const CLOSE_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M6 18L18 6M6 6l12 12' } }
];

let activeErrorKeyHandler = null;
let activeConfirmKeyHandler = null;

/**
 * Renders a non-blocking, XSS-safe toast notification from top-right and auto-dismisses.
 * @param {string} message - Toast description
 * @param {'info'|'success'|'warning'|'error'} [type='info'] - Severity category
 * @param {number} [duration=3500] - Duration in milliseconds before fading out
 */
export function showToast(message, type = 'info', duration = 3500) {
  let container = document.getElementById('toastContainer');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toastContainer';
    container.className = 'sf-toast-stack';
    container.setAttribute('aria-live', 'polite');
    container.setAttribute('aria-atomic', 'false');
    document.body.appendChild(container);
  }

  const safeType = Object.prototype.hasOwnProperty.call(TOAST_ICONS, type) ? type : 'info';
  const safeDuration = Math.max(800, Number(duration) || 3500);

  const toast = document.createElement('div');
  toast.className = `sf-toast sf-toast--${safeType}`;
  toast.setAttribute('role', safeType === 'error' ? 'alert' : 'status');

  const icon = createSvgIcon(TOAST_ICONS[safeType], { className: 'sf-toast-icon' });

  const msgEl = document.createElement('p');
  msgEl.className = 'sf-toast-msg';
  msgEl.textContent = String(message ?? '');

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'btn-close-toast sf-toast-close';
  closeBtn.setAttribute('aria-label', 'Đóng thông báo');
  closeBtn.appendChild(createSvgIcon(CLOSE_ICON_PATHS));

  const progressBar = document.createElement('div');
  progressBar.className = 'toast-progress sf-toast-progress';
  progressBar.style.transitionDuration = `${safeDuration}ms`;

  toast.append(icon, msgEl, closeBtn, progressBar);
  container.appendChild(toast);

  requestAnimationFrame(() => {
    toast.classList.add('is-visible');
    requestAnimationFrame(() => {
      progressBar.style.width = '0%';
    });
  });

  let dismissed = false;
  const dismissTimer = setTimeout(dismiss, safeDuration);

  function dismiss() {
    if (dismissed) return;
    dismissed = true;
    clearTimeout(dismissTimer);
    toast.classList.remove('is-visible');
    setTimeout(() => {
      if (toast.parentElement) toast.parentElement.removeChild(toast);
    }, 240);
  }

  closeBtn.addEventListener('click', dismiss);
}

/**
 * Displays the Studio Error Modal with category, actionable advice, and technical traceback.
 * @param {Object} options
 * @param {string} options.title - Short informative title
 * @param {string} options.message - User-friendly error message
 * @param {string} [options.suggestion] - Actionable suggestion or advice
 * @param {string} [options.details] - Technical traceback or command log
 * @param {string} [options.actionText] - Label for primary button (e.g. "Mở Cài đặt")
 * @param {Function} [options.onAction] - Callback when primary button is clicked
 */
export function showErrorModal({ title, message, suggestion, details, actionText, onAction }) {
  const modal = document.getElementById('studioErrorModal');
  if (!modal) {
    console.error('studioErrorModal element not found in DOM');
    return;
  }

  if (activeErrorKeyHandler) {
    document.removeEventListener('keydown', activeErrorKeyHandler, true);
    activeErrorKeyHandler = null;
  }

  const titleEl = document.getElementById('studioErrorTitle');
  const messageEl = document.getElementById('studioErrorMessage');
  const suggestionContainer = document.getElementById('studioErrorSuggestionContainer');
  const suggestionText = document.getElementById('studioErrorSuggestionText');
  const detailsContainer = document.getElementById('studioErrorDetailsContainer');
  const detailsText = document.getElementById('studioErrorDetailsText');
  const btnAction = document.getElementById('studioErrorBtnAction');
  const btnClose = document.getElementById('studioErrorBtnClose');
  const btnDismiss = document.getElementById('studioErrorBtnDismiss');
  const btnCopy = document.getElementById('studioErrorBtnCopy');

  if (titleEl) titleEl.textContent = String(title || 'Đã xảy ra sự cố');
  if (messageEl) messageEl.textContent = String(message || 'Không thể hoàn tất tác vụ.');

  if (suggestion && suggestionContainer && suggestionText) {
    suggestionText.textContent = String(suggestion);
    suggestionContainer.classList.remove('hidden');
  } else if (suggestionContainer) {
    suggestionContainer.classList.add('hidden');
  }

  if (details && detailsContainer && detailsText) {
    detailsText.textContent = String(details);
    detailsContainer.classList.remove('hidden');
  } else if (detailsContainer) {
    detailsContainer.classList.add('hidden');
  }

  function closeErrorModal() {
    modal.classList.add('hidden');
    if (btnClose) btnClose.onclick = null;
    if (btnDismiss) btnDismiss.onclick = null;
    if (btnAction) btnAction.onclick = null;
    modal.onclick = null;
    if (activeErrorKeyHandler) {
      document.removeEventListener('keydown', activeErrorKeyHandler, true);
      activeErrorKeyHandler = null;
    }
  }

  if (actionText && onAction && btnAction) {
    btnAction.textContent = String(actionText);
    btnAction.classList.remove('hidden');
    btnAction.onclick = () => {
      closeErrorModal();
      onAction();
    };
  } else if (btnAction) {
    btnAction.classList.add('hidden');
    btnAction.onclick = null;
  }

  if (btnCopy) {
    btnCopy.onclick = () => {
      const fullLog = `[${title || 'Lỗi SubFlow AI'}]\n${message || ''}\n${suggestion ? 'Gợi ý: ' + suggestion + '\n' : ''}${details ? '\n--- Chi tiết kỹ thuật ---\n' + details : ''}`;
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(fullLog).then(() => {
          showToast('Đã sao chép mã lỗi vào bộ nhớ tạm!', 'success', 2000);
        }).catch(() => {
          showToast('Không thể sao chép tự động.', 'warning');
        });
      } else {
        showToast('Trình duyệt không hỗ trợ sao chép tự động.', 'warning');
      }
    };
  }

  if (btnClose) btnClose.onclick = closeErrorModal;
  if (btnDismiss) btnDismiss.onclick = closeErrorModal;
  modal.onclick = (e) => {
    if (e.target === modal) closeErrorModal();
  };

  activeErrorKeyHandler = (e) => {
    if (e.key === 'Escape' && !modal.classList.contains('hidden')) {
      e.preventDefault();
      e.stopPropagation();
      e.stopImmediatePropagation();
      closeErrorModal();
    }
  };
  document.addEventListener('keydown', activeErrorKeyHandler, true);

  modal.classList.remove('hidden');
}

function openConfirmDialog({
  title,
  message,
  confirmText = 'Đồng ý',
  cancelText = 'Hủy bỏ',
  isDanger = false,
  showOption = false,
  optionLabel = '',
  optionChecked = false
}) {
  return new Promise((resolve) => {
    const modal = document.getElementById('studioConfirmModal');
    if (!modal) {
      console.error('studioConfirmModal element not found in DOM');
      resolve({ confirmed: false, optionChecked: false });
      return;
    }

    if (activeConfirmKeyHandler) {
      document.removeEventListener('keydown', activeConfirmKeyHandler, true);
      activeConfirmKeyHandler = null;
    }

    const shell = modal.querySelector('.sf-dialog-shell--warn');
    const icon = modal.querySelector('.sf-modal-icon--warn');
    const titleEl = document.getElementById('studioConfirmTitle');
    const msgEl = document.getElementById('studioConfirmMessage');
    const optionWrap = document.getElementById('studioConfirmOptionWrap');
    const optionCheckbox = document.getElementById('studioConfirmOptionCheckbox');
    const optionLabelEl = document.getElementById('studioConfirmOptionLabel');
    const btnConfirm = document.getElementById('studioConfirmBtnYes');
    const btnCancel = document.getElementById('studioConfirmBtnNo');

    if (shell) shell.classList.toggle('is-danger', Boolean(isDanger));
    if (icon) icon.classList.toggle('is-danger', Boolean(isDanger));
    if (titleEl) titleEl.textContent = String(title || 'Xác nhận');
    if (msgEl) msgEl.textContent = String(message || '');

    if (optionWrap) {
      if (showOption && optionLabel) {
        optionWrap.classList.remove('hidden');
        if (optionCheckbox) optionCheckbox.checked = Boolean(optionChecked);
        if (optionLabelEl) optionLabelEl.textContent = String(optionLabel);
      } else {
        optionWrap.classList.add('hidden');
        if (optionCheckbox) optionCheckbox.checked = false;
      }
    }

    if (btnConfirm) {
      btnConfirm.textContent = String(confirmText || 'Đồng ý');
      btnConfirm.className = isDanger ? 'sf-btn-danger sf-btn-sm' : 'sf-btn-primary sf-btn-sm';
    }
    if (btnCancel) btnCancel.textContent = String(cancelText || 'Hủy bỏ');

    let settled = false;
    function cleanup(confirmed) {
      if (settled) return;
      settled = true;
      const checkedVal = Boolean(showOption && optionCheckbox?.checked);
      modal.classList.add('hidden');
      if (optionWrap) optionWrap.classList.add('hidden');
      if (btnConfirm) btnConfirm.onclick = null;
      if (btnCancel) btnCancel.onclick = null;
      modal.onclick = null;
      if (activeConfirmKeyHandler) {
        document.removeEventListener('keydown', activeConfirmKeyHandler, true);
        activeConfirmKeyHandler = null;
      }
      resolve({ confirmed: Boolean(confirmed), optionChecked: confirmed ? checkedVal : false });
    }

    if (btnConfirm) btnConfirm.onclick = () => cleanup(true);
    if (btnCancel) btnCancel.onclick = () => cleanup(false);
    modal.onclick = (e) => {
      if (e.target === modal) cleanup(false);
    };

    activeConfirmKeyHandler = (e) => {
      if (e.key === 'Escape' && !modal.classList.contains('hidden')) {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        cleanup(false);
      }
    };
    document.addEventListener('keydown', activeConfirmKeyHandler, true);

    modal.classList.remove('hidden');
  });
}

/**
 * Displays an asynchronous confirmation modal.
 * @param {Object} options
 * @param {string} options.title - Confirmation title
 * @param {string} options.message - Confirmation description
 * @param {string} [options.confirmText='Đồng ý'] - Confirmation button label
 * @param {string} [options.cancelText='Hủy bỏ'] - Cancel button label
 * @param {boolean} [options.isDanger=false] - Whether primary action is destructive
 * @returns {Promise<boolean>} Resolves true if confirmed, false if cancelled
 */
export function showConfirmModal({ title, message, confirmText = 'Đồng ý', cancelText = 'Hủy bỏ', isDanger = false }) {
  return openConfirmDialog({
    title,
    message,
    confirmText,
    cancelText,
    isDanger,
    showOption: false
  }).then(({ confirmed }) => confirmed);
}

/**
 * Displays an asynchronous confirmation modal with an additional checkbox option.
 * @param {Object} options
 * @param {string} options.title - Confirmation title
 * @param {string} options.message - Confirmation description
 * @param {string} options.optionLabel - Checkbox option label
 * @param {boolean} [options.optionChecked=false] - Initial checkbox state
 * @param {string} [options.confirmText='Đồng ý'] - Confirmation button label
 * @param {string} [options.cancelText='Hủy bỏ'] - Cancel button label
 * @param {boolean} [options.isDanger=false] - Whether primary action is destructive
 * @returns {Promise<{confirmed: boolean, optionChecked: boolean}>}
 */
export function showConfirmWithOption({
  title,
  message,
  optionLabel,
  optionChecked = false,
  confirmText = 'Đồng ý',
  cancelText = 'Hủy bỏ',
  isDanger = false
}) {
  return openConfirmDialog({
    title,
    message,
    optionLabel,
    optionChecked,
    confirmText,
    cancelText,
    isDanger,
    showOption: true
  });
}
