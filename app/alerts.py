"""One alert channel: post a short message to a Slack- or Discord-style incoming webhook.

Best effort by design: an alert that can't be delivered is logged, never raised, so a broken
webhook can't fail the work it reports on.
"""

import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)


def alert(text: str) -> None:
    url = get_settings().alert_webhook_url
    if not url:
        return
    try:
        # Slack reads "text", Discord reads "content"; each ignores the other.
        httpx.post(url, json={"text": text, "content": text}, timeout=5).raise_for_status()
    except httpx.HTTPError as e:
        log.warning("alert not delivered: %s", e)
