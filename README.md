# SingleCellTME Modeling

An interactive single-cell machine learning and mechanistic tumor–immune modeling studio built on the **Bassez et al.** breast cancer anti-PD-1 clinical dataset (42 patients).

![SingleCellTME Modeling Preview](PREVIEW.png)

---

## Overview

This project explores why some breast cancer patients respond to anti-PD-1 immunotherapy (**pembrolizumab**) while others do not. It brings together:

1. **Single-Cell Data Processing & UMAP Exploration** (42-patient cohort map and biopsy feature extraction)
2. **Global ML & SHAP Biomarker Analysis** (pre-treatment response prediction)
3. **Mechanistic ODE Treatment Simulator _(Experimental)_** (60-day tumor–immune–drug dynamics)

---

## Project Parts

### Part 1: Single-Cell Data Processing & UMAP Exploration (`ml/src/` & `data/`)

- **Dataset:** 42 breast cancer patients across **TNBC**, **HER2+**, and **ER+** subtypes with paired **Pre-treatment (Day 0)** and **On-treatment (Day 12)** single-cell biopsies:
  - **40 Labeled Patients:** `E` (T-cell Expander / Responder) vs. `NE` (Non-Expander / Non-Responder).
  - **2 Unlabeled Patients:** `BIOKEY_1` and `BIOKEY_13`.
- **Extracted Features (`data/processed/patient_master.csv`):**
  - **8 Cell-Type Proportions (`Pre` & `On`):** `T_cell`, `Cancer_cell`, `Fibroblast`, `Myeloid_cell`, `B_cell`, `Endothelial_cell`, `Mast_cell`, and `pDC`.
  - **Microenvironment Ratios (`Pre` & `On`):** `tcell_to_cancer` and `tcell_to_fibroblast` (measuring immune infiltration vs. physical stromal barrier).
  - **22 Immune & Checkpoint Genes (`Pre` T-cells):** The Merck 18-gene inflammatory panel (`CCL5`, `CD27`, `CD274`, `CD276`, `CD8A`, `CMKLR1`, `CXCL9`, `CXCR6`, `HLA-DQA1`, `HLA-DRB1`, `HLA-E`, `IDO1`, `LAG3`, `NKG7`, `PDCD1LG2`, `PSMB10`, `STAT1`, `TIGIT`) plus core T-cell functional markers (`PDCD1`, `GZMB`, `IFNG`, `TCF7`).
- **Interactive Single-Cell Map (`data/processed/cell_umap.csv`):** Displayed directly in the web app on an HTML5 Canvas alongside a filterable 42-patient cohort roster, allowing you to highlight any patient's `Pre` and `On` cells against the dimmed cohort background.

---

### Part 2: ML Models & Global SHAP Biomarkers (`ml/src/` & `artifacts/`)

- **Leakage-Free Validation:** Trained strictly on **Pre-treatment (`_Pre`)** biopsy features using two patient-grouped cross-validation strategies so no patient ever appears in both training and validation splits:
  - **5-Fold Stratified Group Cross-Validation** (`StratifiedGroupKFold`)
  - **Leave-One-Patient-Out Cross-Validation** (`LeaveOneGroupOut`)
- **4 Models Evaluated:**
  1. **L1 Logistic Regression** — Sparse linear biomarker baseline.
  2. **Random Forest** — Non-linear interaction trees.
  3. **Regularized PyTorch MLP** — 1-hidden-layer neural network with dropout and L2 regularization.
  4. **Ensemble CV (Soft-Voting Out-of-Fold)** — Averages predicted responder probabilities across all three models on out-of-fold validation splits.
- **Global Explainability (`artifacts/shap_explanations.json`):** Ranks top pre-treatment biomarkers across the entire cohort by **Mean |SHAP|** impact (such as `tcell_to_fibroblast_Pre`, `gene_LAG3_Pre`, and `gene_CXCR6_Pre`).

---

### Part 3: Treatment Response Simulator — ODE Digital Twin _(Experimental)_

> **Note:** This simulator is an **experimental prototype** built while I am still learning mechanistic modeling and ordinary differential equations (ODEs).

