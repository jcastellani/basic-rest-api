import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from basic_rest_api.customer.router import router as customer_router
from basic_rest_api.order.router import router as order_router
from basic_rest_api.product.router import router as product_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield


app = FastAPI(title="Basic REST API", version="0.1.0", lifespan=lifespan)
app.include_router(customer_router)
app.include_router(product_router)
app.include_router(order_router)


def _json_safe(value: Any) -> Any:
    # JSON has no Infinity or NaN, so report a rejected non-finite number as a string.
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Same body as FastAPI's default handler, which fails with a 500 when the input it echoes
    # back contains Infinity or NaN.
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": _json_safe(jsonable_encoder(exc.errors()))},
    )


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
