"""Portable Windows entry. All overrides are local to this process and its children."""
import os
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
runtime = here.parent / "runtime"
py = runtime / "python"
r = runtime / "R"
sys.path.insert(0,str(here))
from languages import default_language
zh = default_language() == "zh"
if not Path(sys.executable).samefile(py / "python.exe"):
    raise RuntimeError("请使用随附的 UMAP Studio.exe 启动。" if zh else "Run UMAP Studio.exe from the extracted folder.")
if not (r / "bin/Rscript.exe").is_file():
    raise RuntimeError("未找到随附的 R。请完整解压压缩包。" if zh else "R is missing. Extract the entire archive before launching.")
win = Path(os.environ["SystemRoot"])
cache = Path(os.environ.get("LOCALAPPDATA", os.environ["TEMP"])) / "UMAP Studio" / "matplotlib"
for key in list(os.environ):
    if key.upper().startswith(("PYTHON", "CONDA_", "R_LIBS", "R_ENVIRON", "R_PROFILE")):
        os.environ.pop(key,None)
os.environ.update({
    "PATH": os.pathsep.join(str(p) for p in (r/"bin/x64", r/"bin", py, py/"DLLs", win/"System32", win)),
    "UMAPSTUDIO_RSCRIPT": str(r / "bin/Rscript.exe"), "UMAPSTUDIO_PYTHON":sys.executable,
    "R_HOME":str(r), "R_LIBS":str(r/"library"), "R_LIBS_USER":"NULL", "R_LIBS_SITE":"NULL",
    "TCL_LIBRARY":str(py/"tcl/tcl8.6"), "TK_LIBRARY":str(py/"tcl/tk8.6"),
    "MPLCONFIGDIR":str(cache), "MPLBACKEND":"Agg", "PYTHONNOUSERSITE":"1",
    "OPENBLAS_NUM_THREADS":"1", "OMP_NUM_THREADS":"1",
})
if __name__ == '__main__':
    from app import main
    main()
