"""Spec 031: a fix quotes what it restores, a changed requirement is approved again, a review waits for the build."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / 'plugins' / 'francis-kit'
STANDARD = KIT / 'STANDARD.md'
FLOW = KIT / 'skills' / 'flow' / 'SKILL.md'
WRITE_SPEC = KIT / 'skills' / 'write-spec' / 'SKILL.md'
CHANGELOG = ROOT / 'CHANGELOG.md'

SENTENCE_END = re.compile(r'(?<=[.?!])\s+')


def read(path):
    return path.read_text(encoding='utf-8')


def between(text, start, end):
    """The lines from the first that starts with `start` up to the next that starts with `end`, outside a code block."""
    lines = text.split('\n')
    first = next(n for n, line in enumerate(lines) if line.startswith(start))
    fenced = False
    for n in range(first + 1, len(lines)):
        fenced ^= lines[n].startswith('```')
        if not fenced and lines[n].startswith(end):
            return lines[first:n]
    return lines[first:]


def sentences(lines):
    return [s for line in lines for s in SENTENCE_END.split(line.strip()) if s]


def holds(lines, *words):
    return [w for w in words if not any(w in line for line in lines)]


def a_sentence_with(lines, *words):
    return any(all(w in s for w in words) for s in sentences(lines))


def fix_section():
    return between(read(STANDARD), '### A fix belongs to a feature', '## ')


def convention_1():
    return between(read(STANDARD), '1. **Status.**', '2. **Ticket.**')


def flow_lines():
    return read(FLOW).split('\n')


def test_a_fix_quotes_the_newest_text_beside_what_the_code_does():
    """031/FR-001, 031/FR-002 (SC-001)"""
    assert holds(fix_section(), 'word for word', 'newest text', '## Modified', 'approved last', 'after the fix') == []


def test_a_change_against_its_quote_is_sent_back_by_stage_5():
    """031/FR-003 (SC-002)"""
    assert a_sentence_with(fix_section(), 'quote', 'stage 5', 'sends it back')


def test_the_fix_lane_of_flow_points_to_the_quote():
    """031/FR-004 (SC-003)"""
    fix = [line for line in flow_lines() if line.startswith('- **Fix**')]
    assert len(fix) == 1 and holds(fix, 'word for word', 'STANDARD.md') == []


def test_convention_1_asks_a_yes_to_both_texts_and_a_committed_draft():
    """031/FR-005, 031/FR-006, 031/FR-011 (SC-004)"""
    lines = convention_1()
    assert holds(lines, 'old text', 'new text', 'success criterion', 'NNN/FR-001', 'YYYY-MM-DD') == []
    assert a_sentence_with(lines, 'Draft', 'committed', 'approval question')


def test_rule_5_of_flow_points_to_convention_1():
    """031/FR-007 (SC-004)"""
    rule = [line for line in flow_lines() if line.startswith('5. ')]
    assert len(rule) == 1 and holds(rule, 'convention 1', 'changed requirement') == []


def test_the_review_of_stage_5_is_recorded_in_the_pull_request():
    """031/FR-009 (SC-006)"""
    lines = flow_lines()
    assert a_sentence_with(lines, 'stage 5', 'pull request', 'tasks.md')
    assert a_sentence_with(lines, 'history.md')


def test_a_fix_that_corrects_the_living_spec_waits_for_the_owner():
    """031/FR-008 (SC-007)"""
    line = [line for line in fix_section() if 'If the fix shows the spec itself was wrong' in line]
    assert len(line) == 1 and holds(line, 'yes', 'before the pull request is merged', '## Fixes') == []


def test_write_spec_commits_the_draft_before_it_asks():
    """031/FR-012 (SC-008)"""
    stop = between(read(WRITE_SPEC), '## Stop', '## ')
    text = '\n'.join(stop)
    asks = text.index('ask for the approval in one question of its own')
    assert all(0 <= text.find(w) < asks for w in ('commit', 'Draft', 'amend')), text


@pytest.mark.private
def test_the_changelog_says_the_four_things():
    """031/FR-010 (SC-009)"""
    unreleased = between(read(CHANGELOG), '## Unreleased', '## 0.19.0')   # the line moves under its release
    assert any(not holds([line], 'quote', 'both texts', 'committed', 'stage 5') for line in unreleased)
