"""Extract Persian price alerts and check them against simulated market history."""

from __future__ import annotations

import asyncio
import json
import os
import re
import webbrowser
from html import escape
from pathlib import Path
from typing import Literal

from agents import (
    Agent,
    MaxTurnsExceeded,
    ModelBehaviorError,
    OpenAIChatCompletionsModel,
    RunConfig,
    Runner,
)
from openai import AsyncOpenAI
from pydantic import BaseModel

from market import find_first_match, list_assets

RUN_CONFIG = RunConfig(tracing_disabled=True)
EXPECTED_RESULT_KEYS = {"status", "asset", "matched_step", "matched_time", "question"}


class AlertRequest(BaseModel):
    """Structured model output. Missing details must be explicitly set to null."""

    asset: str | None
    price: int | None
    currency: Literal["toman", "rial"] | None
    op: Literal["gt", "gte", "lt", "lte"] | None
    status: Literal["ready", "clarify", "unsupported"]
    question: str | None


def create_alert_agent(model):
    """Build the agent with the assets currently available in the market."""
    assets = list_assets()

    agent = Agent(
        name="Price Alert Assistant",
        model=model,
        output_type=AlertRequest,
        instructions=f"""
# Role
You are a Persian price alert assistant.

# Task
Extract a single price alert request from the user's message.
Return structured information according to the AlertRequest schema.

# Supported Assets
Supported assets: {assets}

# Asset Rules
- Identify the actual target asset of the user's request.
- Ignore assets mentioned only as background information.
- Use the exact asset name from the supported assets list.
- Recognize clear variations of supported asset names.
- Never invent an asset.

# Price Rules
- Extract the price threshold from the user's message.
- Convert Persian digits to English digits.
- Convert written numbers into numeric values.
- Remove thousands separators.
- The price must be a positive integer.
- Keep the original currency unit.
- Do not convert Tomans to Rials.

# Currency Rules
- Use "toman" for تومان or تومن.
- Use "rial" for ریال.
- If the currency is missing, return null.
- Never assume the currency.

# Operator Rules
- Use "gt" for بالاتر از or بیشتر از.
- Use "gte" for حداقل or دست‌کم.
- Use "lt" for پایین‌تر از or کمتر از.
- Use "lte" for حداکثر or نهایتاً.
- Words like رسید or شد alone do not specify
  a comparison direction.
- If the direction is unclear, return null for op.

# Status Rules

1. unsupported
- Buying or selling requests.
- Price predictions or financial advice.
- Explicitly unsupported assets.
- Multiple price conditions.
- Unrelated requests.
- Set all other fields to null.

2. clarify
- The request is a price alert but required information
  is missing or ambiguous.
- Keep the available information.
- Return null for missing or unclear fields.
- Generate one short Persian question to obtain
  the missing information.

3. ready
- The request is a valid single price alert.
- Asset, price, currency and operator are all available.
- Set question to null.

# General Rules
- Check unsupported requests before clarification.
- Never guess missing information.
- Do not check market prices.
- Do not determine whether the alert has triggered.
- Always follow the provided output schema.
""",
    )
    return agent


def validate_request(request: AlertRequest, text: str) -> str | None:
    """Return a correction for the model, or None if the request is valid."""
    if request.price is not None and request.price <= 0:
        return "Price must be a positive integer."

    if request.status == "ready":
        # Check the original message before accepting a currency from the model.
        normalized = text.replace("ي", "ی")
        has_toman = "تومان" in normalized or "تومن" in normalized
        has_rial = "ریال" in normalized

        if not has_toman and not has_rial:
            return (
                "The original message has no currency. "
                "Set status to 'clarify', set currency to null, "
                "and ask in Persian whether the user means toman or rial."
            )

        if request.currency is None:
            return "Currency is required for a ready request."

        if request.asset is None:
            return "Asset is required for a ready request."

        if request.asset not in list_assets():
            return "Asset is not supported."

        if request.price is None:
            return "Price must be a positive integer."

        # Persian comparison words may contain spaces or half-spaces.
        compact = normalized.replace("\u200c", "").replace(" ", "")
        directions = (
            "بالاتر", "بیشتر", "پایینتر", "کمتر", "بالای", "زیر",
            "حداقل", "دستکم", "حداکثر", "نهایت",
            ">", "<", "≥", "≤",
        )
        has_direction = any(word in compact for word in directions)

        if re.search(r"\b(رسید|شد)\b", normalized) and not has_direction:
            return (
                "The comparison direction is missing. "
                "Set status to 'clarify', set op to null "
                "and ask in Persian which comparison to use."
            )

        if request.op is None:
            return "Comparison operator is required for a ready request."

        if request.question is not None:
            return "Question must be null for a ready request."

    elif request.status == "clarify":
        if not request.question or not request.question.strip():
            return "A clarification question is required."

        if request.asset is not None and request.asset not in list_assets():
            return "Use a supported asset name or null for a missing asset."

        if (
            request.asset is not None
            and request.price is not None
            and request.currency is not None
            and request.op is not None
        ):
            return "For clarify, at least one required field must be missing."

    elif request.status == "unsupported":
        if (
            request.asset is not None
            or request.price is not None
            or request.currency is not None
            or request.op is not None
            or request.question is not None
        ):
            return "For unsupported, set asset, price, currency, op and question to null."

    return None


