"""Build and read back the portable archive. Reject debug output and accidental data."""
from pathlib import Path
import argparse
import hashlib
import re
import zipfile

def build(root,archive):
    allowed={"app","runtime","第三方组件","使用说明.txt","创建桌面快捷方式.cmd",
             "Quickstart.txt","Create desktop shortcut.cmd","LICENSE",
             "UMAP Studio.exe","UMAP Studio.exe.config","UMAP Studio.ico"}
    assert set(p.name for p in root.iterdir())==allowed, "Check the distribution root for missing or stray files"
    expected=["runtime/python/python.exe","runtime/R/bin/Rscript.exe","app/ui/tour.js",
              "app/windows/WebView2Loader.dll","第三方组件/依赖清单.csv","app/bootstrap.py",
              "runtime/R/library/Seurat/DESCRIPTION", "runtime/R/library/SeuratObject/DESCRIPTION",
              "app/ui/workspace.js","app/ui/workspace.css","app/ui/viewport.js","app/ui/colors.js",
              "app/ui/spatial.js","app/spatial_plot.py","app/languages.py","app/messages.py",
              "app/ui/en_static.json","app/ui/en_scripts.json"]
    assert all((root/p).is_file() for p in expected)
    files=[]
    reject={".log",".h5ad",".rdata",".ipynb",".pdb",".pyc",".lnk",".rhistory",".renviron",".bak",".pfx"}
    privacy=[str(p).encode() for p in (Path.home(),Path.cwd(),root.parent) if len(str(p))>5]
    for item in sorted(root.rglob("*")):
        assert not item.is_symlink()
        if not item.is_file():
            continue
        rel=item.relative_to(root).as_posix()
        if item.suffix.lower()==".pyc" and "__pycache__" in item.parts:
            continue
        if item.suffix.lower() in reject or ("__pycache__" in item.parts):
            raise ValueError("Disallowed file "+rel)
        if not rel.startswith("runtime/"):
            assert item.suffix.lower() not in [".rds",".rda",".xlsx"]
            content=item.read_bytes()
            assert not any(s in content or s.replace(b"\\",b"/") in content or s.decode().encode("utf-16le") in content for s in privacy),rel
        files.append((item,"UMAP Studio/"+rel))
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p,key in files:
            z.write(p,key)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert len(z.infolist())==len(files)
        print("Validated files",len(files),"uncompressed",sum(i.file_size for i in z.infolist()),
              "compressed",archive.stat().st_size,"longest relative name",max(map(len,z.namelist())))
    sha=hashlib.sha256()
    with archive.open("rb") as src:
        for block in iter(lambda:src.read(1<<20),b""):
            sha.update(block)
    archive.with_suffix(".zip.sha256").write_text(sha.hexdigest()+"  "+archive.name+"\n",encoding="utf8")
    print(sha.hexdigest())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("archive",type=Path)
    a=p.parse_args()
    build(a.root.resolve(),a.archive.resolve())
