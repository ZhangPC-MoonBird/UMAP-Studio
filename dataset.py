"""Per-object data and bounded caches aligned to the reader's cell index."""
from collections import OrderedDict
from pathlib import Path
import re
import secrets

import numpy as np
import pandas as pd

from messages import tr, using_english


def natural(value):
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", str(value))]


def preferred(keys, names, fallback=""):
    def norm(s):
        return re.sub("[^a-z0-9]", "", s.casefold())
    for name in names:
        for key in keys:
            if norm(key) == name:
                return key
    return fallback


def open_data(path=None):
    if not path:
        from demo import DemoReader
        return Dataset(DemoReader(), "心脏细胞图谱", "DEMO")
    p = Path(str(path).strip().strip('"').strip("'")).expanduser()
    if p.suffix.lower() not in (".rds", ".h5ad"):
        raise ValueError("请选择处理好的 .rds 或 .h5ad 文件。")
    if not p.is_file():
        raise ValueError("没有找到该文件，请检查路径和访问权限。")
    if p.suffix.lower() == ".rds":
        from r_reader import RReader
        reader = RReader(p)
    else:
        from h5_reader import H5Reader
        reader = H5Reader(p)
    try:
        return Dataset(reader, p.name, p.suffix[1:].upper())
    except Exception:
        reader.close()
        raise


