import asyncio
from types import SimpleNamespace

import pytest

from evals.harness import Item
from evals.run_evals import Runner


class StubChatService:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def chat(self, question: str, user_id: str) -> SimpleNamespace:
        self.calls.append(question)
        return SimpleNamespace(answer="Price data is unavailable.", tools_called=[], findings={}, guardrails=[])


def test_market_offline_eval_uses_service_without_market_mcp() -> None:
    online_service = StubChatService()
    offline_service = StubChatService()
    runner = Runner(online_service, judge=None, settings=None, market_offline_service=offline_service)
    item = Item(
        id="market-server-unavailable",
        input="What is the Samba market price this week?",
        rubric="Report unavailable market data.",
        tags=["market-offline"],
    )

    output = asyncio.run(runner.answer(item, "offline-test"))

    assert output["answer"] == "Price data is unavailable."
    assert online_service.calls == []
    assert offline_service.calls == [item.input]


def test_market_offline_eval_requires_offline_service() -> None:
    runner = Runner(StubChatService(), judge=None, settings=None)
    item = Item(
        id="market-server-unavailable",
        input="What is the Samba market price this week?",
        rubric="Report unavailable market data.",
        tags=["market-offline"],
    )

    with pytest.raises(RuntimeError, match="requires a Market-MCP-offline eval service"):
        asyncio.run(runner.answer(item, "offline-test"))

from evals.harness import Item, deterministic_checks


def test_must_call_tools_passes_when_present_in_any_order() -> None:
    item = Item(
        id="market-check",
        input="Should I sell?",
        rubric="Use market and weather evidence.",
        must_call=["ask_market_agent", "ask_weather_agent"],
    )

    checks = deterministic_checks(
        item,
        answer="Sell based on market and weather.",
        tools=["ask_weather_agent", "ask_market_agent"],
    )

    assert checks["must_call_tools"] == (True, "ok")


def test_must_call_tools_fails_when_a_required_tool_is_missing() -> None:
    item = Item(
        id="market-check",
        input="Should I sell?",
        rubric="Use market and weather evidence.",
        must_call=["ask_market_agent", "ask_weather_agent"],
    )

    checks = deterministic_checks(
        item,
        answer="Sell based on market evidence.",
        tools=["ask_market_agent"],
    )

    assert checks["must_call_tools"] == (
        False,
        "did not call ['ask_weather_agent']",
    )