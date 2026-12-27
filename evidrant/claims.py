"""The only things an agent may assert. No dollar amounts and no code: the ledger measures."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Filter = dict[str, str]


class _Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    title: str = Field(min_length=3, max_length=90)
    reason: str = Field(min_length=3, max_length=400)

    def key(self) -> str:
        raise NotImplementedError


class CalendarClaim(_Claim):
    kind: Literal["calendar"] = "calendar"

    def key(self) -> str:
        return "calendar"


class MissingDaysClaim(_Claim):
    kind: Literal["missing_days"] = "missing_days"

    def key(self) -> str:
        return "missing_days"


class EventClaim(_Claim):
    kind: Literal["event"] = "event"
    dates: tuple[date, ...] = Field(min_length=1, max_length=5)

    def key(self) -> str:
        return "event"


class DriverClaim(_Claim):
    kind: Literal["driver"] = "driver"
    driver: str

    def key(self) -> str:
        return f"driver:{self.driver}"


class PriceClaim(_Claim):
    kind: Literal["price"] = "price"
    mode: Literal["flat", "percent"]
    where: Filter = Field(default_factory=dict)

    def key(self) -> str:
        return "price:" + filter_key(self.where)


class ChargeClaim(_Claim):
    """A fee or surcharge that the data records on its own, included in the amount."""
    kind: Literal["charge"] = "charge"

    def key(self) -> str:
        return "charge"


class VolumeClaim(_Claim):
    kind: Literal["volume"] = "volume"
    where: Filter = Field(default_factory=dict)

    def key(self) -> str:
        return "volume:" + filter_key(self.where)


class EntryExitClaim(_Claim):
    kind: Literal["entry_exit"] = "entry_exit"

    def key(self) -> str:
        return "entry_exit"


Claim = Annotated[
    Union[CalendarClaim, MissingDaysClaim, EventClaim, DriverClaim, PriceClaim, ChargeClaim, VolumeClaim, EntryExitClaim],
    Field(discriminator="kind"),
]
CLAIM = TypeAdapter(Claim)


def filter_key(where: Filter) -> str:
    return "&".join(f"{k}={where[k]}" for k in sorted(where)) or "*"


def parse_claim(data: dict) -> Claim:
    return CLAIM.validate_python(data)
