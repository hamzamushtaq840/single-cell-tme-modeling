import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from app.ode.model import DEFAULT_ODE_PARAMS, simulate_trajectory

ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_MASTER_PATH = ROOT_DIR / "data" / "processed" / "patient_master.csv"
DEFAULT_OUTPUT_PATH = ROOT_DIR / "ml" / "artifacts" / "ode_calibrations.json"


# ---------------------------------------------------------------------------
# step 1: extract Pre/On states and baseline fibroblast barrier for one patient
# ---------------------------------------------------------------------------
def extract_patient_targets(row):
    c0 = float(np.clip(row["Cancer_cell_Pre"], 1e-4, 0.95))
    t0 = float(np.clip(row["T_cell_Pre"], 1e-4, 0.95))

    c_on = float(np.clip(row["Cancer_cell_On"], 0.0, 0.95))
    t_on = float(np.clip(row["T_cell_On"], 0.0, 0.95))

    # map baseline fibroblast fraction [0, 1] into a gentle stromal barrier penalty [0, 0.6]
    fib_pre = float(row["Fibroblast_Pre"]) if pd.notna(row.get("Fibroblast_Pre")) else 0.0
    barrier = float(np.clip(fib_pre, 0.0, 0.6))

    return {
        "c0": c0,
        "t0": t0,
        "c_on": c_on,
        "t_on": t_on,
        "fibroblast_barrier": round(barrier, 4),
    }


# ---------------------------------------------------------------------------
# step 2: fit patient-specific k_exp to match Day 12 On-treatment biopsy
# ---------------------------------------------------------------------------
def fit_patient_k_exp(
    targets,
    biopsy_day = 12.0,
    cancer_weight = 0.5,
    k_exp_bounds = (0.0, 3.0),
):
    c0 = targets["c0"]
    t0 = targets["t0"]
    c_obs = targets["c_on"]
    t_obs = targets["t_on"]
    barrier = targets["fibroblast_barrier"]

    def objective(k_exp_val):
        params = {
            **DEFAULT_ODE_PARAMS,
            "k_exp": float(k_exp_val),
            "fibroblast_barrier": barrier,
        }
        # integrate exactly from Day 0 to Day 12 (2 points: start and end)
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

    # run a full 60-day trajectory with the calibrated patient parameter
    calibrated_params = {
        **DEFAULT_ODE_PARAMS,
        "k_exp": round(best_k_exp, 5),
        "fibroblast_barrier": barrier,
    }
    trajectory_60d = simulate_trajectory(
        c0=c0,
        t0=t0,
        params=calibrated_params,
        t_end=60.0,
        n_points=121,
    )

    # grab Day 12 simulated values (index 24 on a 0.5-day grid: 24 * 0.5 = 12.0)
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


# ---------------------------------------------------------------------------
# step 3: calibrate all patients in patient_master.csv and save artifact
# ---------------------------------------------------------------------------
def calibrate_cohort(
    master_path = DEFAULT_MASTER_PATH,
    output_path = DEFAULT_OUTPUT_PATH,
):
    df = pd.read_csv(master_path)
    calibrations = {}

    for _, row in df.iterrows():
        pid = str(row["patient_id"])
        raw_label = str(row["expansion"]).strip() if pd.notna(row["expansion"]) else "Unlabeled"
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"

        targets = extract_patient_targets(row)
        fit_res = fit_patient_k_exp(targets)

        calibrations[pid] = {
            "patient_id": pid,
            "BC_type": bc_type,
            "expansion_label": raw_label,
            "initial_state": {
                "C0": round(targets["c0"], 4),
                "T0": round(targets["t0"], 4),
                "fibroblast_barrier": targets["fibroblast_barrier"],
            },
            **fit_res,
        }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(calibrations, f, indent=2)

    return calibrations


if __name__ == "__main__":
    results = calibrate_cohort()
    print(f"Calibrated {len(results)} patients -> saved to {DEFAULT_OUTPUT_PATH}")

    # summary comparison: mean calibrated k_exp in Expanders (E) vs Non-Expanders (NE)
    rows = [
        {
            "patient_id": v["patient_id"],
            "BC_type": v["BC_type"],
            "label": v["expansion_label"],
            "T0": v["initial_state"]["T0"],
            "T_obs_12": v["day12_comparison"]["T_obs"],
            "T_sim_12": v["day12_comparison"]["T_sim"],
            "k_exp": v["calibrated_k_exp"],
            "mse": v["fit_mse"],
        }
        for v in results.values()
    ]
    summary_df = pd.DataFrame(rows)

    print("\n=== MEAN CALIBRATED k_exp BY EXPANSION GROUP ===")
    print(
        summary_df.groupby("label")[["T0", "T_obs_12", "T_sim_12", "k_exp", "mse"]]
        .mean()
        .round(4)
        .to_string()
    )

    print("\n=== SAMPLE PATIENT FITS (BIOKEY_10, BIOKEY_8, BIOKEY_13) ===")
    sample_df = summary_df[
        summary_df["patient_id"].isin(["BIOKEY_10", "BIOKEY_8", "BIOKEY_13"])
    ]
    print(sample_df.to_string(index=False))