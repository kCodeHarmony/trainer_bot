"""Запускает Telethon userbot и aiogram bot одновременно."""
import asyncio
import sys

try:
    import config
except ImportError:
    print("❌ Нет config.py — скопируй config.example.py → config.py и заполни.")
    sys.exit(1)

import db
import parser as plan_parser
import bot as bot_module
from userbot import UserbotManager


async def main():
    db.init()
    print("[main] БД инициализирована")

    async def on_workout_text(text: str):
        if not plan_parser.looks_like_workout_plan(text):
            return
        # Закрываем предыдущую активную тренировку, если есть
        prev = db.get_active_workout()
        if prev:
            db.finish_workout(prev['id'])
            print(f"[main] закрыл предыдущую тренировку #{prev['id']}")

        workout_id = db.save_workout(text)
        exercises = plan_parser.parse_plan(text)
        for ex in exercises:
            db.save_exercise(
                workout_id,
                ex['position'],
                ex['name'],
                ex['description'],
                ex['plan_hint'],
            )
        print(f"[main] сохранил тренировку #{workout_id} с {len(exercises)} упражнениями")
        await bot_module.notify_new_workout(workout_id)

    ub = UserbotManager(config, on_workout_text)
    await ub.start()

    bot, dp = await bot_module.setup_bot(config, ub.send_to_trainer)
    print("[main] стартую бота и userbot")

    await asyncio.gather(
        dp.start_polling(bot),
        ub.run(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПока!")
