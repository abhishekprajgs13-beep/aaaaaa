"""
Parse quiz questions from .txt files.

Supports three formats:
  NEW_FORMATE  — Q{n}. question ... 😂 ... options ... Ex: explanation
  OLD_FORMATE_1 — Q.{n}) long-question-on-one-line \n options \n Ex: explanation
  OLD_FORMATE_2 — same as OLD_FORMATE_1 but options use 1️⃣/2️⃣ numbered combos
"""

import re
from typing import List, Dict, Tuple

MAX_QUESTIONS = 300
POLL_Q_MAX = 300
POLL_OPT_MAX = 100

# Numbered emoji map for formatting
EMOJI_NUMS = {
    '1️⃣': '\n1.',
    '2️⃣': '\n2.',
    '3️⃣': '\n3.',
    '4️⃣': '\n4.',
    '5️⃣': '\n5.',
    '6️⃣': '\n6.',
    '7️⃣': '\n7.',
    '8️⃣': '\n8.',
    '9️⃣': '\n9.',
    '🔟': '\n10.',
}

# Watermark/noise patterns found in test-series PDFs
NOISE_RE = re.compile(
    r'\s+(PowerUp|GS Test\s*\d+|Test\s+Series|V\d{4}\))\s*.*$',
    re.IGNORECASE
)


def _clean_option(text: str) -> str:
    """Strip ✅ marker and trailing watermark text from an option."""
    text = text.replace('✅', '').strip()
    text = NOISE_RE.sub('', text).strip()
    return text


def _format_inline_nums(text: str) -> str:
    """
    Replace inline numbered emojis (1️⃣ 2️⃣ …) with newline-separated items
    so they display cleanly in a Telegram poll question.
    """
    for emoji, replacement in EMOJI_NUMS.items():
        text = text.replace(emoji, replacement)
    return text.strip()


def _truncate(text: str, max_len: int) -> str:
    if len(text) > max_len:
        return text[:max_len - 3] + '...'
    return text


# ---------------------------------------------------------------------------
# NEW_FORMATE parser
# ---------------------------------------------------------------------------

def _parse_new_format(text: str) -> List[Dict]:
    """
    Format:
        Q{n}. <question text – may be multi-line>
        😂
        <option 1>
        <option 2>
        <option 3>  ✅
        <option 4>
        Ex: <explanation>
    """
    # Split on lines that start a new question (Q1., Q2. etc.)
    blocks = re.split(r'\n(?=Q\d+\.)', text)
    questions = []

    for block in blocks:
        block = block.strip()
        if not block or not re.match(r'^Q\d+\.', block):
            continue
        if '😂' not in block:
            continue

        q_part, _, rest = block.partition('😂')

        # Remove "Q{n}." prefix
        question_text = re.sub(r'^Q\d+\.\s*', '', q_part).strip()

        lines = [ln.strip() for ln in rest.split('\n') if ln.strip()]

        # Locate Ex: line
        ex_idx = next(
            (i for i, ln in enumerate(lines) if re.match(r'^Ex\s*:', ln, re.IGNORECASE)),
            None
        )
        if ex_idx is None:
            continue

        option_lines = lines[:ex_idx]
        explanation = ' '.join(lines[ex_idx:])
        explanation = re.sub(r'^Ex\s*:\s*', '', explanation, flags=re.IGNORECASE).strip()

        options: List[str] = []
        correct_idx = 0
        for i, opt in enumerate(option_lines[:4]):
            if '✅' in opt:
                correct_idx = i
            options.append(_clean_option(opt))

        if len(options) >= 2 and question_text:
            questions.append({
                'question': question_text,
                'options': options,
                'correct': correct_idx,
                'explanation': explanation,
            })

    return questions


# ---------------------------------------------------------------------------
# OLD_FORMATE parser  (handles both OLD_FORMATE_1 and OLD_FORMATE_2)
# ---------------------------------------------------------------------------

def _parse_old_format(text: str) -> List[Dict]:
    """
    Format:
        Q.{n}) <full question + inline statements on ONE line>
        <option 1>
        <option 2>
        <option 3>  ✅
        <option 4>
        Ex: <explanation>
    """
    starts = list(re.finditer(r'^Q\.\d+\)', text, re.MULTILINE))
    questions = []

    for i, match in enumerate(starts):
        start = match.start()
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        block = text[start:end].strip()

        lines = [ln.strip() for ln in block.split('\n') if ln.strip()]
        if not lines:
            continue

        # Find Ex: line
        ex_idx = next(
            (j for j, ln in enumerate(lines) if re.match(r'^Ex\s*:', ln, re.IGNORECASE)),
            None
        )
        if ex_idx is None or ex_idx < 2:
            continue

        # In OLD_FORMATE the question is line[0] (sometimes very long).
        # Options are the last ≤4 lines before Ex:.
        # We always assume exactly 4 options; if the question wrapped we
        # include those extra lines in the question text.
        num_opts = min(4, ex_idx - 1)
        option_start = ex_idx - num_opts   # first option line index

        question_lines = lines[:option_start]
        option_lines = lines[option_start:ex_idx]
        explanation = ' '.join(lines[ex_idx:])
        explanation = re.sub(r'^Ex\s*:\s*', '', explanation, flags=re.IGNORECASE).strip()

        # Build question text
        first_line = re.sub(r'^Q\.\d+\)\s*', '', question_lines[0]).strip()
        question_text = first_line
        if len(question_lines) > 1:
            question_text += '\n' + '\n'.join(question_lines[1:])

        options: List[str] = []
        correct_idx = 0
        for j, opt in enumerate(option_lines):
            if '✅' in opt:
                correct_idx = j
            options.append(_clean_option(opt))

        if len(options) >= 2 and question_text:
            questions.append({
                'question': question_text,
                'options': options,
                'correct': correct_idx,
                'explanation': explanation,
            })

    return questions


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_questions(text: str) -> List[Dict]:
    """Auto-detect format and parse up to MAX_QUESTIONS questions."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')

    if '😂' in text:
        qs = _parse_new_format(text)
    else:
        qs = _parse_old_format(text)

    return qs[:MAX_QUESTIONS]


def format_for_poll(q: Dict) -> Tuple[str, List[str], int]:
    """
    Return (question_text, options, correct_index) adjusted to Telegram's limits:
      - question  ≤ 300 chars
      - each option ≤ 100 chars
    Inline numbered emojis in the question are converted to newline items.
    """
    question = _format_inline_nums(q['question'])
    question = _truncate(question, POLL_Q_MAX)

    options = [_truncate(opt, POLL_OPT_MAX) for opt in q['options']]
    return question, options, q['correct']
