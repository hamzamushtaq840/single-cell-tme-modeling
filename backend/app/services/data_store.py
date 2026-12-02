import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.config import (
    CELL_UMAP_PATH,
    CV_METRICS_PATH,
    ODE_CALIBRATIONS_PATH,
    PATIENT_MASTER_PATH,
    SHAP_EXPLANATIONS_PATH,
)
from app.ode.model import DEFAULT_ODE_PARAMS, simulate_trajectory

TRACKED_GENES = ["GZMB", "IFNG", "TCF7", "PDCD1", "LAG3", "TIGIT"]

MODEL_KEY_TO_LABEL = {
    "logreg_l1": "L1 Logistic Regression",
    "random_forest": "Random Forest",
    "pytorch_mlp": "Regularized PyTorch MLP",
}

_BIOKEY_PATTERN = re.compile(r"^BIOKEY_(\d+)$", re.IGNORECASE)


def _normalize_patient_id(val: Any) -> Any:
    """Maps 'BIOKEY_<n>' (and unpadded 'SYNTH_<n>') to zero-padded 'SYNTH_<02d>'."""
    if not isinstance(val, str):
        return val
    s = val.strip()
    m = _BIOKEY_PATTERN.match(s)
    if m:
        return f"SYNTH_{int(m.group(1)):02d}"
    m_synth = re.match(r"^SYNTH_(\d+)$", s, re.IGNORECASE)
    if m_synth:
        return f"SYNTH_{int(m_synth.group(1)):02d}"
    return s


def _remap_calibrations(cal: Dict[str, Any]) -> Dict[str, Any]:
    """Remaps calibration dictionary keys and inner 'patient_id' fields to SYNTH_<02d>."""
    if not isinstance(cal, dict):
        return {}
    remapped: Dict[str, Any] = {}
    for k, v in cal.items():
        new_key = _normalize_patient_id(k)
        if isinstance(v, dict):
            entry = dict(v)
            if "patient_id" in entry:
                entry["patient_id"] = _normalize_patient_id(entry["patient_id"])
            remapped[new_key] = entry
        else:
            remapped[new_key] = v
    return remapped


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _generate_synthetic_cohort(
    n_patients: int = 42, seed: int = 42
) -> tuple[pd.DataFrame, Dict[str, Any], pd.DataFrame]:
    """Generates purely synthetic demo profiles (no real patient IDs or clinical records)."""
    rng = np.random.default_rng(seed)
    subtypes = ["TNBC", "HER2+", "ER+"]
    labels = ["E", "NE", "Unlabeled"]
    cell_keys = [
        "T_cell",
        "Cancer_cell",
        "Fibroblast",
        "Myeloid_cell",
        "B_cell",
        "Endothelial_cell",
    ]
    cell_anchors = {
        "T_cell": (3.2, 1.8),
        "Cancer_cell": (-1.2, -2.4),
        "Fibroblast": (-4.0, 0.5),
        "Myeloid_cell": (-1.8, 2.8),
        "B_cell": (0.8, 2.4),
        "Endothelial_cell": (-3.5, 1.9),
    }

    rows: List[Dict[str, Any]] = []
    calibrations: Dict[str, Any] = {}
    umap_rows: List[Dict[str, Any]] = []

    for i in range(1, n_patients + 1):
        pid = f"SYNTH_{i:02d}"
        bc_type = subtypes[i % len(subtypes)]
        true_label = labels[i % len(labels)]

        raw_pre = rng.dirichlet(np.ones(len(cell_keys)))
        raw_on = rng.dirichlet(np.ones(len(cell_keys)))
        pre_comp = {k: round(float(v), 4) for k, v in zip(cell_keys, raw_pre)}
        on_comp = {k: round(float(v), 4) for k, v in zip(cell_keys, raw_on)}

        c0 = float(np.clip(pre_comp["Cancer_cell"], 0.05, 0.85))
        t0 = float(np.clip(pre_comp["T_cell"], 0.05, 0.85))
        barrier = round(float(np.clip(pre_comp["Fibroblast"], 0.0, 0.6)), 4)
        k_kill = round(float(rng.uniform(0.12, 0.48)), 4)
        k_exp = round(float(rng.uniform(0.15, 1.40)), 5)

        ode_params = {
            **DEFAULT_ODE_PARAMS,
            "k_exp": k_exp,
            "k_kill": k_kill,
            "fibroblast_barrier": barrier,
        }
        traj_60d = simulate_trajectory(
            c0=c0,
            t0=t0,
            params=ode_params,
            t_end=60.0,
            n_points=121,
        )

        row_dict: Dict[str, Any] = {
            "patient_id": pid,
            "BC_type": bc_type,
            "expansion": true_label,
        }
        for k, v in pre_comp.items():
            row_dict[f"{k}_Pre"] = v
        for k, v in on_comp.items():
            row_dict[f"{k}_On"] = v
        rows.append(row_dict)

        calibrations[pid] = {
            "patient_id": pid,
            "BC_type": bc_type,
            "expansion_label": true_label,
            "initial_state": {
                "C0": round(c0, 4),
                "T0": round(t0, 4),
                "fibroblast_barrier": barrier,
                "k_kill": k_kill,
            },
            "calibrated_k_exp": k_exp,
            "fit_mse": round(float(rng.uniform(0.001, 0.02)), 6),
            "day12_comparison": {
                "C_obs": round(float(on_comp["Cancer_cell"]), 4),
                "C_sim": round(float(traj_60d["C"][24]), 4),
                "T_obs": round(float(on_comp["T_cell"]), 4),
                "T_sim": round(float(traj_60d["T"][24]), 4),
            },
            "trajectory_60d": traj_60d,
        }

        for tp in ("Pre", "On"):
            tp_shift_x = -0.35 if tp == "Pre" else 0.35
            tp_shift_y = -0.25 if tp == "Pre" else 0.25
            for ct, (ax, ay) in cell_anchors.items():
                pat_x = ax + tp_shift_x + rng.normal(0, 0.45)
                pat_y = ay + tp_shift_y + rng.normal(0, 0.45)
                n_pts = 22 if ct in ("T_cell", "Cancer_cell", "Fibroblast") else 10
                for _ in range(n_pts):
                    umap_rows.append(
                        {
                            "patient_id": pid,
                            "umap_1": round(float(pat_x + rng.normal(0, 0.55)), 4),
                            "umap_2": round(float(pat_y + rng.normal(0, 0.55)), 4),
                            "cell_type": ct,
                            "timepoint": tp,
                        }
                    )

    return pd.DataFrame(rows), calibrations, pd.DataFrame(umap_rows)


