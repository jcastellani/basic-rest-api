from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, Field, PlainSerializer

# Largest value an INTEGER column holds in Postgres.
MAX_INT = 2**31 - 1

# Matches the Numeric(10, 2) money columns. Exact in Python and the database; sent as a JSON
# number, which represents any two-decimal value of this size exactly.
Money = Annotated[
    Decimal,
    Field(max_digits=10, decimal_places=2, allow_inf_nan=False),
    PlainSerializer(float, return_type=float, when_used="json"),
]

# Ids start at 1, so anything lower is rejected before it reaches the database.
Id = Annotated[int, Field(gt=0, le=MAX_INT)]


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


# A timezone is required, so a time can't be misread; it's then stored as UTC.
UTCDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
