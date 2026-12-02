from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SimulationRequest(BaseModel):
    dose_amount: float = Field(default=1.0, ge=0.0, le=5.0)
    dosing_interval_days: float = Field(default=21.0, ge=3.0, le=60.0)
    tcell_kill_rate: float = Field(default=0.22, ge=0.0, le=2.0)
    fibroblast_barrier: float = Field(default=0.0, ge=0.0, le=0.95)
    k_exp_multiplier: float = Field(default=1.0, ge=0.0, le=5.0)


class PatientSummary(BaseModel):
    patient_id: str
    BC_type: str
    true_label: str
    calibrated_k_exp: Optional[float] = None
    pre_composition: Dict[str, float]
    on_composition: Dict[str, float]


class CohortOverviewResponse(BaseModel):
    total_patients: int
    model_metrics: Dict[str, Dict[str, float]]
    global_shap: Dict[str, List[Dict[str, Any]]]
    patients: List[PatientSummary]
    single_cell_atlas: List[Dict[str, Any]]


class PatientAnalysisResponse(BaseModel):
    patient_id: str
    BC_type: str
    true_label: str
    pre_composition: Dict[str, float]
    on_composition: Dict[str, float]
    ode_calibration: Dict[str, Any]
    patient_umap_cells: List[Dict[str, Any]]


class SimulationResponse(BaseModel):
    patient_id: str
    applied_sliders: SimulationRequest
    calibrated_k_exp: float
    effective_k_exp: float
    baseline_trajectory: Dict[str, Any]
    simulated_trajectory: Dict[str, Any]