"""Stable one-button context binding for on-demand D01 and D18 guidance.

No session store. An old Telegram repeat/decision button belongs to exactly
one operator, battery ID and immutable registered battery snapshot.
"""
from __future__ import annotations

from hashlib import sha256


def d01_context_token(*,user_id:int,battery_id:str,
                      registry_snapshot:str)->str:
    if (type(user_id) is not int or user_id<=0
            or type(battery_id) is not str or not battery_id.strip()
            or type(registry_snapshot) is not str
            or not registry_snapshot.strip()):
        raise ValueError("actual Telegram user and selected battery required")
    return sha256(
        f"{user_id}\x00{battery_id}\x00{registry_snapshot}".encode(
            "utf-8")).hexdigest()[:20]


def d01_battery_token(battery_id:str)->str:
    """Bind the INITIAL menu button to the original selected battery ID.

    The subsequent D01 repeat/decision buttons additionally bind the exact
    immutable registry snapshot and requesting Telegram operator.
    """
    if type(battery_id) is not str or not battery_id.strip():
        raise ValueError("selected battery identity required")
    return sha256(battery_id.encode("utf-8")).hexdigest()[:16]


__all__=["d01_context_token","d01_battery_token"]
