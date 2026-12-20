import re
import time
import logging
import urllib.parse
import requests
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from openai import OpenAI
from backend.settings_manager import settings_manager

logger = logging.getLogger("translate_task")

_SRT_TIME_RANGE_PATTERN = re.compile(
    r"^(\d{2}:\d{2}:\d{2}[,\.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,\.]\d{3})$"
)

_SENTENCE_END_CHARS = ("。", "！", "？", "!", "?", "；", ";", "…", ".")
_CLOSING_WRAPPER_CHARS = "\"'”’）】)]»›》」』"
_CLAUSE_PUNCT_CHARS = (",", ".", ";", ":", "!", "?", "…", "—", "–")

_CJK_PUNCT_MAP: List[Tuple[str, str]] = [
    ("\u3000", " "),
    ("，", ", "),
    ("。", ". "),
    ("！", "! "),
    ("？", "? "),
    ("；", "; "),
    ("：", ": "),
    ("、", ", "),
    ("（", " ("),
    ("）", ") "),
    ("“", '"'),
    ("”", '"'),
    ("‘", "'"),
    ("’", "'"),
    ("【", " ["),
    ("】", "] "),
]

_DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://translate.google.com/",
}


def clean_markdown_fences(content: str) -> str:
    """
    Removes optional markdown code fences ```srt ... ``` or ``` ... ```
    if emitted by a language model.
    """
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:srt)?\s*", "", content, flags=re.IGNORECASE)
        content = re.sub(r"\s*```$", "", content)
    return content.strip()


def has_cjk(text: str) -> bool:
    """Checks if a string contains Chinese/Japanese/Korean characters."""
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def _srt_time_to_seconds(ts: str) -> float:
    """Converts HH:MM:SS,mmm or HH:MM:SS.mmm to float seconds."""
    parts = re.split(r"[:,\.]", ts.strip())
    if len(parts) != 4:
        return 0.0
    try:
        hours, minutes, seconds, millis = (int(p) for p in parts)
        return hours * 3600.0 + minutes * 60.0 + seconds + millis / 1000.0
    except ValueError:
        return 0.0


def parse_srt_blocks(srt_content: str) -> List[Dict[str, Any]]:
    """
    Parses SRT text into structured cue dicts:
    {"seq": str, "time_range": str, "start_sec": float, "end_sec": float, "text": str}
    Normalizes '.' to ',' in time_range. Returns [] on empty input.
    """
    if not srt_content or not srt_content.strip():
        return []

    cleaned = srt_content.lstrip("\ufeff").strip()
    blocks: List[Dict[str, Any]] = []
    for raw_chunk in re.split(r"\r?\n[ \t]*\r?\n+", cleaned):
        chunk = raw_chunk.strip()
        if not chunk:
            continue
        lines = chunk.splitlines()
        if len(lines) < 2:
            continue
        seq = lines[0].strip()
        if not seq.isdigit():
            continue
        time_match = _SRT_TIME_RANGE_PATTERN.match(lines[1].strip())
        if not time_match:
            continue

        time_range = time_match.group(1).replace(".", ",").strip()
        text = "\n".join(lines[2:]).strip()

        start_str, end_str = (part.strip() for part in time_range.split("-->", 1))
        blocks.append({
            "seq": seq,
            "time_range": time_range,
            "start_sec": _srt_time_to_seconds(start_str),
            "end_sec": _srt_time_to_seconds(end_str),
            "text": text,
        })
    return blocks


def serialize_srt_blocks(blocks: List[Dict[str, Any]]) -> str:
    """
    Serializes structured SRT blocks back to valid SRT text, preserving seq
    and time_range 100%. Joins blocks with '\\n\\n' and a trailing '\\n'.
    """
    if not blocks:
        return ""

    entries = [
        f"{block['seq']}\n{block['time_range']}\n{(block.get('text') or '').strip()}"
        for block in blocks
    ]
    return "\n\n".join(entries) + "\n"


def _is_non_lexical_cue(text: str) -> bool:
    """Returns True if cue text is empty or contains no alphanumeric/CJK characters."""
    return not any(ch.isalnum() for ch in (text or ""))