class DataStore:
    def __init__(self) -> None:
        synth_df, synth_cal, synth_umap = _generate_synthetic_cohort()

        # Load only if local non-patient-identifying files exist; fallback to synthetic cohort
        if PATIENT_MASTER_PATH.exists():
            df = pd.read_csv(PATIENT_MASTER_PATH)
            if "patient_id" in df.columns:
                df["patient_id"] = df["patient_id"].map(_normalize_patient_id)
            self.patient_df = df
        else:
            self.patient_df = synth_df

        self.cv_metrics = _load_json(CV_METRICS_PATH, {})
        self.shap_data = _load_json(SHAP_EXPLANATIONS_PATH, {})
        raw_cal = _load_json(ODE_CALIBRATIONS_PATH, {})
        self.ode_calibrations = _remap_calibrations(raw_cal) if raw_cal else synth_cal

        loaded_umap = self._load_normalized_umap()
        self.cell_umap_df = loaded_umap if not loaded_umap.empty else synth_umap

        self.model_metrics = self._build_model_metrics()
        self.global_shap = self._build_global_shap()

    def _build_model_metrics(self) -> Dict[str, Dict[str, float]]:
        metrics: Dict[str, Dict[str, float]] = {}
        cv_5fold = (
            self.cv_metrics.get("5fold_stratified_group", {})
            if isinstance(self.cv_metrics, dict)
            else {}
        )

        for raw_k, label in MODEL_KEY_TO_LABEL.items():
            entry = cv_5fold.get(raw_k, {})
            if isinstance(entry, dict) and "val_roc_auc" in entry:
                metrics[label] = {
                    "roc_auc": round(float(entry["val_roc_auc"]), 4),
                    "pr_auc": round(float(entry.get("val_pr_auc", 0.0)), 4),
                    "balanced_acc": round(float(entry.get("val_balanced_acc", 0.0)), 4),
                    "f1": round(float(entry.get("val_f1", 0.0)), 4),
                }

        if metrics:
            n = len(metrics)
            metrics["Ensemble CV"] = {
                k: round(sum(m[k] for m in metrics.values()) / n, 4)
                for k in ["roc_auc", "pr_auc", "balanced_acc", "f1"]
            }
        return metrics

    def _build_global_shap(self) -> Dict[str, List[Dict[str, Any]]]:
        out: Dict[str, List[Dict[str, Any]]] = {}
        models_block = (
            self.shap_data.get("models", {})
            if isinstance(self.shap_data, dict)
            else {}
        )

        for raw_k, label in MODEL_KEY_TO_LABEL.items():
            g_list = models_block.get(raw_k, {}).get("global_biomarkers", [])
            if isinstance(g_list, list):
                out[label] = [
                    {
                        "feature": str(item.get("feature", "")),
                        "mean_abs_shap": round(float(item.get("mean_abs_shap", 0.0)), 4),
                    }
                    for item in g_list
                ]

        if out:
            feat_abs: Dict[str, List[float]] = {}
            for model_items in out.values():
                for item in model_items:
                    feat_abs.setdefault(item["feature"], []).append(item["mean_abs_shap"])
            ensemble_list = [
                {
                    "feature": f,
                    "mean_abs_shap": round(sum(vals) / len(vals), 4),
                }
                for f, vals in feat_abs.items()
            ]
            ensemble_list.sort(key=lambda x: x["mean_abs_shap"], reverse=True)
            out["Ensemble CV"] = ensemble_list

        return out

    def _load_normalized_umap(self) -> pd.DataFrame:
        if not CELL_UMAP_PATH.exists():
            return pd.DataFrame()
        df = pd.read_csv(CELL_UMAP_PATH)

        u1_col = next(
            (c for c in ["UMAP_1", "umap_1", "UMAP1", "PC1", "x", "X"] if c in df.columns),
            None,
        )
        u2_col = next(
            (c for c in ["UMAP_2", "umap_2", "UMAP2", "PC2", "y", "Y"] if c in df.columns),
            None,
        )
        ct_col = next(
            (c for c in ["cell_type", "cellType", "cell_subtype", "cluster"] if c in df.columns),
            None,
        )
        tp_col = next(
            (c for c in ["timepoint", "timePoint", "sample_type", "stage"] if c in df.columns),
            None,
        )

        if not u1_col or not u2_col or "patient_id" not in df.columns:
            return pd.DataFrame()

        return pd.DataFrame(
            {
                "patient_id": df["patient_id"].map(_normalize_patient_id).astype(str),
                "umap_1": df[u1_col].astype(float).round(4),
                "umap_2": df[u2_col].astype(float).round(4),
                "cell_type": df[ct_col].astype(str) if ct_col else "Unknown",
                "timepoint": df[tp_col].astype(str) if tp_col else "Pre",
            }
        )

    def get_sampled_atlas(self, max_cells: int = 4500) -> List[Dict[str, Any]]:
        if self.cell_umap_df.empty:
            return []
        df = (
            self.cell_umap_df.sample(n=max_cells, random_state=42)
            if len(self.cell_umap_df) > max_cells
            else self.cell_umap_df
        )
        return df.to_dict(orient="records")

    def get_patient_umap_cells(
        self, patient_id: str, max_cells: int = 1000
    ) -> List[Dict[str, Any]]:
        if self.cell_umap_df.empty:
            return []
        norm_id = _normalize_patient_id(patient_id)
        sub = self.cell_umap_df[self.cell_umap_df["patient_id"] == str(norm_id)]
        if len(sub) > max_cells:
            sub = sub.sample(n=max_cells, random_state=42)
        return sub.to_dict(orient="records")

    def _extract_compositions(
        self, row: pd.Series
    ) -> tuple[Dict[str, float], Dict[str, float]]:
        pre_comp: Dict[str, float] = {}
        on_comp: Dict[str, float] = {}
        for col in self.patient_df.columns:
            val = row[col]
            if pd.isna(val):
                continue
            if col.endswith("_Pre") and col[:-4] not in TRACKED_GENES:
                pre_comp[col[:-4]] = round(float(val), 4)
            elif col.endswith("_On") and col[:-3] not in TRACKED_GENES:
                on_comp[col[:-3]] = round(float(val), 4)
        return pre_comp, on_comp

    def get_patient_row(self, patient_id: str) -> Optional[pd.Series]:
        norm_id = _normalize_patient_id(patient_id)
        matches = self.patient_df[
            self.patient_df["patient_id"].astype(str) == str(norm_id)
        ]
        return None if matches.empty else matches.iloc[0]

    def build_patient_summary(self, row: pd.Series) -> Dict[str, Any]:
        pid = _normalize_patient_id(str(row["patient_id"]))
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"
        true_label = (
            str(row["expansion"]).strip() if pd.notna(row.get("expansion")) else "Unlabeled"
        )
        pre_comp, on_comp = self._extract_compositions(row)
        ode_entry = self.ode_calibrations.get(pid, {})

        return {
            "patient_id": pid,
            "BC_type": bc_type,
            "true_label": true_label,
            "calibrated_k_exp": ode_entry.get("calibrated_k_exp"),
            "pre_composition": pre_comp,
            "on_composition": on_comp,
        }


store = DataStore()