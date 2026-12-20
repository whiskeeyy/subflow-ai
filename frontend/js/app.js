import { parseSRT, serializeCuesToSRT, hexToAssBgr, downloadBlob } from './utils.js';
import { initPlayer } from './player.js';
import { initEditor } from './editor.js';
import { initPipeline } from './pipeline.js';
import { initHistoryDrawer } from './history.js';
import { initBatchQueue } from './batch.js';
import { initSettings, openSettingsModal } from './settings.js';
import { initWizard } from './wizard.js';
import { showToast, showErrorModal, showConfirmModal } from './ui_dialog.js';

// --- State ---
let cues = [];
let originalAiSrt = '';
let currentTaskId = '';
let currentTaskTitle = '';
let lastActiveCueId = null;
let selectedFile = null;
let lastOutputDir = '';
let currentWorkspaceTab = 'single';

// --- DOM Elements ---
const $ = id => document.getElementById(id);
const dropzone = $('dropzone');
const videoFileInput = $('videoFileInput');
const fileSelectedBadge = $('fileSelectedBadge');
const selectedFileName = $('selectedFileName');
const selectedFileSize = $('selectedFileSize');
const btnStart = $('btnStart');
const btnStartText = $('btnStartText');
const btnSpinner = $('btnSpinner');
const progressSection = $('progressSection');
const progressBar = $('progressBar');
const progressPercent = $('progressPercent');
const progressStepLabel = $('progressStepLabel');
const btnCancelTask = $('btnCancelTask');
const btnResetWorkspace = $('btnResetWorkspace');
const progressLiveText = $('progressLiveText');
const progressMetricTime = $('progressMetricTime');
const progressMetricSpeed = $('progressMetricSpeed');
const srtEditorSection = $('srtEditorSection');
const previewVideoWrapper = $('previewVideoWrapper');
const previewPlayer = $('previewPlayer');
const subOverlay = $('subOverlay');
const videoRatioBadge = $('videoRatioBadge');
const previewResText = $('previewResText');
const cueCardsContainer = $('cueCardsContainer');
const studioQualityBar = $('studioQualityBar');
const srtTextarea = $('srtTextarea');
const cueCountBadge = $('cueCountBadge');
const btnToggleEditorMode = $('btnToggleEditorMode');
const toggleModeIcon = $('toggleModeIcon');
const toggleModeText = $('toggleModeText');
const btnRetranslateAll = $('btnRetranslateAll');
const btnExportSrt = $('btnExportSrt');
const btnExportVtt = $('btnExportVtt');
const btnResetSrt = $('btnResetSrt');
const btnConfirmSrt = $('btnConfirmSrt');
const subColorPicker = $('subColorPicker');
const subColorVal = $('subColorVal');
const subFontSizeSlider = $('subFontSizeSlider');
const subFontSizeVal = $('subFontSizeVal');
const subMarginVSlider = $('subMarginVSlider');
const subMarginVVal = $('subMarginVVal');
const resultCard = $('resultCard');
const finalVideoPlayer = $('finalVideoPlayer');
const btnDownloadFinalVideo = $('btnDownloadFinalVideo');
const btnBackToEditor = $('btnBackToEditor');
const outputDirPath = $('outputDirPath');
const btnOpenFolder = $('btnOpenFolder');
const terminalLogs = $('terminalLogs');
const btnClearLog = $('btnClearLog');
const connectionStatus = $('connectionStatus');

// --- Navbar & Workspace DOM Elements ---
const tabBtnSingle = $('tabBtnSingle');
const tabBtnBatch = $('tabBtnBatch');
const singleWorkflowSection = $('singleWorkflowSection');
const batchWorkflowSection = $('batchWorkflowSection');
const batchDropzone = $('batchDropzone');
const batchFileInput = $('batchFileInput');
const btnNavOpenFolder = $('btnNavOpenFolder');
const btnNavSettings = $('btnNavSettings');
const hwStatusPill = $('hwStatusPill');

// --- Quick Run Bar DOM Elements ---
const quickSingleModel = $('quickSingleModel');
const quickSingleLang = $('quickSingleLang');
const quickSingleEngine = $('quickSingleEngine');
const quickSingleBadge = $('quickSingleBadge');
const btnQuickSingleReset = $('btnQuickSingleReset');
const quickBatchModel = $('quickBatchModel');
const quickBatchLang = $('quickBatchLang');
const quickBatchEngine = $('quickBatchEngine');
const quickBatchBadge = $('quickBatchBadge');
const btnQuickBatchReset = $('btnQuickBatchReset');

let cachedSettingsSnapshot = null;
let cachedModelsList = [];
let cachedHasOpenAiKey = false;
let quickRunInitialized = false;

function getQuickBarRefs(mode) {
  if (mode === 'batch') {
    return {
      model: quickBatchModel,
      lang: quickBatchLang,
      engine: quickBatchEngine,
      badge: quickBatchBadge,
      resetBtn: btnQuickBatchReset
    };
  }
  return {
    model: quickSingleModel,
    lang: quickSingleLang,
    engine: quickSingleEngine,
    badge: quickSingleBadge,
    resetBtn: btnQuickSingleReset
  };
}

