"""
All Telegram update handlers for the quiz bot.
"""

import asyncio
import os
import logging
import tempfile

from telegram import Bot, Poll, InputPollOption
from telegram.error import TelegramError

from .parser import parse_questions, format_for_poll
from .state import load_state, save_state, reset_state

logger = logging.getLogger(__name__)

BOT_TOKEN: str = os.environ.get('BOT_TOKEN', '')
ALLOWED_USER_ID: int = int(os.environ.get('ALLOWED_USER_ID', '0'))

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def handle_update(data: dict) -> None:
    if not BOT_TOKEN:
        logger.error('BOT_TOKEN not set')
        return

    async with Bot(token=BOT_TOKEN) as bot:
        if 'message' in data:
            await _handle_message(bot, data['message'])
        elif 'poll_answer' in data:
            await _handle_poll_answer(bot, data['poll_answer'])


# ---------------------------------------------------------------------------
# Authorization
# ---------------------------------------------------------------------------

def _is_allowed(user_id: int) -> bool:
    if ALLOWED_USER_ID == 0:
        return True  # No restriction set → open to anyone (not recommended)
    return user_id == ALLOWED_USER_ID


# ---------------------------------------------------------------------------
# Message router
# ---------------------------------------------------------------------------

async def _handle_message(bot: Bot, message: dict) -> None:
    chat_id: int = message['chat']['id']
    user_id: int = message.get('from', {}).get('id', 0)

    if not _is_allowed(user_id):
        await bot.send_message(chat_id=chat_id, text='Sorry, this bot is private.')
        return

    text: str = message.get('text', '')
    document = message.get('document')

    if text.startswith('/start'):
        await _cmd_start(bot, chat_id)
    elif text.startswith('/quiz'):
        await _cmd_quiz(bot, chat_id, user_id)
    elif text.startswith('/stop'):
        await _cmd_stop(bot, chat_id)
    elif text.startswith('/status'):
        await _cmd_status(bot, chat_id)
    elif text.startswith('/score'):
        await _cmd_score(bot, chat_id)
    elif text.startswith('/skip'):
        await _cmd_skip(bot, chat_id, user_id)
    elif text.startswith('/reset'):
        await _cmd_reset(bot, chat_id)
    elif document:
        await _handle_document(bot, chat_id, user_id, document)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

async def _cmd_start(bot: Bot, chat_id: int) -> None:
    text = (
        '<b>🎯 Quiz Bot — Commands</b>\n\n'
        '📤 <b>Send a .txt file</b> to load your questions\n\n'
        '/quiz — Start the loaded quiz\n'
        '/stop — Stop the current quiz\n'
        '/skip — Skip the current question\n'
        '/score — Show your current score\n'
        '/status — Show quiz progress\n'
        '/reset — Clear all loaded questions\n'
        '/start — Show this help message\n\n'
        '<i>Supported formats:</i>\n'
        '• NEW_FORMATE (question + 😂 + options)\n'
        '• OLD_FORMATE 1 &amp; 2 (Q.n) style)\n\n'
        '<i>Up to 300 questions per file. '
        'The correct option is detected by the ✅ symbol.</i>'
    )
    await bot.send_message(chat_id=chat_id, text=text, parse_mode='HTML')


async def _cmd_quiz(bot: Bot, chat_id: int, user_id: int) -> None:
    state = load_state()

    if not state['questions']:
        await bot.send_message(
            chat_id=chat_id,
            text='No questions loaded yet.\nSend a <b>.txt file</b> first, then /quiz.',
            parse_mode='HTML',
        )
        return

    if state['quiz_active']:
        await bot.send_message(
            chat_id=chat_id,
            text='A quiz is already running!\nUse /stop to end it first.',
        )
        return

    state['quiz_active'] = True
    state['current_idx'] = 0
    state['chat_id'] = chat_id
    state['user_id'] = user_id
    state['score'] = 0
    state['total_answered'] = 0
    state['current_poll_id'] = ''
    state['current_explanation'] = ''
    save_state(state)

    total = len(state['questions'])
    fname = state.get('file_name', 'your file')
    await bot.send_message(
        chat_id=chat_id,
        text=f'🚀 Starting quiz — <b>{total} questions</b> from <i>{fname}</i>\n\nAnswer each poll to continue.',
        parse_mode='HTML',
    )
    await _send_question(bot, state)


async def _cmd_stop(bot: Bot, chat_id: int) -> None:
    state = load_state()
    if not state['quiz_active']:
        await bot.send_message(chat_id=chat_id, text='No quiz is currently running.')
        return

    answered = state['total_answered']
    total = len(state['questions'])
    state['quiz_active'] = False
    state['current_poll_id'] = ''
    state['current_explanation'] = ''
    save_state(state)

    await bot.send_message(
        chat_id=chat_id,
        text=(
            f'⏹ Quiz stopped.\n'
            f'Progress: {answered}/{total} questions answered.\n\n'
            f'Send /quiz to restart from the beginning, or upload a new file.'
        ),
    )


