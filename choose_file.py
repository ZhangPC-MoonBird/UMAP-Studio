import json
import sys
from tkinter import Tk, filedialog

if __name__ == "__main__":
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        files = filedialog.askopenfilenames(
            parent=root, title="Open data files (use Ctrl or Shift to select multiple)" if sys.argv[1:]==["en"] else "打开单细胞数据（可按 Ctrl 或 Shift 多选）",
            filetypes=[("RDS / H5AD", "*.rds *.h5ad"), ("Seurat / SCE", "*.rds"),
                       ("AnnData", "*.h5ad")])
        print(json.dumps(list(files), ensure_ascii=False))
    finally:
        root.destroy()