function getSettingsDefaults() {
  const s = cachedSettingsSnapshot || (typeof getSettings === 'function' ? getSettings() : null);
  return {
    whisper_model: s?.ai?.whisper_model || 'base',
    language: s?.ai?.language || 'zh',
    translation_engine: s?.translation?.engine || 'google_gtx'
  };
}

function populateQuickModelOptions(selectEl, models, desiredValue) {
  if (!selectEl) return;
  selectEl.replaceChildren();
  const safeModels = Array.isArray(models) ? models : [];
  if (!safeModels.length) {
    const opt = document.createElement('option');
    opt.value = desiredValue || 'base';
    opt.textContent = desiredValue || 'base';
    selectEl.appendChild(opt);
    return;
  }

  let matchedInstalled = false;
  let firstInstalledId = '';

  safeModels.forEach(m => {
    const id = String(m.id ?? '');
    const name = String(m.name ?? id);
    const installed = Boolean(m.installed);
    const opt = document.createElement('option');
    opt.value = id;
    opt.textContent = installed ? name : `${name} (chưa tải)`;
    opt.disabled = !installed;
    selectEl.appendChild(opt);
    if (installed && !firstInstalledId) firstInstalledId = id;
    if (installed && id === desiredValue) matchedInstalled = true;
  });

  if (matchedInstalled) {
    selectEl.value = desiredValue;
  } else if (firstInstalledId) {
    selectEl.value = firstInstalledId;
  } else if (safeModels.length > 0) {
    selectEl.value = String(safeModels[0].id ?? '');
  }
}

function syncQuickEngineOptions(selectEl, desiredEngine) {
  if (!selectEl) return;
  const openaiOpt = selectEl.querySelector('option[value="openai"]');
  if (openaiOpt) {
    openaiOpt.disabled = !cachedHasOpenAiKey;
    openaiOpt.textContent = cachedHasOpenAiKey
      ? 'OpenAI GPT-4o mini'
      : 'OpenAI GPT-4o mini (chưa có API key)';
  }
  const target = (desiredEngine === 'openai' && !cachedHasOpenAiKey)
    ? 'google_gtx'
    : (desiredEngine || 'google_gtx');
  selectEl.value = target;
}

function updateQuickBarBadge(mode) {
  const refs = getQuickBarRefs(mode);
  if (!refs.badge) return;
  const defaults = getSettingsDefaults();
  const selectedModelOpt = refs.model?.selectedOptions?.[0];
  const modelSelectable = Boolean(selectedModelOpt && !selectedModelOpt.disabled);
  const modelVal = refs.model?.value || defaults.whisper_model;
  const langVal = refs.lang?.value || defaults.language;
  const selectedEngineOpt = refs.engine?.selectedOptions?.[0];
  const engineVal = (selectedEngineOpt && !selectedEngineOpt.disabled)
    ? refs.engine.value
    : 'google_gtx';

  const defaultModelInstalled = cachedModelsList.some(
    m => String(m.id ?? '') === defaults.whisper_model && Boolean(m.installed)
  );
  const firstInstalledModel = cachedModelsList.find(m => Boolean(m.installed));
  const effectiveDefaultModel = defaultModelInstalled
    ? defaults.whisper_model
    : (firstInstalledModel ? String(firstInstalledModel.id ?? '') : defaults.whisper_model);
  const effectiveDefaultEngine = (defaults.translation_engine === 'openai' && !cachedHasOpenAiKey)
    ? 'google_gtx'
    : defaults.translation_engine;

  const isCustom = (
    (modelSelectable && modelVal !== effectiveDefaultModel) ||
    langVal !== defaults.language ||
    engineVal !== effectiveDefaultEngine
  );
  refs.badge.classList.toggle('is-custom', isCustom);
  refs.badge.textContent = isCustom ? 'Đã tùy chỉnh lần chạy' : 'Chỉ áp dụng lần chạy này';
}

function syncQuickBarToDefaults(mode) {
  const refs = getQuickBarRefs(mode);
  const defaults = getSettingsDefaults();
  populateQuickModelOptions(refs.model, cachedModelsList, defaults.whisper_model);
  if (refs.lang) refs.lang.value = defaults.language;
  syncQuickEngineOptions(refs.engine, defaults.translation_engine);
  updateQuickBarBadge(mode);
}

function applyQuickRunOptionsToMode(mode, opts) {
  if (!opts || typeof opts !== 'object') return;
  const refs = getQuickBarRefs(mode);
  if (opts.whisper_model) {
    populateQuickModelOptions(refs.model, cachedModelsList, opts.whisper_model);
  }
  if (refs.lang && opts.language) {
    refs.lang.value = opts.language;
  }
  if (refs.engine && opts.translation_engine) {
    syncQuickEngineOptions(refs.engine, opts.translation_engine);
  }
  updateQuickBarBadge(mode);
}

function refreshQuickBarModels(models, { snapToDefaults = false } = {}) {
  cachedModelsList = Array.isArray(models) ? models : [];
  const defaults = getSettingsDefaults();
  ['single', 'batch'].forEach(mode => {
    const refs = getQuickBarRefs(mode);
    const preferred = snapToDefaults ? defaults.whisper_model : (refs.model?.value || defaults.whisper_model);
    populateQuickModelOptions(refs.model, cachedModelsList, preferred);
    updateQuickBarBadge(mode);
  });
}

