  
# AgriVibe extension design

## Problems
Case 1: Ask First
Farmers often ask a question before giving enough information to answer it safely. For example, “Should I spray SL-PADDY-MINNERIYA?” names a field but not what the farmer wants to spray for. AgriVibe should ask for the missing purpose before asking a specialist to recommend an action.

Case 2:  The Fifth Specialist
The existing field and knowledge specialists also did not cover rice market questions. Farmers need current or recorded market-price information, government-guaranteed prices, and help relating those findings to field conditions such as rain. 
For Example,  Farmers ask "Should I sell my rice now or wait?" and no agent can see market prices.



## Design

### Case 1: Ask-first request routing

#### What the classifier determines

Before tool selection, the `RequestRouter` asks for a structured classification of the latest request. The classifier returns four pieces of information:

| Field | Meaning in the router | Example |
|---|---|---|
| `question_type` | `decision` (whether to take an action), `field_state` (condition of a field), or `knowledge` (facts or guidance). | “Should I spray?” is a decision; “Is my field stressed?” is field state. |
| `field_known` | An exact field ID is in the request, or the thread already has a saved field. | `SL-PADDY-MINNERIYA` is an exact ID; a saved field also counts. |
| `field_name_given` | The farmer named a field or location but did not provide an exact ID. This does not claim the name is registered. | “Atlantis” is a name; “my field” without a name is not. |
| `purpose_known` | For a decision, the requested action or purpose is clear. | Fertilising is a purpose; “spray” without saying what to spray for is not. |

#### How the first tool is chosen

| Classifier result | First tool | What happens next |
|---|---|---|
| A field name was given but no known field ID is available | `list_fields` | The orchestrator resolves the name against the farmer's available fields. |
| No field is known and no named field needs resolving | `request_clarification` | Ask which field the farmer means. |
| A decision has a known field but no clear purpose | `request_clarification` | Ask what action or spray purpose the farmer means. |
| Required details are known | `save_requirements` | Save field, crop, problem, and timeframe before selecting specialists. |
| The request is a knowledge question | No forced first tool | Continue normal tool selection; knowledge questions need no field or purpose. |

After the first tool result, the orchestrator continues with its normal tool-selection flow. A clarification ends that turn before a specialist runs. The `/chat` response uses `status: "needs_clarification"` when `request_clarification` was called and includes the `thread_id`. The checkpointer carries the thread's messages and saved requirements into the farmer's reply, so the router can use information already provided instead of asking for it again. The system prompt limits clarification to one question per turn and no more than two clarification turns in a row. If classification raises an error, the middleware logs it and falls back to ordinary orchestrator selection.

### Case 2: Market Specialist

#### Data and tool path

Market MCP reads market and guaranteed-price columns from `market-mcp/data/market_prices.csv`. It exposes `search_market_prices_by_variety_and_week` and `get_guaranteed_price`. At backend startup, AgriVibe loads the MCP server's tools and instructions, then builds the Market Agent. The orchestrator sees that agent through the `ask_market_agent` tool.

#### How market questions flow

| Farmer's request | Specialist calls | Response path |
|---|---|---|
| Market price or guaranteed-price lookup | Market Agent | Return the market finding to the farmer. |
| Sell-now-or-wait decision | Market Agent and Weather Agent | Save both findings, then ask the Advisory Agent for one recommendation. |
| Another kind of question | Existing specialist routing | Continue through the existing knowledge, field, or weather paths. |

The orchestrator's specialist instructions guide this routing; the model selects the tools after the request router handles missing details. The Market Agent's result is saved in `findings`, so the Advisory Agent can use it with weather or other evidence. If the backend cannot connect to Market MCP during startup, it can build without the Market Agent; market requests then report that price information is unavailable rather than inventing a price. Docker Compose separately waits for Market MCP to become healthy before it starts the backend.

## Where it plugs into AgriVibe

The farmer uses the existing Gradio UI. The UI sends chat turns to the FastAPI `POST /chat` endpoint. `ChatService` invokes the orchestrator, where the request-routing middleware runs before specialist selection. The market extension follows the same specialist-tool boundary as the existing weather, field-context, and knowledge agents.

