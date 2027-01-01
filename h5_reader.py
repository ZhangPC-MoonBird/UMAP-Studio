"""Read only the metadata, existing projections and requested columns of an H5AD."""

from collections import Counter
import re

import h5py
import numpy as np
import pandas as pd


_BLOCK = 1 << 20  # nonzero entries per CSR block
_SYMBOL_KEYS = ("genesymbols", "genesymbol", "symbol", "symbols", "genename",
                "genenames", "featurename", "featurenames", "geneshortname")


def _text(value):
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def _unique(names):
    """Disambiguate duplicate IDs without taking a suffix already used in the file."""
    taken = set(names)
    seen = Counter()
    for name in names:
        seen[name] += 1
        if seen[name] == 1:
            yield name
            continue
        while (candidate := f"{name} [{seen[name]}]") in taken:
            seen[name] += 1
        taken.add(candidate)
        yield candidate


def _gene_indexes(var):
    """Expose a second view when symbols differ from IDs. Never sum genes by name."""
    labels = list(_unique([_text(name) for name in var.index]))
    base = ("", {name: i for i, name in enumerate(labels)})
    keys = {re.sub(r"[^a-z]", "", str(k).lower()): k for k in var.columns}
    for alias in _SYMBOL_KEYS:
        if alias not in keys:
            continue
        key = keys[alias]
        symbols = [str(x).strip() if not pd.isna(x) else "" for x in var[key]]
        if not any(symbols):
            continue
        symbols = [s or ident for s, ident in zip(symbols, labels)]
        if symbols == labels:
            continue
        counts = Counter(symbols)
        names = [s if counts[s] == 1 else f"{s} [{ident}]"
                 for s, ident in zip(symbols, labels)]
        by_symbol = (f" · {key}", {s: i for i, s in enumerate(_unique(names))})
        id_count = sum(bool(re.match(r"^(ENS[A-Z]*[GTP]\d+|\d+$)", x, re.I)) for x in labels)
        return [by_symbol, base] if id_count > len(labels) / 2 else [base, by_symbol]
    return [base]


def _layout(node):
    if isinstance(node, h5py.Dataset):
        return ("dense", node.shape) if node.dtype.kind in "biuf" else ("", ())
    fmt = _text(node.attrs.get("encoding-type", node.attrs.get("h5sparse_format", "")))
    fmt = fmt.removesuffix("_matrix")
    if fmt in ("csr", "csc") and all(k in node for k in ("data", "indices", "indptr")):
        return fmt, tuple(node.attrs.get("shape", node.attrs.get("h5sparse_shape", ())))
    return "", ()


def _read_columns(node, cols):
    """cols is unique and sorted. Peak memory scales with output plus one block."""
    fmt, (n, m) = _layout(node)
    if fmt == "dense":
        return np.asarray(node[:, cols], dtype=float)
    data, indices, ptr = node["data"], node["indices"], node["indptr"][:]
    if (len(ptr) != (n if fmt == "csr" else m) + 1 or ptr[0] != 0
            or np.any(ptr[1:] < ptr[:-1]) or ptr[-1] != len(indices) or len(indices) != len(data)):
        raise ValueError(f"{node.name} 的稀疏矩阵索引不完整。")
    out = np.zeros((n, len(cols)), dtype=float)
    if fmt == "csc":
        for j, col in enumerate(cols):
            part = slice(ptr[col], ptr[col + 1])
            rows = indices[part]
            if np.any(rows < 0) or np.any(rows >= n):
                raise ValueError(f"{node.name} 的细胞索引超出范围。")
            np.add.at(out[:, j], rows, data[part])
        return out

    # CSR stores genes interleaved within each cell. Scan once for all requested
    # genes, including non-canonical sparse arrays with unsorted / repeated indices.
    lookup = np.full(m, -1, dtype=np.int32)
    lookup[cols] = np.arange(len(cols))
    for start in range(0, len(indices), _BLOCK):
        part = slice(start, start + _BLOCK)
        columns = indices[part]
        if columns.min() < 0 or columns.max() >= m:
            raise ValueError(f"{node.name} 的基因索引超出范围。")
        mapped = lookup[columns]
        pos = np.flatnonzero(mapped >= 0)
        if pos.size:
            rows = np.searchsorted(ptr, start + pos, side="right") - 1
            np.add.at(out, (rows, mapped[pos]), data[part][pos])
    return out


