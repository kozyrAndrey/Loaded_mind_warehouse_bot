from datetime import date
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from telegram import InlineKeyboardMarkup, ReplyKeyboardRemove
from telegram.error import BadRequest

from modules.tasks.handlers import (
    daily_staff_job,
    export_warehouse_tasks_for_date,
    remove_warehouse_task_reply_keyboard,
    send_or_edit_task_message,
    warehouse_tasks_inline_keyboard,
)


class MorningWarehouseRoutingTests(IsolatedAsyncioTestCase):
    async def test_legacy_keyboard_is_removed_from_warehouse_topic(self):
        cleanup_message = SimpleNamespace(message_id=77)
        context = SimpleNamespace(
            bot=SimpleNamespace(
                send_message=AsyncMock(return_value=cleanup_message),
                delete_message=AsyncMock(),
            )
        )

        with (
            patch("modules.tasks.handlers.GROUP_CHAT_ID", "-100123"),
            patch("modules.tasks.handlers.WAREHOUSE_MAIN_TOPIC", "456"),
        ):
            await remove_warehouse_task_reply_keyboard(context)

        call = context.bot.send_message.await_args
        self.assertEqual(call.kwargs["chat_id"], -100123)
        self.assertEqual(call.kwargs["message_thread_id"], 456)
        self.assertIsInstance(call.kwargs["reply_markup"], ReplyKeyboardRemove)
        context.bot.delete_message.assert_awaited_once_with(
            chat_id=-100123,
            message_id=77,
        )

    def test_warehouse_task_controls_are_inline_buttons_attached_to_message(self):
        keyboard = warehouse_tasks_inline_keyboard([
            {
                "task_id": "task-1",
                "Тип задачи": "warehouse",
                "Описание": "Проверить поставку",
                "Статус": "active",
                "Дедлайн": "12:00",
            },
        ])

        self.assertIsInstance(keyboard, InlineKeyboardMarkup)
        button = keyboard.inline_keyboard[0][0]
        self.assertEqual(button.text, "⬜ Проверить поставку")
        self.assertEqual(button.callback_data, "taskdone:task-1")

    async def test_existing_export_is_edited_in_place(self):
        context = SimpleNamespace(
            bot=SimpleNamespace(
                edit_message_text=AsyncMock(),
                send_message=AsyncMock(),
            )
        )
        day = date(2026, 10, 16)
        keyboard = warehouse_tasks_inline_keyboard([
            {
                "task_id": "task-1",
                "Тип задачи": "warehouse",
                "Описание": "Проверить поставку",
                "Статус": "done",
                "Дедлайн": "12:00",
            },
        ])

        with (
            patch(
                "modules.tasks.handlers.get_task_export",
                return_value={
                    "chat_id": "-100123",
                    "thread_id": "456",
                    "message_id": "55",
                },
            ),
            patch("modules.tasks.handlers.upsert_task_export") as save_export,
        ):
            status = await send_or_edit_task_message(
                context,
                day,
                "warehouse",
                "-100123",
                "456",
                "Обновлённые задачи",
                keyboard,
            )

        self.assertEqual(status, "обновлено")
        context.bot.edit_message_text.assert_awaited_once_with(
            chat_id=-100123,
            message_id=55,
            text="Обновлённые задачи",
            reply_markup=keyboard,
        )
        context.bot.send_message.assert_not_awaited()
        save_export.assert_not_called()

    async def test_edit_error_does_not_create_duplicate_export(self):
        context = SimpleNamespace(
            bot=SimpleNamespace(
                edit_message_text=AsyncMock(
                    side_effect=BadRequest("Inline keyboard expected"),
                ),
                send_message=AsyncMock(),
            )
        )
        day = date(2026, 10, 16)

        with (
            patch(
                "modules.tasks.handlers.get_task_export",
                return_value={
                    "chat_id": "-100123",
                    "thread_id": "456",
                    "message_id": "55",
                },
            ),
            patch("modules.tasks.handlers.upsert_task_export") as save_export,
        ):
            status = await send_or_edit_task_message(
                context,
                day,
                "warehouse",
                "-100123",
                "456",
                "Обновлённые задачи",
            )

        self.assertEqual(status, "ошибка обновления")
        context.bot.send_message.assert_not_awaited()
        save_export.assert_not_called()

    async def test_existing_export_in_old_topic_is_recreated_in_warehouse_topic(self):
        sent_message = SimpleNamespace(message_id=99)
        context = SimpleNamespace(
            bot=SimpleNamespace(
                edit_message_text=AsyncMock(),
                send_message=AsyncMock(return_value=sent_message),
            )
        )
        day = date(2026, 10, 16)

        with (
            patch(
                "modules.tasks.handlers.get_task_export",
                return_value={
                    "chat_id": "-100123",
                    "thread_id": "111",
                    "message_id": "55",
                },
            ),
            patch("modules.tasks.handlers.upsert_task_export") as save_export,
        ):
            status = await send_or_edit_task_message(
                context,
                day,
                "warehouse",
                "-100123",
                "456",
                "Задачи",
            )

        self.assertEqual(status, "отправлено")
        context.bot.edit_message_text.assert_not_awaited()
        context.bot.send_message.assert_awaited_once_with(
            chat_id=-100123,
            message_thread_id=456,
            text="Задачи",
        )
        save_export.assert_called_once_with(day, "warehouse", "-100123", "456", 99)

    async def test_staff_message_is_sent_to_warehouse_topic(self):
        context = SimpleNamespace(bot=SimpleNamespace(send_message=AsyncMock()))

        with (
            patch("modules.tasks.handlers.GROUP_CHAT_ID", "-100123"),
            patch("modules.tasks.handlers.WAREHOUSE_MAIN_TOPIC", "456"),
            patch("modules.tasks.handlers.is_module_enabled", return_value=True),
            patch("modules.tasks.handlers.today_msk", return_value=date(2026, 10, 16)),
            patch(
                "modules.tasks.handlers.get_schedule_matrix",
                return_value=([], [], {}, {}),
            ),
            patch(
                "modules.tasks.handlers.format_daily_staff_message",
                return_value="Сотрудники на смене",
            ),
        ):
            await daily_staff_job(context)

        context.bot.send_message.assert_awaited_once_with(
            chat_id=-100123,
            message_thread_id=456,
            text="Сотрудники на смене",
        )

    async def test_warehouse_tasks_are_sent_to_warehouse_topic(self):
        context = SimpleNamespace(bot=SimpleNamespace())
        day = date(2026, 10, 16)

        with (
            patch("modules.tasks.handlers.GROUP_CHAT_ID", "-100123"),
            patch("modules.tasks.handlers.WAREHOUSE_MAIN_TOPIC", "456"),
            patch("modules.tasks.handlers.materialize_templates_for_date"),
            patch("modules.tasks.handlers.assign_working_employees_to_unassigned_template_tasks"),
            patch("modules.tasks.handlers.get_tasks_by_date", return_value=[]),
            patch("modules.tasks.handlers.format_warehouse_tasks_message", return_value="Задачи"),
            patch("modules.tasks.handlers.warehouse_tasks_inline_keyboard", return_value="keyboard"),
            patch(
                "modules.tasks.handlers.remove_warehouse_task_reply_keyboard",
                new=AsyncMock(),
            ) as remove_keyboard,
            patch(
                "modules.tasks.handlers.send_or_edit_task_message",
                new=AsyncMock(return_value="отправлено"),
            ) as send_message,
        ):
            status = await export_warehouse_tasks_for_date(context, day)

        self.assertEqual(status, "отправлено")
        remove_keyboard.assert_awaited_once_with(context)
        send_message.assert_awaited_once_with(
            context,
            day,
            "warehouse",
            "-100123",
            "456",
            "Задачи",
            "keyboard",
        )
