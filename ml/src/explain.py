import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import shap

from train import DEFAULT_ARTIFACTS_DIR, DEFAULT_MASTER_PATH, load_pre_dataset

DEFAULT_UMAP_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "processed" / "cell_umap.csv"
)


# ---------------------------------------------------------------------------
# step 0: export downsampled single-cell UMAP coordinates for frontend explorer
# ---------------------------------------------------------------------------
def export_umap(
    out_path: str | Path = DEFAULT_UMAP_PATH,
    frac: float = 0.03,
):
    from data_loader import datasets

    adata_v2 = datasets["v2"]
    obs = adata_v2.obs[["patient_id", "timepoint", "cellType"]].reset_index(drop=True)
    obs["row_idx"] = np.arange(len(obs))

    # Sample at least 1 cell per present group, then grab matching rows cleanly
    sampled_idx = (
        obs.groupby(["patient_id", "timepoint", "cellType"], observed=True)["row_idx"]
        .apply(lambda s: s.sample(n=max(1, round(len(s) * frac)), random_state=42))
        .to_numpy()
    )
    sampled_idx = np.sort(sampled_idx)

    umap_df = obs.iloc[sampled_idx][["patient_id", "timepoint", "cellType"]].reset_index(
        drop=True
    )
    coords = adata_v2.obsm["X_umap"][sampled_idx]
    umap_df["x"], umap_df["y"] = coords[:, 0], coords[:, 1]

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    umap_df.to_csv(out, index=False)
    print("Saved cell_umap.csv:", umap_df.shape)
    return umap_df


# ---------------------------------------------------------------------------
# step 1: transform X through imputer -> scaler -> selectkbest
# ---------------------------------------------------------------------------
def preprocess_for_model(pipe, X_df, feature_cols):
    preprocessor = pipe[:-1]
    X_trans = preprocessor.transform(X_df[feature_cols])

    # [True, False, False, True, ...]) list so we can recover the exact 10 feature names
    support_mask = pipe.named_steps["select"].get_support()
    selected_features = [
        col for col, keep in zip(feature_cols, support_mask) if keep
    ]
    return X_trans, selected_features


# ---------------------------------------------------------------------------
# step 2: compute model-agnostic probability shap values (class E = 1)
# ---------------------------------------------------------------------------
def compute_model_shap(pipe, X_bg_df, X_target_df, feature_cols):
    X_bg, selected_features = preprocess_for_model(pipe, X_bg_df, feature_cols)
    X_target, _ = preprocess_for_model(pipe, X_target_df, feature_cols)

    model = pipe.named_steps["model"]
    predict_pos = lambda data: model.predict_proba(data)[:, 1]

    explainer = shap.Explainer(predict_pos, X_bg, feature_names=selected_features)
    shap_exp = explainer(X_target)

    shap_values = np.asarray(shap_exp.values, dtype=float)
    base_values = np.asarray(shap_exp.base_values, dtype=float)
    return shap_values, base_values, selected_features


# ---------------------------------------------------------------------------
# step 3: build global biomarker ranking + per-patient explanation payloads
# ---------------------------------------------------------------------------
def build_shap_report(
    labeled_df,
    X_labeled,
    y_labeled,
    pipelines,
    feature_cols,
    artifacts_dir=DEFAULT_ARTIFACTS_DIR,
):
    report = {"models": {}}

    for model_name, pipe in pipelines.items():
        shap_vals, base_vals, selected_features = compute_model_shap(
            pipe, X_labeled, X_labeled, feature_cols
        )
        probs_E = pipe.predict_proba(X_labeled[feature_cols])[:, 1]

        # 1. global importance: mean(|SHAP|) across all labeled patients
        mean_abs_shap = np.mean(np.abs(shap_vals), axis=0)
        mean_signed_shap = np.mean(shap_vals, axis=0)

        global_df = (
            pd.DataFrame(
                {
                    "feature": selected_features,
                    "mean_abs_shap": np.round(mean_abs_shap, 4),
                    "mean_signed_shap": np.round(mean_signed_shap, 4),
                }
            )
            .sort_values("mean_abs_shap", ascending=False)
            .reset_index(drop=True)
        )

        # attach L1 coefficients when inspecting logreg_l1
        if model_name == "logreg_l1":
            coefs = pipe.named_steps["model"].coef_.ravel()
            coef_map = dict(zip(selected_features, np.round(coefs, 4)))
            global_df["l1_coef"] = global_df["feature"].map(coef_map)

        # 2. per-patient SHAP breakdown (sorted by strongest impact per patient)
        patient_records = []
        for i in range(len(labeled_df)):
            contribs = [
                {
                    "feature": feat,
                    "shap_value": round(float(shap_vals[i, j]), 4),
                    "raw_value": round(float(X_labeled.iloc[i][feat]), 4)
                    if pd.notna(X_labeled.iloc[i][feat])
                    else None,
                }
                for j, feat in enumerate(selected_features)
            ]
            contribs.sort(key=lambda x: abs(x["shap_value"]), reverse=True)

            patient_records.append(
                {
                    "patient_id": str(labeled_df.loc[i, "patient_id"]),
                    "BC_type": str(labeled_df.loc[i, "BC_type"]),
                    "true_label": "E" if int(y_labeled[i]) == 1 else "NE",
                    "pred_prob_E": round(float(probs_E[i]), 4),
                    "base_value": round(float(base_vals[i]), 4),
                    "contributions": contribs,
                }
            )

        report["models"][model_name] = {
            "global_biomarkers": global_df.to_dict(orient="records"),
            "patients": patient_records,
        }

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    with open(artifacts_dir / "shap_explanations.json", "w") as f:
        json.dump(report, f, indent=2)

    return report


