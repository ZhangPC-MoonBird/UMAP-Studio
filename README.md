# UMAP Studio

[Windows x64 preview · v1.4.0-preview.1](https://github.com/ZhangPC-MoonBird/UMAP-Studio/releases/tag/v1.4.0-preview.1) · [简体中文](README.zh-CN.md) · [Report an issue](https://github.com/ZhangPC-MoonBird/UMAP-Studio/issues)

Explore processed single-cell and spatial transcriptomics data on your computer. Open a Seurat or SingleCellExperiment `.rds` file or an AnnData `.h5ad` file, switch between cluster labels and sample groups, and plot genes on the saved embedding or tissue section.

UMAP Studio reads the stored coordinates, annotations and expression values. It leaves the input files unchanged and does not rerun clustering, normalization or dimensionality reduction.

![Cluster map and interactive legend for simulated cells in UMAP Studio](docs/images/overview-en.png)

## Quick start on Windows

1. Download the portable Windows x64 archive from the [release page](https://github.com/ZhangPC-MoonBird/UMAP-Studio/releases/tag/v1.4.0-preview.1). Extract the entire archive and run **UMAP Studio.exe**. Keep the accompanying folders together.
2. Try the simulated dataset or choose **Open files** to load your own data. **Only open RDS files from trusted sources.**
3. In **Clusters & samples**, choose a field under **Color by**. In the demo, try `celltype` and then split by `condition`. Scroll to zoom, drag to pan and double-click to reset.
4. In **Gene expression**, paste `Tnnt2 Col1a1 Pecam1` and press Enter. Choose **Export PDF** to save the active plot. The adjacent menu offers SVG, PNG, TIFF and CSV.

The portable build includes Python and R. It requires Windows 10 or 11 x64, .NET Framework 4.7.2 or later and the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). The interface follows your system language initially. Use **English** or **中文** to switch languages. Your preference is saved. Replay the walkthrough from **Help → Guided tour**.

## What you can explore

| Input | Grouping fields | Coordinates | Expression |
| --- | --- | --- | --- |
| Seurat RDS | `meta.data`, current identities (`active.ident`) | Saved reductions and supported spatial images | Assay layers, including RNA, SCT and Spatial |
| SingleCellExperiment RDS | `colData` | `reducedDims` | `assays` |
| AnnData H5AD | `obs` | `obsm`, including `X_umap`, `X_pca` and `spatial` | `X`, `layers`, `raw.X` |

Field names come from each object. Select any two saved principal components, compare files side by side, or open a dataset in a separate window. Each dataset retains its own coordinates and filters. Independently computed embeddings do not share a coordinate system.

**Spatial sections.** Select one section or view all sections with a shared scale per gene. Rotation moves the spots and tissue image together. A matching image and scale information are needed for an overlay. PDF and SVG preserve vector spots and text. Hide the raster tissue image for an entirely vector export.

![Spatial gene expression across simulated tissue sections](docs/images/spatial-en.png)

**Interpreting plots.** Violin plots show the median and interquartile range. Composition plots use the remaining cells in each x-axis group after filtering. Dot color shows mean expression and dot area shows the fraction of measured values above zero. For centered or scaled layers, that fraction does not measure detection. Before comparing expression across files, check the layer units and use matching color limits.

## Run from source

From the repository root, use Python 3.11 with Tk. The following commands run the browser interface in Windows PowerShell.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

H5AD works without R. For RDS, install R, make `Rscript` available on `PATH` or set `UMAPSTUDIO_RSCRIPT` to its executable, and run the relevant commands in R.

```r
install.packages(c("jsonlite", "Matrix"))

# Seurat objects, including SCT assays
install.packages(c("SeuratObject", "Seurat"))

# SingleCellExperiment objects
install.packages("BiocManager")
BiocManager::install(c("SingleCellExperiment", "SummarizedExperiment"))
```

Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` to check the readers and plots. Desktop build scripts are in [packaging](packaging/).

## Privacy, limits and feedback

The application serves its interface on `127.0.0.1` and processes files locally. Each RDS opens in a separate R process, so large comparisons can require substantial memory. Disk-backed objects may need their original matrix files. Some H5AD compression formats require additional plugins.

When [reporting a problem](https://github.com/ZhangPC-MoonBird/UMAP-Studio/issues), include the app version, operating system, file format, steps to reproduce and a redacted error message. Use simulated examples. Please keep private datasets, sample identifiers, file paths and credentials out of public issues.

The [MIT license](LICENSE) covers UMAP Studio code. Third-party runtimes and packages retain their own licenses.
