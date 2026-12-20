// frontend/js/settings.js — Dynamic Settings Center & Hardware Diagnostics (XSS-Safe)
import { hexToAssBgr } from './utils.js';
import { showToast, showConfirmModal } from './ui_dialog.js';

const SVG_NS = 'http://www.w3.org/2000/svg';

let currentSettings = null;
let currentDiagnostics = null;
let activeTab = 'storage';
let onUpdateCallback = null;
let settingsPollInterval = null;

function createSvgIcon(paths, { strokeWidth = '1.85', viewBox = '0 0 24 24' } = {}) {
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

const DOWNLOAD_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M12 4v11m0 0l-4-4m4 4l4-4M4.75 17.25v1.5A1.25 1.25 0 006 20h12a1.25 1.25 0 001.25-1.25v-1.5' } }
];

const TRASH_ICON_PATHS = [
  { attrs: { 'stroke-linecap': 'round', 'stroke-linejoin': 'round', d: 'M4.75 7h14.5M9.5 7V5a1.25 1.25 0 011.25-1.25h2.5A1.25 1.25 0 0114.5 5v2m-7.5 0l.75 11.75A1.5 1.5 0 009.25 20h5.5a1.5 1.5 0 001.5-1.25L17 7m-6.5 3.75v5.5m3-5.5v5.5' } }
];

// Convert ASS color (&H00BBGGRR&) to CSS hex (#RRGGBB)
function assBgrToHex(assStr) {
  if (!assStr) return '#ffff00';
  const clean = String(assStr).replace('&H', '').replace('&', '').replace('00', '');
  if (clean.length === 6) {
    const b = clean.substring(0, 2);
    const g = clean.substring(2, 4);
    const r = clean.substring(4, 6);
    return `#${r}${g}${b}`.toLowerCase();
  }
  return '#ffff00';
}

function formatGlossaryToText(glossaryObj) {
  if (!glossaryObj || typeof glossaryObj !== 'object' || Array.isArray(glossaryObj)) {
    return '';
  }
  return Object.entries(glossaryObj)
    .filter(([k, v]) => String(k).trim() && String(v).trim())
    .map(([k, v]) => `${String(k).trim()} = ${String(v).trim()}`)
    .join('\n');
}

function parseGlossaryText(rawText) {
  const glossary = {};
  const lines = String(rawText || '').split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('//')) continue;
    const eqIdx = trimmed.indexOf('=');
    if (eqIdx <= 0) continue;
    const src = trimmed.slice(0, eqIdx).trim();
    const dst = trimmed.slice(eqIdx + 1).trim();
    if (src && dst) {
      glossary[src] = dst;
    }
  }
  return glossary;
}

export async function loadSettings() {
  try {
    const res = await fetch('/api/settings');
    if (!res.ok) throw new Error('Không thể tải cấu hình từ máy chủ');
    const data = await res.json();
    currentSettings = data.settings;
    currentDiagnostics = data.diagnostics;

    updateHardwarePill(currentDiagnostics);
    populateSettingsForm(currentSettings, currentDiagnostics);
    window.dispatchEvent(new CustomEvent('settings:loaded', {
      detail: { settings: currentSettings, diagnostics: currentDiagnostics }
    }));
    return data;
  } catch (err) {
    console.error('Error loading settings:', err);
    showToast('Lỗi khi nạp cài đặt: ' + err.message, 'error');
  }
}

// Update top navbar hardware status indicator
function updateHardwarePill(diag) {
  const pill = document.getElementById('hwStatusPill');
  const dot = document.getElementById('hwStatusDot');
  const text = document.getElementById('hwStatusText');
  if (!pill || !diag) return;

  pill.classList.remove('hidden');
  if (diag.has_nvidia_gpu) {
    pill.dataset.hwMode = 'gpu';
    if (dot) dot.className = 'sf-hw-dot sf-hw-dot--gpu';
    const gpuName = String(diag.gpu_name || 'NVIDIA GPU');
    const gpuShort = gpuName.replace('NVIDIA GeForce ', '').replace('NVIDIA ', '');
    const enc = diag.has_nvenc ? 'NVENC' : (diag.cuda_usable ? 'CUDA' : 'CPU');
    const tooltip = `GPU: ${gpuName} | VRAM: ${diag.vram_gb} GB | Encoder: ${diag.resolved_encoder} | AI: ${String(diag.resolved_device || 'cpu').toUpperCase()}`;
    if (text) {
      text.textContent = `${gpuShort} (${enc})`;
      text.title = tooltip;
    }
    pill.title = tooltip;
  } else {
    pill.dataset.hwMode = 'cpu';
    if (dot) dot.className = 'sf-hw-dot sf-hw-dot--cpu';
    const tooltip = 'Hệ thống đang chạy trên CPU (chưa phát hiện GPU NVIDIA tương thích)';
    if (text) {
      text.textContent = 'CPU (int8)';
      text.title = tooltip;
    }
    pill.title = tooltip;
  }
}

