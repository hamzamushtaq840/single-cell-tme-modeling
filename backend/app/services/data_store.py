import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_PROCESSED_DIR = ROOT_DIR / "data" / "processed"
ML_ARTIFACTS_DIR = ROOT_DIR / "ml" / "artifacts"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with open(path, "r") as f:
        return json.load(f)


class DataStore:
    def __init__(self) -> None:
        self.patient_df = pd.read_csv(DATA_PROCESSED_DIR / "patient_master.csv")
        self.cv_metrics = _load_json(ML_ARTIFACTS_DIR / "cv_metrics.json", {})
        self.shap_data = _load_json(ML_ARTIFACTS_DIR / "shap_explanations.json", {})
        self.unlabeled_preds = _load_json(
            ML_ARTIFACTS_DIR / "unlabeled_predictions.json", {}
        )
        self.ode_calibrations = _load_json(
            ML_ARTIFACTS_DIR / "ode_calibrations.json", {}
        )

        # load single-cell UMAP coordinates if present and compute patient centroids
        umap_path = DATA_PROCESSED_DIR / "cell_umap.csv"
        self.cell_umap_df = pd.read_csv(umap_path) if umap_path.exists() else pd.DataFrame()
        self.patient_umap_centroids = self._compute_patient_umap_centroids()

    def _compute_patient_umap_centroids(self) -> Dict[str, Dict[str, float]]:
        if self.cell_umap_df.empty or "patient_id" not in self.cell_umap_df.columns:
            return {}

        u1_col = next(
            (c for c in ["UMAP_1", "umap_1", "UMAP1", "PC1"] if c in self.cell_umap_df.columns),
            None,
        )
        u2_col = next(
            (c for c in ["UMAP_2", "umap_2", "UMAP2", "PC2"] if c in self.cell_umap_df.columns),
            None,
        )
        if not u1_col or not u2_col:
            return {}

        grouped = (
            self.cell_umap_df.groupby("patient_id")[[u1_col, u2_col]]
            .mean()
            .reset_index()
        )
        return {
            str(row["patient_id"]): {
                "umap_1": round(float(row[u1_col]), 4),
                "umap_2": round(float(row[u2_col]), 4),
            }
            for _, row in grouped.iterrows()
        }

    def get_sampled_atlas(self, max_cells: int = 1500) -> List[Dict[str, Any]]:
        if self.cell_umap_df.empty:
            return []
        df = self.cell_umap_df
        if len(df) > max_cells:
            df = df.sample(n=max_cells, random_state=42)
        return df.where(pd.notnull(df), None).to_dict(orient="records")

    def _extract_compositions(self, row: pd.Series) -> tuple[Dict[str, float], Dict[str, float]]:
        pre_comp: Dict[str, float] = {}
        on_comp: Dict[str, float] = {}
        for col in self.patient_df.columns:
            val = row[col]
            if pd.isna(val):
                continue
            if col.endswith("_Pre"):
                cell_name = col[: -len("_Pre")]
                pre_comp[cell_name] = round(float(val), 4)
            elif col.endswith("_On"):
                cell_name = col[: -len("_On")]
                on_comp[cell_name] = round(float(val), 4)
        return pre_comp, on_comp

    def _extract_ml_info(self, pid: str, true_label: str) -> tuple[Optional[float], Dict[str, float], str]:
        # check shap_explanations.json (may store per-patient dict or list)
        patient_shap = self.shap_data.get(pid, {}) if isinstance(self.shap_data, dict) else {}
        model_probs: Dict[str, float] = {}
        prob: Optional[float] = None

        if isinstance(patient_shap, dict):
            if "responder_probability" in patient_shap:
                prob = float(patient_shap["responder_probability"])
            elif "predicted_proba" in patient_shap:
                prob = float(patient_shap["predicted_proba"])
            if "model_probabilities" in patient_shap and isinstance(
                patient_shap["model_probabilities"], dict
            ):
                model_probs = {
                    k: round(float(v), 4) for k, v in patient_shap["model_probabilities"].items()
                }

        # fallback / supplement from unlabeled_predictions.json for HER2+ patients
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
        if matches.empty:
            return None
        return matches.iloc[0]

    def build_patient_summary(self, row: pd.Series) -> Dict[str, Any]:
        pid = str(row["patient_id"])
        bc_type = str(row["BC_type"]) if pd.notna(row.get("BC_type")) else "Unknown"
        true_label = str(row["expansion"]).strip() if pd.notna(row.get("expansion")) else "Unlabeled"

        pre_comp, on_comp = self._extract_compositions(row)
        prob, _, pred_label = self._extract_ml_info(pid, true_label)
        ode_entry = self.ode_calibrations.get(pid, {})
        centroid = self.patient_umap_centroids.get(pid, {})

        return {
            "patient_id": pid,
            "BC_type": bc_type,
            "true_label": true_label,
            "predicted_label": pred_label,
            "responder_probability": prob,
            "calibrated_k_exp": ode_entry.get("calibrated_k_exp"),
            "umap_1": centroid.get("umap_1"),
            "umap_2": centroid.get("umap_2"),
            "pre_composition": pre_comp,
            "on_composition": on_comp,
        }

    def get_shap_drivers(self, patient_id: str, top_k: int = 8) -> List[Dict[str, Any]]:
        if not isinstance(self.shap_data, dict):
            return []
        entry = self.shap_data.get(patient_id, {})
        if isinstance(entry, dict):
            drivers = entry.get("top_features") or entry.get("drivers") or entry.get("features") or []
            if isinstance(drivers, list):
                return drivers[:top_k]
            # if stored as {feature_name: shap_value}
            if "shap_values" in entry and isinstance(entry["shap_values"], dict):
                sorted_items = sorted(
                    entry["shap_values"].items(), key=lambda x: abs(float(x[1])), reverse=True
                )
                return [
                    {"feature": k, "shap_value": round(float(v), 5)}
                    for k, v in sorted_items[:top_k]
                ]
        return []


store = DataStore()