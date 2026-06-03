"""
Lightweight quiz state stored in /tmp as a pickle file.

On Vercel, /tmp persists for the lifetime of a function instance (several
minutes typically). Because this bot is single-user, this is sufficient:
if the instance recycles, the user just re-uploads the file and restarts.
"""

import os
import pickle
import logging

logger = logging.getLogger(__name__)

STATE_FILE = '/tmp/quiz_state.pkl'

DEFAULT_STATE = {
    'questions': [],
    'current_idx': 0,
    'quiz_active': False,
    'current_poll_id': '',
    'current_explanation': '',
    'chat_id': 0,
    'user_id': 0,
    'score': 0,
    'total_answered': 0,
    'file_name': '',
}


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'rb') as fh:
                stored = pickle.load(fh)
            # Merge with defaults so new keys are always present
            state = {**DEFAULT_STATE, **stored}
            return state
        except Exception as exc:
            logger.warning('Could not load state: %s', exc)
    return dict(DEFAULT_STATE)


def save_state(state: dict) -> None:
    try:
        with open(STATE_FILE, 'wb') as fh:
            pickle.dump(state, fh)
    except Exception as exc:
        logger.warning('Could not save state: %s', exc)


def reset_state() -> dict:
    state = dict(DEFAULT_STATE)
    save_state(state)
    return state
