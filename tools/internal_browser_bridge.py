"""Small bridge from command handlers to the Qt browser dock."""

from __future__ import annotations

import time
from urllib.parse import quote_plus

from memory.ui_state import update_ui_state


def open_url_in_axel(url: str, *, new: int = 0, click_first_result: bool = False) -> bool:
    """Ask the running HUD to show a URL in its embedded browser."""
    value = str(url or "").strip() or "https://www.google.com/"
    update_ui_state(
        {
            "visible": True,
            "internal_browser_request": {
                "url": value,
                "new": int(new or 0),
                "click_first_result": bool(click_first_result),
                "at": time.time(),
            },
        }
    )
    return True


def google_search_in_axel(query: str) -> bool:
    return open_url_in_axel(
        "https://www.google.com/search?q=" + quote_plus(str(query or "").strip())
    )


def click_internal_browser_item(index: int) -> bool:
    update_ui_state(
        {
            "internal_browser_request": {
                "action": "click_item",
                "index": max(0, int(index or 0)),
                "at": time.time(),
            }
        }
    )
    return True
