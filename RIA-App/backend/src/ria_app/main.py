"""Liveness only: no business data, authentication or tenancy implemented yet."""

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="RIA Adviser Application", version="0.1.0", docs_url=None, redoc_url=None)


class Health(BaseModel):
    status: str
    service: str
    check: str


@app.get("/health/live", response_model=Health)
def live() -> Health:
    return Health(status="ok", service="ria-app", check="process-liveness")
