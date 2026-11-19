import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from telegram import InlineKeyboardMarkup
from telegram.ext import ConversationHandler

from modules.returns.loaded_mind import (
    PHOTO,
    back_from_counterparty,
    cancel,
    nav_keyboard,
)


class ReturnsNavigationTests(unittest.IsolatedAsyncioTestCase):
    def test_navigation_is_inline_and_has_back_and_cancel(self):
        keyboard = nav_keyboard()

        self.assertIsInstance(keyboard, InlineKeyboardMarkup)
        callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
        ]
        self.assertIn("lmret:back", callbacks)
        self.assertIn("lmret:cancel", callbacks)

    async def test_cancel_returns_to_returns_menu(self):
        query = SimpleNamespace(answer=AsyncMock(), edit_message_text=AsyncMock())
        context = SimpleNamespace(user_data={"lm_return": {"return_type": "cdek"}})

        state = await cancel(SimpleNamespace(callback_query=query), context)

        self.assertEqual(state, ConversationHandler.END)
        self.assertNotIn("lm_return", context.user_data)
        self.assertIn("Выберите действие", query.edit_message_text.await_args.args[0])
        self.assertIsInstance(
            query.edit_message_text.await_args.kwargs["reply_markup"],
            InlineKeyboardMarkup,
        )

    async def test_back_from_counterparty_returns_to_document_photo(self):
        query = SimpleNamespace(answer=AsyncMock(), edit_message_text=AsyncMock())
        context = SimpleNamespace(user_data={
            "lm_return": {
                "return_type": "cdek",
                "items": [],
                "photo_ids": ["photo-id"],
                "current": {},
            }
        })

        state = await back_from_counterparty(SimpleNamespace(callback_query=query), context)

        self.assertEqual(state, PHOTO)
        self.assertEqual(context.user_data["lm_return"]["photo_ids"], [])
        self.assertIn("фото накладной", query.edit_message_text.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
