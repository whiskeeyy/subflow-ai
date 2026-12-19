// frontend/js/wizard.js — First-Run Setup Wizard & Model Onboarding
import { showToast } from './ui_dialog.js';

export function initWizard({ onWizardCompleted } = {}) {
  const wizardModal = document.getElementById('wizardModal');
  const btnSkipWizard = document.getElementById('btnSkipWizard');
  const btnSkipWizardTop = document.getElementById('btnSkipWizardTop');
  const btnWizardDownloadBase = document.getElementById('btnWizardDownloadBase');
  const wizardProgressSection = document.getElementById('wizardProgressSection');
  const wizardStatusText = document.getElementById('wizardStatusText');
  const wizardPercentText = document.getElementById('wizardPercentText');
  const wizardProgressBar = document.getElementById('wizardProgressBar');
  const wizardSpeedText = document.getElementById('wizardSpeedText');
  const wizardEtaText = document.getElementById('wizardEtaText');

  let pollInterval = null;

  function openWizard() {
    if (!wizardModal) return;
    wizardModal.classList.add('open');
    wizardModal.setAttribute('aria-hidden', 'false');
  }

  function closeWizard() {
    if (!wizardModal) return;
    wizardModal.classList.remove('open');
    wizardModal.setAttribute('aria-hidden', 'true');
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  btnSkipWizard?.addEventListener('click', closeWizard);
  btnSkipWizardTop?.addEventListener('click', closeWizard);

  wizardModal?.addEventListener('click', (e) => {
    if (e.target === wizardModal) closeWizard();
  });

  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.key !== 'Escape' || !wizardModal?.classList.contains('open')) return;
    const errorOpen = !document.getElementById('studioErrorModal')?.classList.contains('hidden');
    const confirmOpen = !document.getElementById('studioConfirmModal')?.classList.contains('hidden');
    if (errorOpen || confirmOpen) return;
    e.preventDefault();
    closeWizard();
  });

  // Check if any model is installed on startup
  async function checkModelsOnStartup() {
    try {
      const res = await fetch('/api/models');
      if (!res.ok) return;
      const models = await res.json();
      const hasInstalled = Array.isArray(models) && models.some(m => m.installed);
      if (!hasInstalled) {
        openWizard();
      }
    } catch (err) {
      console.warn('Could not check models on startup:', err);
    }
  }

  // Trigger Base Model Download
  btnWizardDownloadBase?.addEventListener('click', async () => {
    btnWizardDownloadBase.disabled = true;
    wizardProgressSection?.classList.remove('hidden');
    if (wizardStatusText) {
      wizardStatusText.classList.remove('is-error');
      wizardStatusText.textContent = 'Đang khởi tạo kết nối tải mô hình Base...';
    }

    try {
      const res = await fetch('/api/models/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_id: 'base' })
      });
      if (!res.ok) {
        let detail = 'Không thể bắt đầu tải mô hình';
        try {
          const err = await res.json();
          if (err?.detail) detail = err.detail;
        } catch (_) {}
        throw new Error(detail);
      }

      startWizardProgressPolling();
    } catch (err) {
      if (wizardStatusText) {
        wizardStatusText.classList.add('is-error');
        wizardStatusText.textContent = `Lỗi: ${err.message}`;
      }
      btnWizardDownloadBase.disabled = false;
      showToast(`Lỗi: ${err.message}`, 'error');
    }
  });

  function startWizardProgressPolling() {
    if (pollInterval) clearInterval(pollInterval);

    pollInterval = setInterval(async () => {
      try {
        const res = await fetch('/api/models/progress');
        if (!res.ok) return;
        const data = await res.json();
        const clampedPct = Math.max(0, Math.min(100, Math.round(Number(data.percent) || 0)));

        if (wizardPercentText) wizardPercentText.textContent = `${clampedPct}%`;
        if (wizardProgressBar) wizardProgressBar.style.width = `${clampedPct}%`;
        if (wizardSpeedText) {
          wizardSpeedText.textContent = `${data.speed_mbps ?? '0.0'} MB/s (${data.downloaded_mb ?? 0}/${data.total_mb ?? 0} MB)`;
        }
        if (wizardEtaText) {
          wizardEtaText.textContent = data.eta_seconds !== null && data.eta_seconds !== undefined
            ? `Còn ~${data.eta_seconds}s`
            : 'Đang tính...';
        }

        if (data.status === 'COMPLETED') {
          clearInterval(pollInterval);
          pollInterval = null;
          if (wizardStatusText) {
            wizardStatusText.classList.remove('is-error');
            wizardStatusText.textContent = 'Đã tải mô hình Base thành công. Sẵn sàng sử dụng.';
          }
          if (wizardPercentText) wizardPercentText.textContent = '100%';
          if (wizardProgressBar) wizardProgressBar.style.width = '100%';
          showToast('Đã tải mô hình Base thành công!', 'success');

          try {
            const saveRes = await fetch('/api/settings', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ ai: { whisper_model: 'base' } })
            });
            if (!saveRes.ok) {
              showToast('Đã tải mô hình nhưng chưa lưu được mặc định.', 'warning');
            }
          } catch (_) {
            showToast('Đã tải mô hình nhưng chưa lưu được mặc định.', 'warning');
          }

          if (onWizardCompleted) onWizardCompleted();

          setTimeout(() => {
            closeWizard();
          }, 1200);
        } else if (data.status === 'FAILED') {
          clearInterval(pollInterval);
          pollInterval = null;
          const errMsg = String(data.error || 'Không rõ nguyên nhân');
          if (wizardStatusText) {
            wizardStatusText.classList.add('is-error');
            wizardStatusText.textContent = `Tải thất bại: ${errMsg}`;
          }
          if (btnWizardDownloadBase) btnWizardDownloadBase.disabled = false;
          showToast(`Lỗi: ${errMsg}`, 'error');
        }
      } catch (e) {
        console.warn('Wizard poll error:', e);
      }
    }, 500);
  }

  // Run initial check
  checkModelsOnStartup();

  return { openWizard, closeWizard, checkModelsOnStartup };
}
