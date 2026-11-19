"""Shared Telegram inline-keyboard exports and safe message editing."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest


async def send_or_edit_text(message, text, *args, reply_markup=None, **kwargs):
    """Edit a prompt in place, or send a replacement when it cannot be edited."""
    try:
        return await message.edit_text(
            text,
            *args,
            reply_markup=reply_markup,
            **kwargs,
        )
    except BadRequest as error:
        if "message can't be edited" not in str(error).casefold():
            raise
        return await message.reply_text(
            text,
            *args,
            reply_markup=reply_markup,
            **kwargs,
        )
