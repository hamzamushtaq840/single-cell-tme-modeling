from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SimulationRequest(BaseModel):
    dose_amount: float = Field(
        default=1.0,
        ge=0.0,
        le=5.0,
        description="Anti-PD-1 bolus dose amount per infusion",
    )
    dosing_interval_days: float = Field(
        default=21.0,
        ge=3.0,
        le=60.0,
        description="Days between anti-PD-1 infusions (default: 21 days)",
    )
    tcell_kill_rate: float = Field(
        default=0.22,
        ge=0.0,
        le=2.0,
        description="Cytotoxic T-cell killing rate k_kill (1/day)",
    )
    fibroblast_barrier: float = Field(
        default=0.0,
        ge=0.0,
        le=0.95,
        description="Stromal fibroblast exclusion penalty in [0, 0.95]",
    )
    k_exp_multiplier: float = Field(
        default=1.0,
        ge=0.0,
        le=5.0,
        description="Optional multiplier on the patient's calibrated k_exp",
    )


class PatientSummary(BaseModel):
    patient_id: str
    BC_type: str
    true_label: str
    predicted_label: str
    responder_probability: Optional[float] = None
    calibrated_k_exp: Optional[float] = None
    umap_1: Optional[float] = None
    umap_2: Optional[float] = None
    pre_composition: Dict[str, float]
    on_composition: Dict[str, float]


class CohortOverviewResponse(BaseModel):
    total_patients: int
    cv_metrics: Dict[str, Any]
    patients: List[PatientSummary]
    single_cell_atlas: List[Dict[str, Any]]


class PatientAnalysisResponse(BaseModel):
    patient_id: str
    BC_type: str
    true_label: str
    predicted_label: str
    responder_probability: Optional[float] = None
    model_probabilities: Dict[str, float]
    pre_composition: Dict[str, float]
    on_composition: Dict[str, float]
    shap_drivers: List[Dict[str, Any]]
    ode_calibration: Dict[str, Any]


class SimulationResponse(BaseModel):
    patient_id: str
    applied_sliders: SimulationRequest
    calibrated_k_exp: float
    effective_k_exp: float
    baseline_trajectory: Dict[str, Any]
    simulated_trajectory: Dict[str, Any]