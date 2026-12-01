from fastapi import APIRouter, HTTPException
from app.ode.model import DEFAULT_ODE_PARAMS, simulate_trajectory
from app.schemas import (
    PatientAnalysisResponse,
    SimulationRequest,
    SimulationResponse,
)
from app.services.data_store import store

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get("/{patient_id}/analysis", response_model=PatientAnalysisResponse)
def get_patient_analysis(patient_id: str):
    row = store.get_patient_row(patient_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Patient '{patient_id}' not found")

    summary = store.build_patient_summary(row)
    _, model_probs, _ = store._extract_ml_info(patient_id, summary["true_label"])
    ode_cal = store.ode_calibrations.get(patient_id, {})

    return {
        "patient_id": summary["patient_id"],
        "BC_type": summary["BC_type"],
        "true_label": summary["true_label"],
        "predicted_label": summary["predicted_label"],
        "responder_probability": summary["responder_probability"],
        "model_probabilities": model_probs,
        "pre_composition": summary["pre_composition"],
        "on_composition": summary["on_composition"],
        "shap_drivers": store.get_shap_drivers(patient_id),
        "ode_calibration": ode_cal,
        "patient_umap_cells": store.get_patient_umap_cells(patient_id)
    }


@router.post("/{patient_id}/simulate", response_model=SimulationResponse)
def simulate_patient_intervention(patient_id: str, req: SimulationRequest):
    row = store.get_patient_row(patient_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Patient '{patient_id}' not found")

    ode_cal = store.ode_calibrations.get(patient_id)
    if not ode_cal:
        raise HTTPException(
            status_code=404,
            detail=f"No calibrated ODE parameters found for '{patient_id}'",
        )

    c0 = float(ode_cal["initial_state"]["C0"])
    t0 = float(ode_cal["initial_state"]["T0"])
    base_k_exp = float(ode_cal["calibrated_k_exp"])
    effective_k_exp = round(base_k_exp * float(req.k_exp_multiplier), 5)

    custom_params = {
        **DEFAULT_ODE_PARAMS,
        "k_exp": effective_k_exp,
        "k_kill": float(req.tcell_kill_rate),
        "fibroblast_barrier": float(req.fibroblast_barrier),
    }

    simulated = simulate_trajectory(
        c0=c0,
        t0=t0,
        params=custom_params,
        dose_amount=float(req.dose_amount),
        dosing_interval_days=float(req.dosing_interval_days),
        t_end=60.0,
        n_points=121,
    )

    return {
        "patient_id": patient_id,
        "applied_sliders": req,
        "calibrated_k_exp": base_k_exp,
        "effective_k_exp": effective_k_exp,
        "baseline_trajectory": ode_cal["trajectory_60d"],
        "simulated_trajectory": simulated,
    }