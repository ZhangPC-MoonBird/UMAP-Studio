"""Regression tests for saved component selection and per-cell alignment."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import scipy.sparse as sp

from dataset import open_data
from r_reader import find_rscript


class ProjectionTests(unittest.TestCase):
    def load(self, path=None):
        ds = open_data(path)
        self.addCleanup(ds.close)
        return ds

    def test_demo_principal_scores_and_bounds(self):
        ds = self.load()
        data = ds.reader.expression(ds.sources[0], ds.genes(ds.sources[0]))
        expected = np.linalg.svd(data - data.mean(axis=0), compute_uv=False)
        self.assertEqual(ds.info()["dimensions"], {"umap": 2, "pca": len(expected)})
        self.assertEqual(ds.defaults["embedding"], "umap")
        np.testing.assert_equal(ds.projection("umap", 2, 1), ds.embeddings["umap"][:, ::-1])
        for x, y in [(1, 2), (10, 3), (2, len(expected))]:
            xy = ds.projection("pca", x, y)
            np.testing.assert_allclose(np.linalg.norm(xy, axis=0), expected[[x-1, y-1]])
            np.testing.assert_allclose(xy[:, 0] @ xy[:, 1], 0, atol=1e-8)
        for x, y in [(0, 1), (1, 44), (2, 2), (1, 1.5), (True, 2), ("x", 2), (None, 1)]:
            with self.subTest(x=x,y=y), self.assertRaisesRegex(ValueError, "分量"):
                ds.projection("pca", x, y)
        with self.assertRaisesRegex(ValueError, "降维"):
            ds.projection("unknown", 1, 2)

    def test_h5ad_dense_dataframe_and_sparse_all_components(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "多维坐标.h5ad"
        ids = ["D", "B", "A", "C"]
        obj = ad.AnnData(obs=pd.DataFrame({"cluster": [1, 1, 2, 3]}, index=ids))
        source = np.arange(20, dtype=float).reshape(4,5) - 2.
        source[2,4] = np.nan
        obj.obsm["X_pca"] = source
        obj.obsm["csr"] = sp.csr_matrix(source)
        obj.obsm["csc"] = sp.csc_matrix(source)
        # Persist column order independent of lexicographic sorting. Deliberately
        # permute the stored row order to check alignment by the DataFrame index.
        names = ["PC_2", "PC_10", "PC_7", "a", "b"]
        obj.obsm["frame"] = pd.DataFrame(source, index=ids, columns=names)
        obj.write_h5ad(path, compression="gzip")
        perm = [2, 0, 3, 1]
        with h5py.File(path, "r+") as h:
            for dataset in h["obsm/frame"].values():
                dataset[:] = dataset[:][perm]
        ds = self.load(path)
        self.assertEqual(ds.info()["dimensions"], {key:5 for key in obj.obsm})
        with patch("h5_reader._BLOCK", 3):
            for key in obj.obsm:
                with self.subTest(key=key):
                    self.assertEqual(ds.embeddings[key].shape, (4, 2))
                    np.testing.assert_equal(ds.projection(key),source[:, :2])
                    np.testing.assert_equal(ds.projection(key,5,2),source[:, [4,1]])
                    np.testing.assert_equal(ds.projection(key,"3","4"),source[:, [2,3]])
                    np.testing.assert_equal(ds.projection(key,4,3),source[:, [3,2]])
        with patch.object(ds.reader, "projection", wraps=ds.reader.projection) as read:
            ds.projection("X_pca", 5, 4)
            ds.projection("X_pca", 4, 5)
            ds.projection("X_pca", 1, 2)
            self.assertEqual(read.call_count, 1)


class RProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            exe = find_rscript()
        except FileNotFoundError as e:
            raise unittest.SkipTest(str(e))
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        code = '''
ids <- c("Z","A","D","B")
counts <- matrix(1:12, nrow=3, dimnames=list(c("Clu","Myh6","Tnnt2"),ids))
pc <- outer(1:4, seq(0,40,10), "+")
dimnames(pc) <- list(ids, paste0("PC_",1:5))
if (requireNamespace("SeuratObject", quietly=TRUE)) {
    s <- SeuratObject::CreateSeuratObject(counts=counts)
    s@reductions[["pca"]] <- SeuratObject::CreateDimReducObject(
       embeddings=pc[c(4,2,1), ], key="PC_", assay="RNA")
    saveRDS(s, "seurat.rds")
}
if (requireNamespace("SingleCellExperiment", quietly=TRUE)) {
    s <- SingleCellExperiment::SingleCellExperiment(
       assays=list(counts=counts), reducedDims=list(PCA=pc))
    saveRDS(s, "sce.rds")
}
'''
        (cls.folder / "create.R").write_text(code, encoding="utf-8")
        env = os.environ.copy()
        for k in ("LANG", "LC_ALL", "LC_CTYPE"):
            env.pop(k, None)
        subprocess.run([exe,"--vanilla","create.R"], cwd=cls.folder, env=env, check=True)

    def compare(self, filename, key, missing=False):
        if not (self.folder / filename).exists():
            self.skipTest("Missing R packages")
        ds = open_data(self.folder / filename)
        self.addCleanup(ds.close)
        self.assertEqual(ds.info()["dimensions"], {key:5})
        self.assertEqual(ds.meta.index.tolist(), ["Z", "A", "D", "B"])
        self.assertEqual(ds.embeddings[key].shape, (4, 2))
        expected = np.arange(1.,5.)[:,None] + np.arange(0.,50.,10.)
        if missing:
            expected[2] = np.nan
        for x, y in [(1,2), (5,3), (4,1), (1,4)]:
            np.testing.assert_equal(ds.projection(key,x,y), expected[:,[x-1,y-1]])
        np.testing.assert_equal(ds.expression(ds.sources[0], ["Tnnt2"])[:,0], [3,6,9,12])

    def test_seurat_subset_and_row_alignment(self):
        self.compare("seurat.rds","pca",missing=True)

    def test_singlecellexperiment(self):
        self.compare("sce.rds","PCA")
