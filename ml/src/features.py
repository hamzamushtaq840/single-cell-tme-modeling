from pathlib import Path
import pandas as pd
from data_loader import datasets

# Immune and checkpoint genes from the Merck 18-gene panel + core T-cell markers
IMMUNE_GENES = [
    "CCL5", "CD27", "CD274", "CD276", "CD8A", "CMKLR1", "CXCL9", "CXCR6",
    "HLA-DQA1", "HLA-DRB1", "HLA-E", "IDO1", "LAG3", "NKG7", "PDCD1LG2",
    "PSMB10", "STAT1", "TIGIT", "PDCD1", "GZMB", "IFNG", "TCF7",
]


def build_patient_master(
    adata_v2=None,
    adata_t=None,
    output_path: str | Path = "../../data/processed/patient_master.csv",
) -> pd.DataFrame:
    # Fall back to the default datasets from data_loader if nothing is passed in
    adata_v2 = adata_v2 if adata_v2 is not None else datasets["v2"]
    adata_t = adata_t if adata_t is not None else datasets["t_cells"]

    # Get cell type percentages per patient for both Pre and On timepoints
    props = (
        adata_v2.obs.groupby(["patient_id", "timepoint"], observed=False)["cellType"]
        .value_counts(normalize=True)
        .unstack(fill_value=0)
        .unstack("timepoint")
    )
    props.columns = [f"{cell}_{tp}" for cell, tp in props.columns]
    props = props.reset_index()

    # T-cell ratios relative to cancer cells and fibroblasts (note: eps avoids dividing by zero)
    eps = 1e-5
    props["tcell_to_cancer_Pre"] = props["T_cell_Pre"] / (props["Cancer_cell_Pre"] + eps)
    props["tcell_to_fibroblast_Pre"] = props["T_cell_Pre"] / (props["Fibroblast_Pre"] + eps)
    props["tcell_to_cancer_On"] = props["T_cell_On"] / (props["Cancer_cell_On"] + eps)
    props["tcell_to_fibroblast_On"] = props["T_cell_On"] / (props["Fibroblast_On"] + eps)

    # Filter to Pre cells only so no On-treatment info leaks into the training features
    adata_t_pre = adata_t[adata_t.obs["timepoint"] == "Pre"]
    genes = [g for g in IMMUNE_GENES if g in adata_t_pre.var_names]

    # Average the selected T-cell genes for each patient
    tcell_genes_pre = adata_t_pre[:, genes].to_df()
    tcell_genes_pre.columns = [f"gene_{g}_Pre" for g in genes]
    tcell_genes_pre = (
        tcell_genes_pre
        .groupby(adata_t_pre.obs["patient_id"], observed=False)
        .mean()
        .reset_index()
    )

    props = props.merge(tcell_genes_pre, on="patient_id", how="left")
    gene_cols = [f"gene_{g}_Pre" for g in genes]
    props[gene_cols] = props[gene_cols].fillna(0.0)

    # Attach cancer subtype and treatment response label (expansion)
    meta = (
        adata_v2.obs[["patient_id", "BC_type", "expansion"]]
        .drop_duplicates(subset=["patient_id"])
    )
    patient_master = props.merge(meta, on="patient_id", how="left")

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        patient_master.to_csv(out, index=False)

    return patient_master


if __name__ == "__main__":
    df = build_patient_master()
    print("Final shape:", df.shape)
    print("Target counts:\n", df["expansion"].value_counts(dropna=False))