def group_cues_by_context(
    blocks: List[Dict[str, Any]],
    max_gap_sec: float = 0.8,
    max_group_size: int = 4,
    max_chars: int = 120,
) -> List[List[int]]:
    """
    Groups consecutive subtitle cues into context groups (0-based index lists)
    so short sentence fragments are translated together with full semantic context.
    """
    if not blocks:
        return []

    groups: List[List[int]] = []
    current_group: List[int] = [0]
    current_chars = len((blocks[0].get("text") or "").strip())

    for idx in range(1, len(blocks)):
        prev_block = blocks[idx - 1]
        curr_block = blocks[idx]

        prev_text = (prev_block.get("text") or "").strip()
        curr_text = (curr_block.get("text") or "").strip()
        gap = float(curr_block.get("start_sec", 0.0)) - float(prev_block.get("end_sec", 0.0))

        non_lexical_boundary = _is_non_lexical_cue(prev_text) or _is_non_lexical_cue(curr_text)
        prev_trimmed = prev_text.rstrip(_CLOSING_WRAPPER_CHARS)
        ends_sentence = bool(prev_trimmed) and (
            prev_trimmed[-1] in _SENTENCE_END_CHARS or prev_trimmed.endswith("...")
        )
        gap_exceeded = gap > (max_gap_sec + 1e-6)
        size_exceeded = len(current_group) >= max_group_size
        chars_exceeded = (current_chars + len(curr_text)) > max_chars

        if non_lexical_boundary or ends_sentence or gap_exceeded or size_exceeded or chars_exceeded:
            groups.append(current_group)
            current_group = [idx]
            current_chars = len(curr_text)
        else:
            current_group.append(idx)
            current_chars += len(curr_text)

    if current_group:
        groups.append(current_group)

    return groups


def _word_ends_with_clause_punct(word: str) -> bool:
    stripped = word.rstrip("\"'”’)]")
    return bool(stripped) and stripped[-1] in _CLAUSE_PUNCT_CHARS


def split_translation_to_cues(
    translated_text: str,
    original_blocks: List[Dict[str, Any]],
) -> Optional[List[str]]:
    """
    Splits a context-group translation back into exact len(original_blocks) cues,
    proportionally by source character lengths while preferring nearby clause
    punctuation boundaries. Returns None if there are fewer words than cues.
    """
    k = len(original_blocks)
    if k == 0:
        return []
    if k == 1:
        return [translated_text.strip()]

    words = translated_text.strip().split()
    n = len(words)
    if n < k:
        return None

    weights = [max(1, len((blk.get("text") or "").strip())) for blk in original_blocks]
    total_weight = sum(weights)

    split_positions: List[int] = [0]
    cum_weight = 0
    window = max(2, int(round((n / k) * 0.45)))

    for s in range(1, k):
        cum_weight += weights[s - 1]
        prev_pos = split_positions[-1]
        min_pos = prev_pos + 1
        max_pos = n - (k - s)

        raw_target = int(round(n * cum_weight / total_weight))
        target_pos = max(min_pos, min(max_pos, raw_target))

        search_lo = max(min_pos, target_pos - window)
        search_hi = min(max_pos, target_pos + window)

        best_pos = target_pos
        best_dist: Optional[int] = None
        for cand in range(search_lo, search_hi + 1):
            if _word_ends_with_clause_punct(words[cand - 1]):
                dist = abs(cand - target_pos)
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best_pos = cand

        split_positions.append(best_pos)

    split_positions.append(n)

    cues: List[str] = []
    for idx in range(k):
        piece = " ".join(words[split_positions[idx] : split_positions[idx + 1]]).strip()
        if not piece:
            return None
        cues.append(piece)

    return cues


def _strip_unmatched_brackets(text: str, open_ch: str, close_ch: str) -> str:
    """Removes stray unmatched opening or closing brackets while preserving balanced pairs."""
    stack: List[int] = []
    remove_indices = set()
    for idx, ch in enumerate(text):
        if ch == open_ch:
            stack.append(idx)
        elif ch == close_ch:
            if stack:
                stack.pop()
            else:
                remove_indices.add(idx)
    remove_indices.update(stack)
    if not remove_indices:
        return text
    return "".join(ch for idx, ch in enumerate(text) if idx not in remove_indices)


