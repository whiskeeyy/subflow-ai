"""
TDD Test Suite for Phase 5 (v2.2):
- SRT parse/serialize helpers
- Context-aware cue grouping & proportional splitting
- Vietnamese subtitle post-processing
- Glossary normalization, placeholder masking & case-insensitive restoration
- SettingsManager atomic glossary replacement
- Free Google engine context-grouped batching, fallbacks, progress & cancel
- translate_srt_to_vietnamese engine_override & glossary dispatch (3-arg OpenAI compatibility)
- retranslate_srt (mode="all" and mode="cues")
"""
import copy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch):
    """Isolates APPDATA and storage.output_dir in tmp_path."""
    appdata_dir = tmp_path / "appdata"
    outputs_dir = tmp_path / "outputs"
    appdata_dir.mkdir(parents=True, exist_ok=True)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APPDATA", str(appdata_dir))

    import backend.settings_manager as sm_mod
    import backend.tasks.translate_task as tt_mod

    settings_file = appdata_dir / "SubFlowAI" / "settings.json"
    fresh_settings = copy.deepcopy(sm_mod.DEFAULT_SETTINGS)
    fresh_settings["storage"]["output_dir"] = str(outputs_dir)

    monkeypatch.setattr(sm_mod.settings_manager, "file_path", settings_file)
    monkeypatch.setattr(sm_mod.settings_manager, "_settings", fresh_settings)
    sm_mod.settings_manager._write_file(fresh_settings)
    monkeypatch.setattr(tt_mod, "settings_manager", sm_mod.settings_manager)

    return SimpleNamespace(
        appdata=appdata_dir,
        outputs=outputs_dir,
        sm_mod=sm_mod,
        sm=sm_mod.settings_manager,
        tt_mod=tt_mod,
        tmp_path=tmp_path,
    )


# ---------------------------------------------------------------------------
# 1. parse_srt_blocks / serialize_srt_blocks
# ---------------------------------------------------------------------------

def test_parse_and_serialize_srt_blocks_roundtrip_and_dot_normalization():
    from backend.tasks.translate_task import parse_srt_blocks, serialize_srt_blocks

    raw_srt = (
        "\ufeff1\r\n"
        "00:00:00.500 --> 00:00:02.250\r\n"
        "你好世界\r\n\r\n"
        "2\n"
        "00:00:02,500 --> 00:00:05,000\n"
        "Line one\nLine two\n"
    )

    blocks = parse_srt_blocks(raw_srt)
    assert len(blocks) == 2

    assert blocks[0]["seq"] == "1"
    assert blocks[0]["time_range"] == "00:00:00,500 --> 00:00:02,250"
    assert blocks[0]["start_sec"] == pytest.approx(0.5)
    assert blocks[0]["end_sec"] == pytest.approx(2.25)
    assert blocks[0]["text"] == "你好世界"

    assert blocks[1]["seq"] == "2"
    assert blocks[1]["time_range"] == "00:00:02,500 --> 00:00:05,000"
    assert blocks[1]["start_sec"] == pytest.approx(2.5)
    assert blocks[1]["end_sec"] == pytest.approx(5.0)
    assert blocks[1]["text"] == "Line one\nLine two"

    serialized = serialize_srt_blocks(blocks)
    assert serialized == (
        "1\n00:00:00,500 --> 00:00:02,250\n你好世界\n\n"
        "2\n00:00:02,500 --> 00:00:05,000\nLine one\nLine two\n"
    )

    assert parse_srt_blocks("") == []
    assert parse_srt_blocks("   \n\t  ") == []
    assert serialize_srt_blocks([]) == ""


# ---------------------------------------------------------------------------
# 2. group_cues_by_context
# ---------------------------------------------------------------------------

