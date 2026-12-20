// frontend/js/editor.js
import { secondsToDisplay, secondsToSRT, serializeCuesToSRT, serializeCuesToVTT, parseSRT, downloadBlob, timeStringToSeconds, hasCJK, calculateCueCPS } from './utils.js';
import { showToast } from './ui_dialog.js';

export function initEditor({ cueCardsContainer, studioQualityBar, srtTextarea, cueCountBadge, btnToggleEditorMode, toggleModeIcon, toggleModeText, btnExportSrt, btnExportVtt, btnResetSrt, subColorPicker, subColorVal, subFontSizeSlider, subFontSizeVal, subMarginVSlider, subMarginVVal, subOverlay, previewPlayer, appendLog, getCues, setCues, getOriginalAiSrt, syncLiveOverlay, onRetranslateCue }) {

  let isRawMode = false;
  let rawSyncTimer = null;
  const lastJumpIdx = { cjk: -1, fast: -1 };

  const ICON_CODE_SVG = `<svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M8 9l-3 3 3 3m8-6l3 3-3 3m-5-9l-2 12"/></svg>`;
  const ICON_CARDS_SVG = `<svg fill="none" stroke="currentColor" stroke-width="1.75" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M4 6.5h16M4 12h16M4 17.5h16"/></svg>`;

  function autoResizeTextarea(el) {
    el.style.height = 'auto';
    el.style.height = (el.scrollHeight + 2) + 'px';
  }

  function updateCardQualityBadges(card, cue) {
    if (!card || !cue) return;
    const cjkBadge = card.querySelector('.cue-badge-cjk');
    const cpsBadge = card.querySelector('.cue-badge-cps');
    const hasHanzi = hasCJK(cue.text);
    const cps = calculateCueCPS(cue);

    card.classList.toggle('has-cjk-warn', hasHanzi);

    if (cjkBadge) {
      cjkBadge.classList.toggle('hidden', !hasHanzi);
    }
    if (cpsBadge) {
      if (cps > 26) {
        cpsBadge.textContent = `${cps.toFixed(1)} ch/s`;
        cpsBadge.className = 'cue-badge-cps sf-cue-badge sf-cue-badge--danger';
      } else if (cps > 20) {
        cpsBadge.textContent = `${cps.toFixed(1)} ch/s`;
        cpsBadge.className = 'cue-badge-cps sf-cue-badge sf-cue-badge--warn';
      } else {
        cpsBadge.textContent = '';
        cpsBadge.className = 'cue-badge-cps sf-cue-badge hidden';
      }
    }
  }

  function getMatchingCueIndices(kind) {
    const cues = getCues();
    const indices = [];
    cues.forEach((cue, idx) => {
      if (kind === 'cjk' && hasCJK(cue.text)) indices.push(idx);
      else if (kind === 'fast' && calculateCueCPS(cue) > 20) indices.push(idx);
    });
    return indices;
  }

  function jumpToNextMatchingCue(kind) {
    if (isRawMode) {
      btnToggleEditorMode?.click();
    }
    const matchingIndices = getMatchingCueIndices(kind);
    if (!matchingIndices.length) return;

    const prev = lastJumpIdx[kind];
    let nextIndex = matchingIndices.find((idx) => idx > prev);
    if (nextIndex === undefined) {
      nextIndex = matchingIndices[0];
    }
    lastJumpIdx[kind] = nextIndex;

    const cues = getCues();
    const targetCue = cues[nextIndex];
    const targetCard = cueCardsContainer.querySelector(`.cue-card[data-index="${nextIndex}"]`);
    if (targetCard) {
      targetCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
      targetCard.classList.remove('sf-cue-flash');
      void targetCard.offsetWidth;
      targetCard.classList.add('sf-cue-flash');
      const ta = targetCard.querySelector('.cue-text');
      if (ta) ta.focus({ preventScroll: true });
    }
    if (targetCue) {
      previewPlayer.currentTime = targetCue.start;
      try { previewPlayer.pause(); } catch (err) {}
      subOverlay.textContent = targetCue.text;
      subOverlay.style.display = 'block';
    }
  }

  function updateQualityBar() {
    if (!studioQualityBar) return;
    const cues = getCues();
    studioQualityBar.replaceChildren();

    if (!cues.length) {
      studioQualityBar.classList.add('hidden');
      lastJumpIdx.cjk = -1;
      lastJumpIdx.fast = -1;
      return;
    }

    studioQualityBar.classList.remove('hidden');

    const cjkIndices = [];
    const fastIndices = [];
    cues.forEach((cue, idx) => {
      if (hasCJK(cue.text)) cjkIndices.push(idx);
      if (calculateCueCPS(cue) > 20) fastIndices.push(idx);
    });

    if (cjkIndices.length === 0 && fastIndices.length === 0) {
      const okPill = document.createElement('span');
      okPill.className = 'sf-quality-pill sf-quality-pill--ok';
      const dot = document.createElement('span');
      dot.className = 'sf-quality-dot sf-quality-dot--ok';
      dot.setAttribute('aria-hidden', 'true');
      const text = document.createElement('span');
      text.textContent = 'Chuẩn phụ đề';
      okPill.append(dot, text);
      studioQualityBar.appendChild(okPill);
      return;
    }

    const label = document.createElement('span');
    label.className = 'sf-quality-label';
    label.textContent = 'Kiểm tra chất lượng:';
    studioQualityBar.appendChild(label);

    if (cjkIndices.length > 0) {
      const btnCjk = document.createElement('button');
      btnCjk.type = 'button';
      btnCjk.className = 'sf-quality-chip sf-quality-chip--danger';
      btnCjk.title = 'Nhấp để nhảy tới câu phụ đề còn sót chữ Hán tiếp theo';
      btnCjk.textContent = `Sót chữ Hán: ${cjkIndices.length}`;
      btnCjk.addEventListener('click', () => jumpToNextMatchingCue('cjk'));
      studioQualityBar.appendChild(btnCjk);
    }

    if (fastIndices.length > 0) {
      const btnFast = document.createElement('button');
      btnFast.type = 'button';
      btnFast.className = 'sf-quality-chip sf-quality-chip--warn';
      btnFast.title = 'Nhấp để nhảy tới câu phụ đề có tốc độ đọc >20 ký tự/giây tiếp theo';
      btnFast.textContent = `Đọc nhanh (>20 ch/s): ${fastIndices.length}`;
      btnFast.addEventListener('click', () => jumpToNextMatchingCue('fast'));
      studioQualityBar.appendChild(btnFast);
    }
  }

  function nudgeCueTime(cue, field, delta, inputEl, cardEl) {
    if (field === 'start') {
      const newStart = Math.max(0, Math.round((cue.start + delta) * 10) / 10);
      if (newStart < cue.end) {
        cue.start = newStart;
        cue.startTimeStr = secondsToSRT(newStart);
        if (inputEl) inputEl.value = secondsToDisplay(newStart);
        previewPlayer.currentTime = newStart;
        try { previewPlayer.pause(); } catch(err) {}
        syncLiveOverlay();
        updateCardQualityBadges(cardEl || inputEl?.closest('.cue-card'), cue);
        updateQualityBar();
      }
    } else if (field === 'end') {
      const minEnd = Math.round((cue.start + 0.1) * 10) / 10;
      const newEnd = Math.max(minEnd, Math.round((cue.end + delta) * 10) / 10);
      cue.end = newEnd;
      cue.endTimeStr = secondsToSRT(newEnd);
      if (inputEl) inputEl.value = secondsToDisplay(newEnd);
      syncLiveOverlay();
      updateCardQualityBadges(cardEl || inputEl?.closest('.cue-card'), cue);
      updateQualityBar();
    }
  }

  function renderCueCards() {
    const cues = getCues();
    cueCountBadge.textContent = `${cues.length} câu phụ đề`;
    if (cues.length === 0) {
      cueCardsContainer.innerHTML = `
        <div class="sf-cue-empty">
          <div>Chưa có câu phụ đề nào.</div>
          <button type="button" id="btnAddFirstCue" class="sf-btn-primary sf-btn-sm">
            <svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M12 5v14m-7-7h14"/></svg>
            <span>Thêm câu phụ đề đầu tiên</span>
          </button>
        </div>`;
      cueCardsContainer.querySelector('#btnAddFirstCue')?.addEventListener('click', () => {
        addCueAfter(-1);
      });
      updateQualityBar();
      return;
    }
    cueCardsContainer.innerHTML = '';
    const fragment = document.createDocumentFragment();

    cues.forEach((cue, index) => {
      const isLast = index === cues.length - 1;
      const card = document.createElement('div');
      card.className = 'cue-card sf-cue-card';
      card.dataset.id = cue.id;
      card.dataset.index = index;

      const idxLabel = `#${String(index + 1).padStart(2, '0')}`;

      card.innerHTML = `
        <div class="sf-cue-head">
          <div class="sf-cue-meta">
            <span class="cue-idx sf-cue-idx">${idxLabel}</span>
            <button type="button" class="btn-play-cue sf-cue-play" title="Phát từ mốc này">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>
            </button>
            <div class="sf-time-well">
              <button type="button" class="btn-step-time btn-start-dec" data-target="start" data-delta="-0.1" title="Giảm giờ bắt đầu 0.1 giây">−</button>
              <input type="text" class="inp-time inp-start sf-time-input" title="Sửa giờ bắt đầu (Enter hoặc nhấp ra ngoài để lưu; phím ↑/↓ ±0.1s)" />
              <button type="button" class="btn-step-time btn-start-inc" data-target="start" data-delta="0.1" title="Tăng giờ bắt đầu 0.1 giây">+</button>
            </div>
            <span class="sf-time-sep" aria-hidden="true">→</span>
            <div class="sf-time-well">
              <button type="button" class="btn-step-time btn-end-dec" data-target="end" data-delta="-0.1" title="Giảm giờ kết thúc 0.1 giây">−</button>
              <input type="text" class="inp-time inp-end sf-time-input" title="Sửa giờ kết thúc (Enter hoặc nhấp ra ngoài để lưu; phím ↑/↓ ±0.1s)" />
              <button type="button" class="btn-step-time btn-end-inc" data-target="end" data-delta="0.1" title="Tăng giờ kết thúc 0.1 giây">+</button>
            </div>
            <span class="sf-cue-badges">
              <span class="cue-badge-cjk sf-cue-badge sf-cue-badge--danger hidden" title="Câu này vẫn còn ký tự chữ Hán">CJK</span>
              <span class="cue-badge-cps sf-cue-badge hidden" title="Tốc độ đọc (ký tự / giây)"></span>
            </span>
          </div>
          <div class="sf-cue-actions">
            <button type="button" class="btn-retranslate-cue sf-cue-action sf-cue-action--accent" title="Dịch lại riêng câu phụ đề này">Dịch lại</button>
            <button type="button" class="btn-add sf-cue-action sf-cue-action--add" title="Thêm câu phụ đề mới ngay sau mốc này">+ Thêm</button>
            <button type="button" class="btn-split sf-cue-action" title="Tách câu làm đôi">Tách</button>
            ${!isLast ? '<button type="button" class="btn-merge sf-cue-action" title="Gộp với câu tiếp theo">Gộp</button>' : ''}
            <button type="button" class="btn-delete sf-cue-action sf-cue-action--danger" title="Xóa câu này">Xóa</button>
          </div>
        </div>
        <textarea rows="1" class="cue-text sf-cue-textarea" placeholder="Nhập nội dung phụ đề..."></textarea>
      `;

      // Safe DOM property assignment (prevents </textarea> / XSS injection)
      const inpStart = card.querySelector('.inp-start');
      const inpEnd = card.querySelector('.inp-end');
      const textarea = card.querySelector('.cue-text');
      inpStart.value = secondsToDisplay(cue.start);
      inpEnd.value = secondsToDisplay(cue.end);
      textarea.value = cue.text ?? '';
      updateCardQualityBadges(card, cue);

      // Click card -> jump to time and PAUSE (allows user to calmly inspect frame and tweak)
      card.addEventListener('click', (e) => {
        if (
          e.target.closest('.btn-retranslate-cue') ||
          e.target.closest('.btn-add') ||
          e.target.closest('.btn-split') ||
          e.target.closest('.btn-merge') ||
          e.target.closest('.btn-delete') ||
          e.target.closest('.btn-step-time') ||
          e.target.closest('.inp-time') ||
          e.target.closest('.btn-play-cue') ||
          e.target.closest('.cue-text')
        ) return;
        previewPlayer.currentTime = cue.start;
        try { previewPlayer.pause(); } catch(err) {}
        subOverlay.textContent = cue.text;
        subOverlay.style.display = 'block';
      });

      // Play button on cue -> jump and PLAY
      card.querySelector('.btn-play-cue').addEventListener('click', (e) => {
        e.stopPropagation();
        previewPlayer.currentTime = cue.start;
        previewPlayer.play().catch(() => {});
      });

      // ±0.1s Timecode Stepper Buttons
      card.querySelectorAll('.btn-step-time').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const field = btn.dataset.target;
          const delta = parseFloat(btn.dataset.delta);
          const inputEl = field === 'start' ? inpStart : inpEnd;
          nudgeCueTime(cue, field, delta, inputEl, card);
        });
      });

      // Start Time Input
      inpStart.addEventListener('click', (e) => e.stopPropagation());
      inpStart.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          e.preventDefault();
          const delta = e.key === 'ArrowUp' ? 0.1 : -0.1;
          nudgeCueTime(cue, 'start', delta, inpStart, card);
        } else if (e.key === 'Enter') {
          inpStart.blur();
        }
      });
      inpStart.addEventListener('change', () => {
        const val = timeStringToSeconds(inpStart.value);
        if (!isNaN(val) && val >= 0 && val < cue.end) {
          cue.start = val;
          cue.startTimeStr = secondsToSRT(val);
          inpStart.value = secondsToDisplay(val);
          previewPlayer.currentTime = val;
          try { previewPlayer.pause(); } catch(err) {}
          syncLiveOverlay();
          updateCardQualityBadges(card, cue);
          updateQualityBar();
        } else {
          inpStart.value = secondsToDisplay(cue.start);
        }
      });

      // End Time Input
      inpEnd.addEventListener('click', (e) => e.stopPropagation());
      inpEnd.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          e.preventDefault();
          const delta = e.key === 'ArrowUp' ? 0.1 : -0.1;
          nudgeCueTime(cue, 'end', delta, inpEnd, card);
        } else if (e.key === 'Enter') {
          inpEnd.blur();
        }
      });
      inpEnd.addEventListener('change', () => {
        const val = timeStringToSeconds(inpEnd.value);
        if (!isNaN(val) && val > cue.start) {
          cue.end = val;
          cue.endTimeStr = secondsToSRT(val);
          inpEnd.value = secondsToDisplay(val);
          syncLiveOverlay();
          updateCardQualityBadges(card, cue);
          updateQualityBar();
        } else {
          inpEnd.value = secondsToDisplay(cue.end);
        }
      });

      // Text input
      textarea.addEventListener('input', (e) => {
        cue.text = e.target.value;
        if (previewPlayer.currentTime >= cue.start && previewPlayer.currentTime <= cue.end) {
          subOverlay.textContent = cue.text;
          subOverlay.style.display = 'block';
        }
        autoResizeTextarea(textarea);
        updateCardQualityBadges(card, cue);
        updateQualityBar();
      });

      // Action buttons
      const btnRetranslateCue = card.querySelector('.btn-retranslate-cue');
      btnRetranslateCue?.addEventListener('click', async (e) => {
        e.stopPropagation();
        if (typeof onRetranslateCue !== 'function' || btnRetranslateCue.disabled) return;
        const originalText = btnRetranslateCue.textContent;
        btnRetranslateCue.disabled = true;
        btnRetranslateCue.textContent = 'Đang dịch...';
        try {
          await onRetranslateCue(index);
        } finally {
          if (btnRetranslateCue.isConnected) {
            btnRetranslateCue.disabled = false;
            btnRetranslateCue.textContent = originalText;
          }
        }
      });

      card.querySelector('.btn-add')?.addEventListener('click', (e) => {
        e.stopPropagation();
        addCueAfter(index);
      });
      card.querySelector('.btn-split').addEventListener('click', (e) => {
        e.stopPropagation();
        splitCue(index);
      });
      card.querySelector('.btn-merge')?.addEventListener('click', (e) => {
        e.stopPropagation();
        mergeCue(index);
      });
      card.querySelector('.btn-delete').addEventListener('click', (e) => {
        e.stopPropagation();
        deleteCue(index);
      });

      fragment.appendChild(card);
    });

    cueCardsContainer.appendChild(fragment);
    updateQualityBar();
    setTimeout(() => cueCardsContainer.querySelectorAll('.cue-text').forEach(autoResizeTextarea), 50);
  }

  function addCueAfter(index) {
    const cues = getCues();
    let newStart = 0;
    let newEnd = 1.5;

    if (index === -1) {
      // Adding at beginning (before cue #1) or when cues list is empty
      if (cues.length > 0) {
        newStart = 0;
        const first = cues[0];
        if (first.start >= 0.8) {
          newEnd = Math.min(1.5, Math.round((first.start - 0.05) * 1000) / 1000);
        } else {
          newEnd = 1.2;
          const shiftDelta = Math.round(((newEnd + 0.05) - first.start) * 1000) / 1000;
          if (shiftDelta > 0) {
            for (let i = 0; i < cues.length; i++) {
              cues[i].start = Math.round((cues[i].start + shiftDelta) * 1000) / 1000;
              cues[i].end = Math.round((cues[i].end + shiftDelta) * 1000) / 1000;
              cues[i].startTimeStr = secondsToSRT(cues[i].start);
              cues[i].endTimeStr = secondsToSRT(cues[i].end);
            }
          }
        }
        cues.unshift({
          id: 0,
          start: newStart,
          end: newEnd,
          startTimeStr: secondsToSRT(newStart),
          endTimeStr: secondsToSRT(newEnd),
          text: ''
        });
      } else {
        newStart = Math.max(0, Math.floor(previewPlayer.currentTime * 10) / 10);
        newEnd = Math.round((newStart + 1.5) * 1000) / 1000;
        cues.push({
          id: 1,
          start: newStart,
          end: newEnd,
          startTimeStr: secondsToSRT(newStart),
          endTimeStr: secondsToSRT(newEnd),
          text: ''
        });
      }
    } else {
      const curr = cues[index];
      newStart = Math.round((curr.end + 0.05) * 1000) / 1000;
      const isLast = (index === cues.length - 1);

      if (isLast) {
        newEnd = Math.round((newStart + 1.5) * 1000) / 1000;
      } else {
        const next = cues[index + 1];
        const gap = next.start - newStart;
        if (gap >= 0.8) {
          // Fits inside available gap without moving next cues
          newEnd = Math.min(Math.round((newStart + 1.5) * 1000) / 1000, Math.round((next.start - 0.05) * 1000) / 1000);
        } else {
          // Gap is too tight -> assign 1.2s and push subsequent cues forward
          newEnd = Math.round((newStart + 1.2) * 1000) / 1000;
          const shiftDelta = Math.round(((newEnd + 0.05) - next.start) * 1000) / 1000;
          if (shiftDelta > 0) {
            for (let i = index + 1; i < cues.length; i++) {
              cues[i].start = Math.round((cues[i].start + shiftDelta) * 1000) / 1000;
              cues[i].end = Math.round((cues[i].end + shiftDelta) * 1000) / 1000;
              cues[i].startTimeStr = secondsToSRT(cues[i].start);
              cues[i].endTimeStr = secondsToSRT(cues[i].end);
            }
          }
        }
      }

      cues.splice(index + 1, 0, {
        id: 0,
        start: newStart,
        end: newEnd,
        startTimeStr: secondsToSRT(newStart),
        endTimeStr: secondsToSRT(newEnd),
        text: ''
      });
    }

    cues.forEach((c, idx) => c.id = idx + 1);
    renderCueCards();
    syncLiveOverlay();

    // Pause video and position playhead at start of new cue
    previewPlayer.currentTime = newStart;
    try { previewPlayer.pause(); } catch(err) {}

    // Focus and scroll to newly created cue card
    const targetIdx = index === -1 ? 0 : index + 1;
    setTimeout(() => {
      const newCard = cueCardsContainer.querySelector(`.cue-card[data-index="${targetIdx}"]`);
      if (newCard) {
        newCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
        const ta = newCard.querySelector('.cue-text');
        if (ta) ta.focus();
      }
    }, 60);

    appendLog(`Đã thêm câu mới #${targetIdx + 1} (${secondsToDisplay(newStart)} → ${secondsToDisplay(newEnd)}).`, 'info');
  }

  function splitCue(index) {
    const cues = getCues();
    const cue = cues[index];
    const mid = (cue.start + cue.end) / 2;
    const words = cue.text.trim().split(/\s+/);
    let text1 = cue.text, text2 = '...';
    if (words.length > 1) {
      const midWord = Math.ceil(words.length / 2);
      text1 = words.slice(0, midWord).join(' ');
      text2 = words.slice(midWord).join(' ');
    }
    const originalEnd = cue.end;
    cue.end = mid;
    cue.endTimeStr = secondsToSRT(mid);
    cue.text = text1;
    cues.splice(index + 1, 0, {
      id: 0,
      start: mid,
      end: originalEnd,
      startTimeStr: secondsToSRT(mid),
      endTimeStr: secondsToSRT(originalEnd),
      text: text2
    });
    cues.forEach((c, idx) => c.id = idx + 1);
    renderCueCards();
    syncLiveOverlay();
    appendLog(`Đã tách câu #${index + 1} thành 2 mốc.`, 'info');
  }

  function mergeCue(index) {
    const cues = getCues();
    if (index >= cues.length - 1) return;
    const curr = cues[index], next = cues[index + 1];
    curr.text = (curr.text.trim() + ' ' + next.text.trim()).trim();
    curr.end = next.end;
    curr.endTimeStr = next.endTimeStr;
    cues.splice(index + 1, 1);
    cues.forEach((c, idx) => c.id = idx + 1);
    renderCueCards();
    syncLiveOverlay();
    appendLog(`Đã gộp câu #${index + 1} với câu tiếp theo.`, 'info');
  }

  function deleteCue(index) {
    const cues = getCues();
    if (index < 0 || index >= cues.length) return;
    const removedText = cues[index].text.substring(0, 20);
    cues.splice(index, 1);
    cues.forEach((c, idx) => c.id = idx + 1);
    renderCueCards();
    syncLiveOverlay();
    appendLog(`Đã xóa câu #${index + 1}: "${removedText}..."`, 'warn');
  }

  // Hook up button to add cue at top
  const btnAddCueTop = document.getElementById('btnAddCueTop');
  btnAddCueTop?.addEventListener('click', () => {
    addCueAfter(-1);
  });

  function updateSubOverlayStyle() {
    const color = subColorPicker.value;
    const fontSize = parseInt(subFontSizeSlider.value, 10);
    const marginPercent = parseInt(subMarginVSlider.value, 10);
    subColorVal.textContent = color.toUpperCase();
    subFontSizeVal.textContent = `${fontSize}px`;
    subMarginVVal.textContent = `${marginPercent}%`;
    subOverlay.style.color = color;
    subOverlay.style.fontSize = `${fontSize}px`;
    subOverlay.style.bottom = `${marginPercent}%`;
  }

  subColorPicker.addEventListener('input', updateSubOverlayStyle);
  subFontSizeSlider.addEventListener('input', updateSubOverlayStyle);
  subMarginVSlider.addEventListener('input', updateSubOverlayStyle);

  srtTextarea?.addEventListener('input', () => {
    if (!isRawMode) return;
    if (rawSyncTimer) clearTimeout(rawSyncTimer);
    rawSyncTimer = setTimeout(() => {
      const parsed = parseSRT(srtTextarea.value);
      setCues(parsed);
      cueCountBadge.textContent = `${parsed.length} câu phụ đề`;
      updateQualityBar();
      syncLiveOverlay();
    }, 180);
  });

  btnToggleEditorMode.addEventListener('click', () => {
    if (rawSyncTimer) {
      clearTimeout(rawSyncTimer);
      rawSyncTimer = null;
    }
    isRawMode = !isRawMode;
    btnToggleEditorMode.classList.toggle('is-active', isRawMode);
    btnToggleEditorMode.setAttribute('aria-pressed', String(isRawMode));
    if (isRawMode) {
      srtTextarea.value = serializeCuesToSRT(getCues());
      cueCardsContainer.classList.add('hidden');
      srtTextarea.classList.remove('hidden');
      toggleModeIcon.innerHTML = ICON_CARDS_SVG;
      toggleModeText.textContent = 'Chế độ thẻ';
    } else {
      setCues(parseSRT(srtTextarea.value));
      renderCueCards();
      srtTextarea.classList.add('hidden');
      cueCardsContainer.classList.remove('hidden');
      toggleModeIcon.innerHTML = ICON_CODE_SVG;
      toggleModeText.textContent = 'Mã nguồn SRT';
    }
  });

  btnExportSrt.addEventListener('click', () => {
    if (isRawMode) setCues(parseSRT(srtTextarea.value));
    if (!getCues().length) { showToast('Chưa có phụ đề để xuất!', 'warning'); return; }
    downloadBlob(serializeCuesToSRT(getCues()), 'subtitles.srt', 'text/plain;charset=utf-8');
    appendLog('Đã tải .srt thành công.', 'success');
    showToast('Đã tải file .srt thành công!', 'success');
  });

  btnExportVtt.addEventListener('click', () => {
    if (isRawMode) setCues(parseSRT(srtTextarea.value));
    if (!getCues().length) { showToast('Chưa có phụ đề để xuất!', 'warning'); return; }
    downloadBlob(serializeCuesToVTT(getCues()), 'subtitles.vtt', 'text/vtt;charset=utf-8');
    appendLog('Đã tải .vtt thành công.', 'success');
    showToast('Đã tải file .vtt thành công!', 'success');
  });

  btnResetSrt.addEventListener('click', () => {
    const orig = getOriginalAiSrt();
    if (orig) {
      setCues(parseSRT(orig));
      renderCueCards();
      srtTextarea.value = orig;
      syncLiveOverlay();
      appendLog('Đã khôi phục phụ đề gốc.', 'info');
    }
  });

  return { renderCueCards, updateSubOverlayStyle, updateQualityBar, getIsRawMode: () => isRawMode };
}
