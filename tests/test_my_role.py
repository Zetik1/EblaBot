import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, MessageEntity, Update, User
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from db.models import Person
from db.session import create_engine, create_tables
from handlers import create_router
from handlers.selves import logger as selves_logger
from middlewares.database import DatabaseMiddleware

USER_ID = 111
NO_PROFILE = "На данный момент ваш профиль не сохранен. Пожалуйста напишите мне /start."
DB_ERROR = (
    "Не удалось осуществить проверку вашей роли, "
    "пожалуйста обратитесь к главному администратору."
)


class MyRoleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = create_engine(Path(self.tmp.name) / "test.sqlite3")
        self.addAsyncCleanup(self.engine.dispose)
        await create_tables(self.engine)

        self.dispatcher = Dispatcher()
        self.dispatcher.update.outer_middleware(
            DatabaseMiddleware(async_sessionmaker(self.engine, expire_on_commit=False))
        )
        self.dispatcher.include_router(create_router())
        self.bot = Bot("123456:local-test-token")
        self.addAsyncCleanup(self.bot.session.close)

    async def _add_person(self, telegram_id=USER_ID, role=None):
        values = {"telegram_id": telegram_id, "first_name": "Тест"}
        if role is not None:
            values["role"] = role
        async with AsyncSession(self.engine) as session:
            session.add(Person(**values))
            await session.commit()

    async def _send(self, chat_type="private", text_="/myrole", from_user=True):
        message = Message(
            message_id=1,
            date=datetime.now(),
            chat=Chat(id=USER_ID if chat_type == "private" else -100123, type=chat_type),
            from_user=User(id=USER_ID, is_bot=False, first_name="Тест") if from_user else None,
            text=text_,
            entities=[MessageEntity(type="bot_command", offset=0, length=len(text_))],
        )
        with patch.object(self.bot.session, "make_request", AsyncMock()) as request:
            await self.dispatcher.feed_update(self.bot, Update(update_id=1, message=message))
        return request

    async def test_no_profile_suggests_start(self):
        request = await self._send()
        request.assert_awaited_once()
        sent = request.call_args.args[1]
        self.assertEqual(sent.chat_id, USER_ID)
        self.assertEqual(sent.text, NO_PROFILE)

    async def test_default_role_user(self):
        await self._add_person()  # роль по умолчанию из БД
        request = await self._send()
        self.assertEqual(request.call_args.args[1].text, "На данный момент вам присвоена роль: пользователь")

    async def test_moderator(self):
        await self._add_person(role="moderator")
        request = await self._send()
        self.assertEqual(request.call_args.args[1].text, "На данный момент вам присвоена роль: модератор")

    async def test_admin(self):
        await self._add_person(role="admin")
        request = await self._send()
        self.assertEqual(request.call_args.args[1].text, "На данный момент вам присвоена роль: администратор")

    async def test_other_profile_role_not_used(self):
        await self._add_person(telegram_id=222, role="admin")
        request = await self._send()
        self.assertEqual(request.call_args.args[1].text, NO_PROFILE)

    async def test_group_chat_no_answer(self):
        await self._add_person(role="admin")
        for chat_type in ("group", "supergroup"):
            with self.subTest(chat_type=chat_type):
                request = await self._send(chat_type=chat_type)
                request.assert_not_awaited()

    async def test_db_failure_logs_and_answers(self):
        await self._add_person(role="admin")
        async with self.engine.begin() as conn:
            await conn.execute(text("DROP TABLE people"))
        with self.assertLogs(selves_logger, level="ERROR"):
            request = await self._send()
        request.assert_awaited_once()
        sent = request.call_args.args[1]
        self.assertEqual(sent.text, DB_ERROR)
        self.assertNotIn("Ваша роль", sent.text)


if __name__ == "__main__":
    unittest.main()