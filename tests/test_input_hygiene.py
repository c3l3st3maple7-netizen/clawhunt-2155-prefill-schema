"""Input hygiene for the prefill engine (S3-MINI-003).

A member pastes a chat message into the publish page. It can carry newlines,
control characters, ANSI colour escapes or zero-width fillers copied from another
app. ``title`` is a single-line field in the list UI and ``description`` is shown
in a text block, so those characters must not survive into the draft. The engine
must also stay deterministic and bounded on very long input.
"""

from __future__ import annotations

import pytest

from app.engine import build_result, sanitize

TEXT = "我们想找 300 平米 的培训场地，长期使用，位于示例园区，预算面议。"


def _draft(engine, text):
    return build_result(text, [], engine.taxonomy)


def test_sanitize_collapses_newlines_tabs_and_control_characters():
    raw = "  我们想找\n\n300 平米\t的场地\x00，\x1b[31m长期\x1b[0m使用  "
    assert sanitize(raw) == "我们想找 300 平米 的场地，[31m长期[0m使用"


def test_sanitize_removes_zero_width_and_bidi_fillers():
    raw = "我\u200b们\u200d想\u202e找 场地\ufeff"
    assert sanitize(raw) == "我们想找 场地"


def test_sanitize_keeps_emoji_and_cjk():
    assert sanitize("场地很好 😀 价格面议") == "场地很好 😀 价格面议"


def test_a_pasted_message_never_leaks_a_newline_into_the_title(engine):
    raw = TEXT + "\n联系电话：13800138000\n第二行"
    result = _draft(engine, raw)
    assert "\n" not in result.title
    assert "\n" not in result.description
    assert "\x00" not in result.title


def test_control_characters_do_not_appear_in_any_field(engine):
    raw = "\x00\x01" + TEXT + "\x7f\u200b"
    result = _draft(engine, raw)
    for field in (result.title, result.description):
        assert all(ord(ch) >= 32 for ch in field), field
        assert "\u200b" not in field


def test_whitespace_only_input_is_rejected_as_too_little_information(engine):
    for raw in ("", "   ", "\n\n\t", "\u3000"):
        result = _draft(engine, raw)
        assert result.reject_reason == "too_little_information", raw


def test_a_very_long_paste_is_bounded_and_deterministic(engine):
    raw = TEXT * 200
    first = _draft(engine, raw)
    second = _draft(engine, raw)
    assert first == second
    assert 4 <= len(first.title) <= 30
    assert 150 <= len(first.description) <= 400


def test_sanitize_is_idempotent():
    once = sanitize(TEXT + "\n\n第二行")
    assert sanitize(once) == once


@pytest.mark.parametrize("raw", ["\x00", "\x1b[1m", "\u200b"])
def test_only_invisible_characters_is_empty(engine, raw):
    assert _draft(engine, raw).reject_reason == "too_little_information"