function getQuickRunOptions(mode) {
  const refs = getQuickBarRefs(mode);
  const defaults = getSettingsDefaults();
  const selectedModelOpt = refs.model?.selectedOptions?.[0];
  const modelVal = selectedModelOpt && !selectedModelOpt.disabled ? refs.model.value : defaults.whisper_model;
  const selectedEngineOpt = refs.engine?.selectedOptions?.[0];
  const engineVal = (selectedEngineOpt && !selectedEngineOpt.disabled)
    ? refs.engine.value
    : 'google_gtx';
  return {
    whisper_model: modelVal || defaults.whisper_model,
    language: refs.lang?.value || defaults.language,
    translation_engine: engineVal || 'google_gtx'
  };
}

function getActiveQuickEngine() {
  const refs = getQuickBarRefs(currentWorkspaceTab === 'batch' ? 'batch' : 'single');
  const selectedEngineOpt = refs.engine?.selectedOptions?.[0];
  if (selectedEngineOpt && !selectedEngineOpt.disabled && refs.engine.value) {
    return refs.engine.value;
  }
  const defaults = getSettingsDefaults();
  if (defaults.translation_engine === 'openai' && !cachedHasOpenAiKey) {
    return 'google_gtx';
  }
  return defaults.translation_engine || 'google_gtx';
}

// --- Helpers ---
function appendLog(message, type = 'info') {
  const time = new Date().toLocaleTimeString('vi-VN');
  const line = document.createElement('div');
  let typeClass = 'sf-log-line--info', tag = '[INFO]';
  if (type === 'success') { typeClass = 'sf-log-line--success'; tag = '[OK]'; }
  else if (type === 'warn') { typeClass = 'sf-log-line--warn'; tag = '[ACTION]'; }
  else if (type === 'error') { typeClass = 'sf-log-line--error'; tag = '[ERROR]'; }
  else if (type === 'system') { typeClass = 'sf-log-line--system'; tag = '[TASK]'; }
  line.className = `sf-log-line ${typeClass}`;

  const timeEl = document.createElement('span');
  timeEl.className = 'sf-log-time';
  timeEl.textContent = `[${time}]`;

  const tagEl = document.createElement('span');
  tagEl.className = 'sf-log-tag';
  tagEl.textContent = tag;

  const msgEl = document.createElement('span');
  msgEl.className = 'sf-log-msg';
  msgEl.textContent = String(message ?? '');

  line.append(timeEl, tagEl, msgEl);
  terminalLogs.appendChild(line);
  terminalLogs.scrollTop = terminalLogs.scrollHeight;
}

function updateConnectionStatus(state) {
  if (!connectionStatus) return;
  connectionStatus.dataset.state = state;
  if (state === 'ready') {
    connectionStatus.innerHTML = `<span class="sf-status-dot sf-status-dot--ready" aria-hidden="true"></span><span>Sẵn sàng</span>`;
  } else if (state === 'processing') {
    connectionStatus.innerHTML = `<span class="sf-status-dot sf-status-dot--processing" aria-hidden="true"></span><span>Đang xử lý</span>`;
  } else {
    connectionStatus.innerHTML = `<span class="sf-status-dot sf-status-dot--offline" aria-hidden="true"></span><span>Chưa kết nối</span>`;
  }
}

function updateProgress(percent, message, liveText = '', metrics = null) {
  progressBar.style.width = `${percent}%`;
  progressPercent.textContent = `${percent}%`;
  if (message) progressStepLabel.textContent = message;

  if (progressLiveText) {
    if (liveText && liveText.trim()) {
      progressLiveText.textContent = `"${liveText.trim()}"`;
      progressLiveText.classList.remove('opacity-50');
    } else if (percent >= 100) {
      progressLiveText.textContent = 'Đã hoàn tất toàn bộ quy trình!';
    } else {
      progressLiveText.textContent = 'Đang xử lý luồng AI trong nền...';
      progressLiveText.classList.add('opacity-50');
    }
  }

  if (metrics) {
    if (progressMetricTime && metrics.time) {
      progressMetricTime.textContent = metrics.time;
      progressMetricTime.classList.remove('hidden');
    }
    if (progressMetricSpeed) {
      let speedStr = '';
      if (metrics.fps && metrics.fps !== '0') speedStr += `${metrics.fps} FPS `;
      if (metrics.speed && metrics.speed !== '0') speedStr += `• ${metrics.speed}`;
      if (metrics.eta_seconds && metrics.eta_seconds > 0) speedStr += ` • ~${Math.round(metrics.eta_seconds)}s`;
      if (speedStr.trim()) {
        progressMetricSpeed.textContent = speedStr.trim();
        progressMetricSpeed.classList.remove('hidden');
      } else if (metrics.completed_cues && metrics.total_cues) {
        progressMetricSpeed.textContent = `${metrics.completed_cues}/${metrics.total_cues} câu`;
        progressMetricSpeed.classList.remove('hidden');
      }
    }
  }
}

function setProcessingState(isProcessing) {
  if (isProcessing) {
    btnStart.disabled = true;
    btnSpinner.classList.remove('hidden');
    btnStartText.textContent = 'Đang xử lý video...';
    progressSection.classList.remove('hidden');
    resultCard.classList.add('hidden');
    updateConnectionStatus('processing');
  } else {
    btnStart.disabled = false;
    btnSpinner.classList.add('hidden');
    btnStartText.textContent = 'Bắt đầu chuyển đổi & bóc phụ đề';
  }
}

