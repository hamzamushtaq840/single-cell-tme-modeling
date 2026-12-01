import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import LeaveOneGroupOut, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from models.logreg import build_logreg
from models.pytorch_mlp import build_pytorch_mlp
from models.random_forest import build_random_forest

DEFAULT_MASTER_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "processed" / "patient_master.csv"
)
DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"


# ---------------------------------------------------------------------------
# step 1: load pre-treatment features and separate labeled vs. unlabeled groups
# ---------------------------------------------------------------------------
def load_pre_dataset(master_path = DEFAULT_MASTER_PATH):
    df = pd.read_csv(master_path)

    # 1. blocks any *_On post-treatment leakage
    feature_cols = [
        col
        for col in df.columns
        if col.endswith("_Pre") and col not in {"patient_id", "BC_type", "expansion"}
    ]
    # sanity check!
    assert len(feature_cols) > 0, "No *_Pre feature columns found in patient_master.csv"

    # 2. split known (E/NE) and unknown patients
    clean_labels = df["expansion"].astype(str).str.strip()
    is_labeled = df["expansion"].notna() & clean_labels.isin(["E", "NE"])

    labeled_df = df[is_labeled].copy().reset_index(drop=True)
    unlabeled_df = df[~is_labeled].copy().reset_index(drop=True)

    # 3. extract Pre feature matrix X, binary target y (E = 1, NE = 0), and patient IDs
    X_labeled = labeled_df[feature_cols].copy()
    y_labeled = (
        (labeled_df["expansion"].astype(str).str.strip() == "E")
        .astype(int)
        .to_numpy()
    )
    patient_ids = labeled_df["patient_id"].to_numpy()

    return labeled_df, unlabeled_df, X_labeled, y_labeled, patient_ids, feature_cols


# ---------------------------------------------------------------------------
# step 2: patient-based cross validation splits
# ---------------------------------------------------------------------------
def get_cv_splits(X, y, patient_ids, n_splits = 5):
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=42)
    logo = LeaveOneGroupOut()

    kfold_splits = list(sgkf.split(X, y, groups=patient_ids))
    lopo_splits = list(logo.split(X, y, groups=patient_ids))

    # sanity check! no patient ever appears in both train and validation
    for splits in (kfold_splits, lopo_splits):
        for tr_idx, va_idx in splits:
            assert set(patient_ids[tr_idx]).isdisjoint(set(patient_ids[va_idx]))

    return {
        "5fold_stratified_group": kfold_splits,
        "leave_one_patient_out": lopo_splits,
    }


# ---------------------------------------------------------------------------
# step 3: preprocessing pipeline wrapper
# ---------------------------------------------------------------------------
def build_pipelines(k_features: int = 10):
    def wrap_in_pipeline(model):
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                # selects the top k features according to avg between y classes data.
                ("select", SelectKBest(score_func=f_classif, k=k_features)),
                ("model", model),
            ]
        )

    return {
        "logreg_l1": wrap_in_pipeline(build_logreg()),
        "random_forest": wrap_in_pipeline(build_random_forest()),
        "pytorch_mlp": wrap_in_pipeline(build_pytorch_mlp()),
    }


# ---------------------------------------------------------------------------
# step 4: run full cross-validation and compute out-of-fold metrics
# ---------------------------------------------------------------------------
def evaluate_cv(X, y, splits_dict, pipelines):
    results = {}

    for split_name, splits in splits_dict.items():
        results[split_name] = {}

        for model_name, base_pipe in pipelines.items():
            # empty slots for all 40 patients
            oof_probs = np.zeros(len(y), dtype=float)
            train_aucs = []

            for tr_idx, va_idx in splits:
                pipe = clone(base_pipe)
                pipe.fit(X.iloc[tr_idx], y[tr_idx])

                # fill held-out validation slots
                oof_probs[va_idx] = pipe.predict_proba(X.iloc[va_idx])[:, 1]

                # track training auc to check overfitting gap
                tr_probs = pipe.predict_proba(X.iloc[tr_idx])[:, 1]
                train_aucs.append(roc_auc_score(y[tr_idx], tr_probs))

            oof_preds = (oof_probs >= 0.5).astype(int)
            tn, fp, fn, tp = confusion_matrix(y, oof_preds).ravel()

            results[split_name][model_name] = {
                "train_roc_auc_mean": round(float(np.mean(train_aucs)), 4),
                "val_roc_auc": round(float(roc_auc_score(y, oof_probs)), 4),
                "val_pr_auc": round(float(average_precision_score(y, oof_probs)), 4),
                "val_balanced_acc": round(float(balanced_accuracy_score(y, oof_preds)), 4),
                "val_f1": round(float(f1_score(y, oof_preds, zero_division=0)), 4),
                "confusion_matrix": {
                    "tn": int(tn),
                    "fp": int(fp),
                    "fn": int(fn),
                    "tp": int(tp),
                },
                "oof_probs": np.round(oof_probs, 4).tolist(),
            }

    return results


# ---------------------------------------------------------------------------
# step 5: fit final pipelines on all labeled patients and save artifacts
# ---------------------------------------------------------------------------
def save_artifacts(X, y, feature_cols, pipelines, cv_results, artifacts_dir = DEFAULT_ARTIFACTS_DIR):
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    fitted_pipelines = {}
    for model_name, base_pipe in pipelines.items():
        final_pipe = clone(base_pipe)
        final_pipe.fit(X, y)
        fitted_pipelines[model_name] = final_pipe

    joblib.dump(
        {"pipelines": fitted_pipelines, "feature_cols": feature_cols},
        artifacts_dir / "trained_pipelines.joblib",
    )

    with open(artifacts_dir / "cv_metrics.json", "w") as f:
        json.dump(cv_results, f, indent=2)


if __name__ == "__main__":
    labeled_df, unlabeled_df, X_labeled, y_labeled, patient_ids, feature_cols = load_pre_dataset()
    splits = get_cv_splits(X_labeled, y_labeled, patient_ids, n_splits=5)
    pipelines = build_pipelines(k_features=min(10, len(feature_cols)))

    cv_results = evaluate_cv(X_labeled, y_labeled, splits, pipelines)
    save_artifacts(X_labeled, y_labeled, feature_cols, pipelines, cv_results)

    for split_name, models_metrics in cv_results.items():
        print(f"\n=== {split_name.upper()} ===")
        rows = []
        for model_name, m in models_metrics.items():
            cm = m["confusion_matrix"]
            rows.append(
                {
                    "model": model_name,
                    "train_auc": m["train_roc_auc_mean"],
                    "val_auc": m["val_roc_auc"],
                    "pr_auc": m["val_pr_auc"],
                    "bal_acc": m["val_balanced_acc"],
                    "f1": m["val_f1"],
                    "TP/FP/FN/TN": f"{cm['tp']}/{cm['fp']}/{cm['fn']}/{cm['tn']}",
                }
            )
        print(pd.DataFrame(rows).to_string(index=False))