def _positive_scalar(group, key):
    """Scale factors may be numeric scalars or one-element HDF5 arrays."""
    node = group.get(key)
    if not isinstance(node, h5py.Dataset) or node.size != 1:
        return None
    try:
        value = float(np.asarray(node[()]).item())
        return value if np.isfinite(value) and value > 0 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _section_ids(meta, libraries, warnings):
    """Return explicit obs labels. Never pair categorical codes with library order."""
    fields = {re.sub("[^a-z0-9]", "", str(k).lower()): k for k in meta.columns}
    aliases = ("libraryid", "library", "slideid", "slide", "sliceid", "slice",
               "sectionid", "section", "sampleid", "sample", "origident", "batch")
    standard = [fields[name] for name in aliases if name in fields]
    keys = standard.copy()
    # Include nonstandard keys only when values identify embedded libraries exactly.
    if len(libraries) > 1:
        keys.extend(k for k in meta if k not in keys and
                    not pd.api.types.is_numeric_dtype(meta[k]) and
                    meta[k].nunique() == len(libraries))
    fallback = None
    matches = []
    for column in keys:
        labels = meta[column].astype("string").fillna("").to_numpy(dtype=object)
        values = set(labels) - {""}
        if not values:
            continue
        if column == fields.get("libraryid"):
            return labels
        if libraries and values <= set(libraries):
            if len(libraries) == 1 or column == fields.get("library"):
                return labels
            matches.append(labels)
        if fallback is None and len(values) > 1 and column in standard:
            fallback = labels
    if matches:
        if any(not np.array_equal(labels, matches[0]) for labels in matches[1:]):
            warnings.append("多个 obs 字段与切片名匹配但分配不一致。请在 obs.library_id 中明确标注切片。")
            return None
        return matches[0]
    if fallback is not None:
        return fallback
    if len(libraries) > 1:
        warnings.append("找不到与多张底图对应的切片编号，已停用空间叠加。请核对 obs.library_id。")
        return None
    return np.full(len(meta), next(iter(libraries), "spatial"), dtype=object)


def _image_level(group, xy):
    """Use a saved scale only. Never infer registration from coordinate ranges."""
    images = group.get("images", {})
    factors = group.get("scalefactors", {})
    if not isinstance(images, h5py.Group) or not isinstance(factors, (dict, h5py.Group)):
        return None
    for level in ("hires", "lowres", "fullres"):
        image = images.get(level)
        if (not isinstance(image, h5py.Dataset) or image.dtype.kind not in "biuf" or
                image.ndim not in (2, 3) or (image.ndim == 3 and image.shape[2] not in (1,3,4))):
            continue
        scale = 1. if level == "fullres" else _positive_scalar(factors, f"tissue_{level}_scalef")
        if scale is None:
            continue
        height, width = image.shape[:2]
        projected = xy * scale
        if np.all((projected >= 0) & (projected < [width, height])):
            return image.name, scale
    return None


def _image_pixels(node):
    """Convert Scanpy float RGB and integer grayscale/RGB/RGBA to display pixels."""
    image = node[()]
    if image.dtype.kind == "f":
        image = np.nan_to_num(image, copy=False, nan=0., posinf=0., neginf=0.)
        if image.max() <= 1:
            image *= 255
        image = np.rint(np.clip(image, 0, 255)).astype(np.uint8)
    elif image.dtype.kind == "b":
        image = image.astype(np.uint8) * 255
    elif image.dtype != np.uint8:
        if image.dtype.kind == "u" and image.max() > 255:
            image = np.rint(image.astype(np.float32) * (255. / np.iinfo(image.dtype).max))
        image = np.clip(image, 0, 255).astype(np.uint8)
    if image.ndim == 2:
        image = image[..., None]
    if image.shape[2] == 1:
        image = np.repeat(image, 3, axis=2)
    return image


