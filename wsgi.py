"""WSGI entry for gunicorn on Render.

    gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT wsgi:app

Use one worker only: the Telegram polling loop must run once. Gunicorn
serves the Mini App and /health on $PORT (Render gives 10000). The same
background workers as `python bot.py` start in daemon threads, so the
history and the Activity page keep filling. Set BOT_WORKERS=0 to run the
web part only.
"""

import os
import threading

import bot
import webserver

db, api = bot.init_runtime()
token = (os.getenv("BOT_TOKEN", "") or "").strip() or None
app = webserver.create_app(db, api, bot_token=token)

_workers = threading.Event()


def _run_workers():
    """Start the checker and the polling loop once in this process."""
    if _workers.is_set() or os.getenv("BOT_WORKERS", "1").strip() == "0":
        return
    _workers.set()
    threading.Thread(
        target=bot.start_background_workers, name="bot-workers", daemon=True
    ).start()
    threading.Thread(
        target=bot.polling_loop, name="telegram-polling", daemon=True
    ).start()


_run_workers()
