from pydantic import BaseModel, Field, field_validator
from planner.timeutils import to_minutes


def _to_min(value):
    """Accept 'HH:MM' strings or integer minutes."""
    return to_minutes(value) if isinstance(value, str) else value


class Venue(BaseModel):
    id: str
    name: str
    type: str                                   # "bookstore" or "cafe"
    lat: float = 0.0
    lon: float = 0.0
    hours: dict[str, list[tuple[int, int]]]     # day -> [(open, close)] in minutes
    price_level: int = 0
    est_cost: float = 0.0
    diet: dict[str, bool | None] = Field(default_factory=dict)
    indie: bool = False
    source: str = ""

    @field_validator("hours", mode="before")
    @classmethod
    def convert_hours(cls, value):
        return {
            day: [(_to_min(a), _to_min(b)) for a, b in intervals]
            for day, intervals in value.items()
        }

    @field_validator("diet", mode="before")
    @classmethod
    def default_diet(cls, value):
        return value if value is not None else {}


class Stop(BaseModel):
    venue_id: str
    arrive: int
    depart: int

    @field_validator("arrive", "depart", mode="before")
    @classmethod
    def convert_time(cls, value):
        return _to_min(value)


class Plan(BaseModel):
    stops: list[Stop]


class UserConstraints(BaseModel):
    day: str
    region: str = ""
    num_bookstores: int = 0
    num_cafes: int = 0
    budget: float
    start_after: int
    end_by: int
    min_visit: dict[str, int] = Field(
        default_factory=lambda: {"bookstore": 30, "cafe": 30}
    )
    diet: list[str] = Field(default_factory=list)
    mode: str = "driving"

    @field_validator("start_after", "end_by", mode="before")
    @classmethod
    def convert_time(cls, value):
        return _to_min(value)
