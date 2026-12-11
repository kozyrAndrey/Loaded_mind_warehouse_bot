import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from telegram.ext import ConversationHandler

from modules.payroll.google_sheets import (
    PENALTY_HEADERS,
    PENALTY_TYPE_HEADERS,
    create_custom_penalty_type,
    delete_custom_penalty_type,
    delete_penalty,
    list_custom_penalty_types,
    list_penalties,
)
from modules.payroll.handlers import (
    delete_penalty_topic_messages,
    penalties_keyboard,
    penalty_confirm_received,
    penalty_delete_confirmed,
    penalty_employees_keyboard,
    penalty_type_group_keyboard,
    penalty_type_keyboard,
    payroll_main_keyboard,
    set_penalty_allocations,
    split_penalty_amount,
)


class FakePenaltyWorksheet:
    def __init__(self, rows=None):
        self.rows = [list(row) for row in (rows or [])]

    def get_all_values(self):
        return [list(PENALTY_HEADERS)] + [list(row) for row in self.rows]

    def get_all_records(self, numericise_ignore=None):
        return [dict(zip(PENALTY_HEADERS, row)) for row in self.rows]

    def delete_rows(self, row_number):
        del self.rows[int(row_number) - 2]


def penalty_row(penalty_id, date, employee="Иван Иванов"):
    return [
        penalty_id,
        date,
        "employee-1",
        employee,
        "Дисциплина",
        "Опоздание",
        "Комментарий",
        500,
        "Руководитель",
        "26.11.2026 10:00",
    ]


class PenaltyStorageTests(unittest.TestCase):
    def test_list_returns_latest_penalties_first_and_delete_uses_id(self):
        worksheet = FakePenaltyWorksheet(
            [
                penalty_row("penalty-old", "01.11.2026"),
                penalty_row("penalty-new", "25.11.2026", employee="Петр Петров"),
            ]
        )

        with patch("modules.payroll.google_sheets.get_worksheet", return_value=worksheet):
            penalties = list_penalties(limit=10)
            deleted = delete_penalty("penalty-old")

        self.assertEqual([item["penalty_id"] for item in penalties], ["penalty-new", "penalty-old"])
        self.assertEqual(deleted["penalty_id"], "penalty-old")
        self.assertEqual(worksheet.rows, [penalty_row("penalty-new", "25.11.2026", employee="Петр Петров")])

    def test_delete_unknown_penalty_does_nothing(self):
        worksheet = FakePenaltyWorksheet([penalty_row("penalty-1", "25.11.2026")])

        with patch("modules.payroll.google_sheets.get_worksheet", return_value=worksheet):
            deleted = delete_penalty("missing")

        self.assertIsNone(deleted)
        self.assertEqual(len(worksheet.rows), 1)


class PenaltyDeletionHandlerTests(unittest.IsolatedAsyncioTestCase):
    def test_manager_menu_opens_penalties_module(self):
        callbacks = {
            button.callback_data
            for row in payroll_main_keyboard(manager=True).inline_keyboard
            for button in row
        }
        self.assertIn("pay:penalties", callbacks)
        penalty_callbacks = {
            button.callback_data
            for row in penalties_keyboard().inline_keyboard
            for button in row
        }
        self.assertIn("pay:add_penalty", penalty_callbacks)
        self.assertIn("pay:delete_penalty", penalty_callbacks)
        self.assertIn("pay:add_penalty_type", penalty_callbacks)
        self.assertIn("pay:delete_penalty_type", penalty_callbacks)

    async def test_confirmed_deletion_checks_manager_and_deletes_by_id(self):
        query = SimpleNamespace(
            data="penaltydelconfirm:penalty-1",
            answer=AsyncMock(),
            edit_message_text=AsyncMock(),
        )
        update = SimpleNamespace(callback_query=query)
        context = SimpleNamespace(user_data={"penalty_delete_items": {"penalty-1": {}}})
        deleted = {
            "penalty_id": "penalty-1",
            "date": "25.11.2026",
            "full_name": "Иван Иванов",
            "amount": 500,
            "penalty_type": "Опоздание",
            "comment": "Комментарий",
            "assigned_by": "Руководитель",
        }

        with (
            patch("modules.payroll.handlers.current_employee_or_none", return_value={"role": "admin"}),
            patch("modules.payroll.handlers.is_manager", return_value=True),
            patch("modules.payroll.handlers.delete_penalty", return_value=deleted) as delete,
        ):
            state = await penalty_delete_confirmed(update, context)

        self.assertEqual(state, ConversationHandler.END)
        delete.assert_called_once_with("penalty-1")
        self.assertEqual(context.user_data, {})
        self.assertIn("Штраф удален", query.edit_message_text.await_args.args[0])


