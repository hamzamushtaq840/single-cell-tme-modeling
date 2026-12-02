import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

from app.config import (
    CELL_UMAP_PATH,
    CV_METRICS_PATH,
    ODE_CALIBRATIONS_PATH,
    PATIENT_MASTER_PATH,
    SHAP_EXPLANATIONS_PATH,
)

TRACKED_GENES = ["GZMB", "IFNG", "TCF7", "PDCD1", "LAG3", "TIGIT"]

MODEL_KEY_TO_LABEL = {
    "logreg_l1": "L1 Logistic Regression",
    "random_forest": "Random Forest",
    "pytorch_mlp": "Regularized PyTorch MLP",
}


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, "r") as f:
        return json.load(f)


class DataStore:
    def __init__(self) -> None:
        self.patient_df = pd.read_csv(PATIENT_MASTER_PATH)
        self.cv_metrics = _load_json(CV_METRICS_PATH, {})
        self.shap_data = _load_json(SHAP_EXPLANATIONS_PATH, {})
        self.ode_calibrations = _load_json(ODE_CALIBRATIONS_PATH, {})

        self.cell_umap_df = self._load_normalized_umap()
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

        u1_col = next((c for c in ["UMAP_1", "umap_1", "UMAP1", "PC1", "x", "X"] if c in df.columns), None)
        u2_col = next((c for c in ["UMAP_2", "umap_2", "UMAP2", "PC2", "y", "Y"] if c in df.columns), None)
        ct_col = next((c for c in ["cell_type", "cellType", "cell_subtype", "cluster"] if c in df.columns), None)
        tp_col = next((c for c in ["timepoint", "timePoint", "sample_type", "stage"] if c in df.columns), None)

        if not u1_col or not u2_col or "patient_id" not in df.columns:
            return pd.DataFrame()

        return pd.DataFrame(
            {
                "patient_id": df["patient_id"].astype(str),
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

    def get_patient_umap_cells(self, patient_id: str, max_cells: int = 1000) -> List[Dict[str, Any]]:
        if self.cell_umap_df.empty:
            return []
        sub = self.cell_umap_df[self.cell_umap_df["patient_id"] == str(patient_id)]
        if len(sub) > max_cells:
            sub = sub.sample(n=max_cells, random_state=42)
        return sub.to_dict(orient="records")

    def _extract_compositions(self, row: pd.Series) -> tuple[Dict[str, float], Dict[str, float]]:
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
        matches = self.patient_df[self.patient_df["patient_id"].astype(str) == str(patient_id)]
        return None if matches.empty else matches.iloc[0]

    def build_patient_summary(self, row: pd.Series) -> Dict[str, Any]:
        pid = str(row["patient_id"])
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"
        true_label = str(row["expansion"]).strip() if pd.notna(row.get("expansion")) else "Unlabeled"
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