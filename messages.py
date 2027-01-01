"""Request-local translations for generated messages, never for user data."""
from contextvars import ContextVar
import re

_language = ContextVar("studio_language", default="zh")


def set_language(language):
    """Select the UI language in this request/thread only."""
    _language.set("en" if str(language).lower().split("-")[0] == "en" else "zh")


def tr(text):
    return english(text) if _language.get() == "en" else text


def using_english():
    return _language.get() == "en"


_TEXT = {
    "心脏细胞图谱": "Heart cell atlas",
    "切片": "Section",
    "(缺失)": "(Missing)",
    "(合并)": "(merged)",
    "请选择处理好的 .rds 或 .h5ad 文件。": "Select a processed .rds or .h5ad file.",
    "没有找到该文件，请检查路径和访问权限。": "File not found. Check the path and permissions.",
    "文件没有细胞。": "The file contains no cells.",
    "元数据列名有重复，无法唯一定位分组，请先处理重名列。": "Rename duplicate metadata columns before selecting a group.",
    "找不到所选降维结果，请从文件中已有的坐标选择。": "Select an embedding stored in the file.",
    "横轴和纵轴需要选择不同的分量。": "Select different components for the X and Y axes.",
    "降维坐标与细胞数不一致，已停止绘图。": "Cannot plot. The number of coordinates does not match the number of cells.",
    "请选择可用的表达矩阵。": "Select an available expression matrix.",
    "请先选择至少一个基因。": "Select at least one gene.",
    "一次最多展示 40 个基因。": "Select up to 40 genes at a time.",
    "表达矩阵与细胞数不一致，已停止绘图。": "Cannot plot. The expression matrix does not match the cell count.",
    "请选择元数据中的分组字段。": "Select a grouping field from the metadata.",
    "筛选后没有细胞，请至少勾选一个类别。": "No cells match the filter. Select at least one category.",
    "找不到模拟切片": "Demo section not found.",
    "找不到该表达矩阵": "Expression matrix not found.",
    "模拟数据中没有该基因": "This gene is not in the demo dataset.",
    "多个 obs 字段与切片名匹配但分配不一致。请在 obs.library_id 中明确标注切片。":
        "Multiple obs fields assign cells to different sections. Specify each section in obs.library_id.",
    "找不到与多张底图对应的切片编号，已停用空间叠加。请核对 obs.library_id。":
        "Cannot match coordinates to tissue images. Check obs.library_id to enable the overlay.",
    "文件缺少 obs 细胞信息，请选择 AnnData 格式的 .h5ad 文件。": "Missing obs. Select an AnnData .h5ad file.",
    "obs 未包含可读取的细胞。": "No readable cells in obs.",
    "降维矩阵的细胞名顺序不符且有重复值。": "Duplicate cell IDs prevent reordering the embedding.",
    "降维矩阵和 obs 中的细胞名不一致。": "Cell IDs in the embedding do not match obs.",
    "obs 有重复细胞名，已仅在本次显示中添加序号。": "Duplicate cell IDs in obs are numbered for display only.",
    "部分观测点缺少切片编号，未将它们叠加到其他切片。": "Spots without section IDs were omitted from the overlay.",
    "文件已关闭，请重新打开。": "The file is closed. Open it again.",
    "坐标行数与 obs 不一致。": "The number of coordinate rows does not match obs.",
    "请选择低、中、高三个有效颜色。": "Choose valid colors for low, middle and high values.",
    "色阶范围必须是有限数值。": "Color limits must be finite numbers.",
    "百分位需在 0 到 100 之间，且下限必须小于上限。":
        "Use percentiles from 0 to 100, with the lower limit below the upper limit.",
    "部分色阶的上下百分位值相同，已对这些色阶使用完整范围":
        "Some percentile limits were identical. Those color scales use the full range.",
    "手动色阶的下限必须小于上限。": "The lower color limit must be below the upper limit.",
    "未知的色阶范围模式。": "Unknown color range mode.",
    "色阶范围过大，请选择更小的区间。": "Choose a narrower color range.",
    "无法获取散点图预览坐标。": "Could not read scatter plot coordinates for the preview.",
    "矢量预览生成失败。": "Could not generate the vector preview.",
    "未知图形。": "Unknown plot type.",
    "画布过大，请减少分面、基因或分组数，或调整每行列数。":
        "The plot is too large. Use fewer facets, genes or groups, or adjust the number of columns.",
    "没有找到所选的降维坐标。可改选文件中其他坐标，或切换到统计图。":
        "Embedding not found. Select another embedding or a summary plot.",
    "所选细胞没有可用的二维坐标。": "The selected cells have no valid 2D coordinates.",
    "该列没有可绘制的数值，请切换为分类着色。": "This field has no numeric values. Use categorical colors.",
    "横轴与堆叠字段相同，可分别选择样本和细胞类型":
        "Both fields are the same. Try samples on the X axis and cell types in each stack.",
    "小提琴图请筛选至 60 组以内。": "Filter to 60 groups or fewer for a violin plot.",
    "气泡图请筛选至 75 组以内。": "Filter to 75 groups or fewer for a dot plot.",
    "不支持该格式。": "Unsupported file format.",
    "图片像素过多，请降低分辨率或改用矢量 PDF。": "The image is too large. Lower the resolution or export a vector PDF.",
    "无法读取 SVG 画布尺寸。": "Could not read the SVG dimensions.",
    "无法定位 SVG 散点图层。": "Could not locate the SVG scatter layer.",
    "请在 R 中安装 jsonlite 包。": "Install the jsonlite package in R.",
    "组织底图的像素范围无效。": "The tissue image contains invalid pixel values.",
    "请在 R 中安装 SeuratObject 包以打开 Seurat 数据。": "Install SeuratObject in R to open Seurat data.",
    "meta.data 需要唯一且非空的细胞名称。": "Cell names in meta.data must be unique and nonempty.",
    "请在 R 中安装 SingleCellExperiment 包。": "Install the SingleCellExperiment package in R.",
    "SingleCellExperiment 的细胞名称重复或缺失。": "The SingleCellExperiment object has duplicate or missing cell names.",
    "此 RDS 中没有 Seurat 或 SingleCellExperiment 对象。": "This RDS contains neither a Seurat nor a SingleCellExperiment object.",
    "元数据存在重复列名，请在 R 中确认列名唯一。": "Duplicate metadata column names found. Make them unique in R.",
    "降维分量编号无效。": "Invalid component index.",
    "所选分量不是数值型坐标。": "The selected components do not contain numeric coordinates.",
    "表达矩阵的行名或列名与表达层不符，无法安全对齐细胞。":
        "The matrix and layer have different row or column names. Cell alignment failed.",
    "未知的 R 读取操作。": "Unknown R reader operation.",
    "UMAPSTUDIO_RSCRIPT 指向的 Rscript 不存在。": "UMAPSTUDIO_RSCRIPT does not point to an existing Rscript executable.",
    "找不到 Rscript。请安装 R，或将环境变量 UMAPSTUDIO_RSCRIPT 设为其完整路径。":
        "Rscript not found. Install R or set UMAPSTUDIO_RSCRIPT to the full path to Rscript.",
    "请完整解压便携包，内置 Rscript 文件缺失。": "Bundled Rscript not found. Extract the entire portable archive.",
    "R 返回的数据长度与细胞数不符。": "The data returned by R does not match the cell count.",
    "RDS 已关闭，请重新打开。": "The RDS is closed. Open it again.",
    "没有可用的切片坐标。请检查 Seurat 的 images 或 H5AD 的 obsm/spatial。":
        "No spatial coordinates found. Check images in Seurat or obsm/spatial in H5AD.",
    "未找到所选切片，请重新选择。": "Section not found. Select another section.",
    "同一条形码属于多张切片，请选择单张查看。": "Some barcodes occur in multiple sections. View one section at a time.",
    "此切片在当前筛选下没有可显示的点。请更换切片或移除筛选。":
        "No spots in this section match the filter. Select another section or clear the filter.",
    "已跳过筛选后没有有效坐标的切片": "Sections with no valid coordinates after filtering were skipped.",
    "所选字段没有可显示的数值，请改用分类着色。": "This field has no numeric values. Use categorical colors.",
    "旋转角度无效。": "Invalid rotation angle.",
    "无匹配底图的切片仅显示原始空间点": "Sections without a matching tissue image show spots only.",
    "系统文件选择器无法打开，可以在输入框粘贴完整路径。": "Could not open the file picker. Paste the full file path instead.",
    "请选择文件或粘贴路径。": "Select a file or paste its path.",
    "未找到桌面启动器，请确认便携包完整。": "Desktop launcher not found. Extract the entire portable archive.",
    "新窗口启动失败，请检查软件目录和运行权限。": "Could not open a new window. Check the application folder and permissions.",
    "此数据已关闭，请重新打开。": "This dataset is closed. Open it again.",
    "无效操作。": "Invalid operation.",
    "不支持此格式。": "Unsupported file format.",
    "当前工作区已关闭。": "This workspace is closed.",
    "窗口授权已过期，请使用启动器重新打开。": "The session has expired. Reopen the app with the launcher.",
    "请求数据大小无效。": "Invalid request size.",
    "操作失败，请检查文件和所选字段。": "Check the input file and selected fields, then try again.",
}

