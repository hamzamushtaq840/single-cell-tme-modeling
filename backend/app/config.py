from pathlib import Path

# Repository root: SINGLE-CELL-TME-MODELING/
ROOT_DIR = Path(__file__).resolve().parents[2]

# Top-level directories
DATA_DIR = ROOT_DIR / "data"
DATA_PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = ROOT_DIR / "artifacts"

# Processed data files
PATIENT_MASTER_PATH = DATA_PROCESSED_DIR / "patient_master.csv"
CELL_UMAP_PATH = DATA_PROCESSED_DIR / "cell_umap.csv"

# Shared ML & ODE artifact files
CV_METRICS_PATH = ARTIFACTS_DIR / "cv_metrics.json"
SHAP_EXPLANATIONS_PATH = ARTIFACTS_DIR / "shap_explanations.json"
UNLABELED_PREDICTIONS_PATH = ARTIFACTS_DIR / "unlabeled_predictions.json"
TRAINED_PIPELINES_PATH = ARTIFACTS_DIR / "trained_pipelines.joblib"
ODE_CALIBRATIONS_PATH = ARTIFACTS_DIR / "ode_calibrations.json"