function setSubmittingState(isSubmitting, isReRender = false) {
  if (isSubmitting) {
    btnConfirmSrt.disabled = true;
    btnConfirmSrt.innerHTML = `<svg class="sf-btn-spinner animate-spin" fill="none" viewBox="0 0 24 24" aria-hidden="true"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg><span>Đang tiến hành nhúng phụ đề bằng FFmpeg...</span>`;
  } else {
    btnConfirmSrt.disabled = false;
    btnConfirmSrt.innerHTML = isReRender
      ? `<span>Cập nhật &amp; nhúng lại phụ đề</span><svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg>`
      : `<span>Xác nhận &amp; nhúng phụ đề vào video</span><svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M14 5l7 7m0 0l-7 7m7-7H3"/></svg>`;
  }
}

// --- Init modules ---
const { syncLiveOverlay } = initPlayer({ previewPlayer, previewVideoWrapper, subOverlay, videoRatioBadge, previewResText,
  getCues: () => cues,
  setLastActiveCueId: (id) => { lastActiveCueId = id; },
  getLastActiveCueId: () => lastActiveCueId,
  cueCardsContainer
});

const { renderCueCards, updateSubOverlayStyle, updateQualityBar, getIsRawMode } = initEditor({
  cueCardsContainer, studioQualityBar, srtTextarea, cueCountBadge, btnToggleEditorMode, toggleModeIcon, toggleModeText,
  btnExportSrt, btnExportVtt, btnResetSrt, subColorPicker, subColorVal, subFontSizeSlider, subFontSizeVal,
  subMarginVSlider, subMarginVVal, subOverlay, previewPlayer, appendLog,
  getCues: () => cues,
  setCues: (c) => { cues = c; },
  getOriginalAiSrt: () => originalAiSrt,
  syncLiveOverlay,
  onRetranslateCue: handleRetranslateSingleCue
});

