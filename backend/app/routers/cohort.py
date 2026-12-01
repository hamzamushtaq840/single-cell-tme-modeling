from fastapi import APIRouter
from app.schemas import CohortOverviewResponse
from app.services.data_store import store

router = APIRouter(prefix="/cohort", tags=["Cohort"])


@router.get("/overview", response_model=CohortOverviewResponse)
def get_cohort_overview():
    patients = [
        store.build_patient_summary(row)
        for _, row in store.patient_df.iterrows()
    ]
    return {
        "total_patients": len(patients),
        "cv_metrics": store.cv_metrics,
        "patients": patients,
        "single_cell_atlas": store.get_sampled_atlas(max_cells=1500),
    }