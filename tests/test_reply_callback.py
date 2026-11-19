import unittest
from unittest.mock import AsyncMock

from telegram import InlineKeyboardMarkup as TelegramInlineKeyboardMarkup

from core.reply_callback import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    send_or_edit_text,
)


class ReplyCallbackKeyboardTests(unittest.TestCase):
    def test_scenario_keyboard_is_rendered_inside_message(self):
        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Открыть", callback_data="section:test")]]
        )

        self.assertIsInstance(markup, TelegramInlineKeyboardMarkup)

    def test_inline_button_keeps_callback_data(self):
        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Открыть", callback_data="section:test")]]
        )

        self.assertEqual(markup.inline_keyboard[0][0].text, "Открыть")
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, "section:test")

class ReplyCallbackRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_inline_keyboard_is_attached_to_edited_message(self):
        message = type("Message", (), {})()
        message.edit_text = AsyncMock()
        message.reply_text = AsyncMock()
        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Открыть", callback_data="section:test")]]
        )

        await send_or_edit_text(message, "Готово", reply_markup=markup)

        message.edit_text.assert_awaited_once_with("Готово", reply_markup=markup)
        message.reply_text.assert_not_awaited()