function createHwMetricTile(labelText, valText, valModifier = '') {
  const tile = document.createElement('div');
  tile.className = 'sf-hw-metric';

  const label = document.createElement('span');
  label.className = 'sf-hw-metric-label';
  label.textContent = labelText;

  const val = document.createElement('span');
  val.className = valModifier ? `sf-hw-metric-val ${valModifier}` : 'sf-hw-metric-val';
  val.textContent = valText;

  tile.append(label, val);
  return tile;
}

function renderHardwareCard(diag) {
  const gpuCard = document.getElementById('gpuInfoCard');
  if (!gpuCard || !diag) return;

  gpuCard.replaceChildren();

  if (diag.has_nvidia_gpu) {
    const head = document.createElement('div');
    head.className = 'sf-hw-card-head';

    const titleWrap = document.createElement('div');
    titleWrap.className = 'sf-hw-card-title';

    const dot = document.createElement('span');
    dot.className = 'sf-hw-dot sf-hw-dot--gpu';
    dot.setAttribute('aria-hidden', 'true');

    const nameEl = document.createElement('span');
    nameEl.textContent = String(diag.gpu_name || 'NVIDIA GPU');

    titleWrap.append(dot, nameEl);

    const badge = document.createElement('span');
    badge.className = diag.cuda_usable ? 'sf-badge sf-badge--ok' : 'sf-badge sf-badge--warn';
    badge.textContent = diag.cuda_usable ? 'CUDA & NVENC khả dụng' : 'NVENC GPU + CPU int8 AI';

    head.append(titleWrap, badge);

    const metrics = document.createElement('div');
    metrics.className = 'sf-hw-metrics';

    const encoderText = String(diag.resolved_encoder || (diag.has_nvenc ? 'h264_nvenc' : 'libx264'));
    const aiDeviceText = String(diag.resolved_device || (diag.cuda_usable ? 'cuda' : 'cpu')).toUpperCase();

    metrics.append(
      createHwMetricTile('Dung lượng VRAM', `${diag.vram_gb ?? 0} GB`),
      createHwMetricTile('Bộ mã hóa FFmpeg', encoderText, diag.has_nvenc ? 'sf-hw-metric-val--ok' : ''),
      createHwMetricTile('Thiết bị AI', aiDeviceText, 'sf-hw-metric-val--accent')
    );

    gpuCard.append(head, metrics);
  } else {
    const notice = document.createElement('div');
    notice.className = 'sf-hw-cpu-notice';

    const dot = document.createElement('span');
    dot.className = 'sf-hw-dot sf-hw-dot--cpu';
    dot.setAttribute('aria-hidden', 'true');

    const msg = document.createElement('span');
    msg.textContent = 'Không tìm thấy GPU NVIDIA rời. Hệ thống đang sử dụng CPU int8 để xử lý an toàn.';

    notice.append(dot, msg);
    gpuCard.appendChild(notice);
  }
}

