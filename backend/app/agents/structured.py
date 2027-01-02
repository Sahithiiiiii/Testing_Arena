"""Shared LangChain helper: structured output with validation retries."""
import os

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, SystemMessage


def build_model(max_tokens: int):
    name = os.getenv("LANGCHAIN_MODEL")  # format: "provider:model-name"
    if not name:
        raise ValueError("LANGCHAIN_MODEL is missing from environment variables")
    return init_chat_model(name, max_tokens=max_tokens, timeout=90, max_retries=2)


async def ask_structured(model, schema, system: str, user: str,
                         context: dict | None = None, max_attempts: int = 3):
    llm = model.with_structured_output(schema, method="function_calling", include_raw=True)
    messages = [SystemMessage(system), HumanMessage(user)]
    last_error = None

    for _ in range(max_attempts):
        result = await llm.ainvoke(messages)  # API errors are raised as they are
        parsed = result["parsed"]
        if parsed is None:
            last_error = result["parsing_error"] or "No structured output returned"
        else:
            try:
                return schema.model_validate(parsed.model_dump(), context=context)
            except ValueError as error:
                last_error = error
        messages.append(HumanMessage(f"Your last answer was invalid: {last_error}\nTry again."))

    raise RuntimeError(f"No valid output after {max_attempts} attempts: {last_error}")