async function handleRetranslateSingleCue(index) {
  if (!currentTaskId) {
    showToast('Chưa xác định mã tác vụ để dịch lại câu này.', 'warning');
    return;
  }
  if (getIsRawMode()) cues = parseSRT(srtTextarea.value);
  if (index < 0 || index >= cues.length) return;

  const reqTaskId = currentTaskId;
  const scrollTop = cueCardsContainer.scrollTop;
  const activeEngine = getActiveQuickEngine();
  appendLog(`Đang dịch lại câu #${index + 1} (${activeEngine})...`, 'system');

  try {
    const res = await fetch(`/api/tasks/${encodeURIComponent(reqTaskId)}/retranslate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        mode: 'cues',
        cue_indices: [index + 1],
        current_srt: serializeCuesToSRT(cues),
        engine: activeEngine
      })
    });
    if (!res.ok) {
      let detail = `Không thể dịch lại câu phụ đề (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    const data = await res.json();
    if (currentTaskId !== reqTaskId) return;
    const newSrt = data.srt_content || '';
    srtTextarea.value = newSrt;
    cues = parseSRT(newSrt);
    renderCueCards();
    cueCardsContainer.scrollTop = scrollTop;
    const updatedCard = cueCardsContainer.querySelector(`.cue-card[data-index="${index}"]`);
    updatedCard?.querySelector('.cue-text')?.focus({ preventScroll: true });
    syncLiveOverlay();
    if (data.fallback_used) {
      appendLog('Chưa cấu hình OpenAI API key hợp lệ — đã tự động dịch bằng Google + MyMemory.', 'warn');
      showToast('Chưa có OpenAI API key — đã dịch bằng Google + MyMemory.', 'warning');
    } else {
      appendLog(data.message || `Đã dịch lại câu #${index + 1}.`, 'success');
      showToast(data.message || `Đã dịch lại câu #${index + 1}!`, 'success');
    }
  } catch (err) {
    appendLog(`Lỗi dịch lại câu #${index + 1}: ${err.message}`, 'error');
    showErrorModal({
      title: 'Dịch lại câu phụ đề thất bại',
      message: err.message
    });
  }
}

btnRetranslateAll?.addEventListener('click', async () => {
  if (!currentTaskId) {
    showToast('Chưa xác định mã tác vụ để dịch lại toàn bộ phụ đề.', 'warning');
    return;
  }
  if (btnRetranslateAll.disabled) return;
  if (getIsRawMode()) cues = parseSRT(srtTextarea.value);

  const reqTaskId = currentTaskId;
  const activeEngine = getActiveQuickEngine();
  const engineLabel = activeEngine === 'openai' ? 'OpenAI GPT-4o mini' : 'Google + MyMemory';
  const confirmed = await showConfirmModal({
    title: 'Dịch lại toàn bộ phụ đề',
    message: `Hệ thống sẽ dịch lại toàn bộ kịch bản bằng "${engineLabel}" cùng bảng thuật ngữ hiện tại. Nội dung bạn vừa chỉnh sửa thủ công sẽ được thay thế.`,
    confirmText: 'Dịch lại toàn bộ',
    cancelText: 'Hủy bỏ',
    isDanger: false
  });
  if (!confirmed) return;

  const labelSpan = btnRetranslateAll.querySelector('span');
  const originalLabel = labelSpan ? labelSpan.textContent : 'Dịch lại toàn bộ';
  btnRetranslateAll.disabled = true;
  if (labelSpan) labelSpan.textContent = 'Đang dịch lại...';
  appendLog(`Đang dịch lại toàn bộ phụ đề cho ${reqTaskId} bằng ${engineLabel}...`, 'system');

  try {
    const res = await fetch(`/api/tasks/${encodeURIComponent(reqTaskId)}/retranslate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        mode: 'all',
        engine: activeEngine
      })
    });
    if (!res.ok) {
      let detail = `Không thể dịch lại toàn bộ phụ đề (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    const data = await res.json();
    if (currentTaskId !== reqTaskId) return;
    const newSrt = data.srt_content || '';
    originalAiSrt = newSrt;
    srtTextarea.value = newSrt;
    cues = parseSRT(newSrt);
    renderCueCards();
    syncLiveOverlay();
    if (data.fallback_used) {
      appendLog('Chưa cấu hình OpenAI API key hợp lệ — đã tự động dịch lại bằng Google + MyMemory.', 'warn');
      showToast('Chưa có OpenAI API key — đã dịch lại bằng Google + MyMemory.', 'warning');
    } else {
      appendLog(data.message || 'Đã dịch lại toàn bộ phụ đề thành công.', 'success');
      showToast(data.message || `Đã dịch lại ${data.total_cues ?? cues.length} câu phụ đề!`, 'success');
    }
  } catch (err) {
    appendLog(`Lỗi dịch lại toàn bộ: ${err.message}`, 'error');
    showErrorModal({
      title: 'Dịch lại toàn bộ thất bại',
      message: err.message
    });
  } finally {
    btnRetranslateAll.disabled = false;
    if (labelSpan) labelSpan.textContent = originalLabel;
  }
});

const { connectWebSocket, sendPhase2, cancelPipeline } = initPipeline({
  appendLog, updateProgress, setProcessingState, setSubmittingState, updateConnectionStatus,
  getCues: () => cues,
  setCues: (c) => { cues = c; },
  getIsRawMode, renderCueCards, updateSubOverlayStyle, previewPlayer,
  srtEditorSection, srtTextarea, resultCard, finalVideoPlayer, btnDownloadFinalVideo, outputDirPath,
  subColorPicker, subFontSizeSlider, subMarginVSlider, previewVideoWrapper,
  setCurrentTaskId: (id) => { currentTaskId = id; },
  getCurrentTaskId: () => currentTaskId,
  setOriginalAiSrt: (srt) => { originalAiSrt = srt; },
  setLastOutputDir: (dir) => { lastOutputDir = dir || ''; }
});

// --- Active Task Control: Cancel & Reset Workspace ---
btnCancelTask?.addEventListener('click', async () => {
  const confirmed = await showConfirmModal({
    title: 'Hủy tác vụ đang chạy',
    message: 'Bạn có chắc chắn muốn hủy tiến trình hiện tại không? Mọi tài nguyên CPU/GPU và tiến trình AI sẽ được dừng lại ngay lập tức.',
    confirmText: 'Dừng tiến trình',
    cancelText: 'Tiếp tục chạy',
    isDanger: true
  });
  if (confirmed) {
    await cancelPipeline();
  }
});

btnResetWorkspace?.addEventListener('click', () => {
  selectedFile = null;
  lastOutputDir = '';
  if (videoFileInput) videoFileInput.value = '';
  if (outputDirPath) outputDirPath.textContent = '';
  dropzone?.classList.remove('has-file', 'is-dragover');
  fileSelectedBadge.classList.add('hidden');
  progressSection.classList.add('hidden');
  srtEditorSection.classList.add('hidden');
  resultCard.classList.add('hidden');
  if (progressMetricTime) progressMetricTime.textContent = '00:00 / 00:00';
  if (progressMetricSpeed) progressMetricSpeed.textContent = '--';
  setProcessingState(false);
  try { previewPlayer.pause(); previewPlayer.src = ''; } catch(e) {}
  try { finalVideoPlayer.pause(); finalVideoPlayer.src = ''; } catch(e) {}
  cues = [];
  originalAiSrt = '';
  currentTaskId = '';
  updateQualityBar();
  updateProgress(0, 'Sẵn sàng');
  appendLog('Đã đặt lại toàn bộ không gian làm việc.', 'system');
  showToast('Đã làm mới không gian làm việc!', 'info');
});

initHistoryDrawer();

// --- Init Batch Queue ---
function loadTaskIntoEditor({ taskId, srtContent, videoUrl, filename }) {
  currentTaskId = taskId;
  currentTaskTitle = filename || taskId;
  originalAiSrt = srtContent;
  srtTextarea.value = srtContent;
  cues = parseSRT(srtContent);
  renderCueCards();
  updateSubOverlayStyle();
  if (videoUrl) {
    previewPlayer.src = `${videoUrl}?t=${Date.now()}`;
  }
  setSubmittingState(false, true);
  srtEditorSection.classList.remove('hidden');
  resultCard.classList.add('hidden');
  srtEditorSection.scrollIntoView({ behavior: 'smooth' });
  if (typeof setActiveEditorTaskId === 'function') {
    setActiveEditorTaskId(taskId);
  }
}

const {
  uploadBatchFiles,
  startPolling: startBatchPolling,
  setActiveEditorTaskId,
  getCurrentTasks,
  fetchBatchStatus
} = initBatchQueue({
  appendLog,
  loadTaskIntoEditor,
  subColorPicker,
  subFontSizeSlider,
  subMarginVSlider,
  previewVideoWrapper
});

startBatchPolling();

// --- Workspace Switching ---
function switchWorkspace(tab) {
  currentWorkspaceTab = tab;
  if (tab === 'single') {
    singleWorkflowSection?.classList.remove('hidden');
    batchWorkflowSection?.classList.add('hidden');
    tabBtnSingle?.classList.add('is-active');
    tabBtnSingle?.setAttribute('aria-selected', 'true');
    tabBtnBatch?.classList.remove('is-active');
    tabBtnBatch?.setAttribute('aria-selected', 'false');
  } else if (tab === 'batch') {
    batchWorkflowSection?.classList.remove('hidden');
    singleWorkflowSection?.classList.add('hidden');
    tabBtnBatch?.classList.add('is-active');
    tabBtnBatch?.setAttribute('aria-selected', 'true');
    tabBtnSingle?.classList.remove('is-active');
    tabBtnSingle?.setAttribute('aria-selected', 'false');
    startBatchPolling();
  }
}

tabBtnSingle?.addEventListener('click', () => switchWorkspace('single'));
tabBtnBatch?.addEventListener('click', () => switchWorkspace('batch'));

// Batch Dropzone Listeners
batchDropzone?.addEventListener('click', () => batchFileInput?.click());
batchDropzone?.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    batchFileInput?.click();
  }
});
batchDropzone?.addEventListener('dragover', (e) => {
  e.preventDefault();
  batchDropzone.classList.add('is-dragover');
});
batchDropzone?.addEventListener('dragleave', () => {
  batchDropzone.classList.remove('is-dragover');
});
batchDropzone?.addEventListener('drop', (e) => {
  e.preventDefault();
  batchDropzone.classList.remove('is-dragover');
  if (e.dataTransfer.files?.length) {
    uploadBatchFiles(Array.from(e.dataTransfer.files), getQuickRunOptions('batch'));
  }
});
batchFileInput?.addEventListener('change', (e) => {
  if (e.target.files?.length) {
    const files = Array.from(e.target.files);
    e.target.value = '';
    uploadBatchFiles(files, getQuickRunOptions('batch'));
  }
});

// --- Quick Run Bar Listeners & Sync ---
['single', 'batch'].forEach(mode => {
  const refs = getQuickBarRefs(mode);
  refs.model?.addEventListener('change', () => updateQuickBarBadge(mode));
  refs.lang?.addEventListener('change', () => updateQuickBarBadge(mode));
  refs.engine?.addEventListener('change', () => updateQuickBarBadge(mode));
  refs.resetBtn?.addEventListener('click', () => {
    syncQuickBarToDefaults(mode);
    showToast('Đã đặt lại cấu hình chạy nhanh về mặc định.', 'info', 2000);
  });
});

window.addEventListener('settings:loaded', (e) => {
  const loadedSettings = e.detail?.settings;
  const loadedDiag = e.detail?.diagnostics;
  if (!loadedSettings) return;
  cachedSettingsSnapshot = loadedSettings;
  if (typeof loadedDiag?.has_openai_key === 'boolean') {
    cachedHasOpenAiKey = loadedDiag.has_openai_key;
  } else {
    cachedHasOpenAiKey = String(loadedSettings?.translation?.api_key || '').trim().startsWith('sk-');
  }
  if (!quickRunInitialized) {
    quickRunInitialized = true;
    syncQuickBarToDefaults('single');
    syncQuickBarToDefaults('batch');
  } else {
    ['single', 'batch'].forEach(mode => {
      const refs = getQuickBarRefs(mode);
      syncQuickEngineOptions(refs.engine, refs.engine?.value);
      updateQuickBarBadge(mode);
    });
  }
});

window.addEventListener('models:loaded', (e) => {
  refreshQuickBarModels(e.detail?.models || [], { snapToDefaults: false });
});

// --- Initialize Settings Center ---
const { getSettings, loadSettings, loadModelsList } = initSettings({
  onSettingsUpdated: (newSettings) => {
    appendLog('Cấu hình hệ thống đã được cập nhật thành công.', 'success');
    cachedSettingsSnapshot = newSettings || cachedSettingsSnapshot;
    if (String(newSettings?.translation?.api_key || '').trim().startsWith('sk-')) {
      cachedHasOpenAiKey = true;
    }
    syncQuickBarToDefaults('single');
    syncQuickBarToDefaults('batch');
    if (newSettings?.subtitle_preset) {
      const p = newSettings.subtitle_preset;
      if (p.font_size && subFontSizeSlider) {
        subFontSizeSlider.value = p.font_size;
        if (subFontSizeVal) subFontSizeVal.textContent = `${p.font_size}px`;
      }
      updateSubOverlayStyle();
    }
  }
});

// --- First-Run Onboarding Wizard ---
initWizard({
  onWizardCompleted: () => {
    appendLog('Đã hoàn tất cài đặt mô hình AI Base. Sẵn sàng bóc tách phụ đề!', 'success');
    loadSettings?.();
    loadModelsList?.();
  }
});

// Quick Navbar button bindings
hwStatusPill?.addEventListener('click', () => openSettingsModal('hardware'));
btnNavOpenFolder?.addEventListener('click', async () => {
  try {
    const s = getSettings();
    const outDir = s?.storage?.output_dir || lastOutputDir || 'outputs';
    const res = await fetch(`/api/open-folder?path=${encodeURIComponent(outDir)}`);
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail);
    }
    appendLog(`Đã mở thư mục lưu trữ: ${outDir}`, 'success');
  } catch (err) {
    appendLog(`Lỗi mở thư mục: ${err.message}`, 'error');
  }
});