// Populate values into modal inputs
function populateSettingsForm(settings, diag) {
  if (!settings) return;

  // 1. Storage
  const outDirInput = document.getElementById('settingOutputDir');
  if (outDirInput) outDirInput.value = settings.storage?.output_dir || '';

  const cleanAudioCb = document.getElementById('settingAutoCleanupAudio');
  if (cleanAudioCb) cleanAudioCb.checked = Boolean(settings.storage?.auto_cleanup_audio);

  // 2. AI Model & Language
  const modelInput = document.getElementById('settingWhisperModel');
  if (modelInput) modelInput.value = settings.ai?.whisper_model || 'base';

  const langSelect = document.getElementById('settingWhisperLang');
  if (langSelect) langSelect.value = settings.ai?.language || 'zh';

  loadModelsList();

  // 3. Hardware & Acceleration
  const deviceSelect = document.getElementById('settingDevice');
  if (deviceSelect) {
    deviceSelect.value = settings.ai?.device || 'auto';
    const cudaOption = deviceSelect.querySelector('option[value="cuda"]');
    if (cudaOption && diag) {
      if (!diag.has_nvidia_gpu) {
        cudaOption.disabled = true;
        cudaOption.textContent = 'NVIDIA GPU (CUDA) — Không phát hiện card';
      } else if (!diag.cuda_usable) {
        cudaOption.textContent = 'NVIDIA GPU (CUDA) — Thiếu cuBLAS DLL (Tự động fallback CPU)';
      }
    }
  }

  const encSelect = document.getElementById('settingEncoder');
  if (encSelect) {
    encSelect.value = settings.hardware?.encoder || 'auto';
    const nvencOption = encSelect.querySelector('option[value="h264_nvenc"]');
    if (nvencOption && diag && !diag.has_nvenc) {
      nvencOption.disabled = true;
      nvencOption.textContent = 'h264_nvenc (GPU) — Chưa hỗ trợ';
    }
  }

  renderHardwareCard(diag);

  // 4. Translation
  const transEngine = document.getElementById('settingTransEngine');
  if (transEngine) transEngine.value = settings.translation?.engine || 'google_gtx';

  const transApiKey = document.getElementById('settingTransApiKey');
  if (transApiKey) transApiKey.value = settings.translation?.api_key || '';

  const transGlossary = document.getElementById('settingTransGlossary');
  if (transGlossary) transGlossary.value = formatGlossaryToText(settings.translation?.glossary);

  // 5. Subtitle Preset
  const preset = settings.subtitle_preset || {};
  const fontSizeSlider = document.getElementById('settingFontSize');
  const fontSizeVal = document.getElementById('settingFontSizeVal');
  if (fontSizeSlider) {
    fontSizeSlider.value = preset.font_size || 20;
    if (fontSizeVal) fontSizeVal.textContent = `${fontSizeSlider.value}px`;
  }

  const marginVSlider = document.getElementById('settingMarginV');
  const marginVVal = document.getElementById('settingMarginVVal');
  if (marginVSlider) {
    marginVSlider.value = preset.margin_v || 140;
    if (marginVVal) marginVVal.textContent = `${marginVSlider.value}px`;
  }

  const colorPicker = document.getElementById('settingColorPicker');
  const colorHex = document.getElementById('settingColorHex');
  const hexColor = assBgrToHex(preset.color_bgr);
  if (colorPicker) colorPicker.value = hexColor;
  if (colorHex) colorHex.value = hexColor.toUpperCase();

  const fontNameSelect = document.getElementById('settingFontName');
  if (fontNameSelect) fontNameSelect.value = preset.font_name || 'Arial Black';

  updateLivePreview();
}

function updateLivePreview() {
  const previewBox = document.getElementById('subPresetPreview');
  if (!previewBox) return;

  const fontName = document.getElementById('settingFontName')?.value || 'Arial Black';
  const fontSize = parseInt(document.getElementById('settingFontSize')?.value, 10) || 20;
  const marginV = parseInt(document.getElementById('settingMarginV')?.value, 10) || 140;
  const color = document.getElementById('settingColorPicker')?.value || '#ffff00';

  const scaledBottom = Math.max(4, Math.min(28, Math.round(((marginV - 40) / 220) * 24 + 4)));

  previewBox.style.fontFamily = `"${fontName}", sans-serif`;
  previewBox.style.fontSize = `${fontSize}px`;
  previewBox.style.color = color;
  previewBox.style.marginBottom = `${scaledBottom}px`;
}

// --- Model Downloader & Manager Logic ---
export async function loadModelsList() {
  const container = document.getElementById('modelsManagerContainer');
  try {
    const res = await fetch('/api/models');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const models = await res.json();
    const safeModels = Array.isArray(models) ? models : [];
    renderModelsManager(safeModels);
    window.dispatchEvent(new CustomEvent('models:loaded', { detail: { models: safeModels } }));
    return safeModels;
  } catch (err) {
    if (container) {
      const errEl = document.createElement('div');
      errEl.className = 'sf-model-loading sf-model-loading--error';
      errEl.textContent = `Không thể nạp danh sách mô hình: ${err.message}`;
      container.replaceChildren(errEl);
    }
    return [];
  }
}

