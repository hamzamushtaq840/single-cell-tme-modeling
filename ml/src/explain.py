from pathlib import Path
import numpy as np
from data_loader import datasets


def export_umap(
    out_path: str | Path = "../../data/processed/cell_umap.csv",
    frac: float = 0.03,
):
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

    umap_df = obs.iloc[sampled_idx][["patient_id", "timepoint", "cellType"]].reset_index(drop=True)
    coords = adata_v2.obsm["X_umap"][sampled_idx]
    umap_df["x"], umap_df["y"] = coords[:, 0], coords[:, 1]

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    umap_df.to_csv(out, index=False)
    print("Saved cell_umap.csv:", umap_df.shape)
    return umap_df


if __name__ == "__main__":
    export_umap()