import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import scipy.sparse as sp

from h5_reader import H5Reader


class H5ReaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "样本 A.h5ad"
        self.obs = pd.DataFrame({
            "orig.ident": pd.Categorical(["乙", "甲", None, "乙"], ["甲", "乙", "丙"], ordered=True),
            "RNA_snn_res.0.5": [5, 3, 3, 5],
            "score": [1.5, -0.2, np.nan, 2.5],
        }, index=pd.Index(["D", "C", "A", "B"], name="barcode"))
        self.var = pd.DataFrame(index=["Myh6", "Actb", "Clu"])
        self.x = np.array([[0, 0, 0], [3, 4, 5], [0, -1, 2.5], [0, 0, 0]])
        self.xy = np.arange(12).reshape((4, 3))

    def read(self):
        reader = H5Reader(self.path)
        self.addCleanup(reader.close)
        return reader

    def test_dense_sparse_raw_layers_obs_and_order(self):
        obj = ad.AnnData(sp.csr_matrix(self.x), obs=self.obs, var=self.var)
        obj.obsm["X_pca"] = self.xy + 1
        obj.obsm["X_umap"] = self.xy
        obj.obsm["umap.rna"] = pd.DataFrame(self.xy[:, :2], index=self.obs.index, columns=["x", "y"])
        obj.obsm["sparse"] = sp.csc_matrix(self.xy)
        obj.layers["counts"] = sp.csc_matrix(self.x * 2)
        obj.layers["norm"] = self.x * 3
        raw = np.column_stack([self.x, [9, 8, 7, 6]])
        obj.raw = ad.AnnData(sp.csr_matrix(raw), obs=self.obs,
                             var=pd.DataFrame(index=["C", "B", "A", "D"]))
        obj.write_h5ad(self.path, compression="gzip")
        mtime = self.path.stat().st_mtime_ns
        reader = self.read()
        pd.testing.assert_frame_equal(reader.meta, self.obs)
        self.assertEqual(next(iter(reader.embeddings)), "X_umap")
        for key in ("X_umap", "umap.rna", "sparse"):
            np.testing.assert_equal(reader.embeddings[key], self.xy[:, :2])
        np.testing.assert_equal(reader.embeddings["X_pca"], self.xy[:, :2] + 1)
        self.assertEqual(reader.sources, ["X", "layers/counts", "layers/norm", "raw.X"])
        with patch("h5_reader._BLOCK", 2):
            for i, source in enumerate(reader.sources[:3], 1):
                self.assertEqual(reader.genes(source), list(self.var.index))
                np.testing.assert_allclose(reader.expression(source, ["Clu", "Myh6", "Actb", "Clu"]),
                                           self.x[:, [2, 0, 1, 2]] * i)
            np.testing.assert_equal(reader.expression("raw.X", ["D", "B"]), raw[:, [3, 1]])
        self.assertEqual(reader.expression("X", []).shape, (4, 0))
        with self.assertRaisesRegex(ValueError, "找不到基因"):
            reader.expression("X", ["clu"])
        with self.assertRaisesRegex(ValueError, "表达矩阵"):
            reader.genes("unavailable")
        reader.close()
        self.assertEqual(self.path.stat().st_mtime_ns, mtime)
        with self.assertRaisesRegex(ValueError, "关闭"):
            reader.expression("X", ["Clu"])

    def test_symbols_and_collisions(self):
        var = pd.DataFrame({"gene_symbols": ["Myh6", "Actb", "Actb"]},
                           index=["ENSMUSG0001", "ENSMUSG0002", "ENSMUSG0003"])
        ad.AnnData(self.x, obs=self.obs, var=var).write_h5ad(self.path)
        reader = self.read()
        self.assertEqual(reader.sources, ["X · gene_symbols", "X"])
        self.assertEqual(reader.genes("X"), list(var.index))
        self.assertEqual(reader.genes(reader.sources[0]), ["Myh6", "Actb [ENSMUSG0002]", "Actb [ENSMUSG0003]"])
        np.testing.assert_equal(reader.expression(reader.sources[0], ["Actb [ENSMUSG0003]"]), self.x[:, [2]])
        self.assertFalse(reader.embeddings)

    def test_no_matrix(self):
        obj = ad.AnnData(obs=self.obs, var=self.var)
        obj.obsm["X_umap"] = self.xy
        obj.write_h5ad(self.path)
        reader = self.read()
        self.assertEqual(reader.sources, [])
        np.testing.assert_equal(reader.embeddings["X_umap"], self.xy[:, :2])

    def test_duplicate_ids_noncanonical_sparse(self):
        # Duplicate CSR entries must add within a gene, but two genes with
        # identical labels must stay distinct. The suffix " [2]" exists already.
        csr = sp.csr_matrix(([1, 2, 7, 5], [2, 1, 2, 0], [0, 3, 3, 4, 4]), shape=(4, 3))
        obj = ad.AnnData(csr, obs=self.obs, var=self.var)
        obj.obs_names = ["D", "C", "C", "C [2]"]
        obj.var_names = ["Clu", "Clu", "Clu [2]"]
        obj.write_h5ad(self.path)
        reader = self.read()
        self.assertEqual(list(reader.meta.index), ["D", "C", "C [3]", "C [2]"])
        self.assertEqual(reader.genes("X"), ["Clu", "Clu [3]", "Clu [2]"])
        with patch("h5_reader._BLOCK", 2):
            np.testing.assert_equal(reader.expression("X", reader.genes("X")), csr.toarray())

    def test_incomplete_file(self):
        with h5py.File(self.path, "w"):
            pass
        with self.assertRaisesRegex(ValueError, "obs"):
            self.read()
        # Windows cannot reopen the file in write mode if that read leaked a handle.
        with h5py.File(self.path, "a"):
            pass


if __name__ == "__main__":
    unittest.main()
