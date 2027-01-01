"""Round-trip checks with small R-generated objects, no external data."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np
import pandas as pd

from r_reader import RReader, find_rscript


FIXTURE = r"""
if (!requireNamespace("SeuratObject", quietly = TRUE) ||
    !exists("CreateAssay5Object", envir = asNamespace("SeuratObject"))) quit(status = 77)
suppressPackageStartupMessages(library(SeuratObject))
ids <- c("A1","A2","B1","B2")
counts <- matrix(1:12, nrow=3, dimnames=list(c("Gene-A","Gene-B","Gene-C"), ids))
old <- CreateSeuratObject(counts=CreateAssayObject(counts=counts))
saveRDS(old,"legacy.rds")

# Split batches have different sets of genes. The UMAP intentionally covers
# three cells in a different order from the four metadata rows.
parts <- list(A=counts[1:2,1:2], B=counts[2:3,3:4])
obj <- CreateSeuratObject(counts=CreateAssay5Object(counts=parts))
obj@meta.data[["样本 / 组"]] <- factor(c("乙","甲","乙",NA), levels=c("乙","甲"))
obj@meta.data[["原值"]] <- c("中文","NA","",NA)
obj@meta.data[["cluster"]] <- c(3L, 4L, NA_integer_, 5L)
obj@meta.data[["active.ident"]] <- rep("original", 4)
obj@active.ident <- setNames(factor(rev(ids)), rev(ids))
xy <- matrix(c(4,1,3,14,11,13), ncol=2,
             dimnames=list(c("B2","A1","B1"), c("UMAP_1","UMAP_2")))
obj@reductions[["umap"]] <- CreateDimReducObject(embeddings=xy, key="UMAP_", assay="RNA")
saveRDS(obj,"分层.rds")
saveRDS(list(no="object"), "unsupported.rds")
if (requireNamespace("SingleCellExperiment", quietly = TRUE)) {
    sce <- SingleCellExperiment::SingleCellExperiment(
        assays=list(counts=counts, logcounts=log1p(counts)),
        reducedDims=list(UMAP=cbind(1:4,11:14)))
    saveRDS(sce, "sce.rds")
}
"""


class TestRReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            exe = find_rscript()
        except FileNotFoundError as error:
            raise unittest.SkipTest(str(error))
        cls.work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.work.cleanup)
        cls.folder = Path(cls.work.name)
        (cls.folder / "fixture.R").write_text(FIXTURE, encoding="utf-8")
        env = os.environ.copy()
        if os.name == "nt":
            for key in ("LANG", "LC_ALL", "LC_CTYPE"):
                env.pop(key, None)
        status = subprocess.run([exe, "--vanilla", "fixture.R"], cwd=cls.folder, env=env)
        if status.returncode == 77:
            raise unittest.SkipTest("Requires SeuratObject 5")
        status.check_returncode()

    def open_reader(self, name):
        reader = RReader(self.folder / name)
        self.addCleanup(reader.close)
        return reader

    def test_split_aligned(self):
        r = self.open_reader("分层.rds")
        self.assertEqual(r.meta.index.tolist(), ["A1", "A2", "B1", "B2"])
        self.assertEqual(r.meta["active.ident.1"].tolist(), r.meta.index.tolist())
        self.assertEqual(r.meta["active.ident"].iloc[0], "original")
        self.assertEqual(r.meta["样本 / 组"].cat.categories.tolist(), ["乙", "甲"])
        self.assertTrue(pd.isna(r.meta["样本 / 组"].iloc[-1]))
        self.assertEqual(r.meta["原值"].tolist(), ["中文", "NA", "", None])
        self.assertEqual(r.meta["cluster"].astype("string").fillna("-").tolist(), ["3", "4", "-", "5"])
        np.testing.assert_allclose(r.embeddings["umap"],
                                   [[1, 11], [np.nan, np.nan], [3, 13], [4, 14]])
        src = r.sources[0]
        self.assertIn("合并", src)
        self.assertEqual(r.genes(src), ["Gene-A", "Gene-B", "Gene-C"])
        np.testing.assert_allclose(r.expression(src, ["Gene-C", "Gene-B", "Gene-A"]),
                                   [[np.nan, 2, 1], [np.nan, 5, 4],
                                    [9, 8, np.nan], [12, 11, np.nan]])
        np.testing.assert_allclose(r.expression("RNA / counts.B", ["Gene-B"]),
                                   [[np.nan], [np.nan], [8], [11]])

    def test_legacy(self):
        r = self.open_reader("legacy.rds")
        self.assertEqual(r.embeddings, {})
        with self.assertRaisesRegex(ValueError, "未找到基因"):
            r.expression("RNA / counts", ["missing"])
        np.testing.assert_allclose(r.expression("RNA / counts", ["Gene-C", "Gene-A"]),
                                   [[3, 1], [6, 4], [9, 7], [12, 10]])

    def test_sce(self):
        if not (self.folder / "sce.rds").is_file():
            self.skipTest("SingleCellExperiment not available")
        r = self.open_reader("sce.rds")
        self.assertEqual(r.sources[0], "logcounts")
        np.testing.assert_allclose(r.embeddings["UMAP"][:, 0], [1, 2, 3, 4])
        np.testing.assert_allclose(r.expression("logcounts", ["Gene-A"])[:, 0],
                                   np.log1p([1, 4, 7, 10]))

    def test_unsupported(self):
        with self.assertRaisesRegex(ValueError, "Seurat"):
            self.open_reader("unsupported.rds")


if __name__ == "__main__":
    unittest.main()
