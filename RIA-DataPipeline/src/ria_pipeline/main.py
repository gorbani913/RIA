"""Process liveness only; business APIs are implemented in later milestones."""

from fastapi import FastAPI
from pydantic import BaseModel

from ria_pipeline.research_api import router

app = FastAPI(title="RIA Market Data", version="0.1.0", docs_url=None, redoc_url=None)
app.include_router(router)


class Health(BaseModel):
    status: str
    service: str
    check: str


@app.get("/health/live", response_model=Health)
def live() -> Health:
    return Health(status="ok", service="ria-pipeline", check="process-liveness")
