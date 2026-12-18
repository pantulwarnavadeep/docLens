"""Pull a JSON object out of a model's reply.

Models without schema-constrained decoding sometimes wrap JSON in a code fence
or add a reasoning block first. This takes the first complete top-level object;
validation of its shape happens afterwards, in the caller.
"""

import json
import re
from typing import Any

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class NotJson(ValueError):
    pass


def parse_object(text: str) -> dict[str, Any]:
    cleaned = _THINK.sub("", text).strip()
    decoder = json.JSONDecoder()
    for start in (i for i, ch in enumerate(cleaned) if ch == "{"):
        try:
            value, _ = decoder.raw_decode(cleaned, start)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise NotJson("the reply holds no JSON object")