export function renderModelsManager(models) {
  const container = document.getElementById('modelsManagerContainer');
  if (!container || !Array.isArray(models)) return;

  container.replaceChildren();
  const fragment = document.createDocumentFragment();

  models.forEach(m => {
    const modelId = String(m.id ?? '');
    const modelName = String(m.name ?? modelId);
    const sizeMb = String(m.size_mb ?? '0');
    const vramReq = String(m.vram_req ?? '');
    const descText = String(m.desc ?? '');
    const installed = Boolean(m.installed);
    const isDefault = Boolean(m.is_default);

    const card = document.createElement('div');
    card.className = isDefault ? 'sf-model-card is-default' : 'sf-model-card';
    card.id = `modelCard_${modelId}`;

    // Header row: name + badges | specs
    const head = document.createElement('div');
    head.className = 'sf-model-head';

    const titleGroup = document.createElement('div');
    titleGroup.className = 'sf-model-title-group';

    const nameEl = document.createElement('span');
    nameEl.className = 'sf-model-name';
    nameEl.textContent = modelName;
    titleGroup.appendChild(nameEl);

    const statusBadge = document.createElement('span');
    statusBadge.className = installed ? 'sf-badge sf-badge--ok' : 'sf-badge sf-badge--neutral';
    statusBadge.textContent = installed ? 'Đã tải' : 'Chưa tải';
    titleGroup.appendChild(statusBadge);

    if (isDefault) {
      const defBadge = document.createElement('span');
      defBadge.className = 'sf-badge sf-badge--accent';
      defBadge.textContent = 'Mặc định';
      titleGroup.appendChild(defBadge);
    }

    const specs = document.createElement('div');
    specs.className = 'sf-model-specs';

    const sizeEl = document.createElement('span');
    sizeEl.textContent = `${sizeMb} MB`;
    specs.appendChild(sizeEl);

    if (vramReq) {
      const sep = document.createElement('span');
      sep.className = 'sf-model-sep';
      sep.textContent = '•';
      const vramEl = document.createElement('span');
      vramEl.textContent = vramReq;
      specs.append(sep, vramEl);
    }

    head.append(titleGroup, specs);

    // Description
    const descEl = document.createElement('p');
    descEl.className = 'sf-model-desc';
    descEl.textContent = descText;

    // Footer: actions + inline progress
    const foot = document.createElement('div');
    foot.className = 'sf-model-foot';

    const actions = document.createElement('div');
    actions.className = 'sf-model-actions';

    if (!installed) {
      const dlBtn = document.createElement('button');
      dlBtn.type = 'button';
      dlBtn.className = 'btn-dl-model sf-qbtn sf-qbtn--accent';
      dlBtn.dataset.id = modelId;
      dlBtn.appendChild(createSvgIcon(DOWNLOAD_ICON_PATHS));
      const dlLabel = document.createElement('span');
      dlLabel.textContent = `Tải về (${sizeMb} MB)`;
      dlBtn.appendChild(dlLabel);
      dlBtn.addEventListener('click', () => triggerDownloadInSettings(modelId));
      actions.appendChild(dlBtn);
    } else {
      if (!isDefault) {
        const defBtn = document.createElement('button');
        defBtn.type = 'button';
        defBtn.className = 'btn-select-default-model sf-qbtn';
        defBtn.dataset.id = modelId;
        defBtn.textContent = 'Chọn làm mặc định';
        defBtn.addEventListener('click', async () => {
          await saveModelAsDefault(modelId);
        });
        actions.appendChild(defBtn);
      }

      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'btn-del-model sf-icon-danger-btn';
      delBtn.dataset.id = modelId;
      delBtn.disabled = isDefault;
      delBtn.title = isDefault ? 'Không thể xóa mô hình mặc định' : 'Xóa mô hình khỏi ổ đĩa';
      delBtn.setAttribute('aria-label', isDefault ? 'Không thể xóa mô hình mặc định' : `Xóa mô hình ${modelName}`);
      delBtn.appendChild(createSvgIcon(TRASH_ICON_PATHS));
      if (!isDefault) {
        delBtn.addEventListener('click', async () => {
          const confirmed = await showConfirmModal({
            title: 'Xóa mô hình AI',
            message: `Bạn có chắc muốn xóa mô hình '${modelName}' khỏi máy tính để giải phóng dung lượng không?`,
            confirmText: 'Xóa mô hình',
            cancelText: 'Giữ lại',
            isDanger: true
          });
          if (confirmed) {
            await deleteModelFromDisk(modelId);
          }
        });
      }
      actions.appendChild(delBtn);
    }

    // Inline progress (hidden unless downloading this model)
    const inlineProg = document.createElement('div');
    inlineProg.id = `inlineProgress_${modelId}`;
    inlineProg.className = 'sf-model-progress hidden';

    const progRow = document.createElement('div');
    progRow.className = 'sf-model-progress-row';

    const statusSpan = document.createElement('span');
    statusSpan.className = 'inline-status';
    statusSpan.textContent = 'Đang tải...';

    const pctSpan = document.createElement('span');
    pctSpan.className = 'inline-pct sf-model-progress-pct';
    pctSpan.textContent = '0%';

    progRow.append(statusSpan, pctSpan);

    const track = document.createElement('div');
    track.className = 'sf-progress-track sf-progress-track--slim';

    const bar = document.createElement('div');
    bar.className = 'sf-progress-fill inline-bar';
    track.appendChild(bar);

    inlineProg.append(progRow, track);

    foot.append(actions, inlineProg);
    card.append(head, descEl, foot);
    fragment.appendChild(card);
  });

  container.appendChild(fragment);
}