class MutableFakeWorksheet:
    def __init__(self):
        self.rows = []

    def get_all_values(self):
        return [list(PENALTY_TYPE_HEADERS)] + [list(row) for row in self.rows]

    def get_all_records(self, numericise_ignore=None):
        return [dict(zip(PENALTY_TYPE_HEADERS, row)) for row in self.rows]

    def append_row(self, row):
        self.rows.append(list(row))

    def delete_rows(self, row_number):
        del self.rows[int(row_number) - 2]


class CustomPenaltyTypeTests(unittest.TestCase):
    def test_create_list_and_delete_custom_penalty_type(self):
        worksheet = MutableFakeWorksheet()
        with (
            patch("modules.payroll.google_sheets.get_worksheet", return_value=worksheet),
            patch("modules.payroll.google_sheets.now_str", return_value="10.12.2026 12:00:00"),
        ):
            penalty_type_id = create_custom_penalty_type(
                "Упаковка", "Повреждённая упаковка", 750, "Руководитель"
            )
            items = list_custom_penalty_types()
            deleted = delete_custom_penalty_type(penalty_type_id)

        self.assertEqual(items[0]["amount"], 750)
        self.assertEqual(deleted["name"], "Повреждённая упаковка")
        self.assertEqual(worksheet.rows, [])

    def test_custom_types_are_available_in_penalty_picker(self):
        item = {
            "penalty_type_id": "custom_123", "category": "Упаковка",
            "name": "Повреждённая упаковка", "amount": 750, "manual_amount": False,
        }
        with patch("modules.payroll.handlers.list_custom_penalty_types", return_value=[item]):
            group_callbacks = [button.callback_data for row in penalty_type_group_keyboard().inline_keyboard for button in row]
            type_callbacks = [button.callback_data for row in penalty_type_keyboard("custom").inline_keyboard for button in row]
        self.assertIn("pngrp:custom", group_callbacks)
        self.assertIn("pntype:custom_123", type_callbacks)


class SharedPenaltyTests(unittest.IsolatedAsyncioTestCase):
    def test_employee_picker_and_exact_split(self):
        employees = [
            {"employee_id": "emp-1", "full_name": "Первый"},
            {"employee_id": "emp-2", "full_name": "Второй"},
        ]
        with patch("modules.payroll.handlers.get_employees", return_value=employees):
            keyboard = penalty_employees_keyboard(["emp-2"])
        self.assertEqual(keyboard.inline_keyboard[1][0].text, "✅ Второй")
        self.assertEqual(split_penalty_amount(1000, 3), [333.34, 333.33, 333.33])

    def test_allocations_use_individual_coefficients(self):
        context = SimpleNamespace(user_data={
            "employee_ids": ["emp-1", "emp-2"],
            "penalty_coefficients": {"emp-1": 1.0, "emp-2": 1.35},
        })
        allocations = set_penalty_allocations(context, 1000)
        self.assertEqual([item["amount"] for item in allocations], [500, 675])

    async def test_confirmation_creates_a_share_for_each_employee(self):
        employees = {
            "emp-1": {"employee_id": "emp-1", "full_name": "Первый"},
            "emp-2": {"employee_id": "emp-2", "full_name": "Второй"},
        }
        query = SimpleNamespace(answer=AsyncMock(), edit_message_text=AsyncMock())
        update = SimpleNamespace(callback_query=query, effective_user=SimpleNamespace(id=123))
        context = SimpleNamespace(user_data={
            "employee_ids": ["emp-1", "emp-2"], "employee_id": "emp-1",
            "penalty_date": "11.12.2026", "penalty_category": "Отправка",
            "penalty_type_id": "wrong_shipping", "penalty_type_name": "Неверная отправка",
            "penalty_comment": "Перепутали заказ", "penalty_base_amount": 1000,
            "penalty_coefficients": {"emp-1": 1.0, "emp-2": 1.0}, "penalty_photo_file_ids": [],
        })
        set_penalty_allocations(context, 1000)
        with (
            patch("modules.payroll.handlers.current_employee_or_none", return_value={"full_name": "Руководитель"}),
            patch("modules.payroll.handlers.get_employee_by_id", side_effect=employees.get),
            patch("modules.payroll.handlers.append_penalty", side_effect=["penalty-1", "penalty-2"]) as append,
            patch("modules.payroll.handlers.send_penalty_to_topic", new=AsyncMock(return_value={"status": "Отправлено", "message_ids": []})),
        ):
            await penalty_confirm_received(update, context)
        self.assertEqual(append.call_count, 2)
        self.assertEqual([call.args[5] for call in append.call_args_list], [500, 500])


class PenaltyTopicMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_removes_all_topic_messages(self):
        bot = SimpleNamespace(delete_message=AsyncMock())
        status = await delete_penalty_topic_messages(SimpleNamespace(bot=bot), {
            "telegram_chat_id": "-100123", "telegram_message_ids": [301, 302],
        })
        self.assertEqual(bot.delete_message.await_count, 2)
        self.assertIn("удалено", status)


if __name__ == "__main__":
    unittest.main()
