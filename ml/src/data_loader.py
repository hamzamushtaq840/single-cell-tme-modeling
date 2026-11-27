# AnnData loading, patient deduplication, Pre/On filtering
import anndata as ad

datasets_dic = {
    "base": "inf3815_example_data_breast_cancer.h5ad",
    "t_cells": "inf3815_example_data_breast_cancer_tcells.h5ad",
    "v2": "inf3815_example_data_breast_cancer_v2.h5ad",
}

datasets = {}

for key, filename in datasets_dic.items():
    datasets[key] = ad.read_h5ad(
        f"../../data/raw/{filename}",
        backed="r"
    )