def postprocess_vietnamese_subtitle(
    text: str,
    is_group_start: bool = True,
    strip_unmatched_brackets: bool = True,
) -> str:
    """
    Cleans translated Vietnamese subtitle text:
    - Converts CJK punctuation to Latin equivalents
    - Normalizes spacing around punctuation & brackets
    - Removes duplicate punctuation artifacts and stray unmatched brackets
    - Capitalizes the first letter only when is_group_start is True
    """
    if not text or not text.strip():
        return ""

    s = text
    for src_ch, dst_ch in _CJK_PUNCT_MAP:
        s = s.replace(src_ch, dst_ch)

    # Normalize repeated Unicode ellipsis (e.g. Chinese "……") to ASCII "..."
    s = re.sub(r"…{2,}", "...", s)

    # Remove empty brackets and optionally stray unmatched brackets
    s = re.sub(r"\[\s*\]", "", s)
    s = re.sub(r"\(\s*\)", "", s)
    if strip_unmatched_brackets:
        s = _strip_unmatched_brackets(s, "[", "]")
        s = _strip_unmatched_brackets(s, "(", ")")

    # Normalize lines individually to preserve intentional line breaks
    lines = []
    for line in s.splitlines():
        ln = re.sub(r"[ \t]+", " ", line).strip()
        if not ln:
            continue

        # Remove spaces before punctuation & inside brackets BEFORE deduplication
        # so separated punctuation artifacts like "。。" -> ". . " -> ".." get deduped cleanly
        ln = re.sub(r"\s+([,\.!?;:…])", r"\1", ln)
        ln = re.sub(r"([\(\[])\s+", r"\1", ln)
        ln = re.sub(r"\s+([\)\]])", r"\1", ln)

        # Deduplicate punctuation artifacts while preserving ellipsis "..."
        ln = re.sub(r",{2,}", ",", ln)
        ln = re.sub(r";{2,}", ";", ln)
        ln = re.sub(r":{2,}", ":", ln)
        ln = re.sub(r"(?<!\.)\.\.(?!\.)", ".", ln)
        ln = re.sub(r"\.{4,}", "...", ln)

        # Strip stray leading punctuation (commas/semicolons/colons)
        ln = re.sub(r"^[\s,;:]+", "", ln)

        # Ensure single space after punctuation when followed by a word char,
        # without breaking decimals (3.5), grouped numbers (1,000), or times (10:30)
        ln = re.sub(r"(?<!\d)([,\.:])([^\s,\.;:!?\"'\)\]])", r"\1 \2", ln)
        ln = re.sub(r"(\d[,\.:])([^\s\d,\.;:!?\"'\)\]])", r"\1 \2", ln)
        ln = re.sub(r"([;!?…])([^\s,\.;:!?…\"'\)\]])", r"\1 \2", ln)
        ln = re.sub(r"([\)\]])([^\s,\.;:!?…\"'\)\]])", r"\1 \2", ln)

        ln = re.sub(r"[ \t]+", " ", ln).strip()
        if ln:
            lines.append(ln)

    cleaned = "\n".join(lines).strip()

    if is_group_start and cleaned:
        m = re.match(r'^([\s"\'\(\[\-–—]*)([^\W\d_])', cleaned, flags=re.UNICODE)
        if m:
            prefix, first_char = m.group(1), m.group(2)
            cleaned = prefix + first_char.upper() + cleaned[m.end() :]

    return cleaned


def normalize_glossary(glossary: Optional[Dict[str, str]]) -> Dict[str, str]:
    """Strips keys and values and drops entries with empty keys or values."""
    if not glossary or not isinstance(glossary, dict):
        return {}
    normalized: Dict[str, str] = {}
    for k, v in glossary.items():
        if k is None or v is None:
            continue
        k_clean = str(k).strip()
        v_clean = str(v).strip()
        if k_clean and v_clean:
            normalized[k_clean] = v_clean
    return normalized


def _build_glossary_term_pattern(term: str) -> str:
    """Builds a regex fragment for a glossary key, adding ASCII word boundaries when applicable."""
    escaped = re.escape(term)
    if term and term[0].isascii() and (term[0].isalnum() or term[0] == "_"):
        escaped = r"(?<![A-Za-z0-9_])" + escaped
    if term and term[-1].isascii() and (term[-1].isalnum() or term[-1] == "_"):
        escaped = escaped + r"(?![A-Za-z0-9_])"
    return escaped


def apply_glossary_placeholders(
    text: str,
    glossary: Dict[str, str],
) -> Tuple[str, Dict[str, str]]:
    """
    Replaces glossary terms in a single pass (sorted longest-first to avoid partial matches
    and placeholder self-collision) with uppercase alphanumeric placeholders ZXGLOSS0XZ, ZXGLOSS1XZ, ...
    Returns (replaced_text, placeholder_map).
    """
    clean_glossary = normalize_glossary(glossary)
    if not text or not clean_glossary:
        return text, {}

    sorted_terms = sorted(clean_glossary.keys(), key=len, reverse=True)
    pattern = re.compile("|".join(_build_glossary_term_pattern(term) for term in sorted_terms))

    placeholder_map: Dict[str, str] = {}
    term_to_ph: Dict[str, str] = {}

    def _replace(match: re.Match) -> str:
        src_term = match.group(0)
        ph = term_to_ph.get(src_term)
        if ph is None:
            ph = f"ZXGLOSS{len(term_to_ph)}XZ"
            term_to_ph[src_term] = ph
            placeholder_map[ph] = clean_glossary[src_term]
        return ph

    replaced = pattern.sub(_replace, text)
    return replaced, placeholder_map


def _apply_glossary_to_srt_text(
    srt_text: str,
    glossary: Dict[str, str],
) -> Tuple[str, Dict[str, str]]:
    """
    Masks glossary terms ONLY inside SRT cue text blocks so sequence numbers
    and timestamps are never altered by numeric or ASCII glossary entries.
    """
    clean_glossary = normalize_glossary(glossary)
    if not srt_text or not clean_glossary:
        return srt_text, {}

    blocks = parse_srt_blocks(srt_text)
    if not blocks:
        return apply_glossary_placeholders(srt_text, clean_glossary)

    sorted_terms = sorted(clean_glossary.keys(), key=len, reverse=True)
    pattern = re.compile("|".join(_build_glossary_term_pattern(term) for term in sorted_terms))

    placeholder_map: Dict[str, str] = {}
    term_to_ph: Dict[str, str] = {}

    def _replace(match: re.Match) -> str:
        src_term = match.group(0)
        ph = term_to_ph.get(src_term)
        if ph is None:
            ph = f"ZXGLOSS{len(term_to_ph)}XZ"
            term_to_ph[src_term] = ph
            placeholder_map[ph] = clean_glossary[src_term]
        return ph

    masked_blocks: List[Dict[str, Any]] = []
    for blk in blocks:
        masked_blocks.append({
            **blk,
            "text": pattern.sub(_replace, blk.get("text") or ""),
        })

    return serialize_srt_blocks(masked_blocks), placeholder_map


