"""Telegram bot (long polling: only outbound connections, no public endpoint needed)."""
from __future__ import annotations

import io
import logging

import httpx

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.error import BadRequest
from telegram.request import HTTPXRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from . import widget
from .config import Config
from .db import Database

log = logging.getLogger(__name__)
KEYBOARD = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 Refresh", callback_data="refresh")]])

HELP = (
    "Commands:\n"
    "/status – show the live energy-flow widget (use 🔄 to refresh it in place)\n"
    "/help – this message\n\n"
    "Alarms are sent automatically to this chat."
)


def build_app(cfg: Config, db: Database) -> Application:
    allowed = set(cfg.allowed_chat_ids)

    def authorized(update: Update) -> bool:
        chat = update.effective_chat
        ok = chat is not None and chat.id in allowed
        if not ok:
            log.warning("Ignoring unauthorized chat id %s", chat.id if chat else None)
        return ok

    def image() -> io.BytesIO:
        r = db.latest(cfg.thing_key)
        buf = io.BytesIO(widget.render(r, cfg.timezone, widget.stale_minutes(r)))
        buf.name = "status.png"
        return buf

    async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not authorized(update):
            if update.effective_chat:
                await update.effective_message.reply_text(
                    f"Not authorized. Your chat id is {update.effective_chat.id}; "
                    "add it to ALLOWED_CHAT_IDS."
                )
            return
        await update.effective_message.reply_text("Hi! Use /status to see your solar system.\n\n" + HELP)

    async def status(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not authorized(update):
            return
        await update.effective_message.reply_photo(image(), reply_markup=KEYBOARD, disable_notification=True)

    async def help_(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if authorized(update):
            await update.effective_message.reply_text(HELP)

    async def refresh(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        q = update.callback_query
        if not authorized(update):
            await q.answer()
            return
        try:
            await q.edit_message_media(InputMediaPhoto(image()), reply_markup=KEYBOARD)
            await q.answer("Updated")
        except BadRequest as e:
            # Telegram rejects an edit with identical content
            await q.answer("Already up to date" if "not modified" in str(e).lower() else "Error")

    async def post_init(app: Application) -> None:
        await app.bot.set_my_commands([BotCommand("status", "Show live energy flow"), BotCommand("help", "Help")])

    def request() -> HTTPXRequest:
        # Retry connection-level failures (e.g. TLS resets on flaky networks)
        return HTTPXRequest(httpx_kwargs={"transport": httpx.AsyncHTTPTransport(retries=5)})

    app = (
        Application.builder()
        .token(cfg.telegram_token)
        .request(request())
        .get_updates_request(request())
        .post_init(post_init)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("help", help_))
    app.add_handler(CallbackQueryHandler(refresh, pattern="^refresh$"))
    return app


async def notify_all(app: Application, chat_ids: list[int], text: str) -> None:
    for cid in chat_ids:
        try:
            await app.bot.send_message(cid, text)
        except Exception:
            log.exception("Failed to notify chat %s", cid)