def test_group_cues_by_context_punctuation_gap_size_and_chars():
    from backend.tasks.translate_task import group_cues_by_context

    assert group_cues_by_context([]) == []

    # 1) Sentence-ending punctuation closes group
    blocks_punct = [
        {"seq": "1", "time_range": "", "start_sec": 0.0, "end_sec": 1.0, "text": "今天天气真好"},
        {"seq": "2", "time_range": "", "start_sec": 1.2, "end_sec": 2.0, "text": "我们去公园吧。"},
        {"seq": "3", "time_range": "", "start_sec": 2.1, "end_sec": 3.0, "text": "真的吗？"},
        {"seq": "4", "time_range": "", "start_sec": 3.2, "end_sec": 4.0, "text": "太棒了！"},
        {"seq": "5", "time_range": "", "start_sec": 4.1, "end_sec": 5.0, "text": "走吧"},
    ]
    assert group_cues_by_context(blocks_punct) == [[0, 1], [2], [3], [4]]

    # 2) Gap > max_gap_sec closes group (exact 0.8s stays grouped despite float arithmetic)
    blocks_gap = [
        {"seq": "1", "time_range": "", "start_sec": 0.0, "end_sec": 1.1, "text": "第一句"},
        {"seq": "2", "time_range": "", "start_sec": 1.9, "end_sec": 2.5, "text": "第二句"},  # gap = 0.8
        {"seq": "3", "time_range": "", "start_sec": 3.4, "end_sec": 4.0, "text": "第三句"},  # gap = 0.9 > 0.8
    ]
    assert group_cues_by_context(blocks_gap, max_gap_sec=0.8) == [[0, 1], [2]]

    # 3) max_group_size closes group
    blocks_size = [
        {"seq": str(i + 1), "time_range": "", "start_sec": float(i), "end_sec": float(i) + 0.8, "text": f"短句{i}"}
        for i in range(6)
    ]
    assert group_cues_by_context(blocks_size, max_group_size=4) == [[0, 1, 2, 3], [4, 5]]

    # 4) max_chars closes group
    blocks_chars = [
        {"seq": "1", "time_range": "", "start_sec": 0.0, "end_sec": 1.0, "text": "一二三四五六七八九十"},  # 10
        {"seq": "2", "time_range": "", "start_sec": 1.1, "end_sec": 2.0, "text": "一二三四五六七八九十"},  # 10 -> total 20
        {"seq": "3", "time_range": "", "start_sec": 2.1, "end_sec": 3.0, "text": "一二三四五"},            # 5 -> would be 25 > 20
    ]
    assert group_cues_by_context(blocks_chars, max_chars=20) == [[0, 1], [2]]


# ---------------------------------------------------------------------------
# 3. split_translation_to_cues
# ---------------------------------------------------------------------------

def test_split_translation_to_cues_single_proportional_punctuation_and_fallback():
    from backend.tasks.translate_task import split_translation_to_cues

    # Single cue
    assert split_translation_to_cues("  Xin chào bạn  ", [{"text": "你好"}]) == ["Xin chào bạn"]

    # Too few words -> returns None
    two_blocks = [{"text": "今天"}, {"text": "明天"}]
    assert split_translation_to_cues("Hôm_nay", two_blocks) is None
    assert split_translation_to_cues("", two_blocks) is None

    # Punctuation boundary preference near proportional split
    blocks_punct = [
        {"text": "今天天气很好"},
        {"text": "我们一起去公园玩吧"},
    ]
    res = split_translation_to_cues(
        "Hôm nay trời đẹp lắm, chúng ta cùng đi công viên chơi nhé",
        blocks_punct,
    )
    assert res is not None
    assert len(res) == 2
    assert res[0] == "Hôm nay trời đẹp lắm,"
    assert res[1] == "chúng ta cùng đi công viên chơi nhé"

    # Proportional split without punctuation (short first cue, long second cue)
    blocks_prop = [
        {"text": "你好"},              # 2 chars
        {"text": "今天我们去北京旅游吧"},  # 10 chars
    ]
    res_prop = split_translation_to_cues(
        "Chào hôm nay chúng ta cùng nhau đi du lịch Bắc Kinh nhé",
        blocks_prop,
    )
    assert res_prop is not None
    assert len(res_prop) == 2
    assert all(p.strip() for p in res_prop)
    assert len(res_prop[0].split()) < len(res_prop[1].split())
    assert " ".join(res_prop) == "Chào hôm nay chúng ta cùng nhau đi du lịch Bắc Kinh nhé"


# ---------------------------------------------------------------------------
# 4. postprocess_vietnamese_subtitle
# ---------------------------------------------------------------------------