// --- Event: pipeline:action_required ---
window.addEventListener('pipeline:action_required', (e) => {
  const data = e.detail;
  const parsed = parseSRT(data.srt_content || '');
  cues = parsed;
  renderCueCards();
  updateSubOverlayStyle();
  if (data.video_url) {
    previewPlayer.src = `${data.video_url}?t=${Date.now()}`;
  }
  srtEditorSection.classList.remove('hidden');
  srtEditorSection.scrollIntoView({ behavior: 'smooth' });
  appendLog(`[Bóc tách hoàn tất] ${data.message}`, 'warn');
});

// --- History events ---
window.addEventListener('history:view', (e) => {
  const { videoUrl, taskId } = e.detail;
  currentTaskId = taskId;
  finalVideoPlayer.src = `${videoUrl}?t=${Date.now()}`;
  btnDownloadFinalVideo.href = videoUrl;
  resultCard.classList.remove('hidden');
  resultCard.scrollIntoView({ behavior: 'smooth' });
});

window.addEventListener('history:edit', async (e) => {
  const { taskId, srtUrl, videoUrl } = e.detail;
  currentTaskId = taskId;
  try {
    const srtRes = await fetch(srtUrl);
    if (!srtRes.ok) {
      throw new Error(`Không thể tải tệp phụ đề (${srtRes.status})`);
    }
    const srtText = await srtRes.text();
    originalAiSrt = srtText;
    srtTextarea.value = srtText;
    cues = parseSRT(srtText);
    renderCueCards();
    updateSubOverlayStyle();
    if (videoUrl) {
      previewPlayer.src = `${videoUrl}?t=${Date.now()}`;
    }
    srtEditorSection.classList.remove('hidden');
    srtEditorSection.scrollIntoView({ behavior: 'smooth' });
    setSubmittingState(false, true);
    appendLog(`Đang chỉnh sửa lại dự án: ${taskId}`, 'warn');
  } catch(err) {
    appendLog(`Lỗi tải dự án: ${err.message}`, 'error');
    showErrorModal({
      title: 'Không thể mở dự án để chỉnh sửa',
      message: err.message
    });
  }
});

