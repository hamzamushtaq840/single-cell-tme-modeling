const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export interface UmapCell {
  patient_id: string;
  umap_1: number;
  umap_2: number;
  cell_type: string;
  timepoint: string;
}

export interface PatientSummary {
  patient_id: string;
  BC_type: string;
  true_label: string;
  calibrated_k_exp: number | null;
  pre_composition: Record<string, number>;
  on_composition: Record<string, number>;
}

export interface ModelMetric {
  roc_auc: number;
  pr_auc: number;
  balanced_acc: number;
  f1: number;
}

export interface GlobalShapItem {
  feature: string;
  mean_abs_shap: number;
}

export interface CohortOverview {
  total_patients: number;
  model_metrics: Record<string, ModelMetric>;
  global_shap: Record<string, GlobalShapItem[]>;
  patients: PatientSummary[];
  single_cell_atlas: UmapCell[];
}

export interface OdeTrajectory {
  time: number[];
  C: number[];
  T: number[];
  D: number[];
}

export interface PatientAnalysis {
  patient_id: string;
  BC_type: string;
  true_label: string;
  pre_composition: Record<string, number>;
  on_composition: Record<string, number>;
  ode_calibration: {
    calibrated_k_exp: number;
    fit_mse: number;
    initial_state: {
      C0: number;
      T0: number;
      fibroblast_barrier: number;
      k_kill?: number;
    };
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
  calibrated_k_exp: number;
  effective_k_exp: number;
  baseline_trajectory: OdeTrajectory;
  simulated_trajectory: OdeTrajectory;
}

export const CELL_TYPES = [
  {
    key: "T_cell",
    label: "T cell (CD8+/CD4+)",
    short: "T cell",
    color: "#10B981",
  },
  {
    key: "Cancer_cell",
    label: "Malignant cancer",
    short: "Cancer",
    color: "#F43F5E",
  },
  {
    key: "Fibroblast",
    label: "CAF fibroblast",
    short: "Fibroblast",
    color: "#F59E0B",
  },
  {
    key: "Myeloid_cell",
    label: "Myeloid / TAM",
    short: "Myeloid",
    color: "#0EA5E9",
  },
  { key: "B_cell", label: "B cell", short: "B cell", color: "#8B5CF6" },
  {
    key: "Endothelial_cell",
    label: "Endothelial",
    short: "Endothelial",
    color: "#64748B",
  },
  { key: "Mast_cell", label: "Mast cell", short: "Mast", color: "#EC4899" },
  { key: "pDC", label: "Plasmacytoid DC", short: "pDC", color: "#14B8A6" },
] as const;

/** Responder label as shown in the UI. Anything that is not E or NE is unlabeled. */
export type OutcomeLabel = "E" | "NE" | "Unlabeled";

export function normalizeLabel(label: string | null | undefined): OutcomeLabel {
  return label === "E" || label === "NE" ? label : "Unlabeled";
}

async function request<T>(
  path: string,
  errorPrefix: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(`${errorPrefix} (${res.status})`);
  return res.json() as Promise<T>;
}

export function fetchCohortOverview(): Promise<CohortOverview> {
  return request("/cohort/overview", "Cohort request failed");
}

export function fetchPatientAnalysis(
  patientId: string,
): Promise<PatientAnalysis> {
  return request(
    `/patients/${encodeURIComponent(patientId)}/analysis`,
    "Patient request failed",
  );
}

export function runOdeSimulation(
  patientId: string,
  params: SimulationParams,
): Promise<SimulationResponse> {
  return request(
    `/patients/${encodeURIComponent(patientId)}/simulate-ode`,
    "Simulation failed",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    },
  );
}
