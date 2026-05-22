"""aiogram-бот: интерактивная запись подходов, меню упражнений, отчёт."""
import html
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand,
)
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

import db
import parser as plan_parser
import formatter

router = Router()
_bot: Bot = None
_config = None
_send_to_trainer = None  # callable: async (text: str) -> None


class S(StatesGroup):
    logging = State()  # data: {'exercise_id': int}


def _is_owner(obj) -> bool:
    user = getattr(obj, 'from_user', None)
    return user is not None and user.id == _config.USER_ID


def esc(s: str) -> str:
    return html.escape(s or "")


# ─── Клавиатуры и тексты меню ─────────────────────────────────────────────

def build_menu_keyboard(workout_id: int) -> InlineKeyboardMarkup:
    exercises = db.get_exercises(workout_id)
    buttons, row = [], []
    for ex in exercises:
        sets_count = len(db.get_sets(ex['id']))
        if ex['done']:
            label = f"✅ {ex['position']}"
        elif sets_count > 0:
            label = f"⏳ {ex['position']}"
        else:
            label = f"◯ {ex['position']}"
        row.append(InlineKeyboardButton(text=label, callback_data=f"ex:{ex['id']}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([
        InlineKeyboardButton(text="📄 Отчёт", callback_data="report"),
        InlineKeyboardButton(text="🏁 Завершить", callback_data="finish_ask"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def build_menu_text(workout_id: int) -> str:
    workout = db.get_workout(workout_id)
    exercises = db.get_exercises(workout_id)
    received = (workout['received_at'] or "")[:10]
    lines = [f"📋 <b>Тренировка от {received}</b>\n"]
    for ex in exercises:
        sets = db.get_sets(ex['id'])
        n = len(sets)
        mark = "✅" if ex['done'] else ("⏳" if n > 0 else "◯")
        suffix = f" — {n} подх." if n > 0 else ""
        lines.append(f"{mark} <b>{ex['position']}.</b> {esc(ex['name'])}{suffix}")
    lines.append("\n<i>Нажми на номер упражнения чтобы начать запись</i>")
    return "\n".join(lines)


async def _show_menu_on_message(message: Message, workout_id: int):
    await message.answer(
        build_menu_text(workout_id),
        reply_markup=build_menu_keyboard(workout_id),
    )


async def _show_menu_on_callback(query: CallbackQuery, workout_id: int):
    try:
        await query.message.edit_text(
            build_menu_text(workout_id),
            reply_markup=build_menu_keyboard(workout_id),
        )
    except Exception:
        await query.message.answer(
            build_menu_text(workout_id),
            reply_markup=build_menu_keyboard(workout_id),
        )


# ─── Команды ──────────────────────────────────────────────────────────────

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    await state.clear()
    workout = db.get_active_workout()
    if not workout:
        await message.answer(
            "👋 Привет! Бот готов.\n\n"
            "Как только тренер пришлёт план — увидишь сообщение с упражнениями.\n\n"
            "<b>Команды:</b>\n"
            "/menu — текущая тренировка\n"
            "/raw — исходный текст плана\n"
            "/cancel — выйти из режима записи\n"
            "/undo — удалить последний подход"
        )
        return
    await _show_menu_on_message(message, workout['id'])


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    await state.clear()
    workout = db.get_active_workout()
    if not workout:
        await message.answer("Нет активной тренировки. Дождись плана от тренера.")
        return
    await _show_menu_on_message(message, workout['id'])


@router.message(Command("raw"))
async def cmd_raw(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    workout = db.get_active_workout()
    if not workout:
        await message.answer("Нет активной тренировки.")
        return
    text = workout['raw_text'][:3500]
    await message.answer(f"<b>Исходник плана:</b>\n\n<pre>{esc(text)}</pre>")


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    await state.clear()
    workout = db.get_active_workout()
    if workout:
        await _show_menu_on_message(message, workout['id'])
    else:
        await message.answer("Отменено.")


@router.message(Command("undo"))
async def cmd_undo(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    data = await state.get_data()
    ex_id = data.get('exercise_id')
    if not ex_id:
        await message.answer("Сначала выбери упражнение, потом /undo удалит его последний подход.")
        return
    if db.remove_last_set(ex_id):
        sets = db.get_sets(ex_id)
        await message.answer(f"↩️ Последний подход удалён. Сейчас записано: {len(sets)} подх.")
    else:
        await message.answer("Нет подходов для удаления.")


# ─── Выбор упражнения ─────────────────────────────────────────────────────

async def _enter_exercise(query: CallbackQuery, state: FSMContext, ex_id: int):
    ex = db.get_exercise(ex_id)
    if not ex:
        await query.answer("Упражнение не найдено", show_alert=True)
        return
    sets = db.get_sets(ex_id)
    set_n = len(sets) + 1

    lines = [f"<b>{ex['position']}. {esc(ex['name'])}</b>"]
    if ex['plan_hint']:
        lines.append(f"План: <i>{esc(ex['plan_hint'])}</i>")
    if sets:
        lines.append("\nЗаписано:")
        for s in sets:
            if s['is_bodyweight'] and s['weight'] == 0:
                lines.append(f"  {s['position']}) {s['reps']}")
            else:
                lines.append(f"  {s['position']}) {formatter.format_weight(s['weight'])}кг × {s['reps']}")
    lines.append(
        f"\n➡️ <b>Подход {set_n}</b> — пришли вес и повторы\n"
        f"<i>например</i>  <code>70 6</code>  •  <code>70кг 8</code>  •  <code>бв 12</code>  •  <code>58,9 10</code>"
    )
    lines.append("\n<i>/info — описание  •  /undo — удалить последний  •  /cancel — назад</i>")
    text = "\n".join(lines)

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✓ Готово", callback_data=f"done:{ex_id}"),
        InlineKeyboardButton(text="← В меню", callback_data="back"),
    ]])

    await state.set_state(S.logging)
    await state.update_data(exercise_id=ex_id)
    try:
        await query.message.edit_text(text, reply_markup=kb)
    except Exception:
        await query.message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("ex:"))
async def cb_select_exercise(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    ex_id = int(query.data.split(":")[1])
    await _enter_exercise(query, state, ex_id)
    await query.answer()


@router.callback_query(F.data == "back")
async def cb_back(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    await state.clear()
    workout = db.get_active_workout()
    if workout:
        await _show_menu_on_callback(query, workout['id'])
    await query.answer()


@router.callback_query(F.data.startswith("done:"))
async def cb_done_exercise(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    ex_id = int(query.data.split(":")[1])
    db.mark_exercise_done(ex_id, True)
    await state.clear()
    workout = db.get_active_workout()
    if workout:
        await _show_menu_on_callback(query, workout['id'])
    await query.answer("Упражнение закрыто ✓")


# ─── Запись подхода ───────────────────────────────────────────────────────

@router.message(S.logging)
async def msg_log_set(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    data = await state.get_data()
    ex_id = data.get('exercise_id')
    if not ex_id:
        await message.answer("Нет активного упражнения. /menu")
        return

    parsed = plan_parser.parse_set_input(message.text or "")
    if not parsed:
        await message.answer(
            "Не понял ввод. Пришли в формате <code>70 6</code> или <code>бв 12</code>."
        )
        return

    position = db.add_set(
        ex_id, parsed['weight'], parsed['reps'],
        parsed['is_bodyweight'], parsed['note'],
    )
    if parsed['is_bodyweight'] and parsed['weight'] == 0:
        line = f"✓ Подход {position}: {parsed['reps']}"
    else:
        line = f"✓ Подход {position}: {formatter.format_weight(parsed['weight'])}кг × {parsed['reps']}"

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✓ Готово", callback_data=f"done:{ex_id}"),
        InlineKeyboardButton(text="← В меню", callback_data="back"),
    ]])
    await message.answer(
        f"{line}\n\n➡️ Подход {position + 1}? (или нажми «Готово»)",
        reply_markup=kb,
    )


@router.message(Command("info"))
async def cmd_info(message: Message, state: FSMContext):
    if not _is_owner(message):
        return
    data = await state.get_data()
    ex_id = data.get('exercise_id')
    if not ex_id:
        await message.answer("Сначала выбери упражнение из меню.")
        return
    ex = db.get_exercise(ex_id)
    await message.answer(f"<b>{esc(ex['name'])}</b>\n\n<i>{esc(ex['description'])}</i>")


# ─── Отчёт и отправка тренеру ─────────────────────────────────────────────

def _build_report() -> str:
    workout = db.get_active_workout()
    if not workout:
        return ""
    exercises = db.get_exercises(workout['id'])
    for ex in exercises:
        ex['sets'] = db.get_sets(ex['id'])
    return formatter.format_report(exercises)


@router.callback_query(F.data == "report")
async def cb_report(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    report = _build_report()
    if not report:
        await query.answer("Нет активной тренировки", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Отправить тренеру", callback_data="send_trainer_ask")],
        [InlineKeyboardButton(text="← В меню", callback_data="back")],
    ])
    await query.message.answer(
        f"<b>Отчёт (готов к копированию):</b>\n\n<pre>{esc(report)}</pre>",
        reply_markup=kb,
    )
    await query.answer()


@router.callback_query(F.data == "send_trainer_ask")
async def cb_send_ask(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Да, отправить", callback_data="send_trainer_yes"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="back"),
    ]])
    await query.message.answer("Точно отправить отчёт тренеру?", reply_markup=kb)
    await query.answer()


