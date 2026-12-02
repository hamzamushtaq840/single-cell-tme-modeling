from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT_DIR = Path(__file__).resolve().parents[2]

# Use backend/artifacts & backend/data if present (Vercel), otherwise repo root (local)
BASE_DIR = BACKEND_DIR if (BACKEND_DIR / "artifacts").exists() else REPO_ROOT_DIR

DATA_DIR = BASE_DIR / "data"
DATA_PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = BASE_DIR / "artifacts"

PATIENT_MASTER_PATH = DATA_PROCESSED_DIR / "patient_master.csv"
CELL_UMAP_PATH = DATA_PROCESSED_DIR / "cell_umap.csv"

CV_METRICS_PATH = ARTIFACTS_DIR / "cv_metrics.json"
SHAP_EXPLANATIONS_PATH = ARTIFACTS_DIR / "shap_explanations.json"
UNLABELED_PREDICTIONS_PATH = ARTIFACTS_DIR / "unlabeled_predictions.json"
TRAINED_PIPELINES_PATH = ARTIFACTS_DIR / "trained_pipelines.joblib"
ODE_CALIBRATIONS_PATH = ARTIFACTS_DIR / "ode_calibrations.json"