async function saveModelAsDefault(modelId) {
  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ai: { whisper_model: modelId } })
    });
    if (!res.ok) throw new Error('Không thể lưu cài đặt');
    showToast(`Đã chọn mô hình '${modelId}' làm mặc định!`, 'success');
    const input = document.getElementById('settingWhisperModel');
    if (input) input.value = modelId;
    await loadSettings();
    await loadModelsList();
    if (onUpdateCallback && currentSettings) {
      onUpdateCallback(currentSettings);
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteModelFromDisk(modelId) {
  try {
    const res = await fetch(`/api/models/${encodeURIComponent(modelId)}`, { method: 'DELETE' });
    if (!res.ok) {
      let detail = 'Không thể xóa mô hình';
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    showToast(`Đã xóa mô hình '${modelId}' thành công.`, 'info');
    await loadModelsList();
    await loadSettings();
  } catch (err) {
    showToast(`Lỗi: ${err.message}`, 'error');
  }
}

function triggerDownloadInSettings(modelId) {
  fetch('/api/models/download', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model_id: modelId })
  })
  .then(async res => {
    if (!res.ok) {
      let detail = 'Không thể bắt đầu tải';
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  })
  .then(() => {
    showToast(`Bắt đầu tải mô hình '${modelId}'...`, 'info');
    const inlineEl = document.getElementById(`inlineProgress_${modelId}`);
    if (inlineEl) inlineEl.classList.remove('hidden');

    if (settingsPollInterval) clearInterval(settingsPollInterval);
    settingsPollInterval = setInterval(async () => {
      try {
        const pRes = await fetch('/api/models/progress');
        if (!pRes.ok) return;
        const pData = await pRes.json();
        const clampedPct = Math.max(0, Math.min(100, Math.round(Number(pData.percent) || 0)));

        const cardProgress = document.getElementById(`inlineProgress_${pData.model_id}`);
        if (cardProgress) {
          cardProgress.classList.remove('hidden');
          const statusSpan = cardProgress.querySelector('.inline-status');
          const pctSpan = cardProgress.querySelector('.inline-pct');
          const barSpan = cardProgress.querySelector('.inline-bar');

          if (statusSpan) {
            statusSpan.textContent = `Đang tải: ${pData.speed_mbps ?? '0.0'} MB/s (${pData.downloaded_mb ?? 0}/${pData.total_mb ?? 0} MB)`;
          }
          if (pctSpan) pctSpan.textContent = `${clampedPct}%`;
          if (barSpan) barSpan.style.width = `${clampedPct}%`;
        }

        if (pData.status === 'COMPLETED') {
          clearInterval(settingsPollInterval);
          settingsPollInterval = null;
          showToast(`Tải thành công mô hình '${pData.model_id}'!`, 'success');
          await loadModelsList();
          await loadSettings();
        } else if (pData.status === 'FAILED') {
          clearInterval(settingsPollInterval);
          settingsPollInterval = null;
          showToast(`Lỗi tải mô hình: ${pData.error || 'Không rõ nguyên nhân'}`, 'error');
          await loadModelsList();
        }
      } catch (err) {
        console.warn('Settings poll error:', err);
      }
    }, 500);
  })
  .catch(err => {
    showToast(`Lỗi: ${err.message}`, 'error');
  });
}

