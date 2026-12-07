import os
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException

from .config import load_local_env


@dataclass(frozen=True)
class Actor:
    user_id: int


def get_actor() -> Actor:
    load_local_env()
    if os.getenv("DANCEFLOW_ENV") == "development":
        user_id = os.getenv("DANCEFLOW_DEV_USER_ID", "")
        if user_id.isascii() and user_id.isdecimal() and len(user_id) <= 10:
            value = int(user_id)
            if 1 <= value <= 2147483647:
                return Actor(value)
    raise HTTPException(401, "A trusted user identity is required.")


CurrentActor = Annotated[Actor, Depends(get_actor)]
