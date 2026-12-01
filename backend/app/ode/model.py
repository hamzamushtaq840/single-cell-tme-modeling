import numpy as np
from scipy.integrate import solve_ivp


STATE_NAMES = ["C", "T", "D"]
FLUX_NAMES = [
    "tumor_growth",
    "tcell_killing",
    "tcell_expansion",
    "tcell_death",
    "drug_clearance",
]

DEFAULT_ODE_PARAMS = {
    "k_grow": 0.04,             # how fast cancer cells divide on their own ? (1/day)
    "k_kill": 0.22,             # how effective one T-cell is at killing a cancer cell when they touch (1/day)
    "k_exp": 0.45,              # how strongly this patient's T-cells multiply when anti-PD-1 unlocks them (will be calibrated per patient)
    "k_death": 0.06,            # natural die-off rate of active T-cells (1/day)
    "k_el": 0.046,              # anti-PD-1 elimination rate (~15-day half-life, 1/day)
    "ec50": 0.30,               # the drug concentration where PD-1 receptors are 50% blocked
    "carrying_capacity": 0.95,  # upper cell-fraction cap for logistic growth
    "fibroblast_barrier": 0.0,  # number from 0.0 (no wall) to 0.95 (dense wall of stromal fibroblasts physically blocking T-cells from reaching cancer cells)
}


# ---------------------------------------------------------------------------
# step 1: lecture 8 stoichiometric matrix S (3 states x 5 biological fluxes)
# ---------------------------------------------------------------------------
def build_stoichiometric_matrix():
    # rows: [C, T, D]
    # cols: [v_grow, v_kill, v_exp, v_death, v_el]
    return np.array(
        [
            [+1.0, -1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, +1.0, -1.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, -1.0],
        ],
        dtype=float,
    )


STOICH_MATRIX = build_stoichiometric_matrix()


# ---------------------------------------------------------------------------
# step 2: compute reaction flux vector v(x) from current [C, T, D] state
# ---------------------------------------------------------------------------
def compute_fluxes(state, params):
    c_val, t_val, d_val = np.maximum(state, 0.0)

    k_grow = float(params["k_grow"])
    k_kill = float(params["k_kill"])
    k_exp = float(params["k_exp"])
    k_death = float(params["k_death"])
    k_el = float(params["k_el"])
    ec50 = float(params["ec50"])
    cap = float(params["carrying_capacity"])
    barrier = float(np.clip(params.get("fibroblast_barrier", 0.0), 0.0, 0.95))

    # 1. cancer growth speed (c_val = current amount of cancer)
    v_grow = k_grow * c_val * max(0.0, 1.0 - (c_val / cap))

    # 2. T-cell killing speed based on fibroblast barrier
    effective_kill = k_kill * (1.0 - barrier)
    v_kill = effective_kill * c_val * t_val

    # 3. T-cell cloning speed
    drug_saturation = d_val / (d_val + ec50) if (d_val + ec50) > 0.0 else 0.0
    v_exp = k_exp * c_val * t_val * drug_saturation

    # 4. T-cell death speed
    v_death = k_death * t_val

    # 5. drug clearance speed
    v_el = k_el * d_val

    return np.array([v_grow, v_kill, v_exp, v_death, v_el], dtype=float)


# ---------------------------------------------------------------------------
# step 3: ODE right-hand side dx/dt = S @ v(x)
# ---------------------------------------------------------------------------
def ode_rhs(t, state, params):
    fluxes = compute_fluxes(state, params)
    return STOICH_MATRIX @ fluxes


# ---------------------------------------------------------------------------
# step 4: piece-wise bolus dosing simulation over [0, t_end]
# ---------------------------------------------------------------------------
def simulate_trajectory(
    c0,                         # starting cancer fraction at Day 0 (e.g., 0.45 = 45%)
    t0,                         # starting T-cell fraction at Day 0 (e.g., 0.15 = 15%)
    params = None,              
    dose_amount = 1.0,          # how much drug is injected each time the patient gets an IV infusion
    dosing_interval_days = 21.0,# how many days between hospital infusions (21 days = every 3 weeks)
    t_end = 60.0,               # total length of the simulation in days (60 days)
    n_points = 121,             # total number of timestamps to save in the final output (every 0.5 days)
):
    merged_params = {**DEFAULT_ODE_PARAMS, **(params or {})}
    eval_grid = np.linspace(0.0, float(t_end), int(n_points))

    # build bolus infusion boundaries: [0, tau, 2*tau, ..., t_end]
    interval = max(float(dosing_interval_days), 1.0)
    dose_times = list(np.arange(0.0, float(t_end), interval))
    boundaries = dose_times + [float(t_end)]

    current_state = np.array([float(c0), float(t0), 0.0], dtype=float)
    t_all = []
    y_all = []

    for idx in range(len(boundaries) - 1):
        t_start = boundaries[idx]
        t_stop = boundaries[idx + 1]

        # apply IV bolus spike at each infusion timepoint
        if np.isclose(t_start, round(t_start / interval) * interval):
            current_state[2] += float(dose_amount)

        if t_stop <= t_start:
            continue

        # pick evaluation timestamps falling inside [t_start, t_stop]
        seg_mask = (eval_grid >= t_start) & (eval_grid <= t_stop)
        if idx > 0:
            seg_mask = (eval_grid > t_start) & (eval_grid <= t_stop)
        t_eval_seg = eval_grid[seg_mask]

        # ensure segment endpoints are always included for continuous stitching
        if len(t_eval_seg) == 0 or not np.isclose(t_eval_seg[-1], t_stop):
            t_eval_seg = np.append(t_eval_seg, t_stop)

        sol = solve_ivp(
            fun=lambda t, y: ode_rhs(t, y, merged_params),
            t_span=(t_start, t_stop),
            y0=current_state,
            t_eval=t_eval_seg,
            method="RK45",
            rtol=1e-6,
            atol=1e-8,
        )

        # keep only points belonging to the requested eval_grid
        grid_keep = np.isin(np.round(sol.t, 8), np.round(eval_grid, 8))
        if np.any(grid_keep):
            t_all.append(sol.t[grid_keep])
            y_all.append(sol.y[:, grid_keep])

        current_state = np.maximum(sol.y[:, -1], 0.0)

    t_out = np.concatenate(t_all)
    y_out = np.hstack(y_all)

    # compute flux trajectory at every output timepoint for inspection
    flux_series = np.column_stack(
        [compute_fluxes(y_out[:, i], merged_params) for i in range(y_out.shape[1])]
    )

    return {
        "time": np.round(t_out, 4).tolist(),
        "C": np.round(y_out[0], 5).tolist(),
        "T": np.round(y_out[1], 5).tolist(),
        "D": np.round(y_out[2], 5).tolist(),
        "fluxes": {
            name: np.round(flux_series[idx], 6).tolist()
            for idx, name in enumerate(FLUX_NAMES)
        },
        "stoich_matrix": STOICH_MATRIX.tolist(),
        "params": merged_params,
    }


if __name__ == "__main__":
    # quick smoke test on a responder-like baseline (C0=0.45, T0=0.15)
    res = simulate_trajectory(c0=0.45, t0=0.15, t_end=60.0, n_points=61)
    print("Stoichiometric matrix S shape:", STOICH_MATRIX.shape)
    print("Day 0  -> C:", res["C"][0], "T:", res["T"][0], "D:", res["D"][0])
    print("Day 12 -> C:", res["C"][12], "T:", res["T"][12], "D:", res["D"][12])
    print("Day 60 -> C:", res["C"][-1], "T:", res["T"][-1], "D:", res["D"][-1])