# One worker per RDS file. Only read the original object. Numeric buffers use
# little-endian doubles in column-major order, with NA mapped to NumPy NaN.
options(warn = 1)
if (!requireNamespace("jsonlite", quietly = TRUE))
    stop("请在 R 中安装 jsonlite 包。")

save_json <- function(value, filename, unbox = FALSE) {
    jsonlite::write_json(value, filename, na = "null", null = "null",
                         auto_unbox = unbox, digits = NA)
}
save_numbers <- function(x, filename) {
    writeBin(as.double(x), filename, size = 8L, endian = "little")
}
valid_ids <- function(ids) {
    length(ids) > 0L && !anyNA(ids) && !anyDuplicated(ids) && all(nzchar(ids))
}

# Keep factors and their original order. The strings "NA" and "" remain
# distinguishable from a genuine missing value.
save_column <- function(x, i, name) {
    stem <- paste0("col", i)
    if (is.factor(x)) {
        if (anyNA(levels(x))) x <- droplevels(x, exclude = NA)
        save_json(levels(x), paste0(stem, ".json"))
        codes <- as.integer(x) - 1L
        codes[is.na(codes)] <- -1L
        writeBin(codes, paste0(stem, ".bin"), size = 4L, endian = "little")
        return(list(name = name, kind = "factor", ordered = is.ordered(x)))
    }
    if (is.matrix(x)) x <- apply(x, 1L, paste, collapse = ", ")
    if (is.integer(x) && !is.object(x)) {
        writeBin(as.integer(x), paste0(stem, ".bin"), size = 4L, endian = "little")
        return(list(name = name, kind = "integer"))
    }
    if (is.numeric(x) && !inherits(x, "integer64")) {
        save_numbers(x, paste0(stem, ".bin"))
        return(list(name = name, kind = "numeric"))
    }
    if (is.list(x) && !inherits(x, "POSIXlt")) {
        x <- vapply(x, function(y) {
            if (!length(y)) NA_character_ else paste(as.character(y), collapse = ", ")
        }, character(1))
    }
    save_json(unname(as.character(x)), paste0(stem, ".json"))
    list(name = name, kind = "text")
}

# Layer-specific IDs matter for Assay5, where each matrix can cover a
# different subset of both features and cells. No whole-matrix conversion.
layer_info <- function(assay, key, ids) {
    v5 <- inherits(assay, "StdAssay") || inherits(assay, "Assay5")
    if (v5) {
        cells <- SeuratObject::Cells(assay, layer = key)
        genes <- SeuratObject::Features(assay, layer = key)
    } else {
        mat <- methods::slot(assay, key)
        if (any(dim(mat) == 0L)) return(NULL)
        cells <- colnames(mat)
        genes <- rownames(mat)
    }
    if (!valid_ids(genes) || !valid_ids(cells) || !any(cells %in% ids)) return(NULL)
    list(key = key, cells = cells, genes = genes, v5 = v5)
}

seurat_sources <- function(object, ids) {
    sources <- list()
    for (assay_name in names(object@assays)) {
        assay <- object@assays[[assay_name]]
        if (inherits(assay, "StdAssay") || inherits(assay, "Assay5")) {
            keys <- SeuratObject::Layers(assay)
        } else {
            keys <- intersect(c("counts", "data", "scale.data"), methods::slotNames(assay))
        }
        layers <- lapply(keys, function(k) layer_info(assay, k, ids))
        names(layers) <- keys
        layers <- Filter(Negate(is.null), layers)
        if (!length(layers)) next
        # Offer a virtual union only for conventional split layers with
        # disjoint cell IDs. A missing feature in a batch remains NA.
        candidates <- list()
        for (key in c("data", "counts", "scale.data")) {
            parts <- layers[startsWith(names(layers), paste0(key, "."))]
            if (length(parts) > 1L &&
                !anyDuplicated(unlist(lapply(parts, "[[", "cells"), use.names = FALSE))) {
                candidates[[paste0(key, ".* (合并)")]] <- parts
            }
        }
        for (key in names(layers)) candidates[[key]] <- layers[key]
        for (label in names(candidates)) {
            parts <- candidates[[label]]
            keys <- names(parts)
            norm <- all(keys == "data" | startsWith(keys, "data."))
            counts <- all(keys == "counts" | startsWith(keys, "counts."))
            coverage <- sum(vapply(parts, function(p) sum(p$cells %in% ids), integer(1)))
            score <- (if (norm) 0 else if (counts) 10 else 20) +
                (if (assay_name == "RNA") 0 else if (assay_name == "SCT") 2 else 4) +
                (if (coverage < length(ids)) 30 else 0) - coverage / length(ids)
            sources[[paste(assay_name, label, sep = " / ")]] <-
                list(assay = assay_name, parts = parts, score = score)
        }
    }
    if (length(sources)) sources <- sources[order(vapply(sources, "[[", numeric(1), "score"))]
    sources
}