def test_postprocess_vietnamese_subtitle_punctuation_spacing_artifacts_and_case():
    from backend.tasks.translate_task import postprocess_vietnamese_subtitle

    # CJK punctuation -> Latin + spacing normalization + Vietnamese capitalize
    raw = "đây là AI ，bạn biết không ？tôi nghĩ（có lẽ）là【đúng】rồi 。"
    cleaned = postprocess_vietnamese_subtitle(raw, is_group_start=True)
    assert "，" not in cleaned
    assert "？" not in cleaned
    assert "。" not in cleaned
    assert "（" not in cleaned and "）" not in cleaned
    assert "【" not in cleaned and "】" not in cleaned
    assert cleaned.startswith("Đây là AI,")
    assert "AI" in cleaned  # acronym preserved
    assert "không? tôi" in cleaned or "không? Tôi" in cleaned
    assert "(có lẽ)" in cleaned
    assert "[đúng]" in cleaned

    # is_group_start=False keeps lowercase start
    cont = postprocess_vietnamese_subtitle("chúng ta đi tiếp nhé , bạn ơi !", is_group_start=False)
    assert cont == "chúng ta đi tiếp nhé, bạn ơi!"

    # Artifacts cleanup: double commas, double dots (preserving ellipsis ...), stray unmatched bracket
    art = ",, xin chào..   bạn khỏe không...   ] "
    cleaned_art = postprocess_vietnamese_subtitle(art, is_group_start=True)
    assert cleaned_art == "Xin chào. bạn khỏe không..." or cleaned_art == "Xin chào. Bạn khỏe không..."
    assert ",," not in cleaned_art
    assert "]" not in cleaned_art
    assert "..." in cleaned_art

    # Decimal and time preserved without inserting space
    num_text = postprocess_vietnamese_subtitle("giá là 3.5 triệu lúc 10:30 hôm nay", is_group_start=True)
    assert "3.5" in num_text
    assert "10:30" in num_text
    assert num_text.startswith("Giá là")


# ---------------------------------------------------------------------------
# 5. Glossary helpers
# ---------------------------------------------------------------------------

def test_glossary_normalize_apply_longest_first_and_case_insensitive_restore():
    from backend.tasks.translate_task import (
        apply_glossary_placeholders,
        normalize_glossary,
        restore_glossary_placeholders,
    )

    normalized = normalize_glossary({
        " 仙尊 ": " Tiên Tôn ",
        "仙尊大人": "Tiên Tôn Đại Nhân",
        "   ": "EmptyKey",
        "NoVal": "   ",
        "": "",
    })
    assert normalized == {"仙尊": "Tiên Tôn", "仙尊大人": "Tiên Tôn Đại Nhân"}
    assert normalize_glossary(None) == {}

    # Longest match first: "仙尊大人" must not be partially replaced by "仙尊"
    text = "我拜见仙尊大人，也认识仙尊"
    masked, ph_map = apply_glossary_placeholders(text, normalized)
    assert "仙尊" not in masked
    assert "仙尊大人" not in masked
    assert len(ph_map) == 2

    # Simulate Google Translate lowercasing placeholders AND leaving an extra raw term
    simulated_google = f"Tôi bái kiến {list(ph_map.keys())[0].lower()}, cũng quen {list(ph_map.keys())[1].capitalize()} và 仙尊大人"
    restored = restore_glossary_placeholders(simulated_google, ph_map, normalized)
    assert "Tiên Tôn Đại Nhân" in restored
    assert "Tiên Tôn" in restored
    assert "zxgloss" not in restored.lower()
    assert "仙尊" not in restored


# ---------------------------------------------------------------------------
# 6. SettingsManager translation.glossary default & atomic replacement
# ---------------------------------------------------------------------------

def test_settings_manager_glossary_default_and_atomic_delete(isolated_settings):
    sm = isolated_settings.sm
    sm_mod = isolated_settings.sm_mod

    assert "glossary" in sm_mod.DEFAULT_SETTINGS["translation"]
    assert sm_mod.DEFAULT_SETTINGS["translation"]["glossary"] == {}
    assert sm.get_settings()["translation"]["glossary"] == {}

    # Save two glossary terms
    sm.save_settings({
        "translation": {
            "glossary": {"仙尊": "Tiên Tôn", "宗门": "Tông Môn"}
        }
    })
    assert sm.get_settings()["translation"]["glossary"] == {"仙尊": "Tiên Tôn", "宗门": "Tông Môn"}

    # Delete one term by saving dict without "宗门" -> must NOT deep-merge "宗门" back!
    sm.save_settings({
        "translation": {
            "glossary": {"仙尊": "Tiên Tôn"}
        }
    })
    assert sm.get_settings()["translation"]["glossary"] == {"仙尊": "Tiên Tôn"}

    # Verify persistence across reload
    reloaded = sm_mod.SettingsManager()
    assert reloaded.get_settings()["translation"]["glossary"] == {"仙尊": "Tiên Tôn"}

    # Clear glossary completely
    sm.save_settings({"translation": {"glossary": {}}})
    assert sm.get_settings()["translation"]["glossary"] == {}