# ---------------------------------------------------------------------------
# step 4: out-of-sample inference & shap on unlabeled NaN patients (e.g. BIOKEY_13)
# ---------------------------------------------------------------------------
def predict_unlabeled_patients(
    unlabeled_df,
    X_labeled,
    pipelines,
    feature_cols,
    artifacts_dir=DEFAULT_ARTIFACTS_DIR,
):
    if len(unlabeled_df) == 0:
        return {"patients": []}

    X_unlabeled = unlabeled_df[feature_cols].copy()
    per_model_probs = {}
    per_model_shap = {}

    for model_name, pipe in pipelines.items():
        per_model_probs[model_name] = pipe.predict_proba(X_unlabeled)[:, 1]
        shap_vals, base_vals, selected_features = compute_model_shap(
            pipe, X_labeled, X_unlabeled, feature_cols
        )
        per_model_shap[model_name] = (shap_vals, base_vals, selected_features)

    unlabeled_records = []
    for i in range(len(unlabeled_df)):
        probs_map = {
            m: round(float(per_model_probs[m][i]), 4) for m in pipelines
        }
        mean_prob = round(float(np.mean(list(probs_map.values()))), 4)

        # attach per-model SHAP drivers for each unlabeled patient
        model_explanations = {}
        for model_name, (shap_vals, base_vals, selected_features) in per_model_shap.items():
            contribs = [
                {
                    "feature": feat,
                    "shap_value": round(float(shap_vals[i, j]), 4),
                    "raw_value": round(float(X_unlabeled.iloc[i][feat]), 4)
                    if pd.notna(X_unlabeled.iloc[i][feat])
                    else None,
                }
                for j, feat in enumerate(selected_features)
            ]
            contribs.sort(key=lambda x: abs(x["shap_value"]), reverse=True)
            model_explanations[model_name] = {
                "pred_prob_E": probs_map[model_name],
                "base_value": round(float(base_vals[i]), 4),
                "contributions": contribs,
            }

        unlabeled_records.append(
            {
                "patient_id": str(unlabeled_df.loc[i, "patient_id"]),
                "BC_type": str(unlabeled_df.loc[i, "BC_type"]),
                "consensus_prob_E": mean_prob,
                "consensus_pred": "E" if mean_prob >= 0.5 else "NE",
                "model_probs_E": probs_map,
                "explanations": model_explanations,
            }
        )

    payload = {"patients": unlabeled_records}
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    with open(artifacts_dir / "unlabeled_predictions.json", "w") as f:
        json.dump(payload, f, indent=2)

    return payload


if __name__ == "__main__":
    bundle = joblib.load(DEFAULT_ARTIFACTS_DIR / "trained_pipelines.joblib")
    pipelines = bundle["pipelines"]
    feature_cols = bundle["feature_cols"]

    labeled_df, unlabeled_df, X_labeled, y_labeled, patient_ids, _ = load_pre_dataset(
        DEFAULT_MASTER_PATH
    )

    report = build_shap_report(
        labeled_df, X_labeled, y_labeled, pipelines, feature_cols
    )

    for model_name in ("random_forest", "pytorch_mlp", "logreg_l1"):
        print(f"\n=== TOP BIOMARKERS (SHAP) — {model_name.upper()} ===")
        df_top = pd.DataFrame(report["models"][model_name]["global_biomarkers"])
        print(df_top.to_string(index=False))

    sample = report["models"]["pytorch_mlp"]["patients"][0]
    print(
        f"\n=== SAMPLE PATIENT BREAKDOWN ({sample['patient_id']} | "
        f"True={sample['true_label']} | Pred P(E)={sample['pred_prob_E']}) ==="
    )
    print(pd.DataFrame(sample["contributions"][:5]).to_string(index=False))

    unlabeled_out = predict_unlabeled_patients(
        unlabeled_df, X_labeled, pipelines, feature_cols
    )
    if unlabeled_out["patients"]:
        print("\n=== UNLABELED PATIENTS OUT-OF-SAMPLE INFERENCE ===")
        summary_rows = [
            {
                "patient_id": p["patient_id"],
                "BC_type": p["BC_type"],
                "logreg_P(E)": p["model_probs_E"]["logreg_l1"],
                "rf_P(E)": p["model_probs_E"]["random_forest"],
                "mlp_P(E)": p["model_probs_E"]["pytorch_mlp"],
                "consensus_P(E)": p["consensus_prob_E"],
                "consensus_pred": p["consensus_pred"],
            }
            for p in unlabeled_out["patients"]
        ]
        print(pd.DataFrame(summary_rows).to_string(index=False))