# Inspect stored slots directly for legacy images. Loading an old object must
# not reserialize it, rename its cells, or recalculate any expression values.
spatial_section <- function(im, ids) {
    grid <- attr(im, "coordinates", exact = TRUE)
    scale <- attr(im, "scale.factors", exact = TRUE)
    pixels <- attr(im, "image", exact = TRUE)
    note <- character()
    if (all(c("imagecol", "imagerow") %in% colnames(grid))) {
        cells <- rownames(grid)
        xy <- as.matrix(grid[, c("imagecol", "imagerow"), drop = FALSE])
    } else {
        # A segmentation has many vertices per cell. Only use actual centroids.
        bounds <- attr(im, "boundaries", exact = TRUE)
        centers <- which(vapply(bounds, inherits, logical(1), what = "Centroids"))
        if (!length(centers)) stop("没有可识别的点位或质心。")
        points <- SeuratObject::GetTissueCoordinates(bounds[[centers[1L]]], full = FALSE)
        cells <- as.character(points$cell)
        xy <- as.matrix(points[, c("x", "y"), drop = FALSE])
        if (inherits(im, "VisiumV2") &&
            !identical(attr(im, "coords_x_orientation", exact = TRUE), "horizontal")) {
            # Older VisiumV2 stored y,x. This is the same axis correction
            # used by UpdateSeuratObject, applied to the display matrix only.
            xy <- xy[, 2:1, drop = FALSE]
        }
    }
    if (!valid_ids(cells) || nrow(xy) != length(cells) || !is.numeric(xy))
        stop("条形码重复、缺失或坐标无效。")
    # Match the complete ID, including prefixes/suffixes added by merge().
    rows <- match(ids, cells)
    xy <- xy[rows, , drop = FALSE]
    present <- is.finite(xy[, 1L]) & is.finite(xy[, 2L])
    if (!any(present)) stop("没有坐标能按完整条形码匹配当前数据。")
    xy[!present, ] <- NA_real_
    if (sum(present) < length(cells))
        note <- c(note, sprintf("%d 个坐标未匹配或无效。", length(cells) - sum(present)))
    shape <- dim(pixels)
    image <- (length(shape) %in% 2:3 && all(shape > 0L) &&
              (length(shape) == 2L || shape[3] %in% 1:4) &&
              (is.numeric(pixels) || is.raw(pixels)))
    positive <- function(v) is.numeric(v) && length(v) == 1L && is.finite(v) && v > 0
    factor <- 1
    if (image) {
        low <- scale[["lowres"]]
        high <- scale[["hires"]]
        # Standard Seurat images use tissue_lowres_image.png. A high-resolution
        # replacement can be identified by its size relative to the 600px slide.
        if (positive(high) && positive(low) && max(shape[1:2]) > 600 &&
            abs(max(shape[1:2]) - 600 * high / low) <= 2) {
            factor <- high
        } else if (positive(low)) {
            factor <- low
        } else if (positive(high)) {
            factor <- high
        } else if (inherits(im, c("VisiumV1", "VisiumV2"))) {
            image <- FALSE
            note <- c(note, "缺少有效的图像缩放系数，仅显示坐标。")
        }
        xy <- xy * factor
        inside <- xy[,1] >= 0 & xy[,1] < shape[2] & xy[,2] >= 0 & xy[,2] < shape[1]
        if (image && !all(inside[present])) {
            image <- FALSE
            note <- c(note, "点位超出底图范围，已停用底图以免错位。")
        }
    }
    # Older VisiumV1 objects sometimes contain the hires scaling factor
    # instead of a diameter. In this case the display estimates spot spacing.
    spot <- scale[["spot"]]
    diameter <- if (positive(spot) && !identical(spot, scale[["hires"]])) spot * factor else NULL
    list(xy = xy, diameter = diameter, shape = if (image) shape else NULL, note = note)
}

spatial_index <- function(object, ids) {
    images <- attr(object, "images", exact = TRUE)
    sections <- list()
    notes <- character()
    if (length(images)) {
        keys <- names(images)
        if (is.null(keys)) keys <- rep("", length(images))
        unnamed <- is.na(keys) | !nzchar(keys)
        keys[unnamed] <- paste0("slice", which(unnamed))
        keys <- make.unique(keys)
        for (i in seq_along(images)) {
            section <- tryCatch(spatial_section(images[[i]], ids), error = identity)
            if (inherits(section, "error")) {
                notes <- c(notes, paste(keys[i], conditionMessage(section)))
                next
            }
            if (length(section$note))
                notes <- c(notes, paste(keys[i], section$note))
            save_numbers(section$xy, paste0("slide", i, ".bin"))
            sections[[length(sections) + 1L]] <- list(
                key = keys[i], index = i, diameter = section$diameter, shape = section$shape)
        }
    }
    list(sections = sections, notes = unique(notes))
}

