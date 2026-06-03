"""
Vercel serverless entry point.

Telegram sends POST requests to /api/webhook.
This file exports a Flask `app` that Vercel's @vercel/python runtime serves.
"""

import sys
import os

# Make sure the project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import json
import logging
import hmac
import hashlib

from flask import Flask, request, Response

from bot.handlers import handle_update

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s — %(message)s',
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

SECRET_TOKEN = os.environ.get('WEBHOOK_SECRET', '')  # Optional extra security


@app.route('/api/webhook', methods=['POST'])
def webhook():
    # Optional: verify Telegram's X-Telegram-Bot-Api-Secret-Token header
    if SECRET_TOKEN:
        incoming = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
        if not hmac.compare_digest(incoming, SECRET_TOKEN):
            logger.warning('Invalid secret token')
            return Response('Forbidden', status=403)

    try:
        data = request.get_json(force=True, silent=True) or {}
        if not data:
            return Response('Bad Request', status=400)

        asyncio.run(handle_update(data))
        return Response('ok', status=200)

    except Exception as exc:
        logger.exception('Error handling update: %s', exc)
        # Always return 200 to Telegram so it does not retry forever
        return Response('ok', status=200)


@app.route('/api/health', methods=['GET'])
def health():
    return Response('{"status":"ok"}', status=200, mimetype='application/json')


@app.route('/', methods=['GET'])
def index():
    return Response(
        '<h2>Quiz Bot is running.</h2>'
        '<p>Set your Telegram webhook to <code>/api/webhook</code>.</p>',
        status=200,
        mimetype='text/html',
    )