// --- Dropzone ---
dropzone.addEventListener('click', () => videoFileInput.click());
dropzone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    videoFileInput.click();
  }
});
dropzone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropzone.classList.add('is-dragover');
});
dropzone.addEventListener('dragleave', () => {
  dropzone.classList.remove('is-dragover');
});
dropzone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropzone.classList.remove('is-dragover');
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
    if (e.dataTransfer.files.length > 1) {
      const singleOpts = getQuickRunOptions('single');
      applyQuickRunOptionsToMode('batch', singleOpts);
      switchWorkspace('batch');
      uploadBatchFiles(Array.from(e.dataTransfer.files), singleOpts);
    } else {
      handleFileSelect(e.dataTransfer.files[0]);
    }
  }
});
videoFileInput.addEventListener('change', (e) => {
  if (e.target.files && e.target.files.length > 0) {
    if (e.target.files.length > 1) {
      const singleOpts = getQuickRunOptions('single');
      applyQuickRunOptionsToMode('batch', singleOpts);
      switchWorkspace('batch');
      uploadBatchFiles(Array.from(e.target.files), singleOpts);
    } else {
      handleFileSelect(e.target.files[0]);
    }
  }
});

function handleFileSelect(file) {
  if (!file.type.startsWith('video/') && !file.name.toLowerCase().endsWith('.mp4')) {
    showToast('Vui lòng chọn tệp video hợp lệ (.mp4)', 'warning');
    return;
  }
  selectedFile = file;
  const sizeMb = (file.size / (1024 * 1024)).toFixed(2);
  selectedFileName.textContent = file.name;
  selectedFileSize.textContent = `(${sizeMb} MB)`;
  fileSelectedBadge.classList.remove('hidden');
  dropzone.classList.add('has-file');
  appendLog(`Đã chọn: ${file.name} (${sizeMb} MB)`, 'info');
  showToast(`Đã chọn: ${file.name} (${sizeMb} MB)`, 'info', 2500);
}