def restore_glossary_placeholders(
    text: str,
    placeholder_map: Dict[str, str],
    glossary: Dict[str, str],
) -> str:
    """
    Restores glossary placeholders case-insensitively and applies target-side
    replacements for any remaining un-replaced source glossary terms in a single
    pass (preventing double-replacement when targets contain source terms).
    """
    if not text:
        return ""

    upper_ph_map: Dict[str, str] = {
        ph.upper(): target
        for ph, target in (placeholder_map or {}).items()
        if ph
    }
    clean_glossary = normalize_glossary(glossary)

    pattern_parts: List[str] = [
        f"(?i:{re.escape(ph)})"
        for ph in sorted(upper_ph_map.keys(), key=len, reverse=True)
    ]
    pattern_parts.extend(
        _build_glossary_term_pattern(src_term)
        for src_term in sorted(clean_glossary.keys(), key=len, reverse=True)
    )

    if not pattern_parts:
        return text

    combined_pattern = re.compile("|".join(pattern_parts))

    def _restore(match: re.Match) -> str:
        token = match.group(0)
        upper_tok = token.upper()
        if upper_tok in upper_ph_map:
            return upper_ph_map[upper_tok]
        return clean_glossary.get(token, token)

    return combined_pattern.sub(_restore, text)


def translate_single_mymemory(text: str) -> str:
    """Fallback translator using MyMemory API via deep_translator."""
    if not text or not text.strip():
        return ""
    try:
        from deep_translator import MyMemoryTranslator
        res = MyMemoryTranslator(source="zh-CN", target="vi-VN").translate(text.strip())
        if res and not has_cjk(res):
            return res.strip()
    except Exception as exc:
        logger.debug(f"MyMemory fallback error: {exc}")
    return text.strip()


def translate_single_google(text: str) -> str:
    """
    Translates a single string with multi-engine fallback:
    1. clients5 dict-chrome-ex
    2. Google Translate GTX
    3. MyMemory Translator
    """
    if not text or not text.strip():
        return ""

    # Tier 1: clients5 dict-chrome-ex
    try:
        r = requests.get(
            "https://clients5.google.com/translate_a/t",
            params={"client": "dict-chrome-ex", "sl": "auto", "tl": "vi", "q": text.strip()},
            headers=_DEFAULT_HEADERS,
            timeout=6,
        )
        if r.status_code == 200:
            data = r.json()
            first = data[0]
            res_text = first[0] if isinstance(first, list) else first
            if res_text and not has_cjk(res_text):
                return res_text.strip()
    except Exception:
        pass

    # Tier 2: Google GTX single endpoint
    try:
        url = "https://translate.googleapis.com/translate_a/single"
        params = {"client": "gtx", "sl": "auto", "tl": "vi", "dt": "t", "q": text.strip()}
        r = requests.get(url, params=params, headers=_DEFAULT_HEADERS, timeout=6)
        if r.status_code == 200:
            data = r.json()
            translated = "".join([item[0] for item in data[0] if item[0]]).strip()
            if translated and not has_cjk(translated):
                return translated
    except Exception:
        pass

    # Tier 3: MyMemory
    res_mm = translate_single_mymemory(text)
    if res_mm and not has_cjk(res_mm):
        return res_mm

    return text.strip()


