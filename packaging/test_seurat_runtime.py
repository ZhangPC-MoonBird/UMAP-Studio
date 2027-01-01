"""Regression for RDS objects whose deserialization requires the Seurat namespace.

Run: python -B packaging/test_seurat_runtime.py <unpacked portable directory>
The test itself always runs under the chosen bundle's Python and R.
"""
import argparse
from contextlib import closing
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


FIXTURE = r"""
args <- commandArgs(trailingOnly = TRUE)
canonical <- function(p) tolower(normalizePath(p, winslash = "/", mustWork = TRUE))
root <- canonical(args[1L])
lib <- canonical(file.path(root, "library"))
stopifnot(canonical(R.home()) == root, all(canonical(.libPaths()) == lib))

if (args[2L] == "write") {
    suppressPackageStartupMessages(library(Seurat))
    stopifnot("package:Seurat" %in% search(), "Seurat" %in% loadedNamespaces())
    ids <- c("C1", "C2", "C3")
    counts <- matrix(c(1, 2, 3, 4, 5, 6), nrow = 2,
                     dimnames = list(c("Clu", "Tnnt2"), ids))
    obj <- CreateSeuratObject(counts = Matrix::Matrix(counts, sparse = TRUE))
    # Inspecting an SCTAssay needs actual Seurat class definitions, even if the
    # serialized object does not contain a closure bound to its namespace.
    obj[["SCT"]] <- CreateSCTAssayObject(data = Matrix::Matrix(log1p(counts), sparse = TRUE))
    xy <- matrix(c(30, 10, 20, -3, -1, -2), ncol = 2,
                 dimnames = list(ids[c(3, 1, 2)], c("UMAP_1", "UMAP_2")))
    obj@reductions[["umap"]] <- CreateDimReducObject(embeddings = xy,
                                                       key = "UMAP_", assay = "RNA")
    # A bare Seurat object can load with just SeuratObject. Force serialization
    # of a real namespace reference and a closure from the full Seurat package.
    saveRDS(obj, "sct.rds")
    obj@misc$namespace <- asNamespace("Seurat")
    obj@misc$plotter <- Seurat::DimPlot
    saveRDS(obj, "namespace.rds")
} else {
    # Fresh R process. Do not call library() or asNamespace() before readRDS().
    stopifnot(!("Seurat" %in% loadedNamespaces()))
    obj <- readRDS("namespace.rds")
    stopifnot("Seurat" %in% loadedNamespaces(),
              identical(obj@misc$namespace, asNamespace("Seurat")),
              identical(environment(obj@misc$plotter), asNamespace("Seurat")))
}
for (pkg in c("Seurat", "SeuratObject", "Matrix")) {
    actual <- canonical(getNamespaceInfo(asNamespace(pkg), "path"))
    stopifnot(actual == canonical(file.path(lib, pkg)))
}
cat("PASS bundled Seurat", as.character(packageVersion("Seurat")), args[2L], "\n")
"""


def run_test(root):
    runtime = root / "runtime"
    reader_path = root / "app" / "r_reader.py"
    r_home = runtime / "R"
    rscript = r_home / "bin" / "Rscript.exe"
    # Execute the same isolated-environment initialization as the GUI.
    runpy.run_path(str(root / "app" / "bootstrap.py"))
    import numpy as np
    import r_reader
    if (not Path(r_reader.__file__).samefile(reader_path)
            or not Path(r_reader.find_rscript()).samefile(rscript)):
        raise RuntimeError("Expected the bundled reader and Rscript")
    for key, value in list(os.environ.items()):
        if (key == "LANG" or key.startswith("LC_")) and value.upper() in ("C.UTF-8", "C.UTF8"):
            os.environ.pop(key)
    Path("fixture.R").write_text(FIXTURE, encoding="utf-8")
    for phase in ("write", "read"):
        subprocess.run([str(rscript), "--vanilla", "fixture.R", str(r_home), phase],
                       check=True, timeout=120)
    with closing(r_reader.RReader("sct.rds")) as reader:
        assert reader.sources[0] == "SCT / data", reader.sources
        np.testing.assert_allclose(reader.expression("SCT / data", ["Tnnt2","Clu"]),
                                   np.log1p([[2, 1], [4, 3], [6, 5]]))
    with closing(r_reader.RReader("namespace.rds")) as reader:
        np.testing.assert_array_equal(reader.meta.index.tolist(), ["C1", "C2", "C3"])
        np.testing.assert_array_equal(reader.embeddings["umap"], [[10, -1], [20, -2], [30, -3]])
        np.testing.assert_array_equal(reader.genes("RNA / counts"), ["Clu", "Tnnt2"])
        values = reader.expression("RNA / counts", ["Tnnt2", "Clu"])
        np.testing.assert_array_equal(values, [[2, 1], [4, 3], [6, 5]])
    print("PASS bundled RReader: Seurat namespace, UMAP and expression alignment")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if args.worker:
        run_test(root)
        return
    with tempfile.TemporaryDirectory(prefix="studio-seurat-") as work:
        env = os.environ.copy()
        win = Path(os.environ["SystemRoot"])
        env["PATH"] = os.pathsep.join([str(win / "System32"), str(win)])
        for name in ("R_HOME", "R_LIBS", "R_LIBS_USER", "R_LIBS_SITE", "UMAPSTUDIO_RSCRIPT",
                     "PYTHONPATH", "PYTHONHOME"):
            env[name] = str(Path(work) / "missing")
        for name in ("HOME", "R_USER", "TEMP", "TMP", "LOCALAPPDATA"):
            env[name] = work
        python = root / "runtime" / "python" / "python.exe"
        result = subprocess.run([str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                                 str(root), "--worker"], cwd=work, env=env, timeout=360)
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
