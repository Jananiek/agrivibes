import asyncio

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from agrivibe.agents.advisory import build_advisory_agent
from agrivibe.agents.farm_context import build_farm_context_agent
from agrivibe.agents.fieldoracle import build_fieldoracle_agent
from agrivibe.agents.market.agent import build_market_agent
from agrivibe.agents.orchestrator import build_orchestrator
from agrivibe.agents.orchestrator.agent import RequestRoute
from agrivibe.agents.weather import build_weather_agent
from agrivibe.service.chatting import ChatService
from tests.fakes import FakeVectorStore, ScriptedChatModel, fake_market_mcp, load_fake_fieldsat


def model_tool_call(name: str, arguments: dict[str, str | int]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": arguments, "id": name}],
    )


async def no_route(model, messages, saved_field_id):
    return RequestRoute(
        question_type="knowledge",
        field_known=False,
        field_name_given=False,
        purpose_known=False,
    )


def ask_market(
    question: str,
    replies: list[AIMessage],
    fail_search: bool = False,
) -> tuple[str, ScriptedChatModel, list[tuple[str, dict[str, str | int]]]]:
    calls: list[tuple[str, dict[str, str | int]]] = []
    model = ScriptedChatModel(replies=replies)
    agent = build_market_agent(model, fake_market_mcp(calls, fail_search))
    result = asyncio.run(agent.ainvoke({"messages": [{"role": "user", "content": question}]}))
    return result["messages"][-1].content, model, calls


def chat_with_market_failure(
    question: str,
    market_arguments: dict[str, str | int],
    fail_search: bool = False,
):
    calls: list[tuple[str, dict[str, str | int]]] = []
    fieldsat = asyncio.run(load_fake_fieldsat())
    market_agent = build_market_agent(
        ScriptedChatModel(
            replies=[
                model_tool_call(
                    "search_market_prices_by_variety_and_week",
                    market_arguments,
                )
            ]
        ),
        fake_market_mcp(calls, fail_search),
    )
    orchestrator = build_orchestrator(
        ScriptedChatModel(
            replies=[
                model_tool_call("ask_market_agent", {"task": question}),
                AIMessage(content="Market price information is unavailable."),
            ]
        ),
        fieldsat,
        build_weather_agent(ScriptedChatModel(replies=[]), fieldsat),
        build_farm_context_agent(ScriptedChatModel(replies=[]), fieldsat),
        build_fieldoracle_agent(ScriptedChatModel(replies=[]), FakeVectorStore()),
        build_advisory_agent(ScriptedChatModel(replies=[])),
        market_agent,
        checkpointer=InMemorySaver(),
        store=InMemoryStore(),
        route_classifier=no_route,
    )
    response = asyncio.run(
        ChatService(orchestrator).chat(question, user_id="market-test")
    )
    return response, calls


def test_price_question_when_market_mcp_is_off_reports_unavailable() -> None:
    fieldsat = asyncio.run(load_fake_fieldsat())
    orchestrator_model = ScriptedChatModel(
        replies=[
            model_tool_call("ask_market_agent", {"task": "Samba price this week"}),
            AIMessage(content="Market price information is unavailable because the service is off."),
        ]
    )
    orchestrator = build_orchestrator(
        orchestrator_model,
        fieldsat,
        build_weather_agent(ScriptedChatModel(replies=[]), fieldsat),
        build_farm_context_agent(ScriptedChatModel(replies=[]), fieldsat),
        build_fieldoracle_agent(ScriptedChatModel(replies=[]), FakeVectorStore()),
        build_advisory_agent(ScriptedChatModel(replies=[])),
        market_agent=None,
        checkpointer=InMemorySaver(),
        store=InMemoryStore(),
        route_classifier=no_route,
    )
    response = asyncio.run(
        ChatService(orchestrator).chat(
            "What is the Samba price this week?",
            user_id="market-off-test",
        )
    )

    assert response.tools_called == ["ask_market_agent"]
    assert "unavailable" in response.findings["market"].summary.lower()
    assert response.findings["market"].data == {}
    assert "unavailable" in response.answer.lower()
    assert not any(price in response.answer for price in ("101", "103", "105"))
    system_prompt = orchestrator_model.received[0][0].content
    assert "Never invent, estimate, predict, or copy a price from memory." in system_prompt
    assert "If ask_market_agent reports that Market MCP is unavailable" in system_prompt


