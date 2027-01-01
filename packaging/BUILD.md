# Build the Windows x64 desktop app

These instructions build the portable desktop package from the repository root. To run the browser interface without packaging, follow [Run from source](../README.md#run-from-source).

Use a fresh build directory on Windows x64. Run the commands in one PowerShell session. Stop if a command fails. Keep the build environment, staging directory, test output and release ZIP separate.

## 1. Prepare the build environment

The build uses a standalone, relocatable CPython 3.11 x64 installation with Tcl/Tk, a Windows CRAN R installation, the .NET Framework x64 C# compiler, PowerShell and the WebView2 SDK. The target computer needs the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) and .NET Framework 4.7.2 or later.

Make sure `python` resolves to the standalone CPython installation. The Python bundler derives the base installation from `sys.base_prefix`, copies its standard library and uses wheel metadata to collect application dependencies. A Conda environment may depend on libraries outside the copied directories.

```powershell
$ErrorActionPreference = 'Stop'
$work = Join-Path ([IO.Path]::GetTempPath()) ('umap-build-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$out = Join-Path $work 'portable'
$venv = Join-Path $work 'venv'
python -m venv $venv
$py = Join-Path $venv 'Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt packaging
& $py -c "import sys, tkinter, struct; print(sys.version, sys.base_prefix, struct.calcsize('P') * 8)"
```

For R, use a dedicated, writable Windows installation with the standard and recommended packages and the installation file manifests. The R bundler reads packages directly from `library` under the selected R home. Packages installed only in a user library will be missing from the build.

In that R installation, prepare the runtime dependencies with Windows binary packages. Check that the displayed library is the intended build library before installing.

```r
print(.Library)
.libPaths(.Library, include.site = FALSE)
install.packages(c("jsonlite", "Matrix", "SeuratObject", "Seurat", "BiocManager"),
                 lib = .Library, type = "binary")
BiocManager::install(c("SingleCellExperiment", "SummarizedExperiment"),
                     lib = .Library, type = "binary", ask = FALSE, update = FALSE)
```

Back in PowerShell, make sure `Rscript` on `PATH` points to the installation you prepared. Download the [Microsoft.Web.WebView2 1.0.2903.40 NuGet package](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.2903.40) and supply the downloaded `.nupkg` when prompted.

```powershell
$rHome = (& Rscript --vanilla -e 'cat(R.home())').Trim()
$sdk = Read-Host 'Full path to the Microsoft.Web.WebView2 .nupkg'
Get-Item -LiteralPath $sdk
Get-Item -LiteralPath (Join-Path $rHome 'bin\Rscript.exe')
& $py -m unittest discover -s tests -v
```

## 2. Stage the runtimes and compile the launcher

Use empty runtime destinations. The R bundler follows the `Depends` and `Imports` fields in package descriptions. The staging step copies the app, language resources, project license, quick-start guide and WebView2 files into the portable folder.

```powershell
& $py -I -B packaging/bundle_python.py (Join-Path $out 'runtime\python')
& $py -B packaging/bundle_r.py (Join-Path $out 'runtime\R') --source $rHome
& $py -B packaging/stage.py $out --webview2 $sdk
& .\packaging\build_launcher.ps1 -Destination $out
& $py -B packaging/inventory.py $out --audit
```

Review the generated third-party inventory, notices and audit results. Check the Python package list in `runtime/python/versions.txt` and the R package list in `runtime/R/PACKAGES.tsv`. For a missing license file, consult the matching upstream release and include the applicable text before regenerating the inventory. The [MIT license](../LICENSE) applies to the project code. Third-party components retain their own licenses.

## 3. Test the staged application

```powershell
& $py -B packaging/test_seurat_runtime.py $out
& $py -B packaging/smoke_portable.py $out
& (Join-Path $out 'UMAP Studio.exe')
```

The Seurat test uses a generated object to check namespace loading, SCT assays and coordinate alignment. The smoke test starts the packaged service with an isolated environment, checks the runtime paths, renders the demo and verifies exports. For additional coverage, pass `--rds` and `--h5ad` with trusted synthetic fixtures outside the staging directory. The optional `--genes` argument takes gene names shared by the fixtures.

In the desktop window, switch between English and Chinese, replay the tour and export a plot. Open a second window, close it and confirm the first remains responsive. Close the app before archiving.

## 4. Create and verify the archive

Use a new ZIP filename. The release script checks the staging tree, writes the ZIP, reads it back and creates a SHA-256 sidecar.

```powershell
$zip = Join-Path $work 'UMAPStudio-Windows-x64.zip'
& $py -B packaging/release.py $out $zip
$expected = (Get-Content -LiteralPath "$zip.sha256" -First 1).Split(' ')[0]
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
    throw 'Archive checksum mismatch'
}
$check = Join-Path $work 'Unpacked build'
& $py -m zipfile -e $zip $check
$app = Join-Path $check 'UMAP Studio'
& $py -B packaging/smoke_portable.py $app
Get-Item -LiteralPath $zip, "$zip.sha256"
```

Before distributing a build, verify it on a Windows x64 computer without a separate Python or R installation. Check file selection, non-ASCII paths, plots, exports and shutdown. Keep test fixtures, logs and local settings out of the archive.
