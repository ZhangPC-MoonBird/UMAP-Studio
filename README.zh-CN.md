# UMAP Studio

[Windows x64 预览版 · v1.4.0-preview.1](https://github.com/ZhangPC-MoonBird/UMAP-Studio/releases/tag/v1.4.0-preview.1) · [English](README.md) · [反馈问题](https://github.com/ZhangPC-MoonBird/UMAP-Studio/issues)

UMAP Studio 用于在本机查看已处理好的单细胞和空间转录组数据。打开 Seurat 或 SingleCellExperiment 的 `.rds` 文件，或 AnnData 的 `.h5ad` 文件，就能切换分群和样本字段，在已有降维坐标或组织切片上查看基因表达。

软件沿用文件中保存的坐标、注释和表达值，不修改输入文件，也不重新聚类、归一化或降维。

![UMAP Studio 中的模拟细胞分群与交互图例](docs/images/overview-zh.png)

## Windows 快速上手

1. 从[发布页面](https://github.com/ZhangPC-MoonBird/UMAP-Studio/releases/tag/v1.4.0-preview.1)下载 Windows x64 便携包，完整解压后双击 **UMAP Studio.exe**。请保留同目录下的配套文件夹。
2. 先用模拟数据试画，或点击「打开数据」选择自己的文件。**请只打开来源可信的 RDS 文件。**
3. 在「分群与样本」中选择着色字段。使用模拟数据时，可按 `celltype` 着色，再用 `condition` 分面。滚轮缩放，拖动平移，双击复位。
4. 切到「基因表达」，粘贴 `Tnnt2 Col1a1 Pecam1` 并回车。点击「导出 PDF」保存当前图形，旁边的菜单还提供 SVG、PNG、TIFF 和 CSV。

便携包内置 Python 和 R。运行环境需要 Windows 10 或 11 x64、.NET Framework 4.7.2 或更高版本以及 [Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。首次启动时界面跟随系统语言。点击「English」或「中文」即可切换，软件会记住选择。可从「使用帮助 → 新手引导」重看演示。

## 支持的数据与图形

| 输入对象 | 分组字段 | 坐标 | 表达矩阵 |
| --- | --- | --- | --- |
| Seurat RDS | `meta.data` 和当前身份 `active.ident` | 已保存的降维结果及支持的空间图像 | RNA、SCT、Spatial 等 assay 中的表达层 |
| SingleCellExperiment RDS | `colData` | `reducedDims` | `assays` |
| AnnData H5AD | `obs` | `obsm` 中的 `X_umap`、`X_pca`、`spatial` 等 | `X`、`layers`、`raw.X` |

软件保留各对象的原始字段名。可以任选两个已保存的主成分作图，也可以并排比较多个文件，或在独立窗口中打开一份数据。不同对象分别保留坐标和筛选条件。独立计算的降维结果不共享坐标系，不能直接按位置对应。

**空间表达。** 可以逐张查看组织切片，也可以在全部切片中对同一基因使用统一色阶。旋转时组织图像和空间点一起转动。叠加底图需要与切片匹配的图像和缩放信息。PDF 和 SVG 保留矢量点位与文字，关闭组织底图可导出纯矢量图。

![多张模拟组织切片上的空间基因表达](docs/images/spatial-en.png)

**如何读图。** 小提琴图标出中位数和四分位距。组成柱状图以筛选后各横轴组内的细胞数为分母。气泡图的颜色表示组内均值，面积表示有效测量中数值大于零的比例。中心化或缩放后的正值比例不能当作检出率。跨文件比较表达强弱前，请确认表达层的单位可比，并设置相同的色阶上下限。

## 从源码运行

准备带有 Tk 的 Python 3.11。在仓库根目录打开 Windows PowerShell，运行以下命令启动浏览器界面。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

只使用 H5AD 时无需 R。要打开 RDS，请安装 R，将 `Rscript` 加入 `PATH`，或把环境变量 `UMAPSTUDIO_RSCRIPT` 设为其可执行文件的完整路径。在 R 中按对象类型安装所需的包。

```r
install.packages(c("jsonlite", "Matrix"))

# Seurat 对象，包括 SCT assay
install.packages(c("SeuratObject", "Seurat"))

# SingleCellExperiment 对象
install.packages("BiocManager")
BiocManager::install(c("SingleCellExperiment", "SummarizedExperiment"))
```

运行 `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` 检查数据读取和绘图功能。桌面版构建脚本见 [packaging](packaging/)。

## 隐私、限制与反馈

软件通过 `127.0.0.1` 提供本地界面，文件在本机处理。每份 RDS 使用一个独立的 R 进程，同时打开多个大文件会占用较多内存。引用外部矩阵的对象可能仍需要原始矩阵文件，某些 H5AD 压缩格式需要额外插件。

[反馈问题](https://github.com/ZhangPC-MoonBird/UMAP-Studio/issues)时，请注明软件版本、操作系统、文件格式、复现步骤和脱敏后的报错信息。建议用模拟数据演示。请勿在公开讨论中上传私人数据、样本标识、文件路径或访问凭据。

[MIT 许可证](LICENSE)适用于 UMAP Studio 自身代码。第三方运行时和软件包沿用各自的许可条款。
