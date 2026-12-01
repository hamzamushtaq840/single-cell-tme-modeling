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
    UNLABELED_PREDICTIONS_PATH,
)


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
        self.unlabeled_preds = _load_json(UNLABELED_PREDICTIONS_PATH, {})
        self.ode_calibrations = _load_json(ODE_CALIBRATIONS_PATH, {})

        self.cell_umap_df = self._load_normalized_umap()
        self.patient_umap_centroids = self._compute_patient_umap_centroids()

    def _load_normalized_umap(self) -> pd.DataFrame:
        if not CELL_UMAP_PATH.exists():
            return pd.DataFrame()
        df = pd.read_csv(CELL_UMAP_PATH)

        u1_col = next((c for c in ["UMAP_1", "umap_1", "UMAP1", "PC1"] if c in df.columns), None)
        u2_col = next((c for c in ["UMAP_2", "umap_2", "UMAP2", "PC2"] if c in df.columns), None)
        ct_col = next((c for c in ["cell_type", "cellType", "cell_subtype", "cluster"] if c in df.columns), None)
        tp_col = next((c for c in ["timepoint", "timePoint", "sample_type", "stage"] if c in df.columns), None)

        if not u1_col or not u2_col or "patient_id" not in df.columns:
            return pd.DataFrame()

        out = pd.DataFrame()
        out["patient_id"] = df["patient_id"].astype(str)
        out["umap_1"] = df[u1_col].astype(float).round(4)
        out["umap_2"] = df[u2_col].astype(float).round(4)
        out["cell_type"] = df[ct_col].astype(str) if ct_col else "Unknown"
        out["timepoint"] = df[tp_col].astype(str) if tp_col else "Pre"
        if "BC_type" in df.columns:
            out["BC_type"] = df["BC_type"].fillna("Unknown").astype(str)
        if "expansion" in df.columns:
            out["expansion"] = df["expansion"].fillna("Unlabeled").astype(str)
        return out

    def _compute_patient_umap_centroids(self) -> Dict[str, Dict[str, float]]:
        if self.cell_umap_df.empty:
            return {}

        centroids: Dict[str, Dict[str, float]] = {}
        for pid, grp in self.cell_umap_df.groupby("patient_id"):
            pid_str = str(pid)
            entry: Dict[str, float] = {
                "umap_1": round(float(grp["umap_1"].mean()), 4),
                "umap_2": round(float(grp["umap_2"].mean()), 4),
            }
            pre_grp = grp[grp["timepoint"].str.lower() == "pre"]
            on_grp = grp[grp["timepoint"].str.lower() == "on"]
            if not pre_grp.empty:
                entry["pre_umap_1"] = round(float(pre_grp["umap_1"].mean()), 4)
                entry["pre_umap_2"] = round(float(pre_grp["umap_2"].mean()), 4)
            if not on_grp.empty:
                entry["on_umap_1"] = round(float(on_grp["umap_1"].mean()), 4)
                entry["on_umap_2"] = round(float(on_grp["umap_2"].mean()), 4)
            centroids[pid_str] = entry
        return centroids

    def get_sampled_atlas(self, max_cells: int = 2000) -> List[Dict[str, Any]]:
        if self.cell_umap_df.empty:
            return []
        df = self.cell_umap_df
        if len(df) > max_cells:
            df = df.sample(n=max_cells, random_state=42)
        return df.to_dict(orient="records")

    def get_patient_umap_cells(self, patient_id: str, max_cells: int = 600) -> List[Dict[str, Any]]:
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
            if col.endswith("_Pre"):
                pre_comp[col[: -len("_Pre")]] = round(float(val), 4)
            elif col.endswith("_On"):
                on_comp[col[: -len("_On")]] = round(float(val), 4)
        return pre_comp, on_comp

    def _extract_ml_info(self, pid: str, true_label: str) -> tuple[Optional[float], Dict[str, float], str]:
        patient_shap = self.shap_data.get(pid, {}) if isinstance(self.shap_data, dict) else {}
        model_probs: Dict[str, float] = {}
        prob: Optional[float] = None

        if isinstance(patient_shap, dict):
            for key in ["responder_probability", "predicted_proba", "probability"]:
                if key in patient_shap and patient_shap[key] is not None:
                    prob = float(patient_shap[key])
                    break
            if isinstance(patient_shap.get("model_probabilities"), dict):
                model_probs = {
                    k: round(float(v), 4) for k, v in patient_shap["model_probabilities"].items()
                }

        if prob is None and isinstance(self.unlabeled_preds, dict):
            u_entry = self.unlabeled_preds.get(pid)
            if isinstance(u_entry, dict):
                for key in ["consensus_proba", "responder_probability", "mean_proba", "logreg_proba"]:
                    if key in u_entry and u_entry[key] is not None:
                        prob = float(u_entry[key])
                        break
                for m_key in ["logreg_proba", "rf_proba", "mlp_proba"]:
                    if m_key in u_entry and u_entry[m_key] is not None:
                        model_probs[m_key.replace("_proba", "")] = round(float(u_entry[m_key]), 4)
            elif isinstance(self.unlabeled_preds, list):
                for item in self.unlabeled_preds:
                    if str(item.get("patient_id")) == pid:
                        for key in ["consensus_proba", "responder_probability", "mean_proba", "logreg_proba"]:
                            if key in item and item[key] is not None:
                                prob = float(item[key])
                                break

        if prob is not None:
            prob = round(prob, 4)
            pred_label = "E" if prob >= 0.5 else "NE"
        else:
            pred_label = true_label if true_label in ("E", "NE") else "Unknown"

        return prob, model_probs, pred_label

    def get_patient_row(self, patient_id: str) -> Optional[pd.Series]:
        matches = self.patient_df[self.patient_df["patient_id"].astype(str) == str(patient_id)]
        return None if matches.empty else matches.iloc[0]

    def build_patient_summary(self, row: pd.Series) -> Dict[str, Any]:
        pid = str(row["patient_id"])
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"
        true_label = str(row["expansion"]).strip() if pd.notna(row.get("expansion")) else "Unlabeled"

        pre_comp, on_comp = self._extract_compositions(row)
        prob, _, pred_label = self._extract_ml_info(pid, true_label)
        ode_entry = self.ode_calibrations.get(pid, {})
        c = self.patient_umap_centroids.get(pid, {})

        return {
            "patient_id": pid,
            "BC_type": bc_type,
            "true_label": true_label,
            "predicted_label": pred_label,
            "responder_probability": prob,
            "calibrated_k_exp": ode_entry.get("calibrated_k_exp"),
            "umap_1": c.get("umap_1"),
            "umap_2": c.get("umap_2"),
            "pre_umap_1": c.get("pre_umap_1"),
            "pre_umap_2": c.get("pre_umap_2"),
            "on_umap_1": c.get("on_umap_1"),
            "on_umap_2": c.get("on_umap_2"),
            "pre_composition": pre_comp,
            "on_composition": on_comp,
        }

    def get_shap_drivers(self, patient_id: str, top_k: int = 8) -> List[Dict[str, Any]]:
        if not isinstance(self.shap_data, dict):
            return []
        entry = self.shap_data.get(patient_id, {})
        if isinstance(entry, dict):
            drivers = entry.get("top_features") or entry.get("drivers") or entry.get("features")
            if isinstance(drivers, list):
                return drivers[:top_k]
            if isinstance(entry.get("shap_values"), dict):
                sorted_items = sorted(
                    entry["shap_values"].items(), key=lambda x: abs(float(x[1])), reverse=True
                )
                return [{"feature": k, "shap_value": round(float(v), 5)} for k, v in sorted_items[:top_k]]
        return []


store = DataStore()