# ---------------------------------------------------------------------------
# 7. translate_srt_free_google (context grouping, fallbacks, glossary, progress, cancel)
# ---------------------------------------------------------------------------

def test_translate_srt_free_google_context_grouping_glossary_and_timestamps(isolated_settings, monkeypatch, tmp_path):
    tt = isolated_settings.tt_mod
    monkeypatch.setattr(tt.time, "sleep", lambda _: None)

    chinese_srt = (
        "1\n00:00:00,000 --> 00:00:01,500\n今天见到仙尊大人\n\n"
        "2\n00:00:01,800 --> 00:00:03,200\n真是太幸运了。\n\n"
        "3\n00:00:05,000 --> 00:00:06,500\n谢谢大家！\n"
    )

    batch_queries = []

    def fake_requests_get(url, params=None, headers=None, timeout=None):
        q = params.get("q", "")
        batch_queries.append(q)
        resp = MagicMock()
        resp.status_code = 200
        # Cues 0 & 1 are grouped into [0]; Cue 2 is group [1].
        # Simulate Google lowercasing the glossary placeholder and emitting CJK punctuation.
        assert "[0]" in q and "[1]" in q and "[2]" not in q
        resp.json.return_value = [[
            "[0] Hôm nay gặp zxgloss0xz，thật sự rất may mắn đó。\n"
            "[1] cảm ơn mọi người！"
        ]]
        return resp

    monkeypatch.setattr(tt.requests, "get", fake_requests_get)

    progress_events = []
    out_file = tmp_path / "sub_viet.srt"

    result = tt.translate_srt_free_google(
        chinese_srt,
        output_srt_path=str(out_file),
        progress_callback=lambda done, total: progress_events.append((done, total)),
        glossary={"仙尊大人": "Tiên Tôn Đại Nhân"},
    )

    assert len(batch_queries) == 1
    assert "ZXGLOSS0XZ" in batch_queries[0]

    blocks = tt.parse_srt_blocks(result)
    assert len(blocks) == 3
    # 100% timestamp and sequence preservation
    assert [b["seq"] for b in blocks] == ["1", "2", "3"]
    assert blocks[0]["time_range"] == "00:00:00,000 --> 00:00:01,500"
    assert blocks[1]["time_range"] == "00:00:01,800 --> 00:00:03,200"
    assert blocks[2]["time_range"] == "00:00:05,000 --> 00:00:06,500"

    assert "Tiên Tôn Đại Nhân" in blocks[0]["text"]
    assert "，" not in blocks[0]["text"]
    assert "。" not in blocks[1]["text"]
    assert blocks[2]["text"] == "Cảm ơn mọi người!"
    assert not any(tt.has_cjk(b["text"]) for b in blocks)

    assert progress_events[-1] == (3, 3)
    assert out_file.exists()
    assert out_file.read_text(encoding="utf-8") == result


def test_translate_srt_free_google_fallbacks_when_too_few_words_or_cjk_remains(isolated_settings, monkeypatch):
    tt = isolated_settings.tt_mod
    monkeypatch.setattr(tt.time, "sleep", lambda _: None)

    chinese_srt = (
        "1\n00:00:00,000 --> 00:00:01,000\n第一段话\n\n"
        "2\n00:00:01,200 --> 00:00:02,000\n第二段话。\n\n"
        "3\n00:00:04,000 --> 00:00:05,000\n第三段话\n"
    )

    def fake_requests_get(url, params=None, headers=None, timeout=None):
        resp = MagicMock()
        resp.status_code = 200
        # Group [0] has 2 cues, but batch returns only 1 word -> triggers per-cue fallback!
        # Group [1] still has CJK -> triggers single fallback!
        resp.json.return_value = [["[0] Ngắn\n[1] Vẫn còn 第三段话"]]
        return resp

    single_calls = []

    def fake_single(text):
        single_calls.append(text)
        mapping = {
            "第一段话": "Câu thứ nhất",
            "第二段话。": "câu thứ hai.",
            "第三段话": "câu thứ ba",
        }
        return mapping.get(text, "Bản dịch đơn")

    monkeypatch.setattr(tt.requests, "get", fake_requests_get)
    monkeypatch.setattr(tt, "translate_single_google", fake_single)

    result = tt.translate_srt_free_google(chinese_srt)
    blocks = tt.parse_srt_blocks(result)

    assert len(blocks) == 3
    assert blocks[0]["text"] == "Câu thứ nhất"
    assert blocks[1]["text"] == "câu thứ hai."
    assert blocks[2]["text"] == "Câu thứ ba"
    assert "第一段话" in single_calls
    assert "第二段话。" in single_calls
    assert "第三段话" in single_calls