def test_market_agent_fetches_price_for_requested_variety_and_week() -> None:
    answer, _model, calls = ask_market(
        "What was the Samba price in week 5?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 5},
            ),
            AIMessage(content="Samba was LKR 101/kg in week 5."),
        ],
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 5})
    ]
    assert answer == "Samba was LKR 101/kg in week 5."


def test_market_agent_fetches_nadu_price_for_last_week() -> None:
    answer, _model, calls = ask_market(
        "What was the price of Nadu rice last week?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Nadu", "week": 5},
            ),
            AIMessage(content="Nadu was LKR 95/kg in week 5."),
        ],
    )

    assert calls == [("search_market_prices_by_variety_and_week", {"variety": "Nadu", "week": 5})]
    assert answer == "Nadu was LKR 95/kg in week 5."


def test_market_agent_uses_guaranteed_price_tool_when_requested() -> None:
    answer, _model, calls = ask_market(
        "What is the guaranteed price for Samba?",
        [
            model_tool_call("get_guaranteed_price", {"variety": "Samba"}),
            AIMessage(content="Samba's government-guaranteed price is LKR 105/kg."),
        ],
    )

    assert calls == [("get_guaranteed_price", {"variety": "Samba"})]
    assert "government-guaranteed" in answer
    assert "LKR 105/kg" in answer


def test_market_agent_receives_reference_week_instructions() -> None:
    answer, model, calls = ask_market(
        "What is the Samba price this week?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 6},
            ),
            AIMessage(content="Samba is LKR 103/kg in week 6."),
        ],
    )

    system_message = model.received[0][0]
    assert isinstance(system_message.content, str)
    assert "this week" in system_message.content
    assert "week 6" in system_message.content
    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 6})
    ]
    assert "week 6" in answer


def test_market_agent_asks_for_clarification_on_ambiguous_time() -> None:
    answer, _model, calls = ask_market(
        "What was the Samba price recently?",
        [AIMessage(content="Which exact week do you mean by recently?")],
    )

    assert calls == []
    assert "which exact week" in answer.lower()


def test_market_agent_does_not_invent_unavailable_price() -> None:
    answer, _model, calls = ask_market(
        "What is the Samba price in week 7?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 7},
            ),
            AIMessage(content="There is no listed Samba price for week 7."),
        ],
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 7})
    ]
    assert "no listed" in answer.lower()
    assert not any(price in answer for price in ("101", "103", "105"))


def test_market_agent_reports_unknown_variety_as_unavailable() -> None:
    answer, _model, calls = ask_market(
        "What was the price of Bg 300 rice last week?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Bg 300", "week": 5},
            ),
            AIMessage(content="No market price is listed for Bg 300 in week 5."),
        ],
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Bg 300", "week": 5})
    ]
    assert "no market price is listed for bg 300" in answer.lower()
    assert not any(price in answer for price in ("88", "95", "100", "105"))


def test_market_agent_keeps_current_price_when_future_week_is_unavailable() -> None:
    answer, _model, calls = ask_market(
        "Compare the Samba price this week with week 8.",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 6},
            ),
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 8},
            ),
            AIMessage(
                content=(
                    "Samba is LKR 103/kg in week 6. No week-8 price is listed, "
                    "so a price comparison cannot be made."
                )
            ),
        ],
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 6}),
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 8}),
    ]
    assert "LKR 103/kg" in answer
    assert "no week-8 price is listed" in answer.lower()
    assert "week-8 price is LKR" not in answer


def test_market_agent_reports_tool_failure_as_unavailable() -> None:
    response, calls = chat_with_market_failure(
        "What is the Samba price this week?",
        {"variety": "Samba", "week": 6},
        fail_search=True,
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 6})
    ]
    assert "unavailable" in response.findings["market"].summary.lower()
    assert response.findings["market"].data == {}
    assert "unavailable" in response.answer.lower()
    assert not any(price in response.answer for price in ("101", "103", "105"))


def test_market_agent_reports_price_facts_without_advising_whether_to_sell() -> None:
    answer, _model, calls = ask_market(
        "What are the current Samba market and guaranteed prices?",
        [
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 6},
            ),
            model_tool_call("get_guaranteed_price", {"variety": "Samba"}),
            AIMessage(content="Samba is LKR 103/kg this week; its guaranteed price is LKR 105/kg."),
        ],
    )

    assert calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 6}),
        ("get_guaranteed_price", {"variety": "Samba"}),
    ]
    assert "LKR 103/kg" in answer
    assert "LKR 105/kg" in answer
    assert "sell now" not in answer.lower()
    assert "wait" not in answer.lower()


