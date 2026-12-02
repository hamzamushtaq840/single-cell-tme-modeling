import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from app.config import ODE_CALIBRATIONS_PATH, PATIENT_MASTER_PATH
from app.ode.model import DEFAULT_ODE_PARAMS, simulate_trajectory


def extract_patient_targets(row, cohort_df):
    c0 = float(np.clip(row["Cancer_cell_Pre"], 1e-4, 0.95))
    t0 = float(np.clip(row["T_cell_Pre"], 1e-4, 0.95))

    c_on = float(np.clip(row["Cancer_cell_On"], 0.0, 0.95))
    t_on = float(np.clip(row["T_cell_On"], 0.0, 0.95))

    fib_pre = float(row["Fibroblast_Pre"]) if pd.notna(row.get("Fibroblast_Pre")) else 0.0
    barrier = float(np.clip(fib_pre, 0.0, 0.6))

    # Derive patient-specific k_kill from baseline cytolytic markers (GZMB + IFNG)
    cytolytic_scores = []
    for col in ["gene_GZMB_Pre", "gene_IFNG_Pre"]:
        if col in cohort_df.columns and pd.notna(row.get(col)):
            col_min = float(cohort_df[col].min())
            col_max = float(cohort_df[col].max())
            span = (col_max - col_min) or 1.0
            norm_val = (float(row[col]) - col_min) / span
            cytolytic_scores.append(norm_val)

    cytolytic_idx = float(np.mean(cytolytic_scores)) if cytolytic_scores else 0.5
    # Map [0, 1] cytolytic score to realistic lysis rate range [0.10, 0.50] day^-1
    patient_k_kill = float(np.clip(0.10 + 0.40 * cytolytic_idx, 0.10, 0.50))

    return {
        "c0": c0,
        "t0": t0,
        "c_on": c_on,
        "t_on": t_on,
        "fibroblast_barrier": round(barrier, 4),
        "k_kill": round(patient_k_kill, 4),
    }


def fit_patient_k_exp(
    targets,
    biopsy_day=12.0,
    cancer_weight=0.5,
    k_exp_bounds=(0.0, 3.0),
):
    c0 = targets["c0"]
    t0 = targets["t0"]
    c_obs = targets["c_on"]
    t_obs = targets["t_on"]
    barrier = targets["fibroblast_barrier"]
    k_kill = targets["k_kill"]

    def objective(k_exp_val):
        params = {
            **DEFAULT_ODE_PARAMS,
            "k_exp": float(k_exp_val),
            "k_kill": k_kill,
            "fibroblast_barrier": barrier,
        }
        sim = simulate_trajectory(
            c0=c0,
            t0=t0,
            params=params,
            t_end=float(biopsy_day),
            n_points=2,
        )
        c_sim = sim["C"][-1]
        t_sim = sim["T"][-1]

        t_err = (t_sim - t_obs) ** 2
        c_err = (c_sim - c_obs) ** 2
        return float(t_err + cancer_weight * c_err)

    opt = minimize_scalar(
        objective,
        bounds=k_exp_bounds,
        method="bounded",
        options={"xatol": 1e-4},
    )

    best_k_exp = float(opt.x)
    best_loss = float(opt.fun)

    calibrated_params = {
        **DEFAULT_ODE_PARAMS,
        "k_exp": round(best_k_exp, 5),
        "k_kill": k_kill,
        "fibroblast_barrier": barrier,
    }
    trajectory_60d = simulate_trajectory(
        c0=c0,
        t0=t0,
        params=calibrated_params,
        t_end=60.0,
        n_points=121,
    )

    day12_idx = int(round(biopsy_day / 0.5))
    c_sim_12 = trajectory_60d["C"][day12_idx]
    t_sim_12 = trajectory_60d["T"][day12_idx]

    return {
        "calibrated_k_exp": round(best_k_exp, 5),
        "fit_mse": round(best_loss, 6),
        "day12_comparison": {
            "C_obs": round(c_obs, 4),
            "C_sim": round(c_sim_12, 4),
            "T_obs": round(t_obs, 4),
            "T_sim": round(t_sim_12, 4),
        },
        "trajectory_60d": trajectory_60d,
    }


def calibrate_cohort(
    master_path=PATIENT_MASTER_PATH,
    output_path=ODE_CALIBRATIONS_PATH,
):
    df = pd.read_csv(master_path)
    calibrations = {}

    for _, row in df.iterrows():
        pid = str(row["patient_id"])
        raw_label = str(row["expansion"]).strip() if pd.notna(row["expansion"]) else "Unlabeled"
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"

        targets = extract_patient_targets(row, df)
        fit_res = fit_patient_k_exp(targets)

        calibrations[pid] = {
            "patient_id": pid,
            "BC_type": bc_type,
            "expansion_label": raw_label,
            "initial_state": {
                "C0": round(targets["c0"], 4),
                "T0": round(targets["t0"], 4),
                "fibroblast_barrier": targets["fibroblast_barrier"],
                "k_kill": targets["k_kill"],
            },
            **fit_res,
        }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(calibrations, f, indent=2)

    return calibrations