def test_translate_srt_free_google_empty_non_srt_and_cancel(isolated_settings):
    tt = isolated_settings.tt_mod

    with pytest.raises(ValueError):
        tt.translate_srt_free_google("   ")

    assert tt.translate_srt_free_google("plain text without srt blocks") == "plain text without srt blocks"

    srt = "1\n00:00:00,000 --> 00:00:01,000\n你好\n"
    with pytest.raises(RuntimeError):
        tt.translate_srt_free_google(srt, cancel_check=lambda: True)


# ---------------------------------------------------------------------------
# 8. translate_srt_to_vietnamese (engine_override, glossary, 3-arg OpenAI)
# ---------------------------------------------------------------------------

def test_translate_srt_to_vietnamese_engine_override_and_glossary(isolated_settings, monkeypatch):
    tt = isolated_settings.tt_mod
    sm = isolated_settings.sm

    sm.save_settings({
        "translation": {
            "engine": "openai",
            "api_key": "sk-test-key-12345",
            "glossary": {"师父": "Sư Phụ"},
        }
    })

    srt = "1\n00:00:00,000 --> 00:00:01,000\n你好师父\n"

    # Case A: engine_override="google_gtx" forces free engine even when settings=openai
    google_calls = []

    def fake_free(chinese_srt, output_srt_path=None, progress_callback=None, cancel_check=None, glossary=None):
        google_calls.append({"glossary": glossary})
        return "1\n00:00:00,000 --> 00:00:01,000\nXin chào Sư Phụ\n"

    monkeypatch.setattr(tt, "translate_srt_free_google", fake_free)

    res_google = tt.translate_srt_to_vietnamese(srt, engine_override="google_gtx")
    assert "Xin chào Sư Phụ" in res_google
    assert len(google_calls) == 1
    assert google_calls[0]["glossary"] == {"师父": "Sư Phụ"}

    # Explicit glossary overrides settings glossary
    tt.translate_srt_to_vietnamese(srt, engine_override="google_gtx", glossary={"师父": "Thầy"})
    assert google_calls[1]["glossary"] == {"师父": "Thầy"}

    # Case B: engine_override="openai" calls 3-arg translate_srt_openai cleanly
    sm.save_settings({"translation": {"engine": "google_gtx", "api_key": "sk-test-key-12345"}})
    openai_calls = []

    def fake_openai_3arg(chinese_srt, api_key, output_srt_path=None):
        openai_calls.append((chinese_srt, api_key, output_srt_path))
        return "1\n00:00:00,000 --> 00:00:01,000\nchào ZXGLOSS0XZ 。\n"

    monkeypatch.setattr(tt, "translate_srt_openai", fake_openai_3arg)

    res_openai = tt.translate_srt_to_vietnamese(
        srt,
        engine_override="openai",
        glossary={"师父": "Sư Phụ"},
    )
    assert len(openai_calls) == 1
    assert openai_calls[0][1] == "sk-test-key-12345"
    assert "Chào Sư Phụ." in res_openai


# ---------------------------------------------------------------------------
# 9. retranslate_srt (mode="all" and mode="cues")
# ---------------------------------------------------------------------------