export function openSettingsModal(defaultTab = 'storage') {
  const modal = document.getElementById('settingsModal');
  if (!modal) return;

  switchTab(defaultTab);
  modal.classList.add('open');
  modal.setAttribute('aria-hidden', 'false');
}

export function closeSettingsModal() {
  const modal = document.getElementById('settingsModal');
  if (!modal) return;
  modal.classList.remove('open');
  modal.setAttribute('aria-hidden', 'true');
}

function switchTab(tabId) {
  activeTab = tabId;
  if (tabId === 'ai') {
    loadModelsList();
  }
  const tabButtons = document.querySelectorAll('.settings-tab-btn');
  const tabPanels = document.querySelectorAll('.settings-tab-panel');

  tabButtons.forEach(btn => {
    const isSelected = btn.dataset.tab === tabId;
    btn.classList.toggle('is-active', isSelected);
    btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
  });

  tabPanels.forEach(panel => {
    panel.classList.toggle('hidden', panel.dataset.panel !== tabId);
  });
}

async function handleBrowseFolder() {
  const btn = document.getElementById('btnBrowseOutputDir');
  const iconEl = btn?.querySelector('.sf-btn-icon');
  const spinnerEl = btn?.querySelector('.sf-btn-spinner');
  const labelEl = btn?.querySelector('.sf-btn-label');

  if (btn) {
    btn.disabled = true;
    iconEl?.classList.add('hidden');
    spinnerEl?.classList.remove('hidden');
    if (labelEl) labelEl.textContent = 'Đang mở...';
  }

  try {
    const res = await fetch('/api/settings/browse-folder', { method: 'POST' });
    if (!res.ok) {
      let detail = `Không thể mở hộp thoại chọn thư mục (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = err.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    const data = await res.json();
    if (data.path) {
      const outDirInput = document.getElementById('settingOutputDir');
      if (outDirInput) outDirInput.value = data.path;
      showToast(`Đã chọn: ${data.path}`, 'success');
    }
  } catch (err) {
    showToast('Lỗi mở hộp thoại chọn thư mục: ' + err.message, 'error');
  } finally {
    if (btn) {
      btn.disabled = false;
      iconEl?.classList.remove('hidden');
      spinnerEl?.classList.add('hidden');
      if (labelEl) labelEl.textContent = 'Thay đổi...';
    }
  }
}

async function handleSaveSettings() {
  const btn = document.getElementById('btnSaveSettings');
  if (btn) btn.disabled = true;

  const colorHex = document.getElementById('settingColorPicker')?.value || '#ffff00';
  const payload = {
    storage: {
      output_dir: document.getElementById('settingOutputDir')?.value.trim() || '',
      auto_cleanup_audio: Boolean(document.getElementById('settingAutoCleanupAudio')?.checked)
    },
    ai: {
      whisper_model: document.getElementById('settingWhisperModel')?.value || 'base',
      device: document.getElementById('settingDevice')?.value || 'auto',
      language: document.getElementById('settingWhisperLang')?.value || 'zh'
    },
    hardware: {
      encoder: document.getElementById('settingEncoder')?.value || 'auto',
      gpu_device_id: 0
    },
    translation: {
      engine: document.getElementById('settingTransEngine')?.value || 'google_gtx',
      api_key: document.getElementById('settingTransApiKey')?.value.trim() || '',
      glossary: parseGlossaryText(document.getElementById('settingTransGlossary')?.value || '')
    },
    subtitle_preset: {
      color_bgr: hexToAssBgr(colorHex),
      font_size: parseInt(document.getElementById('settingFontSize')?.value, 10) || 20,
      margin_v: parseInt(document.getElementById('settingMarginV')?.value, 10) || 140,
      font_name: document.getElementById('settingFontName')?.value || 'Arial Black'
    }
  };

  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (!res.ok) throw new Error(result.detail || 'Lưu cài đặt thất bại');

    currentSettings = result.settings;
    showToast('Đã lưu cấu hình hệ thống thành công!', 'success');
    closeSettingsModal();

    if (onUpdateCallback) {
      onUpdateCallback(currentSettings);
    }
    loadSettings();
  } catch (err) {
    showToast('Lỗi khi lưu cài đặt: ' + err.message, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function handleResetSettings() {
  const confirmed = await showConfirmModal({
    title: 'Khôi phục cài đặt gốc',
    message: 'Bạn có chắc chắn muốn khôi phục toàn bộ cài đặt về mặc định của nhà sản xuất? Các cấu hình hiện tại sẽ được làm mới.',
    confirmText: 'Khôi phục mặc định',
    cancelText: 'Hủy bỏ',
    isDanger: true
  });
  if (!confirmed) return;

  try {
    const res = await fetch('/api/settings/reset', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Không thể khôi phục');

    currentSettings = data.settings;
    populateSettingsForm(currentSettings, currentDiagnostics);
    showToast('Đã khôi phục cài đặt gốc thành công!', 'success');

    if (onUpdateCallback) {
      onUpdateCallback(currentSettings);
    }
  } catch (err) {
    showToast('Lỗi khôi phục: ' + err.message, 'error');
  }
}

export function initSettings({ onSettingsUpdated } = {}) {
  onUpdateCallback = onSettingsUpdated;

  // Tab switching listeners
  document.querySelectorAll('.settings-tab-btn').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  // Modal open & close
  document.getElementById('btnNavSettings')?.addEventListener('click', () => openSettingsModal());
  document.getElementById('btnCloseSettingsModal')?.addEventListener('click', closeSettingsModal);
  document.getElementById('btnCancelSettings')?.addEventListener('click', closeSettingsModal);

  // Backdrop click closes
  const modal = document.getElementById('settingsModal');
  modal?.addEventListener('click', (e) => {
    if (e.target === modal) closeSettingsModal();
  });

  // Esc key listener (guarded when Studio Error or Confirm dialog is visible)
  window.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.key !== 'Escape' || !modal || !modal.classList.contains('open')) return;
    const errorOpen = !document.getElementById('studioErrorModal')?.classList.contains('hidden');
    const confirmOpen = !document.getElementById('studioConfirmModal')?.classList.contains('hidden');
    if (errorOpen || confirmOpen) return;
    e.preventDefault();
    closeSettingsModal();
  });

  // Actions
  document.getElementById('btnBrowseOutputDir')?.addEventListener('click', handleBrowseFolder);
  document.getElementById('btnSaveSettings')?.addEventListener('click', handleSaveSettings);
  document.getElementById('btnResetSettings')?.addEventListener('click', handleResetSettings);

  // Open output dir in Windows Explorer
  document.getElementById('btnOpenOutputDir')?.addEventListener('click', async () => {
    const p = document.getElementById('settingOutputDir')?.value;
    if (!p) return;
    try {
      const res = await fetch(`/api/open-folder?path=${encodeURIComponent(p)}`);
      if (!res.ok) {
        let detail = `Không thể mở thư mục (${res.status})`;
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }
    } catch (err) {
      showToast('Lỗi mở thư mục: ' + err.message, 'error');
    }
  });

  // Subtitle preset live preview listeners
  const fontSizeSlider = document.getElementById('settingFontSize');
  fontSizeSlider?.addEventListener('input', (e) => {
    const val = document.getElementById('settingFontSizeVal');
    if (val) val.textContent = `${e.target.value}px`;
    updateLivePreview();
  });

  const marginVSlider = document.getElementById('settingMarginV');
  marginVSlider?.addEventListener('input', (e) => {
    const val = document.getElementById('settingMarginVVal');
    if (val) val.textContent = `${e.target.value}px`;
    updateLivePreview();
  });

  const colorPicker = document.getElementById('settingColorPicker');
  const colorHex = document.getElementById('settingColorHex');
  colorPicker?.addEventListener('input', (e) => {
    if (colorHex) colorHex.value = e.target.value.toUpperCase();
    updateLivePreview();
  });
  colorHex?.addEventListener('input', (e) => {
    if (colorPicker && /^#[0-9A-F]{6}$/i.test(e.target.value)) {
      colorPicker.value = e.target.value;
      updateLivePreview();
    }
  });

  document.getElementById('settingFontName')?.addEventListener('change', updateLivePreview);

  // Initial load
  loadSettings();

  return {
    openSettingsModal,
    closeSettingsModal,
    loadSettings,
    loadModelsList,
    getSettings: () => currentSettings,
    getDiagnostics: () => currentDiagnostics
  };
}