async def _cmd_status(bot: Bot, chat_id: int) -> None:
    state = load_state()
    if not state['questions']:
        await bot.send_message(
            chat_id=chat_id,
            text='No questions loaded. Send a .txt file to get started.',
        )
        return

    total = len(state['questions'])
    idx = state['current_idx']
    active = state['quiz_active']
    score = state['score']
    answered = state['total_answered']
    pct = (score / answered * 100) if answered else 0
    fname = state.get('file_name', '—')

    status_str = '▶️ Running' if active else '⏹ Stopped'
    text = (
        f'<b>📊 Quiz Status</b>\n\n'
        f'File: <i>{fname}</i>\n'
        f'Status: {status_str}\n'
        f'Progress: {idx}/{total} questions\n'
        f'Score: {score}/{answered} ({pct:.1f}%)'
    )
    await bot.send_message(chat_id=chat_id, text=text, parse_mode='HTML')


async def _cmd_score(bot: Bot, chat_id: int) -> None:
    state = load_state()
    score = state['score']
    answered = state['total_answered']
    pct = (score / answered * 100) if answered else 0
    await bot.send_message(
        chat_id=chat_id,
        text=f'🎯 <b>Score:</b> {score}/{answered} ({pct:.1f}%)',
        parse_mode='HTML',
    )


async def _cmd_skip(bot: Bot, chat_id: int, user_id: int) -> None:
    state = load_state()
    if not state['quiz_active']:
        await bot.send_message(chat_id=chat_id, text='No quiz is running. Send /quiz to start.')
        return

    explanation = state.get('current_explanation', '')
    q_idx = state['current_idx']
    total = len(state['questions'])

    await bot.send_message(
        chat_id=chat_id,
        text=f'⏭ <b>Question {q_idx + 1}/{total} skipped.</b>',
        parse_mode='HTML',
    )

    if explanation:
        await _send_explanation(bot, state['chat_id'], explanation)

    state['current_idx'] += 1
    state['current_poll_id'] = ''
    state['current_explanation'] = ''
    save_state(state)

    if state['current_idx'] < total:
        await _send_question(bot, state)
    else:
        await _finish_quiz(bot, state)


async def _cmd_reset(bot: Bot, chat_id: int) -> None:
    reset_state()
    await bot.send_message(
        chat_id=chat_id,
        text='🗑 All data cleared. Send a .txt file to load new questions.',
    )


# ---------------------------------------------------------------------------
# Document handler
# ---------------------------------------------------------------------------

async def _handle_document(bot: Bot, chat_id: int, user_id: int, document: dict) -> None:
    file_name: str = document.get('file_name', '')
    mime_type: str = document.get('mime_type', '')

    if not (file_name.endswith('.txt') or 'text' in mime_type):
        await bot.send_message(
            chat_id=chat_id,
            text='Please send a <b>.txt</b> file.',
            parse_mode='HTML',
        )
        return

    await bot.send_message(chat_id=chat_id, text='📖 Parsing your file, please wait…')

    file_id: str = document['file_id']
    tg_file = await bot.get_file(file_id)

    with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as tmp:
        tmp_path = tmp.name

    try:
        await tg_file.download_to_drive(tmp_path)
        with open(tmp_path, 'r', encoding='utf-8', errors='ignore') as fh:
            content = fh.read()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    questions = parse_questions(content)

    if not questions:
        await bot.send_message(
            chat_id=chat_id,
            text=(
                '❌ No questions could be parsed from this file.\n\n'
                'Supported formats:\n'
                '• <b>NEW_FORMATE</b> — Q1. question … 😂 … options … Ex: explanation\n'
                '• <b>OLD_FORMATE</b> — Q.1) question on one line, then options, then Ex:'
            ),
            parse_mode='HTML',
        )
        return

    state = load_state()
    state.update({
        'questions': questions,
        'current_idx': 0,
        'quiz_active': False,
        'current_poll_id': '',
        'current_explanation': '',
        'chat_id': chat_id,
        'user_id': user_id,
        'score': 0,
        'total_answered': 0,
        'file_name': file_name,
    })
    save_state(state)

    limited = ' (capped at 300)' if len(questions) == 300 else ''
    await bot.send_message(
        chat_id=chat_id,
        text=(
            f'✅ Loaded <b>{len(questions)} questions</b>{limited} from <i>{file_name}</i>\n\n'
            f'Send /quiz to start!'
        ),
        parse_mode='HTML',
    )


