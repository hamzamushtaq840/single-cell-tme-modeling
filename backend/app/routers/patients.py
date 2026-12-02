from fastapi import APIRouter, HTTPException
from app.ode.model import DEFAULT_ODE_PARAMS, simulate_trajectory
from app.schemas import PatientAnalysisResponse, SimulationRequest, SimulationResponse
from app.services.data_store import store

router = APIRouter(prefix="/patients", tags=["Patients & ODE Digital Twin"])


@router.get("/{patient_id}/analysis", response_model=PatientAnalysisResponse)
def get_patient_analysis(patient_id: str):
    row = store.get_patient_row(patient_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Patient '{patient_id}' not found")

    summary = store.build_patient_summary(row)
    ode_cal = store.ode_calibrations.get(patient_id, {})

    return {
        "patient_id": summary["patient_id"],
        "BC_type": summary["BC_type"],
        "true_label": summary["true_label"],
        "pre_composition": summary["pre_composition"],
        "on_composition": summary["on_composition"],
        "ode_calibration": ode_cal,
        "patient_umap_cells": store.get_patient_umap_cells(patient_id),
    }


@router.post("/{patient_id}/simulate-ode", response_model=SimulationResponse)
def simulate_patient_ode(patient_id: str, params: SimulationRequest):
    ode_cal = store.ode_calibrations.get(patient_id)
    if ode_cal is None:
        raise HTTPException(status_code=404, detail=f"ODE calibration for '{patient_id}' not found")

    init_state = ode_cal.get("initial_state", {})
    c0 = float(init_state.get("C0", 0.30))
    t0 = float(init_state.get("T0", 0.25))
    calibrated_k_exp = float(ode_cal.get("calibrated_k_exp", DEFAULT_ODE_PARAMS["k_exp"]))
    effective_k_exp = calibrated_k_exp * params.k_exp_multiplier

    ode_params = {
        **DEFAULT_ODE_PARAMS,
        "k_exp": effective_k_exp,
        "k_kill": params.tcell_kill_rate,
        "fibroblast_barrier": params.fibroblast_barrier,
    }

    sim_traj = simulate_trajectory(
        c0=c0,
        t0=t0,
        params=ode_params,
        dose_amount=params.dose_amount,
        dosing_interval_days=params.dosing_interval_days,
        t_end=60.0,
        n_points=121,
    )

    return {
        "patient_id": patient_id,
        "applied_sliders": params,
        "calibrated_k_exp": calibrated_k_exp,
        "effective_k_exp": round(effective_k_exp, 6),
        "baseline_trajectory": ode_cal.get("trajectory_60d", {}),
        "simulated_trajectory": sim_traj,
    }