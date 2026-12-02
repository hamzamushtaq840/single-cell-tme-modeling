from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import cohort, patients

app = FastAPI(
    title="Single-Cell TME & Mechanistic Tumor-Immune ODE API",
    description="Integrates single-cell ML responder prediction with a calibrated 3-state tumor-immune ODE engine.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(cohort.router)
app.include_router(patients.router)


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok"}