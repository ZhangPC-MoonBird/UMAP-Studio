"""Stage portable app sources without copying private local files or interpreter caches."""
from pathlib import Path
import argparse
from shutil import copyfile
from zipfile import ZipFile

here=Path(__file__).resolve().parent
source=here.parent
args=argparse.ArgumentParser()
args.add_argument("root",type=Path)
args.add_argument("--webview2",type=Path)
cfg=args.parse_args()
root=cfg.root.resolve()
app=root/"app"
(app/"ui").mkdir(exist_ok=True,parents=True)
for file in ["app.py","dataset.py","demo.py","h5_reader.py","r_reader.py","plots.py","spatial_plot.py","ui/spatial.js",
             "languages.py","messages.py","ui/en_static.json","ui/en_scripts.json",
             "choose_file.py","read_object.R","ui/index.html","ui/app.js","ui/style.css","ui/icon.svg",
             "ui/tour.js","ui/tour.css","ui/viewport.js","ui/workspace.js","ui/workspace.css","ui/colors.js"]:
    copyfile(source/file,app/file)
copyfile(here/"bootstrap.py",app/"bootstrap.py")
for filename in ["使用说明.txt","Quickstart.txt","创建桌面快捷方式.cmd","UMAP Studio.exe.config"]:
    if (here/filename).exists():
        (root/filename).write_bytes((here/filename).read_text(encoding="utf8").replace("\n","\r\n").encode(
            "utf-8-sig" if filename.endswith(".txt") else "utf-8"))
copyfile(source/"LICENSE",root/"LICENSE")
copyfile(root/"创建桌面快捷方式.cmd",root/"Create desktop shortcut.cmd")
ui=app/"ui"
def change(file,edits):
    doc=file.read_text(encoding="utf8")
    for before,after in edits.items():
        if before not in doc:
            raise ValueError("UI string missing: "+before)
        doc=doc.replace(before,after)
    file.write_text(doc,encoding="utf8")
change(ui/"index.html",{
    "启动脚本":"UMAP Studio.exe",
    "使用帮助<button":"使用帮助 · v1.4 预览版<button",
    "文件保存到浏览器下载位置。":"导出文件保存在下载文件夹。",
    "关闭网页约 4 分钟后本地服务退出，也可在这里直接退出。":"关闭软件窗口即可结束本次会话。",
})
change(ui/"app.js",{"已生成，请查看浏览器下载。":"已生成，请查看下载文件夹。"})
reader=app/"r_reader.py"
source_code=reader.read_text(encoding="utf8")
reader.write_text(source_code[:source_code.index('def find_rscript()')] + '''
def find_rscript() -> str:
    exe = Path(__file__).resolve().parents[1] / 'runtime/R/bin/Rscript.exe'
    if not exe.is_file():
        raise FileNotFoundError("请完整解压便携包，内置 Rscript 文件缺失。")
    return str(exe)


''' + source_code[source_code.index('class RReader:'):], encoding='utf8')
if cfg.webview2:
    dest=app/"windows"
    dest.mkdir(exist_ok=True)
    with ZipFile(cfg.webview2) as z:
        for key in ["lib/net462/Microsoft.Web.WebView2.Core.dll","lib/net462/Microsoft.Web.WebView2.WinForms.dll",
                    "runtimes/win-x64/native/WebView2Loader.dll","LICENSE.txt","NOTICE.txt"]:
            (dest/Path(key).name).write_bytes(z.read(key))
