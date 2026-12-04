import logging

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from services.roles import check_role

logger = logging.getLogger(__name__)


async def check_my_role(message: Message, session: AsyncSession) -> None:
    assert message.from_user is not None
    telegram_id = message.from_user.id
    role = check_role(session, telegram_id)

    try:
        await message.answer("На данный момент вам присвоена роль: %s", role)
    except SQLAlchemyError:
        logger.exception("Не удалось проверить роль пользователя, %s", telegram_id)
        await message.answer(
            "Не удалось осуществить проверку вашей роли, пожалуйста обратитесь к главному администратору."
        )
        return

def create_router() -> Router:
    router = Router(name="check_role")
    router.message.register(check_my_role, Command("myrole"), F.chat.type == ChatType.PRIVATE)
    
    return router