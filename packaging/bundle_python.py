"""Build a relocatable Python runtime from an existing CPython 3.11 venv of wheels.

Use a standalone python-build-standalone base install, not a conda environment.
Only RECORD-listed files from the selected dependencies are staged.
"""
from importlib.metadata import distribution
import argparse
import os
import re
from pathlib import Path
import shutil
import sys
from packaging.requirements import Requirement


def stage(out):
    base = Path(sys.base_prefix)
    if os.name != 'nt' or sys.version_info[:2] != (3, 11) or not (base / 'tcl').is_dir():
        raise RuntimeError("Use standalone CPython 3.11 x64 with Tk on Windows")
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise FileExistsError('Select an empty target')
    out.mkdir(parents=True, exist_ok=True)
    count = size = 0

    def add(source, target):
        nonlocal count, size
        dest = out / target
        if dest.exists():
            if dest.read_bytes() != source.read_bytes():
                raise ValueError('File collision: '+str(target))
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        count += 1
        size += source.stat().st_size

    for p in base.iterdir():
        if p.suffix.lower() in ('.exe','.dll') or p.name == 'LICENSE.txt':
            add(p, p.name)
    for folder in ['Lib', 'DLLs', 'tcl']:
        for root, directories, files in os.walk(base / folder):
            directories[:] = [d for d in directories if d not in {
                'site-packages', '__pycache__', 'test', 'tests', 'idlelib', 'turtledemo', 'ensurepip',
                'venv', 'nmake', 'tix8.4.3'}]
            for f in files:
                p = Path(root, f)
                if p.suffix in {'.pyc', '.pdb', '.lib', '.sh'} or f.startswith(('_test','_ctypes_test')):
                    continue
                add(p,p.relative_to(base))
    manifest = {}
    todo = 'pandas matplotlib h5py anndata scipy numpy pillow'.split()
    while todo:
        d = distribution(todo.pop())
        name = d.metadata['Name']
        if name in manifest:
            continue
        manifest[name] = d.version
        for item in d.requires or []:
            req = Requirement(item)
            if req.marker is None or req.marker.evaluate():
                todo.append(req.name)
        for entry in d.files or ():
            path = Path(entry)
            if path.is_absolute() or set(path.parts).intersection({
                '..', '__pycache__', 'tests', 'test', 'benchmarks', 'direct_url.json',
                'uv_cache.json', 'uv_build.json', 'REQUESTED', 'INSTALLER'
            }) or path.suffix in {'.pyc','.pdb','.pth','.pyi'}:
                continue
            source = Path(d.locate_file(entry))
            if not source.is_file():
                raise FileNotFoundError(source)
            add(source, Path("Lib/site-packages") / path)
    # Disable registry, site customizations, user packages and environment search paths.
    (out/'python311._pth').write_text("Lib\nDLLs\n.\nLib/site-packages\n",encoding='ascii')
    (out/'versions.txt').write_text("CPython "+sys.version.split()[0]+"\n"+
            "".join(f"{key}=={manifest[key]}\n" for key in sorted(manifest, key=str.lower)),encoding="utf-8")
    print("Staged",len(manifest),"packages in", count,"files,", round(size/1048576,1),"MiB")


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument("out",type=Path)
    stage(args.parse_args().out)
