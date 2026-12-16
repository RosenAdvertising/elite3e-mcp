"""Local review of a single tenant-defined pending timecard."""

from __future__ import annotations

import json
import math
from decimal import Decimal, InvalidOperation
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

# Templates vary by tenant. Check recognizable fields when supplied without
# imposing one firm's field names on another firm's dataCollection.
_BILLING_FIELDS = {
    "hours",
    "workhours",
    "billhours",
    "actualhours",
    "chargehours",
    "rate",
    "hourlyrate",
    "workrate",
    "billrate",
    "chargerate",
    "amount",
    "workamount",
    "billamount",
    "chargeamount",
    "totalamount",
}
_TIMECARD_IDS = {
    "id",
    "pendingtimecardid",
    "timecardpendingid",
    "timependindex",
    "timecardid",
}
_IDENTIFIERS = _TIMECARD_IDS | {
    "timekeeper",
    "timekeepernumber",
    "timekeeperid",
    "matter",
    "matternumber",
    "matterid",
    "workdate",
}
_ENTRY_LISTS = {"rows", "timecards", "records", "entries"}
_NONFINITE_STRINGS = {"nan", "inf", "-inf", "infinity", "-infinity"}


def _billing_value(value: Any) -> str:
    """Keep the decimal digits of JSON numbers and the scale of decimal strings."""
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value)
        try:
            number = Decimal(text)
        except InvalidOperation:
            pass
        else:
            if number.is_finite() and "_" not in text:
                return format(number, "f") if isinstance(value, float) else text.strip()
    raise ToolError("VALIDATION_ERROR: Invalid hours, rate or amount. Supply a finite number.")


def review_timecard(data: dict[str, Any], *, create: bool, confirm: bool) -> dict[str, Any] | None:
    """Validate before both preview and submission. Never call the tenant here."""
    if not isinstance(confirm, bool):
        raise ToolError("VALIDATION_ERROR: Invalid confirm. Supply a JSON boolean.")

    details: list[str] = []
    has_value = False
    has_timecard_id = False

    def inspect_value(value: Any, field: str = "") -> None:
        nonlocal has_value, has_timecard_id
        key = field.strip().casefold().replace("_", "")
        if key in _BILLING_FIELDS:
            details.append(f"{field}={_billing_value(value)}")
        elif key in _IDENTIFIERS or key == "narrative":
            numeric_id = key in _IDENTIFIERS and type(value) is int
            if not numeric_id and not (isinstance(value, str) and value.strip()):
                raise ToolError(
                    "VALIDATION_ERROR: Empty or invalid timecard field. "
                    "Check identifiers, work date and narrative."
                )
            if key in _IDENTIFIERS:
                details.append(f"{field}={json.dumps(value, ensure_ascii=False)}")
                if key in _TIMECARD_IDS:
                    has_timecard_id = True
        elif key in _ENTRY_LISTS and not (
            isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict) and value[0]
        ):
            raise ToolError("VALIDATION_ERROR: Invalid entry list. Supply one populated timecard.")
        if isinstance(value, dict):
            for name, child in value.items():
                if not isinstance(name, str) or not name.strip():
                    raise ToolError("VALIDATION_ERROR: Blank field name. Check the template.")
                inspect_value(child, name)
        elif isinstance(value, list):
            if sum(isinstance(item, dict) for item in value) > 1:
                raise ToolError("VALIDATION_ERROR: Multiple entries. Supply one pending timecard.")
            for item in value:
                inspect_value(item)
        elif (isinstance(value, float) and not math.isfinite(value)) or (
            isinstance(value, str) and value.strip().casefold() in _NONFINITE_STRINGS
        ):
            raise ToolError("VALIDATION_ERROR: Invalid number. Supply finite numeric values.")
        elif value is not None and str(value).strip():
            has_value = True

    if isinstance(data, dict):
        inspect_value(data)
    if not has_value:
        raise ToolError("VALIDATION_ERROR: Empty data_collection. Supply one populated timecard.")
    if confirm:
        return None

    if create:
        target = "New pending timecard"
        effect = "Create one unposted time entry."
    elif has_timecard_id:
        target = "Existing pending timecard"
        effect = "Overwrite supplied fields on one unposted time entry."
    else:
        target = "Pending timecard (target ID not verified in recognized fields)"
        effect = "Overwrite supplied fields on target pending timecard"
    return {
        "status": "confirmation_required",
        "action": "create_pending_timecard" if create else "update_pending_timecard",
        "target": ", ".join([target, *details]),
        "effect": effect,
        "reversible": False,
        "retry_with": {"confirm": True},
    }