class H5Reader:
    def __init__(self, path):
        self._file = None
        self._sources = {}
        self.warnings = []
        self.spatial = {}
        self._spatial_images = {}
        try:
            from anndata.io import read_elem
            self._file = h5py.File(path, "r")
            f = self._file
            if "obs" not in f:
                raise ValueError("文件缺少 obs 细胞信息，请选择 AnnData 格式的 .h5ad 文件。")
            self.meta = read_elem(f["obs"])
            if not isinstance(self.meta, pd.DataFrame) or len(self.meta) == 0:
                raise ValueError("obs 未包含可读取的细胞。")
            ids = self.meta.index.map(_text)
            self.embeddings = {}
            self.dimensions = {}
            self._frames = {}
            obsm = f.get("obsm", {})
            order = lambda k: (k.lower() not in ("x_umap", "umap"), "umap" not in k.lower(), k)
            for name in sorted(obsm, key=order):
                node = obsm[name]
                try:
                    if _text(node.attrs.get("encoding-type")) == "dataframe":
                        # Respect the saved DataFrame order, even when column
                        # names do not sort lexically (e.g. PC_2 and PC_10).
                        columns = [_text(k) for k in node.attrs["column-order"]]
                        index = pd.Index(read_elem(node[_text(node.attrs["_index"])])).map(_text)
                        if len(columns) < 2 or len(index) != len(ids):
                            self.warnings.append(f"obsm/{name} 的行名或维度与细胞不符，已跳过。")
                            continue
                        order_index = None
                        if not index.equals(ids):
                            if not ids.is_unique or not index.is_unique:
                                raise ValueError("降维矩阵的细胞名顺序不符且有重复值。")
                            order_index = index.get_indexer(ids)
                            if (order_index < 0).any():
                                raise ValueError("降维矩阵和 obs 中的细胞名不一致。")
                        self._frames[name] = (columns, order_index)
                        count = len(columns)
                    else:
                        fmt, shape = _layout(node)
                        if not fmt or len(shape) != 2 or shape[0] != len(ids) or shape[1] < 2:
                            continue
                        count = int(shape[1])
                    xy = self.projection(name, 1, 2)
                    if count > 2 or np.isfinite(xy).all(axis=1).any():
                        self.embeddings[name] = xy
                        self.dimensions[name] = count
                except (TypeError, ValueError, KeyError, OSError) as exc:
                    self.warnings.append(f"无法读取 obsm/{name}，已跳过。{exc}")
            if not ids.is_unique:
                self.warnings.append("obs 有重复细胞名，已仅在本次显示中添加序号。")
                ids = pd.Index(list(_unique(list(ids))), name=ids.name)
            self.meta.index = ids
            try:
                self._read_spatial()
            except (ValueError, TypeError, OSError, KeyError, AttributeError) as exc:
                self.warnings.append(f"读取空间信息失败，其余视图仍可使用。{exc}")

            main = [("X", "X")] + [(f"layers/{k}", f"layers/{k}") for k in f.get("layers", {})]
            for var_key, matrices in (("var", main), ("raw/var", [("raw.X", "raw/X")])):
                if var_key not in f or not any(path in f for _, path in matrices):
                    continue
                var = read_elem(f[var_key])
                if not isinstance(var, pd.DataFrame) or len(var) == 0:
                    continue
                views = _gene_indexes(var)
                for label, path in matrices:
                    if path not in f:
                        continue
                    fmt, shape = _layout(f[path])
                    if not fmt or shape != (len(ids), len(var)):
                        self.warnings.append(f"{path} 的维度或存储格式不匹配，已跳过。")
                        continue
                    for suffix, lookup in views:
                        self._sources[label + suffix] = (path, lookup)
            self.sources = list(self._sources)
        except Exception as exc:
            self.close()
            raise ValueError(f"读取 H5AD 失败。{exc}") from exc

    def _read_spatial(self):
        available = {k.lower(): k for k in self.embeddings}
        key = available.get("spatial") or available.get("x_spatial")
        if not key:
            return
        xy = self.embeddings[key]
        if key in self._frames:
            columns = [col.lower() for col in self._frames[key][0]]
            for x, y in (("pxl_col_in_fullres", "pxl_row_in_fullres"), ("imagecol","imagerow"), ("x","y")):
                if x in columns and y in columns:
                    xy = self.projection(key, columns.index(x)+1, columns.index(y)+1)
                    break
        root = self._file.get("uns/spatial", {})
        libraries = ({k: v for k,v in root.items() if isinstance(v, h5py.Group)}
                     if isinstance(root, h5py.Group) else {})
        labels = _section_ids(self.meta, libraries, self.warnings)
        if labels is None:
            return
        finite = np.isfinite(xy).all(axis=1)
        if ((labels == "") & finite).any():
            self.warnings.append("部分观测点缺少切片编号，未将它们叠加到其他切片。")
        for name in pd.unique(labels):
            if not name:
                continue
            mask = (labels == name) & finite
            if not mask.any():
                continue
            group = libraries.get(name, {})
            if libraries and name not in libraries:
                self.warnings.append(f"切片 {name} 未匹配到底图，只显示原始坐标。")
            factors = group.get("scalefactors", {})
            diameter = (_positive_scalar(factors, "spot_diameter_fullres")
                        if isinstance(factors, h5py.Group) else None)
            level = _image_level(group, xy[mask])
            scale = 1.
            if level:
                self._spatial_images[name], scale = level
            elif group.get("images") is not None:
                self.warnings.append(f"切片 {name} 的图像、缩放比例或坐标范围无效，只显示原始坐标。")
            coords = np.full(xy.shape, np.nan)
            coords[mask] = xy[mask] * scale
            self.spatial[name] = dict(xy=coords, hasImage=bool(level),
                                      diameter=diameter * scale if diameter else None)

    def spatial_image(self, name):
        if self._file is None:
            raise ValueError("文件已关闭，请重新打开。")
        path = self._spatial_images.get(name)
        if path is None:
            return None
        try:
            return _image_pixels(self._file[path])
        except (KeyError, ValueError, TypeError, OSError) as exc:
            raise ValueError(f"无法读取切片 {name} 的底图，可关闭底图后重试。{exc}") from exc

    def projection(self, key, x, y):
        if self._file is None:
            raise ValueError("文件已关闭，请重新打开。")
        node = self._file["obsm"][key]
        cols = [x - 1, y - 1]
        try:
            if key in self._frames:
                from anndata.io import read_elem
                columns, order_index = self._frames[key]
                xy = np.column_stack([
                    pd.Series(read_elem(node[columns[i]])).to_numpy(dtype=float, na_value=np.nan)
                    for i in cols
                ])
                if len(xy) != len(self.meta):
                    raise ValueError("坐标行数与 obs 不一致。")
                return xy if order_index is None else xy[order_index]
            xy = _read_columns(node, sorted(cols))
            return xy if x < y else xy[:, ::-1]
        except (TypeError, ValueError, KeyError, OSError, IndexError) as exc:
            raise ValueError(f"无法读取 {key} 的第 {x}、{y} 分量。请检查坐标数据。{exc}") from exc

    def _source(self, source):
        if self._file is None:
            raise ValueError("文件已关闭，请重新打开。")
        if source not in self._sources:
            raise ValueError(f"没有可用的表达矩阵 {source}。")
        return self._sources[source]

    def genes(self, source):
        return list(self._source(source)[1])

    def expression(self, source, genes):
        path, lookup = self._source(source)
        if isinstance(genes, str):
            genes = [genes]
        try:
            cols = [lookup[g] for g in genes]
        except KeyError as exc:
            raise ValueError(f"在 {source} 中找不到基因 {exc.args[0]}。") from exc
        if not cols:
            return np.empty((len(self.meta), 0), dtype=float)
        # Dataset owns the per-gene cache. Read all misses in a single pass.
        ordered = sorted(set(cols))
        try:
            values = _read_columns(self._file[path], ordered)
        except Exception as exc:
            raise ValueError(f"无法读取 {source} 的表达值。{exc}") from exc
        if cols == ordered:
            return values
        return values[:, np.searchsorted(ordered, cols)]

    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = None