# Messages emitted by the R reader may be prefixed with the original slide name.
_SLIDE_NOTES = {
    "没有可识别的点位或质心。": "No spot positions or centroids found.",
    "条形码重复、缺失或坐标无效。": "Duplicate or missing barcodes, or invalid coordinates.",
    "没有坐标能按完整条形码匹配当前数据。": "No coordinates match the complete barcodes in this dataset.",
    "缺少有效的图像缩放系数，仅显示坐标。": "Missing image scale factor. Showing coordinates only.",
    "点位超出底图范围，已停用底图以免错位。": "Some spots fall outside the image. The overlay has been disabled.",
}

# Anchored templates only. Interpolated names are data, even when written in Chinese.
_TEMPLATES = (
    (r"切片 (.+) 的坐标与元数据未对齐。", "Coordinates for section {} do not match the metadata."),
    (r"切片 (.+) 底图格式不支持，请关闭组织底图。", "Unsupported tissue image for section {}. Turn off the image overlay."),
    (r"“(.+)” 的分量编号应为 1 至 (\d+) 的整数。", "Choose an integer from 1 to {1} for a component of “{0}”."),
    (r"当前矩阵找不到 (.+)，请检查名称或切换表达矩阵。", "This matrix does not contain {}. Check the names or switch matrices."),
    (r"“(.+)” 取值过多，请换一个分类字段，或在分群图中使用连续着色。",
     "“{}” has too many distinct values. Select a categorical field or use continuous colors."),
    (r"“(.+)” 中的类别无法区分，请检查元数据类型。", "Some categories in “{}” are indistinguishable. Check the metadata type."),
    (r"(.+) 的稀疏矩阵索引不完整。", "Incomplete sparse matrix index in {}."),
    (r"(.+) 的细胞索引超出范围。", "Cell index out of range in {}."),
    (r"(.+) 的基因索引超出范围。", "Gene index out of range in {}."),
    (r"obsm/(.+) 的行名或维度与细胞不符，已跳过。", "Skipped obsm/{} because the row names or dimensions do not match the cells."),
    (r"(.+) 的维度或存储格式不匹配，已跳过。", "Skipped {} because its dimensions or storage format do not match."),
    (r"切片 (.+) 未匹配到底图，只显示原始坐标。", "No matching image for section {}. Showing coordinates only."),
    (r"切片 (.+) 的图像、缩放比例或坐标范围无效，只显示原始坐标。",
     "Invalid image, scale factor or coordinate range for section {}. Showing coordinates only."),
    (r"没有可用的表达矩阵 (.+)。", "Expression matrix {} is unavailable."),
    (r"在 (.+) 中找不到基因 (.+)。", "Gene {1} not found in {0}."),
    (r"([\d,]+) 个细胞有缺失表达，按基因排除，散点图以灰色显示",
     "Expression is missing in {} cells. Missing values are excluded per gene and shown in gray on scatter plots."),
    (r"“(.+)” 有 (\d+) 类，此图最多显示 (\d+) 类。请筛选细胞或更换字段。",
     "“{}” has {} categories. This plot supports up to {}. Filter cells or choose another field."),
    (r"当前有 (\d+) 个面板，请减少基因或分面类别，单次最多 (\d+) 个。",
     "This selection creates {} panels. Use fewer genes or facets to stay within {} panels."),
    (r"([\d,]+) 个细胞缺少坐标，已从散点图中排除", "The scatter plot omits {} cells without coordinates."),
    (r"此表达层未找到基因 (.+)", "This layer does not contain {}."),
    (r"找不到表达层 (.+)。", "Expression layer {} not found."),
    (r"找不到空间切片 (.+)。", "Spatial section {} not found."),
    (r"([\d,]+) 个点存在缺失值，缺失以灰色表示", "Gray marks missing values in {} spots."),
    (r"(.+) 有 (\d+) 个点超出底图边界，请核对坐标和缩放", "The image for {0} excludes {1} spots. Check the coordinates and scale."),
    (r"(.+) 隐藏零值后没有可见点", "No visible spots in {} after hiding zeros."),
)

