import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, AgentState, ModelRequest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.store.base import BaseStore
from langgraph.types import Checkpointer
from pydantic import BaseModel

from agrivibe.agents.orchestrator.memory import AgriVibeState, FarmerContext, remember_the_farm
from agrivibe.agents.orchestrator.prompts import SYSTEM_PROMPT
from agrivibe.agents.orchestrator.tools import make_specialist_tools, request_clarification, save_requirements
from agrivibe.core.mcp import FieldSat, pick_tools

logger = logging.getLogger(__name__)


class RequestRoute(BaseModel):
    question_type: Literal["decision", "field_state", "knowledge"]
    field_known: bool
    field_name_given: bool
    purpose_known: bool


ROUTE_PROMPT = """Classify the farmer's latest request. Return:
- question_type: decision (asks whether to take an action), field_state (asks about field
  condition), or knowledge (asks for facts or guidance).
- field_known: an exact field ID is mentioned, or a saved field is supplied below.
- field_name_given: the farmer names a field/location without an exact field ID, whether or not
  you know if it is registered. "Atlantis" in "Should I spray on Atlantis?" is a field name.
  "my field" without a name is not.
- purpose_known: for a decision, the requested action or purpose is clear. Fertilising is
  itself a purpose; "spray" without saying what to spray for is not.

Do not treat a crop variety or a general topic as a field name.

Examples:
- "Should I spray?" -> field_known=false, field_name_given=false
- "Should I spray on Atlantis?" -> field_known=false, field_name_given=true
- "Should I fertilise SL-PADDY-INJECT?" -> field_known=true, field_name_given=false"""


async def classify_request(
    model: BaseChatModel,
    messages: list[Any],
    saved_field_id: str | None,
) -> RequestRoute:
    """Classifies what information is missing before the orchestrator selects a tool."""
    context = f"\nSaved field: {saved_field_id}" if saved_field_id else "\nSaved field: none"
    classifier = model.with_structured_output(RequestRoute)
    result = await classifier.ainvoke(
        [SystemMessage(content=ROUTE_PROMPT + context), *messages[-8:]]
    )
    if isinstance(result, BaseModel):
        result = result.model_dump()
    return RequestRoute.model_validate(result)


class RequestRouter(AgentMiddleware[AgentState[Any], FarmerContext | None, Any]):
    """Forces the appropriate existing tool before normal orchestrator tool selection."""

    def __init__(
        self,
        classifier: Callable[..., Awaitable[RequestRoute]] | None = None,
    ):
        super().__init__()
        self.classifier = classifier or classify_request

    async def awrap_model_call(
        self, request: ModelRequest[FarmerContext | None], handler
    ):
        if request.messages and isinstance(request.messages[-1], ToolMessage):
            return await handler(request)

        requirements = request.state.get("requirements") or {}
        saved_field_id = requirements.get("field_id")
        runtime = request.runtime
        if not saved_field_id and runtime is not None and runtime.store and runtime.context:
            saved = runtime.store.get(("farmers", runtime.context.user_id), "farm")
            if saved is not None:
                saved_field_id = saved.value.get("field_id")

        try:
            route = await self.classifier(request.model, request.messages, saved_field_id)
        except Exception as error:  # noqa: BLE001 - preserve chat availability, but log classifier failures
            logger.warning("request classification failed; using normal tool selection: %s", error)
            return await handler(request)

        if route.question_type == "knowledge":
            return await handler(request)

        if route.field_name_given and not route.field_known:
            tool_choice = "list_fields"
            instruction = "Call list_fields to resolve the farmer's field name."
        elif not route.field_known:
            tool_choice = "request_clarification"
            instruction = (
                'Ask exactly: "Which field do you mean?" Do not ask for a field ID, '
                "field name, or any other detail."
            )
        elif route.question_type == "decision" and not route.purpose_known:
            tool_choice = "request_clarification"
            instruction = "Ask only what the farmer wants to do or spray for."
        else:
            tool_choice = "save_requirements"
            instruction = "Call save_requirements with the known field and request."

        system_message = SystemMessage(
            content=f"{request.system_prompt or ''}\n\nROUTING: {instruction}"
        )
        return await handler(
            request.override(tool_choice=tool_choice, system_message=system_message)
        )


def build_orchestrator(
    model: BaseChatModel,
    fieldsat: FieldSat,
    weather_agent,
    farm_context_agent,
    knowledge_agent,
    advisory_agent,
    market_agent=None,
    checkpointer: Checkpointer = None,
    store: BaseStore | None = None,
    guardrails=(),
    route_classifier: Callable[..., Awaitable[RequestRoute]] | None = None,
):
    """Builds the orchestrator: the one agent the farmer talks to.

    It works out what the farmer needs and calls the specialists as tools. Only the
    orchestrator keeps the conversation; every specialist starts fresh on each call.

    Args:
        model: The chat model that decides which specialists to call and writes the reply.
        fieldsat: The FieldSat server's tools and instructions. The orchestrator keeps list_fields,
            to find the farmer's field, and its prompt ends with the server's instructions.
        weather_agent: Built by build_weather_agent.
        farm_context_agent: Built by build_farm_context_agent.
        knowledge_agent: Built by build_fieldoracle_agent, without a checkpointer.
        advisory_agent: Built by build_advisory_agent.
        market_agent: Built by build_market_agent.
        checkpointer: Saves each thread's state (messages, requirements, findings), so the
            farmer can ask follow-up questions.
        store: Long-term memory shared by every thread. Holds each farmer's saved field.
        guardrails: Middleware that runs before the rest (Lesson 3): moderation, PII redaction, call limits.
        route_classifier: Optional function to classify the farmer's request and decide what tool to call first.

    Returns:
        A compiled agent graph. Run it with `ainvoke`, a `thread_id` and a `FarmerContext`.
    """
    tools = [
        *pick_tools(fieldsat.tools, "list_fields"),
        request_clarification,
        save_requirements,
        *make_specialist_tools(weather_agent, farm_context_agent, knowledge_agent, advisory_agent, market_agent),
    ]
    return create_agent(
        model,
        tools=tools,
        system_prompt=fieldsat.prompt(SYSTEM_PROMPT),
        middleware=[RequestRouter(route_classifier), *guardrails, remember_the_farm],
        state_schema=AgriVibeState,
        context_schema=FarmerContext,
        checkpointer=checkpointer,
        store=store,
        name="orchestrator",
    )
