const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export interface UmapCell {
  patient_id: string;
  umap_1: number;
  umap_2: number;
  cell_type: string;
  timepoint: string;
  BC_type?: string;
  expansion?: string;
}

export interface PatientSummary {
  patient_id: string;
  BC_type: string;
  true_label: string;
  predicted_label: string;
  responder_probability: number | null;
  calibrated_k_exp: number | null;
  umap_1: number | null;
  umap_2: number | null;
  pre_umap_1: number | null;
  pre_umap_2: number | null;
  on_umap_1: number | null;
  on_umap_2: number | null;
  pre_composition: Record<string, number>;
  on_composition: Record<string, number>;
}

export interface CohortOverview {
  total_patients: number;
  cv_metrics: Record<string, any>;
  patients: PatientSummary[];
  single_cell_atlas: UmapCell[];
}

export interface OdeTrajectory {
  time: number[];
  C: number[];
  T: number[];
  D: number[];
  fluxes: Record<string, number[]>;
  params: Record<string, number>;
}

export interface PatientAnalysis {
  patient_id: string;
  BC_type: string;
  true_label: string;
  predicted_label: string;
  responder_probability: number | null;
  model_probabilities: Record<string, number>;
  pre_composition: Record<string, number>;
  on_composition: Record<string, number>;
  shap_drivers: Array<{ feature: string; shap_value: number; value?: number }>;
  ode_calibration: {
    calibrated_k_exp: number;
    fit_mse: number;
    initial_state: { C0: number; T0: number; fibroblast_barrier: number };
    day12_comparison: {
      C_obs: number;
      C_sim: number;
      T_obs: number;
      T_sim: number;
    };
    trajectory_60d: OdeTrajectory;
  };
  patient_umap_cells: UmapCell[];
}

export interface SimulationParams {
  dose_amount: number;
  dosing_interval_days: number;
  tcell_kill_rate: number;
  fibroblast_barrier: number;
  k_exp_multiplier: number;
}

export interface SimulationResponse {
  patient_id: string;
  applied_sliders: SimulationParams;
  calibrated_k_exp: number;
  effective_k_exp: number;
  baseline_trajectory: OdeTrajectory;
  simulated_trajectory: OdeTrajectory;
}

export async function fetchCohortOverview(): Promise<CohortOverview> {
  const res = await fetch(`${API_BASE}/cohort/overview`, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load cohort overview");
  return res.json();
}

export async function fetchPatientAnalysis(
  patientId: string,
): Promise<PatientAnalysis> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/analysis`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Failed to load analysis for ${patientId}`);
  return res.json();
}

export async function runOdeSimulation(
  patientId: string,
  params: SimulationParams,
): Promise<SimulationResponse> {
  const res = await fetch(`${API_BASE}/patients/${patientId}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`Simulation failed for ${patientId}`);
  return res.json();
}

export function formatFeatureName(raw: string): string {
  return raw
    .replace(/_Pre$/, " (Baseline)")
    .replace(/_On$/, " (Day 12)")
    .replace(/_/g, " ");
}