# ---------------------------------------------------------------------------
# Poll answer handler
# ---------------------------------------------------------------------------

async def _handle_poll_answer(bot: Bot, poll_answer: dict) -> None:
    state = load_state()

    if not state['quiz_active']:
        return

    poll_id: str = poll_answer.get('poll_id', '')
    if poll_id != state['current_poll_id']:
        return  # Stale answer from a previous poll

    option_ids = poll_answer.get('option_ids', [])
    if not option_ids:
        return  # User retracted their answer

    selected_idx: int = option_ids[0]
    q = state['questions'][state['current_idx']]
    is_correct = selected_idx == q['correct']

    if is_correct:
        state['score'] += 1
    state['total_answered'] += 1

    # Send explanation as a separate message (core feature)
    explanation = state.get('current_explanation', '')
    if explanation:
        await _send_explanation(bot, state['chat_id'], explanation)

    # Advance
    state['current_idx'] += 1
    state['current_poll_id'] = ''
    state['current_explanation'] = ''
    save_state(state)

    if state['current_idx'] < len(state['questions']):
        await _send_question(bot, state)
    else:
        await _finish_quiz(bot, state)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _send_question(bot: Bot, state: dict) -> None:
    idx = state['current_idx']
    total = len(state['questions'])
    q = state['questions'][idx]
    chat_id = state['chat_id']

    question_text, options, correct_idx = format_for_poll(q)

    # Prepend question number
    prefix = f'Q{idx + 1}/{total}: '
    full_q = prefix + question_text
    if len(full_q) > 300:
        full_q = full_q[:297] + '...'

    try:
        sent_poll = await bot.send_poll(
            chat_id=chat_id,
            question=full_q,
            options=[InputPollOption(text=opt) for opt in options],
            type=Poll.QUIZ,
            correct_option_id=correct_idx,
            is_anonymous=False,
        )
        state['current_poll_id'] = sent_poll.poll.id
        state['current_explanation'] = q['explanation']
        save_state(state)
    except TelegramError as exc:
        logger.error('Failed to send poll Q%d: %s', idx + 1, exc)
        # Try to send question as plain text and advance
        options_text = '\n'.join(
            f'{"✅ " if i == correct_idx else ""}{chr(65 + i)}) {opt}'
            for i, opt in enumerate(options)
        )
        await bot.send_message(
            chat_id=chat_id,
            text=f'<b>{full_q}</b>\n\n{options_text}',
            parse_mode='HTML',
        )
        if q['explanation']:
            await _send_explanation(bot, chat_id, q['explanation'])
        state['current_idx'] += 1
        state['current_poll_id'] = ''
        state['current_explanation'] = ''
        save_state(state)
        if state['current_idx'] < total:
            await _send_question(bot, state)
        else:
            await _finish_quiz(bot, state)


async def _send_explanation(bot: Bot, chat_id: int, explanation: str) -> None:
    """Send explanation as a separate message, splitting if over Telegram's 4096-char limit."""
    header = '📚 <b>Explanation:</b>\n\n'
    max_body = 4096 - len(header)

    # Split long explanations into chunks
    chunks = []
    remaining = explanation
    while remaining:
        if len(remaining) <= max_body:
            chunks.append(remaining)
            break
        split_at = remaining[:max_body].rfind(' ')
        if split_at == -1:
            split_at = max_body
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].strip()

    for i, chunk in enumerate(chunks):
        prefix = header if i == 0 else ''
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=prefix + chunk,
                parse_mode='HTML',
            )
        except TelegramError:
            # Fallback: send as plain text if HTML fails
            await bot.send_message(chat_id=chat_id, text=prefix + chunk)


async def _finish_quiz(bot: Bot, state: dict) -> None:
    chat_id = state['chat_id']
    score = state['score']
    total = state['total_answered']
    pct = (score / total * 100) if total else 0

    if pct >= 80:
        emoji, rating = '🏆', 'Excellent!'
    elif pct >= 60:
        emoji, rating = '👍', 'Good job!'
    elif pct >= 40:
        emoji, rating = '📚', 'Keep studying!'
    else:
        emoji, rating = '💪', 'Keep practicing — you will get there!'

    text = (
        f'{emoji} <b>Quiz Complete!</b>\n\n'
        f'Score: <b>{score}/{total}</b> ({pct:.1f}%)\n'
        f'{rating}\n\n'
        f'Upload a new file or send /quiz to retry.'
    )
    await bot.send_message(chat_id=chat_id, text=text, parse_mode='HTML')

    state['quiz_active'] = False
    state['current_poll_id'] = ''
    state['current_explanation'] = ''
    save_state(state)