async def run_alert(text: str, model) -> dict:
    """Validate a Persian alert and report the step and time of its first match.

    The model gets one retry to correct invalid output. Only a valid, complete
    alert is checked against the market. Unused result fields are set to None.
    """
    agent = create_alert_agent(model)
    model_input = text

    for attempt in range(2):
        try:
            result = await Runner.run(
                agent,
                model_input,
                run_config=RUN_CONFIG,
                max_turns=1,
            )
        except (ModelBehaviorError, MaxTurnsExceeded):
            # There is no RunResult to reuse when the SDK rejects the response.
            error = (
                "Missing or invalid JSON output. "
                "Return one JSON object with all six keys: "
                "asset, price, currency, op, status, question. "
                "Follow the schema and use null for missing details."
            )
            model_input = [{"role": "user", "content": text}]
        else:
            request = result.final_output_as(
                AlertRequest,
                raise_if_incorrect_type=True,
            )
            error = validate_request(request, text)
            if error is None:
                break

            model_input = result.to_input_list()

        if attempt == 0:
            model_input.append(
                {
                    "role": "user",
                    "content": f"Validation error: {error} Try again without guessing.",
                }
            )

        if attempt == 1:
            return {
                "status": "failed",
                "asset": None,
                "matched_step": None,
                "matched_time": None,
                "question": None,
            }

    if request.status == "ready":
        # All prices in the market history are in rials.
        if request.currency == "toman":
            threshold_rial = request.price * 10
        else:
            threshold_rial = request.price

        match = find_first_match(request.asset, request.op, threshold_rial)

        if match is not None:
            status = "triggered"
        else:
            status = "not_triggered"

        return {
            "status": status,
            "asset": request.asset,
            "matched_step": match["step"] if match is not None else None,
            "matched_time": match["time"] if match is not None else None,
            "question": None,
        }

    return {
        "status": request.status,
        "asset": None,
        "matched_step": None,
        "matched_time": None,
        "question": request.question,
    }


async def _run_local_demo() -> None:
    """Run the sample messages and open the Persian HTML report locally."""
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip() or "local"
    model_name = os.getenv("LLM_MODEL", "").strip()
    if not base_url or not model_name:
        raise SystemExit(
            "Set LLM_BASE_URL and LLM_MODEL (and LLM_API_KEY if required) "
            "before running locally."
        )

    client = AsyncOpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=60)
    model = OpenAIChatCompletionsModel(model=model_name, openai_client=client)

    sample_messages = [
        "تو این نوسان بازار خودرو، اگه دلار بالاتر از ۸۵٬۰۰۰ تومان رفت خبرم کن.",
        "اگه طلای ۱۸ عیار حداقل ۶٬۵۰۰٬۰۰۰ تومن شد بهم بگو.",
        "قیمت دلار از ۸۵۰۰۰ بالاتر رفت بگو.",
        "اگه طلا بالاتر از ۶٬۵۰۰٬۰۰۰ تومان رفت برام بخر.",
        "اگه دلار بالاتر از ۱۰۰ هزار تومان رفت خبرم کن.",
        "اگه بیت‌کوین کمتر از ۵ میلیارد تومان شد بهم بگو.",
        "اگه طلا به ۶ میلیون تومان رسید خبرم کن.",
    ]

    report = """
    <!DOCTYPE html>
    <html lang="fa" dir="rtl">
    <meta charset="UTF-8">
    <body style="font-family: Tahoma; padding: 30px;">
    """

    for msg in sample_messages:
        output = await run_alert(msg, model)

        formatted = json.dumps(output, ensure_ascii=False, indent=4)
        print(formatted)

        report += f"<h3>{escape(msg)}</h3>"
        report += f'<pre dir="ltr">{escape(formatted)}</pre>'
        report += "<hr>"

        if not isinstance(output, dict) or set(output.keys()) != EXPECTED_RESULT_KEYS:
            print("[WARNING] Invalid output structure")

    report += "</body></html>"
    path = Path("result.html")
    path.write_text(report, encoding="utf-8")
    webbrowser.open(path.resolve().as_uri())


if __name__ == "__main__":
    asyncio.run(_run_local_demo())