def test_sell_or_wait_question_uses_market_weather_then_advisory() -> None:
    field_id = "SL-PADDY-MINNERIYA"
    question = "Should I sell my Samba harvest now or wait two weeks? My field is Minneriya."
    market_calls: list[tuple[str, dict[str, str | int]]] = []
    fieldsat = asyncio.run(load_fake_fieldsat())

    market_model = ScriptedChatModel(
        replies=[
            model_tool_call(
                "search_market_prices_by_variety_and_week",
                {"variety": "Samba", "week": 6},
            ),
            model_tool_call("get_guaranteed_price", {"variety": "Samba"}),
            AIMessage(
                content=(
                    "Samba's current week-6 market price is LKR 103/kg; its "
                    "guaranteed price is LKR 105/kg. The dataset has no week-8 price."
                )
            ),
        ]
    )
    market_agent = build_market_agent(market_model, fake_market_mcp(market_calls))

    weather_model = ScriptedChatModel(
        replies=[
            model_tool_call("get_weather_context", {"field_id": field_id}),
            AIMessage(content="Heavy rain is expected in the next 48 hours."),
        ]
    )
    advisory_model = ScriptedChatModel(
        replies=[
            AIMessage(
                content=(
                    "I recommend waiting until the heavy rain passes before deciding. "
                    "Heavy rain is expected on Minneriya; Samba's current market price "
                    "is LKR 103/kg versus the LKR 105/kg guaranteed price, and week-8 "
                    "price data is unavailable."
                )
            )
        ]
    )
    orchestrator_model = ScriptedChatModel(
        replies=[
            model_tool_call("list_fields", {}),
            model_tool_call(
                "save_requirements",
                {
                    "field_id": field_id,
                    "crop": "paddy",
                    "problem": "sell Samba now or wait two weeks",
                    "timeframe": "now or two weeks",
                },
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "ask_market_agent",
                        "args": {
                            "task": (
                                "Find the current and two-week market prices and "
                                "guaranteed price for Samba."
                            )
                        },
                        "id": "market",
                    },
                    {
                        "name": "ask_weather_agent",
                        "args": {"task": "Rain forecast for the next two weeks"},
                        "id": "weather",
                    },
                ],
            ),
            model_tool_call(
                "ask_advisory_agent",
                {"decision": "Should I sell my Samba harvest now or wait two weeks?"},
            ),
        ]
    )
    orchestrator = build_orchestrator(
        orchestrator_model,
        fieldsat,
        build_weather_agent(weather_model, fieldsat),
        build_farm_context_agent(ScriptedChatModel(replies=[]), fieldsat),
        build_fieldoracle_agent(ScriptedChatModel(replies=[]), FakeVectorStore()),
        build_advisory_agent(advisory_model),
        market_agent,
        checkpointer=InMemorySaver(),
        store=InMemoryStore(),
        route_classifier=no_route,
    )

    response = asyncio.run(
        ChatService(orchestrator).chat(question, user_id="market-decision-test")
    )

    assert response.tools_called == [
        "list_fields",
        "save_requirements",
        "ask_market_agent",
        "ask_weather_agent",
        "ask_advisory_agent",
    ]
    assert market_calls == [
        ("search_market_prices_by_variety_and_week", {"variety": "Samba", "week": 6}),
        ("get_guaranteed_price", {"variety": "Samba"}),
    ]
    assert "LKR 103/kg" in response.findings["market"].summary
    assert "LKR 105/kg" in response.findings["market"].summary
    assert "week-8 price" in response.findings["market"].summary
    assert response.findings["market"].data == {}
    assert response.findings["weather"].data["heavy_rain_expected"] is True
    assert "recommend waiting" in response.answer.lower()
    assert "heavy rain" in response.answer.lower()
    assert "LKR 103/kg" in response.answer
    assert "LKR 105/kg" in response.answer
    assert "week-8" in response.answer
    assert "unavailable" in response.answer.lower()

    advisory_input = advisory_model.received[0][-1].content
    assert "Decision to make: Should I sell my Samba harvest now or wait two weeks?" in advisory_input
    assert "market:\nSamba's current week-6 market price" in advisory_input
    assert "weather:\nHeavy rain is expected" in advisory_input
