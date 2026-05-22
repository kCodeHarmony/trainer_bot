"""Telethon userbot: слушает чат с тренером и передаёт планы наверх."""
from telethon import TelegramClient, events


class UserbotManager:
    def __init__(self, config, on_workout_text):
        """
        config: модуль с API_ID, API_HASH, TRAINER_CHAT
        on_workout_text: async-функция(text: str), вызывается при сообщении от тренера
        """
        self.config = config
        self.on_workout_text = on_workout_text
        self.client = TelegramClient(
            'userbot_session',
            config.API_ID,
            config.API_HASH,
        )
        self._trainer_id = None

    async def start(self):
        await self.client.start()
        me = await self.client.get_me()
        print(f"[userbot] вошёл как {me.first_name} (@{me.username})")

        # Резолвим тренера в entity один раз
        trainer_ref = self.config.TRAINER_CHAT
        if isinstance(trainer_ref, str) and trainer_ref.lstrip('-').isdigit():
            trainer_ref = int(trainer_ref)
        entity = await self.client.get_entity(trainer_ref)
        self._trainer_id = entity.id
        title = getattr(entity, 'username', None) or getattr(entity, 'first_name', '') or str(entity.id)
        print(f"[userbot] слушаю сообщения от: {title} (id={self._trainer_id})")

        @self.client.on(events.NewMessage(from_users=entity))
        async def handler(event):
            text = event.message.message or ""
            print(f"[userbot] входящее от тренера: {len(text)} символов")
            try:
                await self.on_workout_text(text)
            except Exception as e:
                print(f"[userbot] ошибка в обработчике: {e}")

    async def send_to_trainer(self, text: str):
        """Отправить сообщение тренеру от твоего имени."""
        await self.client.send_message(self.config.TRAINER_CHAT, text)

    async def run(self):
        await self.client.run_until_disconnected()