read_spatial_image <- function(state, index) {
    # Transfer only a requested slide, in R column-major order (height, width,
    # channels). No transpose, flip, cropping or resampling of the tissue.
    image <- attr(state$object@images[[index]], "image", exact = TRUE)
    if (is.raw(image)) {
        bytes <- as.raw(image)
    } else {
        limits <- range(image)
        if (!all(is.finite(limits)) || limits[1] < 0 || limits[2] > 255)
            stop("组织底图的像素范围无效。")
        bytes <- as.raw(round(if (limits[2] <= 1) image * 255 else image))
    }
    writeBin(bytes, "tissue.bin")
}

read_seurat <- function(object) {
    if (!requireNamespace("SeuratObject", quietly = TRUE))
        stop("请在 R 中安装 SeuratObject 包以打开 Seurat 数据。")
    # SCTAssay and its methods are in Seurat. Load them before inspecting slots.
    needs_seurat <- vapply(object@assays, function(a)
        inherits(a, "SCTAssay") || identical(attr(class(a), "package"), "Seurat"), logical(1))
    if (any(needs_seurat)) {
        tryCatch(loadNamespace("Seurat"), error = function(e)
            stop("表达矩阵 ", paste(names(needs_seurat)[needs_seurat], collapse = ", "),
                 " 需要完整的 Seurat 包。请检查便携包是否完整解压。\n", conditionMessage(e)))
    }
    meta <- object@meta.data
    ids <- rownames(meta)
    if (!valid_ids(ids)) stop("meta.data 需要唯一且非空的细胞名称。")
    ident <- object@active.ident
    if (!is.null(names(ident)) && valid_ids(names(ident))) {
        ident <- ident[match(ids, names(ident))]
    }
    if (length(ident) == length(ids)) {
        field <- tail(make.unique(c(names(meta), "active.ident")), 1L)
        meta[[field]] <- ident
    }
    reductions <- lapply(object@reductions, function(x) x@cell.embeddings)
    list(meta = meta, reductions = reductions, sources = seurat_sources(object, ids))
}

read_sce <- function(object) {
    if (!requireNamespace("SingleCellExperiment", quietly = TRUE))
        stop("请在 R 中安装 SingleCellExperiment 包。")
    meta <- as.data.frame(SummarizedExperiment::colData(object), optional = TRUE)
    ids <- colnames(object)
    if (is.null(ids)) ids <- as.character(seq_len(ncol(object)))
    if (!valid_ids(ids)) stop("SingleCellExperiment 的细胞名称重复或缺失。")
    rownames(meta) <- ids
    reductions <- as.list(SingleCellExperiment::reducedDims(object))
    if (length(reductions)) {
        keys <- names(reductions)
        if (is.null(keys)) keys <- rep("", length(reductions))
        unnamed <- is.na(keys) | !nzchar(keys)
        if (any(unnamed)) keys[unnamed] <- paste0("reducedDim", which(unnamed))
        names(reductions) <- make.unique(keys)
        reductions <- lapply(reductions, function(m) { rownames(m) <- ids; m })
    }
    features <- rownames(object)
    sources <- list()
    if (length(features) && !anyNA(features) && all(nzchar(features))) {
        features <- make.unique(features, sep = " #")
        keys <- SummarizedExperiment::assayNames(object)
        if (is.null(keys)) keys <- rep("", length(SummarizedExperiment::assays(object)))
        unnamed <- is.na(keys) | !nzchar(keys)
        if (any(unnamed)) keys[unnamed] <- paste0("assay", which(unnamed))
        keys <- make.unique(keys)
        for (i in order(match(keys, c("logcounts", "normcounts", "counts"), nomatch = 4L))) {
            sources[[keys[i]]] <- list(sce = i, parts = list(list(genes = features, cells = ids)))
        }
    }
    list(meta = meta, reductions = reductions, sources = sources)
}