def test_retranslate_srt_mode_all(isolated_settings, monkeypatch):
    tt = isolated_settings.tt_mod

    source_srt = (
        "1\n00:00:00,000 --> 00:00:01,500\n你好\n\n"
        "2\n00:00:02,000 --> 00:00:03,500\n再见\n"
    )

    monkeypatch.setattr(
        tt,
        "translate_srt_to_vietnamese",
        lambda src, **kw: (
            "1\n00:00:00,000 --> 00:00:01,500\nXin chào\n\n"
            "2\n00:00:02,000 --> 00:00:03,500\nTạm biệt 再见\n"
        ),
    )

    res = tt.retranslate_srt(source_srt=source_srt, mode="all")
    assert res["total_cues"] == 2
    assert res["retranslated_indices"] == [1, 2]
    assert res["cjk_remaining"] == 1
    assert "Xin chào" in res["srt_content"]


def test_retranslate_srt_mode_cues_timestamp_overlap_and_untouched_preservation(isolated_settings, monkeypatch):
    tt = isolated_settings.tt_mod

    # Source SRT has 3 cues
    source_srt = (
        "1\n00:00:00,000 --> 00:00:02,000\n你好世界\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\n拜见仙尊\n\n"
        "3\n00:00:04,000 --> 00:00:06,000\n再见朋友\n"
    )
    # Current SRT has only 2 cues (cue 2 spans timestamps overlapping source cue 2 & 3, or different count)
    current_srt = (
        "1\n00:00:00,000 --> 00:00:02,000\nXin chào thế giới (giữ nguyên)\n\n"
        "2\n00:00:02,100 --> 00:00:03,900\nChưa dịch 拜见仙尊\n"
    )

    def fake_single(text):
        assert "ZXGLOSS0XZ" in text
        return "bái kiến zxgloss0xz！"

    monkeypatch.setattr(tt, "translate_single_google", fake_single)

    res = tt.retranslate_srt(
        source_srt=source_srt,
        current_srt=current_srt,
        mode="cues",
        cue_indices=[2],
        glossary={"仙尊": "Tiên Tôn"},
    )

    assert res["total_cues"] == 2
    assert res["retranslated_indices"] == [2]
    assert res["cjk_remaining"] == 0

    blocks = tt.parse_srt_blocks(res["srt_content"])
    assert len(blocks) == 2
    # Cue 1 untouched 100%
    assert blocks[0]["time_range"] == "00:00:00,000 --> 00:00:02,000"
    assert blocks[0]["text"] == "Xin chào thế giới (giữ nguyên)"
    # Cue 2 retranslated with glossary & post-processing, timestamp preserved 100%
    assert blocks[1]["time_range"] == "00:00:02,100 --> 00:00:03,900"
    assert blocks[1]["text"] == "Bái kiến Tiên Tôn!"


def test_retranslate_srt_mode_cues_index_fallback_empty_source_and_invalid_mode(isolated_settings, monkeypatch):
    tt = isolated_settings.tt_mod

    # 1) No timestamp overlap, equal cue counts -> index match fallback
    source_srt = (
        "1\n00:00:00,000 --> 00:00:01,000\n第一句\n\n"
        "2\n00:00:01,000 --> 00:00:02,000\n第二句\n"
    )
    current_srt = (
        "1\n00:00:10,000 --> 00:00:11,000\nGiữ nguyên 1\n\n"
        "2\n00:00:20,000 --> 00:00:21,000\nCũ 2\n"
    )
    seen_inputs = []
    monkeypatch.setattr(tt, "translate_single_google", lambda s: (seen_inputs.append(s), "câu thứ hai mới")[1])

    res = tt.retranslate_srt(
        source_srt=source_srt,
        current_srt=current_srt,
        mode="cues",
        cue_indices=[2],
    )
    assert seen_inputs == ["第二句"]
    blocks = tt.parse_srt_blocks(res["srt_content"])
    assert blocks[0]["text"] == "Giữ nguyên 1"
    assert blocks[1]["text"] == "Câu thứ hai mới"
    assert blocks[1]["time_range"] == "00:00:20,000 --> 00:00:21,000"

    # 2) Empty source_srt -> falls back to cue's own text
    seen_inputs.clear()
    res_empty_src = tt.retranslate_srt(
        source_srt="",
        current_srt="1\n00:00:00,000 --> 00:00:01,000\n你好\n",
        mode="cues",
        cue_indices=[1],
    )
    assert seen_inputs == ["你好"]
    assert "Câu thứ hai mới" in res_empty_src["srt_content"]

    # 3) Invalid mode raises ValueError
    with pytest.raises(ValueError):
        tt.retranslate_srt(source_srt=source_srt, mode="unknown")

