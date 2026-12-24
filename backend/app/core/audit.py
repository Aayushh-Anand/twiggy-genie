
import json
import logging

from datetime import datetime, timezone


logger = logging.getLogger("twiggy.security")


def audit_event(
    event: str,
    *,
    user_id=None,
    outcome: str = "denied",
    reason: str | None = None,
):
    record = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "event": event,
        "user_id": (
            str(user_id)
            if user_id is not None
            else None
        ),
        "outcome": outcome,
        "reason": reason,
    }

    message = json.dumps(record)

    if outcome == "denied":
        logger.warning(message)
    else:
        logger.info(message)