// --- Start Pipeline ---
btnStart.addEventListener('click', async () => {
  if (!selectedFile) {
    showToast('Vui lòng chọn tệp video trước!', 'warning');
    videoFileInput.click();
    return;
  }
  setProcessingState(true);
  updateProgress(5, 'Đang tải lên máy chủ...', 'Đang gửi tệp video lên backend...');
  srtEditorSection.classList.add('hidden');
  resultCard.classList.add('hidden');
  appendLog(`Bắt đầu tải: ${selectedFile.name}...`, 'system');
  try {
    const fd = new FormData();
    fd.append('file', selectedFile);
    const res = await fetch('/api/upload', { method: 'POST', body: fd });
    if (!res.ok) {
      const e = await res.json();
      throw new Error(e.detail || 'Upload thất bại');
    }
    const { task_id } = await res.json();
    appendLog(`Upload thành công! Task: ${task_id}`, 'success');
    updateProgress(10, 'Video đã lưu. Bắt đầu pipeline...', 'Đang chuẩn bị mô hình AI...');
    connectWebSocket(task_id, getQuickRunOptions('single'));
  } catch(err) {
    appendLog(`Lỗi upload: ${err.message}`, 'error');
    showErrorModal({
      title: 'Tải video lên thất bại',
      message: err.message,
      suggestion: 'Đảm bảo tệp không bị khóa bởi ứng dụng khác và có dung lượng hợp lệ.'
    });
    setProcessingState(false);
    updateConnectionStatus('ready');
  }
});

// --- Confirm / Re-render ---
btnConfirmSrt.addEventListener('click', async () => {
  if (btnConfirmSrt.disabled) return;
  if (getIsRawMode()) cues = parseSRT(srtTextarea.value);
  if (!cues.length) {
    showToast('Nội dung phụ đề không được để trống.', 'warning');
    return;
  }
  
  const editedSrt = serializeCuesToSRT(cues);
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

  const allBatchTasks = typeof getCurrentTasks === 'function' ? getCurrentTasks() : [];
  const isBatchTask = allBatchTasks.some(t => t.task_id === currentTaskId);

  if (isBatchTask && currentTaskId) {
    setSubmittingState(true);
    appendLog(`Lưu kịch bản và bắt đầu nhúng phụ đề cho "${currentTaskTitle || currentTaskId}"...`, 'system');
    try {
      // 1. Lưu SRT đã sửa
      const saveRes = await fetch(`/api/batch/task/${encodeURIComponent(currentTaskId)}/save-srt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ srt_content: editedSrt })
      });
      if (!saveRes.ok) {
        let saveErr = 'Không thể lưu nội dung phụ đề';
        try {
          const errBody = await saveRes.json();
          if (errBody?.detail) saveErr = errBody.detail;
        } catch (_) {}
        throw new Error(saveErr);
      }

      // 2. Kích hoạt lệnh nhúng (non-blocking)
      const res = await fetch('/api/batch/render-task', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: currentTaskId, sub_style: subStyle })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Lỗi gửi lệnh nhúng');

      appendLog(`Đã gửi lệnh nhúng phụ đề cho "${currentTaskTitle || currentTaskId}"! Video đang được xử lý trong danh sách hàng đợi.`, 'success');
      showToast(`Đã bắt đầu nhúng phụ đề cho "${currentTaskTitle || currentTaskId}"!`, 'success');
      
      if (typeof fetchBatchStatus === 'function') fetchBatchStatus();

      setSubmittingState(false, true);

      const nextWaiting = allBatchTasks.find(t => t.status === 'waiting_review' && t.task_id !== currentTaskId);
      if (nextWaiting) {
        appendLog(`Gợi ý: Video "${nextWaiting.filename}" đang chờ duyệt kịch bản. Bạn có thể bấm "Duyệt & Xem trước" ở trên để chỉnh sửa ngay!`, 'info');
      }
    } catch(err) {
      setSubmittingState(false);
      appendLog(`Lỗi: ${err.message}`, 'error');
      showErrorModal({
        title: 'Lỗi nhúng phụ đề',
        message: err.message
      });
    }
  } else {
    // Single upload WebSocket flow
    setSubmittingState(true);
    appendLog(`Nhúng phụ đề (${cues.length} câu) - Font: ${assFontSize}px, Lề: ${marginPercent}%...`, 'system');
    updateProgress(80, 'Đang nhúng phụ đề bằng FFmpeg...', 'Bắt đầu luồng mã hóa video...');
    try {
      await sendPhase2(editedSrt, subStyle);
    } catch(err) {
      setSubmittingState(false);
      appendLog(`Lỗi: ${err.message}`, 'error');
      showErrorModal({
        title: 'Lỗi nhúng phụ đề',
        message: err.message
      });
      setProcessingState(false);
    }
  }
});

// --- Back to Editor ---
btnBackToEditor.addEventListener('click', () => {
  srtEditorSection.classList.remove('hidden');
  srtEditorSection.scrollIntoView({ behavior: 'smooth' });
  setSubmittingState(false, true);
  appendLog('Chế độ chỉnh sửa lại: Sửa xong bấm "Cập nhật & Nhúng lại".', 'info');
});

// --- Open Folder ---
btnOpenFolder.addEventListener('click', async () => {
  const targetDir = lastOutputDir || outputDirPath?.textContent?.trim() || getSettings()?.storage?.output_dir || '';
  if (!targetDir) {
    showToast('Chưa có đường dẫn thư mục đầu ra.', 'warning');
    return;
  }
  try {
    const res = await fetch(`/api/open-folder?path=${encodeURIComponent(targetDir)}`);
    if (!res.ok) throw new Error((await res.json()).detail);
    appendLog(`Đã mở thư mục: ${targetDir}`, 'success');
  } catch(err) {
    appendLog(`Lỗi: ${err.message}`, 'error');
  }
});

// --- Clear Logs ---
btnClearLog.addEventListener('click', () => {
  terminalLogs.innerHTML = '';
  appendLog('Đã xóa console.', 'system');
});
