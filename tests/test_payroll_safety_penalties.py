import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from modules.payroll.config import PENALTY_TYPES, PENALTY_TYPE_GROUPS
from modules.payroll.handlers import PENALTY_AMOUNT, PENALTY_PHOTOS, penalty_amount_received


class SafetyPenaltyConfigTests(unittest.TestCase):
    def test_safety_group_contains_all_penalties(self):
        group = PENALTY_TYPE_GROUPS["safety"]
        self.assertEqual(len(group["items"]), 12)
        self.assertEqual(PENALTY_TYPES["safety_climbing_racks"]["min_amount"], 2000)
        self.assertEqual(PENALTY_TYPES["safety_windows_left_open"]["min_amount"], 3000)
        self.assertEqual(PENALTY_TYPES["safety_severe_accident_risk"]["max_amount"], 5000)


class SafetyPenaltyAmountTests(unittest.IsolatedAsyncioTestCase):
    async def test_minimum_and_maximum_are_enforced(self):
        for value, limits in (("2999", {"penalty_min_amount": 3000}), ("5001", {"penalty_max_amount": 5000})):
            message = SimpleNamespace(text=value, reply_text=AsyncMock())
            context = SimpleNamespace(user_data=limits)
            state = await penalty_amount_received(SimpleNamespace(message=message), context)
            self.assertEqual(state, PENALTY_AMOUNT)
            self.assertNotIn("penalty_amount", context.user_data)

    async def test_valid_bounded_amount_continues(self):
        message = SimpleNamespace(text="3000", reply_text=AsyncMock())
        context = SimpleNamespace(user_data={"employee_id": "emp-1", "penalty_min_amount": 3000, "penalty_coefficient": 1.0})
        state = await penalty_amount_received(SimpleNamespace(message=message), context)
        self.assertEqual(state, PENALTY_PHOTOS)
        self.assertEqual(context.user_data["penalty_amount"], 3000)


if __name__ == "__main__":
    unittest.main()
