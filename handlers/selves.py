import logging

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from services.roles import check_role

logger = logging.getLogger(__name__)


RUS_ROLES = {
    "admin": "администратор",
    "moderator": "модератор",
    "user": "пользователь"
}


async def check_my_role(message: Message, session: AsyncSession) -> None:
    assert message.from_user is not None
    telegram_id = message.from_user.id

    try:
        role = await check_role(session, telegram_id)
    except SQLAlchemyError:
        logger.exception("Не удалось проверить роль пользователя, %s", telegram_id)
        await message.answer(
            "Не удалось осуществить проверку вашей роли, пожалуйста обратитесь к главному администратору."
        )
    else:
        if role is None:
            await message.answer("На данный момент ваш профиль не сохранен. Пожалуйста напишите мне /start.")
        else:
            rus_role = RUS_ROLES[role]
            await message.answer(f"На данный момент вам присвоена роль: {rus_role}")


def create_router() -> Router:
    router = Router(name="check_role")
    router.message.register(check_my_role, Command("myrole"), F.chat.type == ChatType.PRIVATE)

    return router