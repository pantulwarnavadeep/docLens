"""Claude behind the JsonGenerator interface.

The SDK reads credentials from the backend's environment (ANTHROPIC_API_KEY or an
`ant auth login` profile); nothing here sends them anywhere else.
"""

from typing import Literal

import anthropic

from doclens.interfaces import JsonReply, Usage

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
Effort = Literal["low", "medium", "high", "xhigh", "max"]

# US dollars per million tokens, from the published price list (December 2026).
PRICES = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}


def cost(model: str, usage: Usage) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (
        usage.input_tokens * price["input"]
        + usage.output_tokens * price["output"]
        + usage.cache_write_tokens * price["cache_write"]
        + usage.cache_read_tokens * price["cache_read"]
    ) / 1_000_000


class ClaudeJson:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic | None = None,
        *,
        model: str = MODEL,
        effort: Effort = "medium",
        max_tokens: int = 32_000,
        cache_document: bool = False,
    ) -> None:
        self._client = client or anthropic.AsyncAnthropic(max_retries=4)
        self.model = model
        self._effort: Effort = effort
        self._max_tokens = max_tokens
        self._cache_document = cache_document
        self.name = f"{model}@{effort}"

    async def generate(
        self, *, system: str, document: str, instruction: str, schema: dict
    ) -> JsonReply:
        # Streaming avoids HTTP timeouts on long replies; thinking counts toward max_tokens.
        document_block: dict = {"type": "text", "text": document}
        if self._cache_document:
            # Worth it only when the same document is sent again: a cache write costs 1.25x.
            document_block["cache_control"] = {"type": "ephemeral"}
        async with self._client.beta.messages.stream(
            model=self.model,
            max_tokens=self._max_tokens,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=system,
            output_config={
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            messages=[
                {
                    "role": "user",
                    "content": [document_block, {"type": "text", "text": instruction}],
                }
            ],
        ) as stream:
            message = await stream.get_final_message()
        text = "".join(block.text for block in message.content if block.type == "text")
        usage = message.usage
        return JsonReply(
            text=text,
            stop_reason=message.stop_reason or "",
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_input_tokens or 0,
                cache_write_tokens=usage.cache_creation_input_tokens or 0,
            ),
        )