open_object <- function(req) {
    setwd(req$folder)
    object <- tryCatch(readRDS(req$path), error = function(e)
        stop("读取 RDS 文件失败，请检查文件完整性和 R 版本。", conditionMessage(e)))
    data <- if (inherits(object, "Seurat")) read_seurat(object) else
            if (inherits(object, "SingleCellExperiment")) read_sce(object) else
            stop("此 RDS 中没有 Seurat 或 SingleCellExperiment 对象。")
    meta <- data$meta
    if (anyDuplicated(names(meta))) stop("元数据存在重复列名，请在 R 中确认列名唯一。")
    ids <- rownames(meta)
    save_json(ids, "cells.json")
    columns <- lapply(seq_along(meta), function(i) save_column(meta[[i]], i, names(meta)[i]))
    embeddings <- character()
    projections <- list()
    dimensions <- integer()
    for (key in names(data$reductions)) {
        coords <- data$reductions[[key]]
        if (length(dim(coords)) != 2L || ncol(coords) < 2L || !valid_ids(rownames(coords))) next
        positions <- match(ids, rownames(coords))
        if (all(is.na(positions))) next
        xy <- as.matrix(coords[, 1:2, drop = FALSE])[positions, , drop = FALSE]
        if (!is.numeric(xy)) next
        if (ncol(coords) == 2L && !any(is.finite(xy[, 1]) & is.finite(xy[, 2]))) next
        embeddings <- c(embeddings, key)
        dimensions <- c(dimensions, ncol(coords))
        # Keep an R reference to the saved matrix. The Python process receives
        # only two columns at a time, including for disk-backed SCE matrices.
        projections[[length(embeddings)]] <- list(coords = coords, positions = positions)
        save_numbers(xy, paste0("xy", length(embeddings), ".bin"))
    }
    spatial <- spatial_index(object, ids)
    save_json(list(columns = columns, embeddings = I(embeddings), dimensions = I(dimensions),
                   spatial = spatial$sections, warnings = I(spatial$notes),
                   sources = I(as.character(names(data$sources)))), "index.json", TRUE)
    list(object = object, ids = ids, sources = data$sources, projections = projections)
}

read_projection <- function(state, index, axes) {
    info <- state$projections[[index]]
    if (!is.numeric(axes) || length(axes) != 2L || anyDuplicated(axes) ||
        anyNA(axes) || any(axes < 1L | axes > ncol(info$coords) | axes != trunc(axes)))
        stop("降维分量编号无效。")
    xy <- as.matrix(info$coords[, axes, drop = FALSE])[info$positions, , drop = FALSE]
    if (!is.numeric(xy)) stop("所选分量不是数值型坐标。")
    save_numbers(xy, "projection.bin")
}

gene_names <- function(src) unique(unlist(lapply(src$parts, "[[", "genes"), use.names = FALSE))

read_expression <- function(state, src, genes) {
    missing <- setdiff(genes, gene_names(src))
    if (length(missing)) stop("此表达层未找到基因 ", paste(missing, collapse = ", "))
    ans <- matrix(NA_real_, nrow = length(state$ids), ncol = length(genes))
    for (p in src$parts) {
        rows <- intersect(genes, p$genes)
        if (!length(rows)) next
        if (!is.null(src$sce)) {
            mat <- SummarizedExperiment::assay(state$object, src$sce, withDimnames = FALSE)
            mat <- mat[match(rows, p$genes), , drop = FALSE]
            colnames(mat) <- p$cells
            rownames(mat) <- rows
        } else {
            assay <- state$object@assays[[src$assay]]
            if (p$v5) {
                mat <- SeuratObject::LayerData(assay, layer = p$key, features = rows)
            } else {
                mat <- methods::slot(assay, p$key)[rows, , drop = FALSE]
            }
        }
        if (!valid_ids(colnames(mat)) || !setequal(rownames(mat), rows))
            stop("表达矩阵的行名或列名与表达层不符，无法安全对齐细胞。")
        to <- match(colnames(mat), state$ids)
        ok <- !is.na(to)
        keep <- genes %in% rows
        ans[to[ok], keep] <- t(as.matrix(mat[match(genes[keep], rownames(mat)), ok, drop = FALSE]))
    }
    save_numbers(ans, "values.bin")
}

input <- file("stdin", open = "r")
repeat {
    line <- readLines(input, n = 1L, warn = FALSE)
    if (!length(line)) break
    tryCatch({
        req <- jsonlite::fromJSON(line)
        if (req$op == "open") {
            state <- open_object(req)
        } else if (req$op == "genes") {
            save_json(gene_names(state$sources[[req$source]]), "genes.json")
        } else if (req$op == "expression") {
            read_expression(state, state$sources[[req$source]], req$genes)
        } else if (req$op == "projection") {
            read_projection(state, req$index, req$axes)
        } else if (req$op == "spatial_image") {
            read_spatial_image(state, req$index)
        } else stop("未知的 R 读取操作。")
        cat("UMAP_OK\n")
    }, error = function(e) {
        save_json(conditionMessage(e), "error.json", TRUE)
        cat("UMAP_ERROR\n")
    })
    flush(stdout())
}
close(input)