# Only the final captured group may be an embedded exception.
_DETAILS = (
    (r"无法读取 obsm/(.+?)，已跳过。(.*)", "Could not read obsm/{}. This embedding was skipped."),
    (r"读取空间信息失败，其余视图仍可使用。(.*)", "Could not read spatial data. Other views are still available."),
    (r"读取 H5AD 失败。(.*)", "Could not read the H5AD file."),
    (r"无法读取切片 (.+?) 的底图，可关闭底图后重试。(.*)", "Could not read the image for section {}. Turn off the image and try again."),
    (r"无法读取 (.+?) 的第 (\d+)、(\d+) 分量。请检查坐标数据。(.*)", "Could not read components {1} and {2} of {0}. Check the coordinates."),
    (r"无法读取 (.+?) 的表达值。(.*)", "Could not read expression values from {}."),
    (r"表达矩阵 (.+?) 需要完整的 Seurat 包。请检查便携包是否完整解压。\s*(.*)",
     "Matrix {} requires the full Seurat package. Extract the entire portable archive."),
    (r"读取 RDS 文件失败，请检查文件完整性和 R 版本。(.*)", "Could not read the RDS file. Check file integrity and the R version."),
    (r"R 进程意外退出，请检查内存及 R 包。\s*(.*)", "The R process stopped unexpectedly. Check available memory and installed R packages."),
    (r"(.+?) 底图未加载，已保留原坐标。(.*)", "Could not load the image for {}. Keeping the original coordinates."),
)


