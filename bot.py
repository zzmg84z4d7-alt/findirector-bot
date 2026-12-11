"""Telegram-бот «Финдиректор». Запуск: BOT_TOKEN=... python bot.py"""
import asyncio
import hashlib
import logging
import os

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, BufferedInputFile, CallbackQuery, Message

import views
from analysis import render_report
from engine import NQ, allowed, current_event, defaults, new_game, q_label, step

router = Router()
# Игры хранятся в памяти: user_id -> {"G": состояние, "D": решения, "R": итог квартала}
GAMES: dict[int, dict] = {}


async def safe_edit(cb: CallbackQuery, text, kb):
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            await cb.message.answer(text, reply_markup=kb)


@router.message(CommandStart())
async def cmd_start(m: Message):
    await m.answer(views.START_TEXT, reply_markup=views.START_KB)


@router.message(Command("rules"))
async def cmd_rules(m: Message):
    await m.answer(views.RULES_TEXT)


@router.message(Command("report"))
async def cmd_report(m: Message):
    g = GAMES.get(m.from_user.id)
    if not g or not g["G"]["log"]:
        await m.answer("Пока нечего разбирать. Начните игру: /start")
        return
    await m.answer(render_report(g["G"]))


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery):
    await cb.answer()


@router.callback_query(F.data == "rules")
async def cb_rules(cb: CallbackQuery):
    await cb.answer()
    await cb.message.answer(views.RULES_TEXT)


@router.callback_query(F.data == "start")
async def cb_start(cb: CallbackQuery):
    G = new_game()
    D = defaults(G)
    GAMES[cb.from_user.id] = {"G": G, "D": D, "R": None}
    await cb.answer("Поехали!")
    await cb.message.answer(views.play_text(G, D), reply_markup=views.play_kb(G, D))


@router.callback_query(F.data.startswith("set:"))
async def cb_set(cb: CallbackQuery):
    g = GAMES.get(cb.from_user.id)
    if not g or g["G"]["over"] or g["G"]["q"] >= NQ:
        await cb.answer("Игра не идёт. Нажмите /start", show_alert=True)
        return
    _, key, val = cb.data.split(":")
    v = int(val)
    G, D = g["G"], g["D"]
    if key == "ev" and not (current_event(G).get("choices") and 0 <= v < len(current_event(G)["choices"])):
        await cb.answer("Это решение уже неактуально")
        return
    if key != "ev" and not allowed(G, key, v):
        await cb.answer("Сейчас недоступно", show_alert=True)
        return
    D[key] = v
    await cb.answer()
    await safe_edit(cb, views.play_text(G, D), views.play_kb(G, D))


@router.callback_query(F.data == "close")
async def cb_close(cb: CallbackQuery):
    g = GAMES.get(cb.from_user.id)
    if not g or g["G"]["over"] or g["G"]["q"] >= NQ:
        await cb.answer("Игра не идёт. Нажмите /start", show_alert=True)
        return
    ql = q_label(g["G"]["q"])
    G, pl = step(g["G"], g["D"])
    g["G"], g["R"] = G, pl
    await cb.answer()
    # убираем кнопки у старого хода, чтобы его нельзя было закрыть дважды
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest:
        pass
    await cb.message.answer(views.result_text(G, pl, ql), reply_markup=views.result_kb(G))


@router.callback_query(F.data == "next")
async def cb_next(cb: CallbackQuery):
    g = GAMES.get(cb.from_user.id)
    if not g:
        await cb.answer("Нажмите /start", show_alert=True)
        return
    await cb.answer()
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest:
        pass
    G = g["G"]
    if G["q"] >= NQ or G["over"]:
        await cb.message.answer_photo(BufferedInputFile(views.chart_png(G), "capital.png"),
                                      caption=views.end_text(G))
        await cb.message.answer(render_report(G))
        await cb.message.answer(f"<i>Поделиться:</i>\n<code>{views.share_text(G)}</code>",
                                reply_markup=views.end_kb())
    else:
        g["D"] = defaults(G)
        await cb.message.answer(views.play_text(G, g["D"]), reply_markup=views.play_kb(G, g["D"]))


@router.callback_query(F.data == "report")
async def cb_report(cb: CallbackQuery):
    g = GAMES.get(cb.from_user.id)
    await cb.answer()
    if g and g["G"]["log"]:
        await cb.message.answer(render_report(g["G"]))


async def main():
    logging.basicConfig(level=logging.INFO)
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Укажите токен: BOT_TOKEN=123:ABC python bot.py")
    # Если задан PROXY, ходим в Telegram через него
    proxy = os.getenv("PROXY")
    session = None
    if proxy:
        from aiogram.client.session.aiohttp import AiohttpSession
        session = AiohttpSession(proxy=proxy)
    bot = Bot(token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="start", description="Новая игра"),
        BotCommand(command="rules", description="Как считается"),
        BotCommand(command="report", description="Разбор последней игры"),
    ])

    # На Render (или любом хостинге с адресом) работаем через вебхук, иначе через polling
    base_url = os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL")
    if base_url:
        from aiohttp import web
        from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

        secret = hashlib.sha256(token.encode()).hexdigest()[:32]
        path = f"/tg/{secret}"
        app = web.Application()

        async def health(_request):
            return web.Response(text="Findirector bot is running")
        app.router.add_get("/", health)
        SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=secret).register(app, path=path)
        setup_application(app, dp, bot=bot)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()
        await bot.set_webhook(base_url.rstrip("/") + path, secret_token=secret, drop_pending_updates=True)
        logging.info("Webhook mode: %s", base_url)
        await asyncio.Event().wait()
    else:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