@router.callback_query(F.data == "send_trainer_yes")
async def cb_send_confirm(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    report = _build_report()
    if not report:
        await query.answer("Нет активной тренировки", show_alert=True)
        return
    try:
        await _send_to_trainer(report)
        await query.message.edit_text("📤 Отправлено тренеру ✓")
    except Exception as e:
        await query.message.edit_text(f"❌ Ошибка отправки: {esc(str(e))}")
    await query.answer()


@router.callback_query(F.data == "finish_ask")
async def cb_finish_ask(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Да, закрыть", callback_data="finish_yes"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="back"),
    ]])
    await query.message.answer("Закрыть тренировку?", reply_markup=kb)
    await query.answer()


@router.callback_query(F.data == "finish_yes")
async def cb_finish_yes(query: CallbackQuery, state: FSMContext):
    if not _is_owner(query):
        await query.answer()
        return
    workout = db.get_active_workout()
    if workout:
        db.finish_workout(workout['id'])
    await state.clear()
    await query.message.edit_text("✅ Тренировка закрыта. Хорошая работа 💪")
    await query.answer()


# ─── Setup ────────────────────────────────────────────────────────────────

async def setup_bot(config, send_to_trainer_func):
    global _bot, _config, _send_to_trainer
    _config = config
    _send_to_trainer = send_to_trainer_func
    _bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await _bot.set_my_commands([
        BotCommand(command="menu", description="Текущая тренировка"),
        BotCommand(command="raw", description="Исходник плана"),
        BotCommand(command="undo", description="Удалить последний подход"),
        BotCommand(command="info", description="Описание упражнения"),
        BotCommand(command="cancel", description="Назад в меню"),
    ])
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    return _bot, dp


async def notify_new_workout(workout_id: int):
    """Вызывается из main, когда userbot поймал новый план."""
    if not _bot or not _config:
        return
    try:
        await _bot.send_message(_config.USER_ID, "🆕 <b>Новая тренировка от тренера!</b>")
        await _bot.send_message(
            _config.USER_ID,
            build_menu_text(workout_id),
            reply_markup=build_menu_keyboard(workout_id),
        )
    except Exception as e:
        print(f"[bot] не смог уведомить: {e}")
