"""FastAPI application for the Credit Rating data warehouse."""

import os

from fastapi import FastAPI

from src.api.routes import companies, snapshots, uploads

app = FastAPI(
    title="Credit Rating API",
    description="REST API for credit rating data warehouse "
                "with temporal tracking and version control",
    version="1.0.0",
    root_path=os.getenv("API_ROOT_PATH", ""),
)

app.include_router(companies.router)
app.include_router(snapshots.router)
app.include_router(uploads.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}
