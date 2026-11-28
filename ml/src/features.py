from pathlib import Path
import pandas as pd
from data_loader import datasets

# Immune and checkpoint genes from the Merck 18-gene panel + core T-cell markers
IMMUNE_GENES = [
    "CCL5", "CD27", "CD274", "CD276", "CD8A", "CMKLR1", "CXCL9", "CXCR6",
    "HLA-DQA1", "HLA-DRB1", "HLA-E", "IDO1", "LAG3", "NKG7", "PDCD1LG2",
    "PSMB10", "STAT1", "TIGIT", "PDCD1", "GZMB", "IFNG", "TCF7",
]

# Anchored to this file's location (adjust .parents[2] if your file depth differs)
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "processed" / "patient_master.csv"
)


def build_patient_master(
    adata_v2=None,
    adata_t=None,
    output_path: str | Path | None = DEFAULT_OUTPUT_PATH,
) -> pd.DataFrame:
    adata_v2 = adata_v2 if adata_v2 is not None else datasets["v2"]
    adata_t = adata_t if adata_t is not None else datasets["t_cells"]

    # 1. Cell-type proportions per (patient_id, timepoint)
    props = (
        adata_v2.obs.groupby(["patient_id", "timepoint"], observed=False)["cellType"]
        .value_counts(normalize=True)
        .unstack(fill_value=0.0)
        .unstack("timepoint")
    )
    props.columns = [f"{cell}_{tp}" for cell, tp in props.columns]
    props = props.reset_index()

    # 2. Ratios with small pseudocount to avoid division by zero
    eps = 1e-5
    for tp in ["Pre", "On"]:
        t_col = f"T_cell_{tp}"
        c_col = f"Cancer_cell_{tp}"
        f_col = f"Fibroblast_{tp}"
        if t_col in props.columns and c_col in props.columns:
            props[f"tcell_to_cancer_{tp}"] = props[t_col] / (props[c_col] + eps)
        if t_col in props.columns and f_col in props.columns:
            props[f"tcell_to_fibroblast_{tp}"] = props[t_col] / (props[f_col] + eps)

    # 3. Pre-treatment T-cell marker expression (avoids On-treatment leakage)
    adata_t_pre = adata_t[adata_t.obs["timepoint"] == "Pre"]
    genes = [g for g in IMMUNE_GENES if g in adata_t_pre.var_names]

    tcell_genes_pre = adata_t_pre[:, genes].to_df()
    tcell_genes_pre.columns = [f"gene_{g}_Pre" for g in genes]
    tcell_genes_pre["patient_id"] = adata_t_pre.obs["patient_id"].to_numpy()

    tcell_summary = (
        tcell_genes_pre.groupby("patient_id", observed=False)
        .mean(numeric_only=True)
        .reset_index()
    )

    patient_master = props.merge(tcell_summary, on="patient_id", how="left")
    gene_cols = [f"gene_{g}_Pre" for g in genes]
    patient_master[gene_cols] = patient_master[gene_cols].fillna(0.0)

    # 4. Patient-level metadata
    meta = (
        adata_v2.obs[["patient_id", "BC_type", "expansion"]]
        .drop_duplicates(subset=["patient_id"])
    )
    assert meta["patient_id"].is_unique, "Expected one row per patient_id in metadata"
    patient_master = patient_master.merge(meta, on="patient_id", how="left")

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        patient_master.to_csv(out, index=False)

    return patient_master


if __name__ == "__main__":
    df = build_patient_master()
    print(f"Saved/built patient_master at {DEFAULT_OUTPUT_PATH} with shape {df.shape}")