def english(text):
    """Translate an application message and keep unrecognized details verbatim."""
    if text in _TEXT:
        return _TEXT[text]
    if not text or text.isascii():
        return text
    for pattern, template in _DETAILS:
        match = re.fullmatch(pattern, text, re.DOTALL)
        if match:
            *names, detail = match.groups()
            message = template.format(*names)
            return message + (" " + english(detail) if detail else "")
    for pattern, template in _TEMPLATES:
        match = re.fullmatch(pattern, text, re.DOTALL)
        if match:
            groups = match.groups()
            if groups[0] == "1":
                template = template.replace("{} cells", "{} cell").replace("{} spots", "{} spot")
            if len(groups) == 2 and groups[1] == "1":
                template = template.replace("{1} spots", "{1} spot")
            return template.format(*groups)
    # A slide name is not a message. Keep it verbatim, including when it
    # resembles another UI string. Two slide notes may be joined with a space.
    tail = ""
    for original, translated in _SLIDE_NOTES.items():
        if text == original:
            return translated
        if text.endswith((" " + original, "个坐标未匹配或无效。" + original)):
            text = text[:-len(original)].removesuffix(" ")
            tail = " " + translated
            break
    unmatched = re.fullmatch(r"(?:(.+) )?(\d+) 个坐标未匹配或无效。", text)
    if unmatched:
        name, count = unmatched.groups()
        noun = "coordinate" if count == "1" else "coordinates"
        return (name + " · " if name else "") + f"Skipped {count} unmatched or invalid {noun}." + tail
    return text + tail