- **3-State Stoichiometric ODE System (`backend/app/ode/`):**
  Tracks **Cancer Cells $C(t)$**, **T-Cells $T(t)$**, and **Anti-PD-1 Drug Concentration $D(t)$** over 60 days using a $3 \times 5$ stoichiometric matrix $\mathbf{S}$ and 5 biological fluxes:
  - `tumor_growth` ($v_{\text{grow}}$): Logistic cancer cell division.
  - `tcell_killing` ($v_{\text{kill}}$): Cancer lysis by T-cells, reduced by the physical `fibroblast_barrier`.
  - `tcell_expansion` ($v_{\text{exp}}$): T-cell proliferation unlocked by anti-PD-1 receptor saturation.
  - `tcell_death` ($v_{\text{death}}$): Natural T-cell turnover.
  - `drug_clearance` ($v_{\text{el}}$): Exponential IV drug clearance (~15-day half-life).
- **Per-Patient Calibration (`artifacts/ode_calibrations.json`):** Uses `scipy.optimize.minimize_scalar` to fit each patient's personal T-cell expansion rate (`k_exp`) so the simulated Day-12 state matches their real Day-12 on-treatment biopsy.
- **Live Interactive What-If Engine (`RK45`):**
  - Solves piecewise IV bolus infusions over 60 days via `scipy.integrate.solve_ivp`.
  - Lets you adjust **Anti-PD-1 Bolus Dose**, **Dosing Interval ($\tau$)**, **T-Cell Lysis Rate ($k_{\text{kill}}$)**, and **Fibroblast Barrier ($F$)**, with quick presets (**Reset to Standard (21d)** and **Test High-Dose + Anti-Fibrotic**).

---

### Part 4: Full-Stack Web App & Vercel Deployment (`backend/` & `frontend/`)

- **Backend (`backend/`):** FastAPI + Python (`numpy`, `scipy`, `pandas`, `pydantic`) serving `/health`, `/cohort/overview`, `/patients/{patient_id}/analysis`, and `/patients/{patient_id}/simulate-ode`.
- **Frontend (`frontend/`):** Next.js (App Router), TypeScript, and Tailwind CSS with custom HTML5 Canvas UMAP rendering and SVG 60-day trajectory charts.
- **Serverless Deployment (No Docker):** Deployed on **Vercel** as two separate projects from the same repository (`Root Directory: backend` for Python FastAPI serverless functions and `Root Directory: frontend` for Next.js connected via `NEXT_PUBLIC_API_URL`).

---

## Repository Structure

```text
SINGLE-CELL-TME-MODELING/
├── ss.png                      # Dashboard preview screenshot
├── artifacts/                  # Saved CV metrics, SHAP rankings, pipelines & ODE calibrations
│   ├── cv_metrics.json
│   ├── ode_calibrations.json
│   ├── shap_explanations.json
│   ├── trained_pipelines.joblib
│   └── unlabeled_predictions.json
├── backend/                    # FastAPI application (deployed to Vercel)
│   ├── app/
│   │   ├── ode/                # Stoichiometric ODE model & patient calibration
│   │   ├── routers/            # /cohort and /patients API endpoints
│   │   ├── services/           # DataStore loader for CSV/JSON artifacts
│   │   ├── config.py           # Path resolution (local & Vercel)
│   │   ├── main.py             # FastAPI app & CORS setup
│   │   └── schemas.py          # Pydantic request/response models
│   ├── artifacts/              # Runtime copy of artifacts for Vercel serverless bundle
│   ├── data/processed/         # Runtime copy of patient_master.csv & cell_umap.csv
│   ├── pyproject.toml
│   └── uv.lock
├── data/
│   ├── processed/              # Cleaned patient_master.csv & cell_umap.csv
│   └── raw/                    # Raw .h5ad single-cell datasets (gitignored)
├── frontend/                   # Next.js studio UI (deployed to Vercel)
│   ├── app/                    # Main page & layout
│   ├── components/             # SingleCellUmapCanvas & OdeTimeSeriesSVG
│   ├── lib/                    # Typed FastAPI client (api.ts)
│   └── package.json
├── ml/                         # Feature engineering, 5-fold/LOPO CV & SHAP scripts
│   ├── src/
│   ├── pyproject.toml
│   └── uv.lock
└── notebooks/                  # Exploratory analysis notebooks
```

---

## Local Setup

### 1. Start the FastAPI Backend

```bash
cd backend
uv run uvicorn app.main:app --reload --port 8000
```

### 2. Start the Next.js Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.
