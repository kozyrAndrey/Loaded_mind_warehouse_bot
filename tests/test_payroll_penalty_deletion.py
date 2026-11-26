import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from telegram.ext import ConversationHandler

from modules.payroll.google_sheets import (
    PENALTY_HEADERS,
    delete_penalty,
    list_penalties,
)
from modules.payroll.handlers import (
    penalty_delete_confirmed,
    payroll_main_keyboard,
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
    def test_manager_menu_contains_penalty_deletion(self):
        callbacks = {
            button.callback_data
            for row in payroll_main_keyboard(manager=True).inline_keyboard
            for button in row
        }
        self.assertIn("penalty:delete", callbacks)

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


if __name__ == "__main__":
    unittest.main()