| Extension part | Code location | Responsibility |
|---|---|---|
| Request classification and first-tool routing | [`backend/src/agrivibe/agents/orchestrator/agent.py`](../backend/src/agrivibe/agents/orchestrator/agent.py) | Classify missing information and constrain the first tool choice. |
| Clarification and saved request details | [`backend/src/agrivibe/agents/orchestrator/tools.py`](../backend/src/agrivibe/agents/orchestrator/tools.py) | Ask one follow-up question or save field, problem, and timeframe. |
| Market MCP connection and server tools | [`market-mcp/`](../market-mcp/) and [`backend/src/agrivibe/core/mcp.py`](../backend/src/agrivibe/core/mcp.py) | Serve and load the market tool interface over MCP. |
| Market Agent | [`backend/src/agrivibe/agents/market/agent.py`](../backend/src/agrivibe/agents/market/agent.py) | Call market-price and guaranteed-price tools and summarize their results. |
| Specialist wrappers and findings | [`backend/src/agrivibe/agents/orchestrator/tools.py`](../backend/src/agrivibe/agents/orchestrator/tools.py) | Expose the Market Agent to the orchestrator and make its result available to the final decision. |
| Startup wiring | [`backend/src/agrivibe/dependencies.py`](../backend/src/agrivibe/dependencies.py) and [`backend/src/agrivibe/main.py`](../backend/src/agrivibe/main.py) | Load MCP services and assemble the chat service and agents. |

## Architecture

```mermaid
flowchart TD
    Farmer --> UI[Gradio frontend]
    UI --> API[FastAPI POST /chat]
    API --> Chat[ChatService]
    Chat --> Router[Orchestrator + RequestRouter]
    Router -->|field or purpose missing| Clarify[request_clarification]
    Clarify --> Farmer
    Router -->|field name needs resolving| Fields[list_fields]
    Router -->|details sufficient| Save[save_requirements]
    Save --> Orchestrator[Orchestrator selects specialists]

    Orchestrator --> Weather[Weather Agent]
    Orchestrator --> Context[Farm Context Agent]
    Orchestrator --> Knowledge[Knowledge Agent]
    Orchestrator --> Market[Market Agent]
    Weather --> FieldSat[FieldSat MCP]
    Context --> FieldSat
    Knowledge --> Pinecone[(Pinecone knowledge index)]
    Market --> MarketMCP[Market MCP]
    MarketMCP --> Prices[CSV: market-mcp/data/market_prices.csv<br/>market and guaranteed prices]

    Weather --> Findings[Specialist findings]
    Context --> Findings
    Knowledge --> Findings
    Market --> Findings
    Findings --> Advisory[Advisory Agent]
    Advisory --> API
    API --> UI
    UI --> Farmer
```

The router constrains the initial interaction when details are missing. With sufficient details, the orchestrator can call the relevant specialists; the Advisory Agent uses their findings when a recommendation is needed. Market and FieldSat services are separate MCP servers, while the orchestrator sees their specialist wrappers as tools.

## Alternatives considered

| Alternative | Why this design was chosen | Trade-off |
|---|---|---|
| **Market data source:** the bundled CSV versus an official live market API or regularly updated feed. | The bundled CSV is easy to version and gives predictable data for demos and evals. | The current CSV is illustrative, not live. An official feed could provide fresher prices, but adds a provider dependency and its availability and access requirements. |
| **Market data storage:** CSV versus a relational database. | The current dataset is small and read-only, so a CSV is simple to inspect and ship with Market MCP. | A database would better support frequent updates, history, and validation, but requires database infrastructure and operations. A database alone would not make the prices live. |
| **Market lookup method:** structured variety/week lookup versus RAG over market documents. | Market prices are exact numeric values keyed by variety and week, so structured lookup is easier to verify and less likely to return an approximate match. | RAG could retrieve details from unstructured market reports, but is less dependable for exact numeric price lookups. |
| **Ask-first routing:** deterministic rules, a structured model classifier, or relying only on the main agent prompt. | The classifier and middleware make the first action explicit for known missing-field and missing-purpose cases while handling varied wording better than a small fixed rule set. | Rules are cheaper and predictable but brittle across phrasing. The classifier adds a model call and can misclassify; prompt-only routing uses fewer calls but gives less explicit control over the first action. |

## Trade-offs

- The router makes missing required details less dependent on free-form model tool selection, but classification adds latency and an extra model call.
- The Market Agent has focused instructions and tools, while the Advisory Agent can combine its finding with weather evidence. This separation adds orchestration steps and can produce differing recommendations when the evidence does not force one decision.
- Market MCP is independently deployable and can be unavailable without preventing the backend code from starting. In that case, market answers are unavailable. The deployment environment still needs to configure the MCP container and its health behavior consistently with the intended availability policy.

## Known limitation

Market MCP can only answer from the market data it has. It cannot supply an unavailable future-week quote or a reliable future price forecast. The Market Agent should say the quote is unavailable instead of estimating it; the farmer may need to check again when a new market quote is available.
