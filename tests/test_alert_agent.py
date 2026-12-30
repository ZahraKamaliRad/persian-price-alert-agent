"""Exercise the real validation and market lookup with simulated model replies."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from agents import ModelBehaviorError

from alert_agent import AlertRequest, run_alert


def reply(**changes):
    """Build a structured model response, starting from a valid dollar alert."""
    fields = dict(
        asset="دلار", price=85_000, currency="toman",
        op="gt", status="ready", question=None,
    )
    request = AlertRequest(**(fields | changes))
    result = Mock()
    result.final_output_as.return_value = request
    result.to_input_list.return_value = [
        {"role": "assistant", "content": request.model_dump_json()}
    ]
    return result


class AlertTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.runner = AsyncMock()
        self.enterContext(patch("alert_agent.Runner.run", self.runner))

    async def test_above_excludes_equality(self):
        self.runner.return_value = reply()
        result = await run_alert("اگه دلار بالاتر از ۸۵۰۰۰ تومان رفت خبرم کن.", "offline")
        self.assertEqual(result, {
            "status": "triggered", "asset": "دلار",
            "matched_step": 4, "matched_time": "09:45", "question": None,
        })

    async def test_at_least_includes_equality(self):
        self.runner.return_value = reply(asset="طلا", price=6_500_000, op="gte")
        result = await run_alert("اگه طلا حداقل ۶۵۰۰۰۰۰ تومن شد خبرم کن.", "offline")
        self.assertEqual((result["matched_step"], result["matched_time"]), (3, "09:30"))

    async def test_rial_threshold_is_not_multiplied_by_ten(self):
        self.runner.return_value = reply(currency="rial")
        result = await run_alert("اگه دلار بالاتر از ۸۵۰۰۰ ریال رفت خبرم کن.", "offline")
        self.assertEqual(result["matched_time"], "09:00")

    async def test_unreached_threshold(self):
        self.runner.return_value = reply(price=100_000)
        result = await run_alert("اگه دلار بالاتر از ۱۰۰ هزار تومان رفت خبرم کن.", "offline")
        self.assertEqual(result["status"], "not_triggered")
        self.assertIsNone(result["matched_time"])

    async def test_missing_currency_rejects_a_guess(self):
        question = "تومان یا ریال؟"
        self.runner.side_effect = [
            reply(),
            reply(currency=None, status="clarify", question=question),
        ]
        result = await run_alert("قیمت دلار از ۸۵۰۰۰ بالاتر رفت بگو.", "offline")
        self.assertEqual((result["status"], result["question"]), ("clarify", question))
        self.assertEqual(self.runner.await_count, 2)

    async def test_reaches_does_not_specify_a_direction(self):
        gold = {"asset": "طلا", "price": 6_000_000}
        self.runner.side_effect = [
            reply(**gold),
            reply(**gold, op=None, status="clarify", question="بالاتر یا پایین‌تر؟"),
        ]
        result = await run_alert("اگه طلا به ۶ میلیون تومان رسید خبرم کن.", "offline")
        self.assertEqual(result["status"], "clarify")
        self.assertIsNone(result["matched_step"])

    async def test_trading_request_is_unsupported(self):
        self.runner.return_value = reply(
            asset=None, currency=None, price=None, op=None, status="unsupported",
        )
        result = await run_alert("اگه دلار بالاتر از ۸۵۰۰۰ تومان رفت برام بخر.", "offline")
        self.assertEqual(result["status"], "unsupported")
        self.runner.assert_awaited_once()

    async def test_invalid_output_stops_after_one_retry(self):
        self.runner.side_effect = ModelBehaviorError("Invalid JSON")
        result = await run_alert("اگه دلار بالاتر از ۸۵۰۰۰ تومان رفت خبرم کن.", "offline")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.runner.await_count, 2)
        for field in ("asset", "matched_step", "matched_time", "question"):
            self.assertIsNone(result[field])