def translate_srt_free_google(
    chinese_srt: str,
    output_srt_path: Optional[str] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    glossary: Optional[Dict[str, str]] = None,
) -> str:
    """
    High-Speed Resilient Free Translation Engine (v2.2):
    - Context-aware cue grouping for natural cross-cue translation.
    - Glossary placeholder protection with case-insensitive restoration.
    - Bracket-tagged batching (chunk_size=25 groups) via clients5.google.com/translate_a/t.
    - Proportional punctuation-aware splitting back to cues, with automatic per-cue fallback.
    - Vietnamese subtitle post-processing and 100% timestamp preservation.
    """
    if not chinese_srt or not chinese_srt.strip():
        raise ValueError("Nội dung phụ đề tiếng Trung (SRT) bị trống.")

    blocks = parse_srt_blocks(chinese_srt)
    if not blocks:
        return chinese_srt

    clean_glossary = normalize_glossary(glossary)
    total_blocks = len(blocks)
    groups = group_cues_by_context(blocks)

    # Prepare masked source text and placeholder maps for each context group;
    # keep empty / punctuation-only standalone cues local so they never steal words
    # or waste batch quota.
    group_payloads: List[Tuple[int, List[int], str, Dict[str, str]]] = []
    translated_map: Dict[int, str] = {}
    completed = 0

    for g_idx, cue_indices in enumerate(groups):
        if len(cue_indices) == 1 and _is_non_lexical_cue(blocks[cue_indices[0]]["text"]):
            c_idx = cue_indices[0]
            raw_non_lex = blocks[c_idx]["text"].strip()
            translated_map[c_idx] = (
                postprocess_vietnamese_subtitle(raw_non_lex, is_group_start=False) or raw_non_lex
                if raw_non_lex
                else ""
            )
            completed += 1
            if progress_callback:
                progress_callback(completed, total_blocks)
            continue

        combined_source = " ".join(blocks[c_idx]["text"].strip() for c_idx in cue_indices).strip()
        masked_text, ph_map = apply_glossary_placeholders(combined_source, clean_glossary)
        group_payloads.append((g_idx, cue_indices, masked_text, ph_map))

    tag_pattern = re.compile(r"\[(\d+)\]\s*(.*?)(?=\s*\[\d+\]|\Z)", re.DOTALL)
    group_translated_map: Dict[int, str] = {}

    # Chunk by both max group count (25) and safe UTF-8 URL-encoded byte budget
    # to prevent HTTP 414 URI Too Long on GET requests.
    max_chunk_groups = 25
    max_url_bytes = 3500
    chunks: List[List[Tuple[int, List[int], str, Dict[str, str]]]] = []
    current_chunk: List[Tuple[int, List[int], str, Dict[str, str]]] = []
    current_encoded_bytes = 0

    for item in group_payloads:
        g_idx, _, masked, _ = item
        line_str = f"[{g_idx}] {masked}"
        line_bytes = len(urllib.parse.quote(line_str, safe=""))
        projected = current_encoded_bytes + (3 if current_chunk else 0) + line_bytes
        if current_chunk and (len(current_chunk) >= max_chunk_groups or projected > max_url_bytes):
            chunks.append(current_chunk)
            current_chunk = [item]
            current_encoded_bytes = line_bytes
        else:
            current_chunk.append(item)
            current_encoded_bytes = projected
    if current_chunk:
        chunks.append(current_chunk)

    for chunk_idx, chunk_groups in enumerate(chunks):
        if cancel_check and cancel_check():
            raise RuntimeError("Tác vụ dịch thuật đã bị người dùng hủy bỏ.")

        tagged_text = "\n".join(f"[{g_idx}] {masked}" for g_idx, _, masked, _ in chunk_groups)

        # Step 1: Batch translation via clients5 dict-chrome-ex
        try:
            r = requests.get(
                "https://clients5.google.com/translate_a/t",
                params={"client": "dict-chrome-ex", "sl": "auto", "tl": "vi", "q": tagged_text},
                headers=_DEFAULT_HEADERS,
                timeout=12,
            )
            if r.status_code == 200:
                data = r.json()
                first = data[0]
                res_text = first[0] if isinstance(first, list) else first
                found = tag_pattern.findall(res_text)
                for k_str, val in found:
                    try:
                        k_int = int(k_str)
                        v_clean = val.strip()
                        if v_clean:
                            group_translated_map[k_int] = v_clean
                    except ValueError:
                        pass
            else:
                logger.warning(f"Batch translation returned status {r.status_code}. Using fallback for this chunk.")
        except Exception as exc:
            logger.warning(f"Batch request error for chunk {chunk_idx}: {exc}")

        # Step 2: Validate each context group, split to cues, fallback when needed
        for g_idx, cue_indices, masked_text, ph_map in chunk_groups:
            if cancel_check and cancel_check():
                raise RuntimeError("Tác vụ dịch thuật đã bị người dùng hủy bỏ.")

            raw_group = group_translated_map.get(g_idx, "")
            restored_group = (
                restore_glossary_placeholders(raw_group, ph_map, clean_glossary)
                if raw_group
                else ""
            )

            if not restored_group or has_cjk(restored_group):
                fallback_group = translate_single_google(masked_text)
                restored_group = restore_glossary_placeholders(fallback_group, ph_map, clean_glossary)

            group_blocks = [blocks[c_idx] for c_idx in cue_indices]
            used_group_split = False

            if len(cue_indices) == 1:
                cue_texts = [restored_group]
            else:
                normalized_group = postprocess_vietnamese_subtitle(restored_group, is_group_start=True)
                split_cues = split_translation_to_cues(normalized_group, group_blocks)
                needs_per_cue_fallback = (
                    split_cues is None
                    or any((not part.strip()) or has_cjk(part) for part in split_cues)
                )
                if needs_per_cue_fallback:
                    cue_texts = []
                    for c_idx in cue_indices:
                        if cancel_check and cancel_check():
                            raise RuntimeError("Tác vụ dịch thuật đã bị người dùng hủy bỏ.")
                        cue_src = blocks[c_idx]["text"].strip()
                        cue_masked, cue_ph_map = apply_glossary_placeholders(cue_src, clean_glossary)
                        cue_raw = translate_single_google(cue_masked)
                        cue_restored = restore_glossary_placeholders(cue_raw, cue_ph_map, clean_glossary)
                        cue_texts.append(cue_restored)
                else:
                    cue_texts = split_cues
                    used_group_split = True

            for pos, (c_idx, cue_text) in enumerate(zip(cue_indices, cue_texts)):
                final_cue = postprocess_vietnamese_subtitle(
                    cue_text,
                    is_group_start=(pos == 0),
                    strip_unmatched_brackets=(not used_group_split),
                )
                translated_map[c_idx] = final_cue
                completed += 1
                if progress_callback:
                    progress_callback(completed, total_blocks)

        if chunk_idx + 1 < len(chunks):
            time.sleep(0.08)

    if cancel_check and cancel_check():
        raise RuntimeError("Tác vụ dịch thuật đã bị người dùng hủy bỏ.")

    # Step 3: Reconstruct SRT preserving 100% of seq and time_range
    output_blocks: List[Dict[str, Any]] = []
    cjk_remained = 0

    for idx_num, blk in enumerate(blocks):
        src_raw = (blk.get("text") or "").strip()
        if not src_raw:
            trans_text = ""
        else:
            trans_text = (translated_map.get(idx_num) or src_raw).strip()
            if not trans_text:
                trans_text = "..."
        if has_cjk(trans_text):
            cjk_remained += 1
        output_blocks.append({
            **blk,
            "text": trans_text,
        })

    if cjk_remained > 0:
        logger.warning(f"Hoàn tất dịch nhưng còn {cjk_remained}/{total_blocks} câu chưa chuyển ngữ được.")

    vietnamese_srt = serialize_srt_blocks(output_blocks)

    if output_srt_path:
        out_p = Path(output_srt_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(vietnamese_srt, encoding="utf-8")

    return vietnamese_srt


def translate_srt_openai(chinese_srt: str, api_key: str, output_srt_path: Optional[str] = None) -> str:
    """
    Translates Chinese SRT using OpenAI GPT-4o-mini if an API key is available.
    """
    if not api_key:
        raise ValueError("OPENAI_API_KEY chưa được thiết lập.")

    client = OpenAI(api_key=api_key)
    system_prompt = (
        "Bạn là chuyên gia dịch thuật và biên tập phụ đề video ngắn (TikTok, Douyin, Reels, Shorts). "
        "Nhiệm vụ của bạn là dịch file phụ đề SRT tiếng Trung sang tiếng Việt giọng đọc tự nhiên, hấp dẫn, chuẩn văn phong lồng tiếng Việt Nam.\n\n"
        "CÁC QUY TẮC BẮT BUỘC:\n"
        "1. GIỮ NGUYÊN 100% CẤU TRÚC SRT: Giữ nguyên số thứ tự câu (1, 2, 3...) và mốc thời gian "
        "   dạng '00:00:01,000 --> 00:00:04,000'. Tuyệt đối không thay đổi hay xóa mốc thời gian.\n"
        "2. VĂN PHONG TỰ NHIÊN: Dịch thoát ý, tự nhiên như lời người Việt đang kể chuyện hoặc lồng tiếng. "
        "   Chuyển ngữ các thành ngữ, tiếng lóng tiếng Trung sang cách nói đời thường của người Việt.\n"
        "3. ĐỊNH DẠNG ĐẦU RA: Chỉ trả về nội dung text SRT thuần túy. KHÔNG bọc trong markdown code block (không dùng ``` hay ```srt). "
        "   KHÔNG thêm bất kỳ lời mở đầu, giải thích hay ghi chú nào.\n"
        "4. BẢO TOÀN PLACEHOLDER: Giữ nguyên tuyệt đối các mã dạng ZXGLOSS0XZ, ZXGLOSS1XZ... nếu xuất hiện trong phụ đề; "
        "   không dịch, không xóa và không thay đổi ký tự của các mã này."
    )
    user_prompt = f"Hãy dịch file phụ đề SRT tiếng Trung sau đây sang tiếng Việt:\n\n{chinese_srt}"

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
    )
    vietnamese_srt = clean_markdown_fences(response.choices[0].message.content or "")

    if output_srt_path:
        out_p = Path(output_srt_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(vietnamese_srt, encoding="utf-8")

    return vietnamese_srt


def _postprocess_srt_with_glossary(
    srt_text: str,
    placeholder_map: Dict[str, str],
    glossary: Dict[str, str],
) -> str:
    """Applies glossary restoration and Vietnamese subtitle cleanup to an SRT string."""
    blocks = parse_srt_blocks(srt_text)
    if not blocks:
        restored = restore_glossary_placeholders(srt_text, placeholder_map, glossary)
        return restored

    cleaned_blocks: List[Dict[str, Any]] = []
    for blk in blocks:
        restored = restore_glossary_placeholders(blk["text"], placeholder_map, glossary)
        cleaned = postprocess_vietnamese_subtitle(restored, is_group_start=True)
        cleaned_blocks.append({**blk, "text": cleaned or restored})
    return serialize_srt_blocks(cleaned_blocks)


def translate_srt_to_vietnamese(
    chinese_srt: str,
    api_key: Optional[str] = None,
    output_srt_path: Optional[str] = None,
    prefer_openai: bool = False,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    engine_override: Optional[str] = None,
    glossary: Optional[Dict[str, str]] = None,
) -> str:
    """
    Main Translation Dispatcher:
    - Engine priority: engine_override > settings["translation"]["engine"] > "google_gtx".
    - Glossary priority: explicit glossary arg (if not None) > settings["translation"]["glossary"].
    - API Key priority: settings["translation"]["api_key"] > api_key argument.
    - Preserves exact 3-arg call to translate_srt_openai(chinese_srt, configured_key, output_srt_path).
    """
    settings = settings_manager.get_settings()
    trans_cfg = settings.get("translation", {})

    override_clean = (engine_override or "").strip()
    effective_engine = override_clean or (trans_cfg.get("engine") or "google_gtx")
    effective_glossary = (
        normalize_glossary(glossary)
        if glossary is not None
        else normalize_glossary(trans_cfg.get("glossary"))
    )

    settings_key = (trans_cfg.get("api_key", "") or "").strip()
    fallback_key = (api_key or "").strip()
    configured_key = settings_key or fallback_key

    use_openai = (effective_engine == "openai") or (not override_clean and prefer_openai)

    if use_openai and configured_key and configured_key.startswith("sk-"):
        try:
            input_srt = chinese_srt
            global_ph_map: Dict[str, str] = {}
            if effective_glossary:
                input_srt, global_ph_map = _apply_glossary_to_srt_text(chinese_srt, effective_glossary)

            raw_result = translate_srt_openai(input_srt, configured_key, output_srt_path)
            final_result = _postprocess_srt_with_glossary(raw_result, global_ph_map, effective_glossary)

            if output_srt_path and final_result != raw_result:
                out_p = Path(output_srt_path)
                if out_p.exists():
                    out_p.write_text(final_result, encoding="utf-8")

            return final_result
        except Exception as e:
            logger.warning(f"OpenAI error: {e}. Tự động chuyển đổi sang Free Engine...")

    return translate_srt_free_google(
        chinese_srt,
        output_srt_path,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
        glossary=effective_glossary,
    )


def _match_source_text_for_cue(
    target_block: Dict[str, Any],
    target_idx: int,
    target_total: int,
    source_blocks: List[Dict[str, Any]],
) -> str:
    """
    Matches source subtitle text for a target cue:
    1. Timestamp overlap (significant overlaps joined, or single highest overlap).
    2. Fallback to index match when cue counts match.
    3. Fallback to target cue's own text when source_blocks is empty or unmatched.
    """
    if not source_blocks:
        return (target_block.get("text") or "").strip()

    t_start = float(target_block.get("start_sec", 0.0))
    t_end = float(target_block.get("end_sec", 0.0))
    t_dur = max(0.001, t_end - t_start)

    significant: List[Dict[str, Any]] = []
    best_sb: Optional[Dict[str, Any]] = None
    best_overlap = 0.0

    for sb in source_blocks:
        s_start = float(sb.get("start_sec", 0.0))
        s_end = float(sb.get("end_sec", 0.0))
        overlap = min(t_end, s_end) - max(t_start, s_start)
        if overlap > 0:
            if overlap > best_overlap:
                best_overlap = overlap
                best_sb = sb
            s_dur = max(0.001, s_end - s_start)
            if overlap >= 0.3 * min(s_dur, t_dur):
                significant.append(sb)

    if significant:
        joined = " ".join((sb.get("text") or "").strip() for sb in significant if (sb.get("text") or "").strip())
        if joined:
            return joined

    if best_sb is not None:
        best_text = (best_sb.get("text") or "").strip()
        if best_text:
            return best_text

    if len(source_blocks) == target_total and 0 <= target_idx < len(source_blocks):
        idx_text = (source_blocks[target_idx].get("text") or "").strip()
        if idx_text:
            return idx_text

    return (target_block.get("text") or "").strip()


def retranslate_srt(
    source_srt: str,
    current_srt: Optional[str] = None,
    mode: str = "all",
    cue_indices: Optional[List[int]] = None,
    api_key: Optional[str] = None,
    engine_override: Optional[str] = None,
    glossary: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Re-translates either the entire SRT (mode="all") or specific 1-based cue indices
    (mode="cues") while preserving 100% of timestamps and untouched cues.
    Returns:
      {
        "srt_content": str,
        "retranslated_indices": List[int],
        "cjk_remaining": int,
        "total_cues": int,
      }
    """
    if mode not in ("all", "cues"):
        raise ValueError(f"Chế độ dịch lại không hợp lệ: {mode}")

    if mode == "all":
        translated_srt = translate_srt_to_vietnamese(
            source_srt,
            api_key=api_key,
            engine_override=engine_override,
            glossary=glossary,
        )
        result_blocks = parse_srt_blocks(translated_srt)
        total_cues = len(result_blocks)
        cjk_remaining = sum(1 for blk in result_blocks if has_cjk(blk["text"]))
        return {
            "srt_content": translated_srt,
            "retranslated_indices": list(range(1, total_cues + 1)),
            "cjk_remaining": cjk_remaining,
            "total_cues": total_cues,
        }

    # mode == "cues"
    base_srt = current_srt if (current_srt and current_srt.strip()) else source_srt
    target_blocks = parse_srt_blocks(base_srt or "")
    source_blocks = parse_srt_blocks(source_srt or "")

    total_cues = len(target_blocks)
    if total_cues == 0:
        return {
            "srt_content": base_srt or "",
            "retranslated_indices": [],
            "cjk_remaining": 0,
            "total_cues": 0,
        }

    valid_indices = sorted({
        int(idx)
        for idx in (cue_indices or [])
        if isinstance(idx, (int, str)) and str(idx).isdigit() and 1 <= int(idx) <= total_cues
    })

    if not valid_indices:
        cjk_remaining = sum(1 for blk in target_blocks if has_cjk(blk["text"]))
        return {
            "srt_content": serialize_srt_blocks(target_blocks),
            "retranslated_indices": [],
            "cjk_remaining": cjk_remaining,
            "total_cues": total_cues,
        }

    settings = settings_manager.get_settings()
    trans_cfg = settings.get("translation", {})
    override_clean = (engine_override or "").strip()
    effective_engine = override_clean or (trans_cfg.get("engine") or "google_gtx")
    effective_glossary = (
        normalize_glossary(glossary)
        if glossary is not None
        else normalize_glossary(trans_cfg.get("glossary"))
    )
    settings_key = (trans_cfg.get("api_key", "") or "").strip()
    configured_key = settings_key or (api_key or "").strip()
    use_openai = (effective_engine == "openai") and bool(configured_key) and configured_key.startswith("sk-")

    output_blocks = [dict(blk) for blk in target_blocks]

    # Collect source text for each requested cue
    selected_sources: Dict[int, str] = {}
    for cue_idx in valid_indices:
        zero_idx = cue_idx - 1
        selected_sources[cue_idx] = _match_source_text_for_cue(
            target_blocks[zero_idx],
            zero_idx,
            total_cues,
            source_blocks,
        )

    openai_translated: Dict[int, str] = {}
    if use_openai:
        try:
            mini_blocks = [
                {
                    "seq": str(cue_idx),
                    "time_range": target_blocks[cue_idx - 1]["time_range"],
                    "text": selected_sources[cue_idx],
                }
                for cue_idx in valid_indices
            ]
            mini_srt = serialize_srt_blocks(mini_blocks)
            masked_mini, mini_ph_map = (
                _apply_glossary_to_srt_text(mini_srt, effective_glossary)
                if effective_glossary
                else (mini_srt, {})
            )
            raw_mini = translate_srt_openai(masked_mini, configured_key, None)
            parsed_mini = parse_srt_blocks(raw_mini)
            if len(parsed_mini) == len(valid_indices):
                for cue_idx, pblk in zip(valid_indices, parsed_mini):
                    restored = restore_glossary_placeholders(pblk["text"], mini_ph_map, effective_glossary)
                    openai_translated[cue_idx] = postprocess_vietnamese_subtitle(restored, is_group_start=True)
        except Exception as exc:
            logger.warning(f"OpenAI retranslate_srt cues fallback to Free Engine: {exc}")

    for cue_idx in valid_indices:
        zero_idx = cue_idx - 1
        if cue_idx in openai_translated and openai_translated[cue_idx]:
            output_blocks[zero_idx]["text"] = openai_translated[cue_idx]
            continue

        src_text = selected_sources[cue_idx]
        masked_text, ph_map = apply_glossary_placeholders(src_text, effective_glossary)
        raw_trans = translate_single_google(masked_text)
        restored = restore_glossary_placeholders(raw_trans, ph_map, effective_glossary)
        cleaned = postprocess_vietnamese_subtitle(restored, is_group_start=True)
        output_blocks[zero_idx]["text"] = cleaned or target_blocks[zero_idx]["text"]

    final_srt = serialize_srt_blocks(output_blocks)
    cjk_remaining = sum(1 for blk in output_blocks if has_cjk(blk["text"]))

    return {
        "srt_content": final_srt,
        "retranslated_indices": valid_indices,
        "cjk_remaining": cjk_remaining,
        "total_cues": total_cues,
    }
