from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from basic_rest_api.customer.router import router as customer_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield


app = FastAPI(title="Basic REST API", version="0.1.0", lifespan=lifespan)
app.include_router(customer_router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
