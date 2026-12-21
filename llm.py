"""The only module that knows about Anthropic: model factory, tool budget, prompts, usage/cost.

Nodes ask for a model by ID and get back a LangChain chat model; if the provider
or pricing changes, this is the one file to edit.
"""
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents.middleware import AgentMiddleware, ModelRequest
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage

from schemas import Usage

load_dotenv()

PROMPTS_DIR = Path(__file__).parent / "prompts"

# USD per million tokens: (input, output). Cache reads bill at 0.1x input,
# cache writes at 1.25x input (5-minute TTL) or 2x (1-hour TTL).
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-4-5-20251001": (1.00, 5.00),
}
# Haiku 4.5 predates the `effort` parameter and rejects it.
SUPPORTS_EFFORT = {"claude-opus-5-5", "claude-sonnet-5-5"}
# Anthropic's server-side web search (runs on their side, billed $10 per 1,000 searches on top of
# tokens). Its answers come back as text blocks carrying `citations`; only the eval baseline uses it.
# The basic variant on purpose: the 20260209 one filters results in code execution, so the model
# never sees them as citable sources and answers with markdown links and no `citations`.
WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search"}


def chat_model(model: str, effort: str | None = None, max_tokens: int = 16_000) -> ChatAnthropic:
    """Build a ChatAnthropic client. Fails fast on models we can't price."""
    if model not in PRICES:
        raise ValueError(f"No price for {model!r}; add it to llm.PRICES")
    kwargs = {}
    if effort and model in SUPPORTS_EFFORT:
        kwargs["output_config"] = {"effort": effort}
    # max_tokens covers thinking too, so leave generous headroom. The SDK's default 10-minute read
    # timeout let one dropped connection stall an ablation sweep for 30+ minutes (x 3 retries);
    # our slowest calls (the full-page judge on ~70K tokens) take a minute or two.
    return ChatAnthropic(model=model, max_tokens=max_tokens, max_retries=3, default_request_timeout=300, **kwargs)


class AnswerWhenBudgetSpent(AgentMiddleware):
    """Once max_tool_calls tool calls have run, forbid tool use so the next model call must answer.

    ToolCallLimitMiddleware only answers over-budget calls with an error, and a model
    still hunting for something (e.g. a claim the page doesn't make) can keep retrying
    until the model-call limit ends the run with no structured answer. tool_choice none
    rather than dropping the tools: the API rejects tool results in a request that
    defines no tools. It goes in model_settings because the agent ignores
    request.tool_choice under ProviderStrategy.
    """

    def __init__(self, max_tool_calls: int):
        super().__init__()
        self.max_tool_calls = max_tool_calls

    def wrap_model_call(self, request: ModelRequest, handler):
        used = sum(isinstance(m, ToolMessage) for m in request.messages)
        if used >= self.max_tool_calls:
            request = request.override(model_settings={**request.model_settings, "tool_choice": {"type": "none"}})
        return handler(request)


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text()


def cached_system(text: str) -> SystemMessage:
    """A system prompt marked as a cache breakpoint, for single-call nodes (planner, writer, audit).

    Agent loops get this from AnthropicPromptCachingMiddleware instead. The 1-hour TTL is because
    these nodes run about once per run, so the next call with the same prompt is usually more than
    5 minutes away. Prefixes under the model's minimum (512 tokens on Sonnet 5.5, 4096 on Haiku 4.5)
    silently aren't cached, at no extra cost.
    """
    return SystemMessage([{"type": "text", "text": text, "cache_control": {"type": "ephemeral", "ttl": "1h"}}])


def usage_from(messages: BaseMessage | list[BaseMessage]) -> Usage:
    """Sum token usage and cost over one AIMessage or a whole agent transcript."""
    if isinstance(messages, BaseMessage):
        messages = [messages]
    total = Usage()
    for m in messages:
        if isinstance(m, AIMessage) and m.usage_metadata:
            total += _message_usage(m)
    return total


def _message_usage(m: AIMessage) -> Usage:
    meta = m.usage_metadata
    details = meta.get("input_token_details") or {}
    cache_read = details.get("cache_read") or 0
    # when the API breaks writes down by TTL, LangChain zeroes cache_creation and
    # reports them under these keys instead
    write_5m = (details.get("cache_creation") or 0) + (details.get("ephemeral_5m_input_tokens") or 0)
    write_1h = details.get("ephemeral_1h_input_tokens") or 0
    # LangChain's input_tokens already includes cached tokens; split them back out
    fresh = meta["input_tokens"] - cache_read - write_5m - write_1h

    model = m.response_metadata.get("model_name", "")
    in_price, out_price = PRICES.get(model, (0.0, 0.0))
    cost = (
        fresh * in_price
        + cache_read * in_price * 0.1
        + write_5m * in_price * 1.25
        + write_1h * in_price * 2.0
        + meta["output_tokens"] * out_price
    ) / 1_000_000
    return Usage(input_tokens=meta["input_tokens"], output_tokens=meta["output_tokens"], cost_usd=cost,
                 cache_read_tokens=cache_read)