class Dataset:
    def __init__(self, reader, name, kind):
        self.reader, self.name, self.kind = reader, name, kind
        self.uid = secrets.token_hex(8)
        self.meta = reader.meta
        self.embeddings = reader.embeddings
        self.dimensions = {key: int(getattr(reader, "dimensions", {}).get(key, xy.shape[1]))
                           for key, xy in self.embeddings.items()}
        self._last_projection = (None, None)
        self.sources = reader.sources
        self.spatial = {}
        self.sections = []
        self._images = OrderedDict()
        for name, item in getattr(reader, "spatial", {}).items():
            xy = np.asarray(item["xy"], dtype=float)
            if xy.shape != (len(self.meta), 2):
                raise ValueError(f"切片 {name} 的坐标与元数据未对齐。")
            count = int(np.isfinite(xy).all(axis=1).sum())
            if not count:
                continue
            diam = item.get("diameter")
            diam = float(diam) if diam is not None and np.isfinite(diam) and diam > 0 else None
            details = dict(name=name,n=count,hasImage=bool(item.get("hasImage")),diameter=diam)
            self.spatial[name] = dict(details, xy=xy)
            self.sections.append(details)
        self._genes = {}
        self._missing_labels = {}
        self.cache = OrderedDict()
        if not len(self.meta):
            raise ValueError("文件没有细胞。")
        if not self.meta.columns.is_unique:
            raise ValueError("元数据列名有重复，无法唯一定位分组，请先处理重名列。")
        if not len(self.meta.columns):
            self.meta["All cells"] = "All cells"
        self.fields = []
        for col, s in self.meta.items():
            n = int(s.nunique(dropna=False))
            num = bool(pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s))
            self.fields.append(dict(name=col, n=n, numeric=num))
        self._init_defaults()

    def _init_defaults(self):
        emb = list(self.embeddings)
        projection = preferred(emb, ["umap", "xumap"], next((s for s in emb if "umap" in s.lower()), ""))
        groupable = [f["name"] for f in self.fields if f["n"] <= 120]
        usable = [f["name"] for f in self.fields if 1 < f["n"] <= 120]
        best = (usable or groupable or list(self.meta))[0]
        group = preferred(usable, ["celltype", "celltypes", "celltype1", "celltypel1", "majorcelltype",
                          "celltypemajor", "annotation", "cellannotation", "celltypemanual",
                          "seuratclusters", "leiden", "louvain", "cluster", "clusters", "activeident"], best)
        sample_names = ["sample", "sampleid", "samplename", "origident", "samples", "condition",
                        "group", "treatment", "batch", "donor", "library", "timepoint"]
        sample = preferred(usable, sample_names, preferred(groupable, sample_names))
        self.defaults = dict(embedding=projection, group=group, sample=sample,
                             source=self.sources[0] if self.sources else "")
        if self.sections and self.kind!="DEMO":
            self.defaults["source"] = next((key for key in self.sources
                                             if key.lower() in ("spatial / data","spatial / data.* (合并)")),
                                            self.defaults["source"])

    def info(self):
        return dict(uid=self.uid, name=tr(self.name) if self.kind=="DEMO" else self.name,
                    kind=self.kind, n=len(self.meta),
                    fields=self.fields, embeddings=list(self.embeddings), sources=self.sources,
                    sourceLabels={s: self.source_label(s) for s in self.sources},
                    dimensions=self.dimensions, warnings=[tr(w) for w in getattr(self.reader, "warnings", [])],
                    sections=self.sections, defaults=self.defaults)

    def source_label(self, key):
        # Only the R adapter generates virtual merged layers. Never rename a
        # user-supplied assay, a component layer or an AnnData matrix.
        if self.kind=="RDS" and re.fullmatch(r".+ / (?:scale\.data|data|counts)\.\* \(合并\)",key):
            prefix=key.removesuffix("* (合并)")
            if sum(s.startswith(prefix) and s!=key for s in self.sources)>1:
                return prefix+"* "+tr("(合并)")
        return key

    def category_label(self, field, key):
        # Keep the stable filter/color key separate from its display text.
        pair=self._missing_labels.get(field)
        if pair and key==pair[0] and using_english():
            return pair[1]
        return key

    def tissue_image(self, name):
        if not self.spatial[name]["hasImage"]:
            return None
        if name in self._images:
            self._images.move_to_end(name)
            return self._images[name]
        image = self.reader.spatial_image(name)
        if image is None:
            return None
        image = np.asarray(image)
        if image.ndim!=3 or image.shape[-1] not in (3,4) or image.dtype!=np.uint8:
            raise ValueError(f"切片 {name} 底图格式不支持，请关闭组织底图。")
        if image.nbytes <= 48*1024**2:
            self._images[name] = image
            while sum(a.nbytes for a in self._images.values()) > 48*1024**2:
                self._images.popitem(last=False)
        return image

    def projection(self, key, x=1, y=2):
        """Return two saved components by their 1-based numbers, in display order."""
        if key not in self.embeddings:
            raise ValueError("找不到所选降维结果，请从文件中已有的坐标选择。")
        n = self.dimensions[key]

        def axis(value):
            if isinstance(value, str) and value.isdecimal() and len(value) <= 16:
                value = int(value)
            if (isinstance(value, (bool, np.bool_)) or
                    not isinstance(value, (int, float, np.integer, np.floating)) or
                    not 1 <= value <= n or int(value) != value):
                raise ValueError(f"“{key}” 的分量编号应为 1 至 {n} 的整数。")
            return int(value)

        x, y = axis(x), axis(y)
        if x == y:
            raise ValueError("横轴和纵轴需要选择不同的分量。")
        a, b = sorted((x, y))
        if b == 2:
            xy = self.embeddings[key][:, :2]
        else:
            # Recolouring and exports often request the same pair repeatedly.
            # Keep at most one additional pair per document, not every PCA column.
            request = (key, a, b)
            previous, xy = self._last_projection
            if previous != request:
                if hasattr(self.reader, "projection"):
                    xy = self.reader.projection(key, a, b)
                else:
                    xy = self.embeddings[key][:, [a-1, b-1]]
                xy = np.asarray(xy, dtype=float)
                if xy.shape != (len(self.meta), 2):
                    raise ValueError("降维坐标与细胞数不一致，已停止绘图。")
                self._last_projection = (request, xy)
        return xy if x < y else xy[:, ::-1]

    def genes(self, source):
        if source not in self.sources:
            raise ValueError("请选择可用的表达矩阵。")
        if source not in self._genes:
            self._genes[source] = self.reader.genes(source)
        return self._genes[source]

    def expression(self, source, genes):
        if not genes:
            raise ValueError("请先选择至少一个基因。")
        if len(genes) > 40:
            raise ValueError("一次最多展示 40 个基因。")
        known = set(self.genes(source))
        bad = [s for s in genes if s not in known]
        if bad:
            raise ValueError("当前矩阵找不到 " + "、".join(bad[:6]) + "，请检查名称或切换表达矩阵。")
        missing = [g for g in genes if (source, g) not in self.cache]
        if missing:
            mat = np.asarray(self.reader.expression(source, missing), dtype=float)
            if mat.shape != (len(self.meta), len(missing)):
                raise ValueError("表达矩阵与细胞数不一致，已停止绘图。")
            for i, gene in enumerate(missing):
                self.cache[source, gene] = mat[:, i].copy()
        out = np.column_stack([self.cache[source, g] for g in genes])
        for gene in genes:
            self.cache.move_to_end((source, gene))
        while len(self.cache) > min(128, max(1, 24_000_000 // len(self.meta))):
            self.cache.popitem(last=False)
        return out

    def categories(self, field, limit=500):
        if field not in self.meta:
            raise ValueError("请选择元数据中的分组字段。")
        s = self.meta[field]
        if s.nunique(dropna=False) > limit:
            raise ValueError(f"“{field}” 取值过多，请换一个分类字段，或在分群图中使用连续着色。")
        if pd.api.types.is_float_dtype(s):
            numeric = s.dropna().to_numpy(dtype=float)
            if np.all(np.abs(numeric)<2**53) and np.all(numeric==np.trunc(numeric)):
                s = s.astype("Int64")
        cat = isinstance(s.dtype, pd.CategoricalDtype)
        valid = s.dropna()
        vals = valid.cat.remove_unused_categories().cat.categories if cat else valid.unique()
        if not cat:
            vals = sorted(vals) if pd.api.types.is_numeric_dtype(s) else sorted(vals, key=natural)
        levels = [str(x) for x in vals]
        na = "(缺失)"
        while na in levels:
            na += "*"
        if cat:
            codes = s.cat.remove_unused_categories().cat.codes.to_numpy()
            texts = np.asarray(levels + [na], dtype=object)[codes]
        else:
            texts = s.astype("string").fillna(na).to_numpy(dtype=object)
        if s.isna().any():
            label = "(Missing)"
            while label in levels:
                label += "*"
            self._missing_labels[field] = (na, label)
            levels.append(na)
        if len(set(levels)) != len(levels) or not set(texts).issubset(levels):
            raise ValueError(f"“{field}” 中的类别无法区分，请检查元数据类型。")
        return texts, levels

    def levels(self, field):
        texts, levels = self.categories(field, 2000)
        counts = pd.Series(texts).value_counts()
        result = [dict(value=k, count=int(counts[k])) for k in levels]
        for item in result:
            label = self.category_label(field, item["value"])
            if label != item["value"]:
                item["label"] = label
        return result

    def select(self, opts):
        mask = np.ones(len(self.meta), bool)
        if opts.get("filter"):
            values, _ = self.categories(opts["filter"], 2000)
            mask &= np.isin(values, opts.get("keep", []))
        if not mask.any():
            raise ValueError("筛选后没有细胞，请至少勾选一个类别。")
        return mask

    def close(self):
        self._images.clear()
        self._last_projection = (None, None)
        self.reader.close()
