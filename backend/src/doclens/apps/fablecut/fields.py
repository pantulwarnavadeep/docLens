"""FableCut's Inspector fields carry the name of the clip value they set, as `data-k`.

The agent docs speak of those values by name (`props.speed`), the window by label
(Speed), so a control's description gets the name to join the two.
"""

import re

from doclens.core.uigraph.model import Control

_KEY = re.compile(r'\[data-k="([A-Za-z][\w-]*)"\]')


def value_of(control: Control) -> str | None:
    """`sets the clip value "speed"` for the Speed slider; None for other controls."""
    for locator in control.saved.get("locators", []):
        if locator.get("by") == "css" and (found := _KEY.search(locator.get("value", ""))):
            return f'sets the clip value "{found.group(1)}"'
    return None
