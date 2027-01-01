"""Single source of truth for previews and full-resolution, non-rasterized figures."""
from io import BytesIO
from math import ceil, sqrt
from collections import Counter
import colorsys
import re

import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.artist import Artist
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_hex
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d
from messages import tr

_available = {font.name for font in mpl.font_manager.fontManager.ttflist}
mpl.rcParams.update({
    "font.family": [f for f in ("Arial", "Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "DejaVu Sans") if f in _available],
    "font.size": 10, "axes.titlesize": 11, "axes.labelsize": 10, "axes.labelcolor": "#34465b",
    "text.color": "#182c43", "xtick.color": "#34465b", "ytick.color": "#34465b",
    "axes.edgecolor": "#a7b6c2", "axes.linewidth": .7, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": "white", "pdf.fonttype": 42, "svg.fonttype": "none", "svg.image_inline": True,
    "text.parse_math": False, "text.usetex": False,
    "legend.frameon": False, "legend.fontsize": 9, "savefig.bbox": None
})

PALETTES = {
    "studio": ["#138d89", "#6674d9", "#ee8c48", "#cf5782", "#53a2d5", "#82ab4a", "#9a68c7", "#d5ac37",
               "#406792", "#da6856", "#4ebfa2", "#b87a50", "#847da6", "#b9cb5c", "#3f8cb7", "#e580ba"],
    "nature": ["#3c5488", "#e64b35", "#00a087", "#4dbbd5", "#f39b7f", "#8491b4", "#91d1c2", "#dc9c40", "#7e6148", "#b09c85"],
    "safe": ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00", "#929021", "#505967"],
}
RAMPS = {
    "violet": ["#e3e7ee", "#bfc0ef", "#9486ea", "#6b4bd4", "#3c1593"],
    "warm": ["#e5e9ed", "#ffd296", "#ef8858", "#d43843", "#891737"],
    "sea": ["#eaedf0", "#9bded1", "#49b9ad", "#008782", "#084456"],
    "diverge": ["#2d55b9", "#9bc6ed", "#f1f1f1", "#f79a76", "#bd263c"],
}
INK = "#263951"
GREY = "#d0d7df"


def number(opts, k, default, lo, hi):
    v = float(opts.get(k, default))
    return max(lo, min(hi, v)) if np.isfinite(v) else default


def colors(labels, opts):
    pal = PALETTES.get(opts.get("palette"), PALETTES["studio"])
    custom = opts.get("colors", {})
    out = {}
    for i, key in enumerate(labels):
        c = custom.get(key, "")
        if not re.fullmatch("#[a-fA-F0-9]{6}", c):
            c = pal[i] if i < len(pal) else to_hex(colorsys.hls_to_rgb((i*.618034+.31) % 1, .45+.13*(i%2), .54))
        out[key] = c
    return out


def gradient(opts):
    stops = opts.get("rampColors")
    if stops:
        if (not isinstance(stops, (list,tuple)) or len(stops) != 3 or
                not all(isinstance(c,str) and re.fullmatch(r"#[a-fA-F0-9]{6}", c) for c in stops)):
            raise ValueError("请选择低、中、高三个有效颜色。")
    else:
        stops = RAMPS.get(opts.get("ramp"), RAMPS["violet"])
    if opts.get("reverse"):
        stops = stops[::-1]
    gamma = number(opts, "gamma", 1, .2, 3)
    # Bend the colour progression while anchoring the middle colour to the
    # requested fraction of the linear data interval. The axis stays linear.
    pivot = number(opts, "midpoint", .5, .05, .95) ** gamma
    positions = [0.,pivot,1.] if len(stops)==3 else [0.,pivot/2,pivot,(1+pivot)/2,1.]
    # A coarse 256-bin LUT otherwise turns faint positives into exactly zero
    # even when the user increases sensitivity at the lower end.
    return LinearSegmentedColormap.from_list(
        "expression", list(zip(positions, stops)), N=8193, gamma=gamma)


def _bound(opts, key, fallback):
    value = opts.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        return float(fallback)
    try:
        result = float(value)
        if np.isfinite(result):
            return result
    except (TypeError, ValueError):
        pass
    raise ValueError("色阶范围必须是有限数值。")


def norm(values, opts, notes=None):
    valid = values[np.isfinite(values)]
    lo, hi = (float(valid.min()), float(valid.max())) if valid.size else (0., 1.)
    mode = opts.get("scaleMode", "quantile" if opts.get("clip") else "auto")
    if mode == "quantile":
        a, b = _bound(opts,"lowQ",0), _bound(opts,"highQ",99)
        if not 0 <= a < b <= 100:
            raise ValueError("百分位需在 0 到 100 之间，且下限必须小于上限。")
        if hi > lo and valid.size:
            qlo, qhi = np.percentile(valid, [a,b])
            if qhi > qlo:
                lo, hi = float(qlo), float(qhi)
            elif notes is not None:
                note = "部分色阶的上下百分位值相同，已对这些色阶使用完整范围"
                if note not in notes:
                    notes.append(note)
    elif mode == "manual":
        lo, hi = _bound(opts, "vmin", lo), _bound(opts, "vmax", hi)
        given = [k for k in ("vmin","vmax") if str(opts.get(k) or "").strip() or opts.get(k) == 0]
        if given and lo >= hi:
            if len(given)==2:
                raise ValueError("手动色阶的下限必须小于上限。")
            # One end can remain automatic even for an all-zero panel.
            if given[0] == "vmin":
                hi = lo + (abs(lo) or 1.)
            else:
                lo = hi - (abs(hi) or 1.)
    elif mode != "auto":
        raise ValueError("未知的色阶范围模式。")
    if lo == hi:
        lo,hi = min(0.,lo), max(0.,hi)
        if lo == hi:
            hi = 1.
    if mode == "auto" and opts.get("ramp") == "diverge" and lo < 0 < hi:
        hi = max(abs(lo), abs(hi))
        lo = -hi
    if not np.isfinite(hi-lo):
        raise ValueError("色阶范围过大，请选择更小的区间。")
    return Normalize(lo, hi, clip=True)


def separate_labels(fig, panels):
    """Fit labels in display coordinates. Preserve editable text in vector output."""
    if not panels:
        return
    fig.draw_without_rendering()
    renderer = fig.canvas.get_renderer()
    for ax, labels in panels:
        used = []
        bounds = ax.get_window_extent()
        transform = ax.transData
        for label in labels:
            center = label.get_position()
            x, y = transform.transform(center)
            box = label.get_window_extent(renderer)
            hw, hh = box.width/2+5, box.height/2+4
            step = 2*hh
            offsets = [(0,0)]
            for j in range(1, 20):
                for sign in (1,-1):
                    offsets.extend([(0,sign*j*step),(sign*j*step,0),
                                    (j*step,sign*j*step),(-j*step,sign*j*step)])
            for dx,dy in offsets:
                a = min(max(x+dx, bounds.x0+hw), bounds.x1-hw) if 2*hw<bounds.width else x
                b = min(max(y+dy, bounds.y0+hh), bounds.y1-hh)
                if all(abs(a-u)>=hw+w or abs(b-v)>=hh+h for u,v,w,h in used):
                    break
            used.append((a,b,hw,hh))
            dest = transform.inverted().transform((a,b))
            label.set_position(dest)
            if abs(a-x)>hw or abs(b-y)>hh:
                ax.plot([center[0],dest[0]], [center[1],dest[1]], color="#526679", lw=.6, zorder=2)


def colorbar(fig, ax, cmap, scale, **kwargs):
    # Sample the high-resolution mapping for the legend without creating
    # thousands of tiny vector patches per panel.
    cb = fig.colorbar(mpl.cm.ScalarMappable(norm=scale, cmap=cmap), ax=ax,
                      boundaries=np.linspace(scale.vmin,scale.vmax,258),
                      spacing="proportional", **kwargs)
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=2, labelsize=8)
    # Always print the cutoffs as well as meaningful interior ticks. A fixed
    # decimal precision would erase narrow ranges and low-expression genes.
    lo, hi = scale.vmin, scale.vmax
    ticks = MaxNLocator(nbins=4).tick_values(lo,hi)
    ticks = [lo] + [t for t in ticks if lo+.15*(hi-lo)<t<hi-.15*(hi-lo)] + [hi]
    for precision in range(4,18):
        labels = [f"{t:.{precision}g}" for t in ticks]
        if len(set(labels)) == len(ticks):
            break
    cb.set_ticks(ticks,labels=labels)
    if cb.solids is not None:
        cb.solids.set_rasterized(False)
        # Avoid thin white seams between neighboring vector swatches.
        cb.solids.set_edgecolor("face")
        cb.solids.set_linewidth(.4)
    return cb


def axes_style(ax):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#e4eaf0", lw=.65)
    ax.tick_params(length=0, pad=6, labelsize=9)
    ax.spines["left"].set_visible(False)


def ticks(ax, ticks_, labels):
    longest = max(map(len, labels))
    angled = len(labels) > 6 or longest > 10
    ax.set_xticks(ticks_, labels, rotation=36 if angled else 0,
                  ha="right" if angled else "center", rotation_mode="anchor", fontsize=9)


def small_axes(ax, name, dimensions=(1,2)):
    tag = re.sub("^X_", "", name, flags=re.I)
    if re.search(r"(^|[_. -])pca?($|[_. -])", tag, re.I):
        tag = "PC"
    elif tag.lower() == "umap":
        tag = "UMAP"
    for i in (0, 1):
        xy = (.205, .038) if i == 0 else (.038, .205)
        ax.annotate("", xy, (.038, .038), xycoords="axes fraction",
                    arrowprops=dict(arrowstyle="-|>", lw=.94, mutation_scale=8, color=INK, shrinkA=0, shrinkB=0))
        ax.text(.117 if not i else .014, .011 if not i else .117, f"{tag} {dimensions[i]}",
                rotation=90*i, transform=ax.transAxes, ha="center", va="center", color=INK, fontsize=8)


def summary_csv(rows):
    frame = pd.DataFrame(rows)
    def safe(v):
        if isinstance(v, str) and re.match(r"^[\s]*[=+@-]", v):
            return "'" + v
        return v
    for col in frame.select_dtypes(include=["object", "string"]):
        frame[col] = frame[col].map(safe)
    return frame.to_csv(index=False, float_format="%.9g").encode("utf-8-sig")


class _PointLayer(Artist):
    """Compact SVG scatter points with hit coordinates from the same draw.

    The temporary artist writes a marker in the normal stacking order. This
    avoids a full SVG path/use, style and transform for every individual cell.
    Matplotlib still owns the layout, clipping margins, labels and colourbar.
    Only numeric coordinates and validated RGB values are interpolated.
    """
    def __init__(self, index, scatter):
        super().__init__()
        self.set_gid(f"cell_layer_{index}")
        self.set_zorder(scatter.get_zorder())
        self.set_in_layout(False)
        self.scatter = scatter
        self.positions = None

    def draw(self, renderer):
        renderer.open_group("cell_layer", gid=self.get_gid())
        renderer.close_group("cell_layer")
        points = self.scatter.get_offsets()
        xy = np.asarray(self.scatter.get_offset_transform().transform(points), dtype=float).copy()
        xy[:,1] = self.figure.bbox.height - xy[:,1]
        self.positions = np.round(xy,3)
        if hasattr(self.scatter, "spot_diameter"):
            # Use the final layout to convert true image-space diameters to SVG units.
            self.spot_radius = abs(self.scatter.get_offset_transform().get_matrix()[0,0]) * self.scatter.spot_diameter / 2

    def svg(self):
        if self.positions is None:
            raise RuntimeError("无法获取散点图预览坐标。")
        if not len(self.positions):
            return b""
        rgb = np.rint(self.scatter.get_facecolors()[:,:3]*255).astype(np.int32)
        packed = rgb @ np.array([65536,256,1], dtype=np.int32)
        r = self.spot_radius if hasattr(self,"spot_radius") else sqrt(self.scatter.get_sizes()[0])/2
        start = f'<g id="{self.get_gid()}" fill-opacity="{self.scatter.get_alpha():g}">'.encode("ascii")
        template = b'<circle cx="%.3f" cy="%.3f" r="' + f"{r:.4f}".encode("ascii") + b'" fill="#%06x"/>'
        if len(packed)==1:
            packed = np.broadcast_to(packed,(len(self.positions),))
        return start + b"".join(template % xyz for xyz in
                                zip(*self.positions.T,packed,strict=True)) + b"</g>"


def _clean_svg(doc):
    # Matplotlib's default SVG 1.1 DOCTYPE points to an external DTD.
    start = doc.find(b"<svg ")
    if start == -1:
        raise RuntimeError("矢量预览生成失败。")
    return re.sub(rb"<metadata>.*?</metadata>", b"", doc[start:], count=1, flags=re.DOTALL)


class Plot:
    def __init__(self, ds, opts, preview=True):
        self.ds, self.o, self.preview = ds, opts, preview
        self.mask = ds.select(opts)
        self.selected = int(self.mask.sum())
        self.view = opts.get("view", "cluster")
        self.group = opts.get("group", ds.defaults["group"])
        self.genes = list(dict.fromkeys(opts.get("genes") or []))
        self.source = opts.get("source", ds.defaults["source"])
        self.info = dict(total=self.selected, n=self.selected, legend=[], notes=[], scales=[])
        self.fig = None
        self.rows, self.hits = [], []
        self.title = str(opts.get("title", "")).strip()[:160]
        if self.view=="spatial":
            from spatial_plot import prepare_spatial
            prepare_spatial(self)
            return
        self.split = opts.get("split", "") if self.view != "composition" else ""
        self.split_values, self.panels = self.cats(self.split, 24) if self.split else (None, [""])
        self.showlegend = opts.get("legend", True)
        if self.view in ("feature", "violin", "dot"):
            self.mat = ds.expression(self.source, self.genes)
            missing = int((self.mask & ~np.isfinite(self.mat).all(axis=1)).sum())
            if missing:
                self.info["notes"].append(f"{missing:,} 个细胞有缺失表达，按基因排除，散点图以灰色显示")
        if self.view != "feature" and not (self.view == "cluster" and opts.get("continuous")):
            self.vals, self.groups = self.cats(self.group, 120)
            _, levels = self.ds.categories(self.group, 2000)
            palette = colors(levels, opts)
            self.colors = {g:palette[g] for g in self.groups}

    def cats(self, field, limit):
        vals, levels = self.ds.categories(field, 2000)
        present = set(vals[self.mask])
        groups = [s for s in levels if s in present]
        if len(groups) > limit:
            raise ValueError(f"“{field}” 有 {len(groups)} 类，此图最多显示 {limit} 类。请筛选细胞或更换字段。")
        return vals, groups

    def subset(self, panel):
        return self.mask & (self.split_values == panel) if self.split else self.mask

    def report_scale(self, label, scale):
        self.info["scales"].append(dict(label=label, low=float(scale.vmin), high=float(scale.vmax)))

    def draw(self):
        self.to_place = []
        if self.view=="spatial":
            from spatial_plot import draw_spatial
            draw_spatial(self)
        elif self.view in ("cluster", "feature"):
            self.scatter()
        elif self.view == "composition":
            self.bars()
        elif self.view == "violin":
            self.violin()
        elif self.view == "dot":
            self.dot()
        else:
            raise ValueError("未知图形。")
        if self.title:
            self.fig.suptitle(self.title, fontsize=14, weight="bold")
        separate_labels(self.fig,self.to_place)
        self.to_place.clear()
        self.info["notes"] = [tr(note) for note in self.info["notes"]]
        for entry in self.info["legend"]:
            label = self.ds.category_label(self.group,entry["value"])
            if label != entry["value"]:
                entry["label"] = label
        return self

    def grid(self, count, width, height, columns=3, max_panels=24):
        if count > max_panels:
            raise ValueError(f"当前有 {count} 个面板，请减少基因或分面类别，单次最多 {max_panels} 个。")
        cols = min(count, int(number(self.o, "columns", min(columns, ceil(sqrt(count))), 1, 6)))
        rows = ceil(count/cols)
        if width*cols > 60 or height*rows > 60:
            raise ValueError("画布过大，请减少分面、基因或分组数，或调整每行列数。")
        self.fig, axs = plt.subplots(rows, cols, figsize=(width*cols, height*rows), squeeze=False, layout="constrained")
        self.fig.get_layout_engine().set(w_pad=.12, h_pad=.12, wspace=.025, hspace=.045)
        for ax in axs.flat[count:]:
            ax.set_visible(False)
        return list(axs.flat[:count])

    def scatter(self):
        key = self.o.get("embedding", self.ds.defaults["embedding"])
        if key not in self.ds.embeddings:
            raise ValueError("没有找到所选的降维坐标。可改选文件中其他坐标，或切换到统计图。")
        dims = self.o.get("xDim",1), self.o.get("yDim",2)
        xy = self.ds.projection(key, *dims)
        dims = tuple(map(int,dims))
        good = np.isfinite(xy).all(axis=1)
        valid = self.mask & good
        self.info["n"] = int(valid.sum())
        if not valid.any():
            raise ValueError("所选细胞没有可用的二维坐标。")
        if valid.sum() < self.selected:
            self.info["notes"].append(f"{self.selected-int(valid.sum()):,} 个细胞缺少坐标，已从散点图中排除")
        category = self.view == "cluster" and not self.o.get("continuous")
        if category:
            counts = Counter(self.vals[valid])
            self.info["legend"] = [dict(value=g, color=c, count=counts[g]) for g,c in self.colors.items()]
            labels, data = [self.group], None
        elif self.view == "cluster":
            labels = [self.group]
            data = pd.to_numeric(self.ds.meta[self.group], errors="coerce").to_numpy(dtype=float, na_value=np.nan)[:,None]
            if not np.isfinite(data[valid]).any():
                raise ValueError("该列没有可绘制的数值，请切换为分类着色。")
        else:
            labels, data = self.genes, self.mat
        plans = [(p, i) for p in self.panels for i in range(len(labels))]
        many = len(plans) > 1
        extra = 1.65 if category and self.showlegend and not self.preview else 0
        axes = self.grid(len(plans), (4.3 if many else 7.25) + extra, 3.85 if many else 5.75)
        low, high = np.min(xy[valid], axis=0), np.max(xy[valid], axis=0)
        span = high - low
        pad = max(span.max(), 1e-6) * .065
        if not category:
            cmap = gradient(self.o)
            if self.o.get("shared"):
                scales = [norm(data[valid], self.o, self.info["notes"])]*len(labels)
            else:
                scales = [norm(data[valid,i], self.o, self.info["notes"]) for i in range(len(labels))]
            for label, scale in zip(labels,scales):
                self.report_scale(label,scale)
        size = number(self.o, "size", 1, .1, 5)
        alpha = number(self.o, "alpha", .86, .08, 1)
        base_size = np.clip(6 * (8500/max(self.info["n"]/len(self.panels), 100))**.58, .55, 20)
        random = np.random.default_rng(16)
        for ax, (p, i) in zip(axes, plans):
            indices = np.flatnonzero(self.subset(p) & good)
            n = len(indices)
            if category:
                random.shuffle(indices)
                c = [self.colors[g] for g in self.vals[indices]]
                self.rows.extend(dict(panel_field=self.split, panel=p, group_field=self.group, group=g, cells=count,
                                      percent=100*count/n if n else 0) for g, count in Counter(self.vals[indices]).items())
            else:
                v = data[indices, i]
                indices = indices[np.argsort(np.where(np.isfinite(v), v, -np.inf), kind="stable")]
                v = data[indices, i]
                c = cmap(scales[i](v))
                c[~np.isfinite(v)] = mpl.colors.to_rgba(GREY)
                colorbar(self.fig, ax, cmap, scales[i], fraction=.035, pad=.015, aspect=18, shrink=.55)
                self.record(p, "", labels[i], v, field=key)
            cloud = ax.scatter(*xy[indices].T, c=c, s=base_size*size*(.65 if many else 1),
                               marker="o", lw=0, alpha=alpha)
            ax.set(xlim=(low[0]-pad, high[0]+pad), ylim=(low[1]-pad*1.55, high[1]+pad))
            ax.set_aspect("equal")
            ax.set_axis_off()
            if self.o.get("axes", True):
                small_axes(ax, key, dims)
            if category and self.o.get("labels", True):
                to_place = []
                for label in self.groups:
                    pts = xy[indices[self.vals[indices] == label]]
                    if len(pts):
                        center = np.median(pts, axis=0)
                        center = pts[np.argmin(np.sum((pts-center)**2, axis=1))]
                        to_place.append(ax.text(*center, self.ds.category_label(self.group,label), ha="center", va="center", fontsize=8 if many else 10,
                                weight="bold", color="#142539", in_layout=False,
                                bbox=dict(boxstyle="round,pad=.15", fc="white", ec="none", alpha=.82)))
                self.to_place.append((ax,to_place))
            title = "  ·  ".join(x for x in ([labels[i] if not category else "", self.ds.category_label(self.split,p)]) if x)
            if title:
                ax.set_title(title, weight="bold", pad=4)
            if self.preview:
                self.hits.append((cloud, indices, labels[i], self.vals if category else data[:,i]))
        if category and self.showlegend and not self.preview:
            self.add_legend(axes, self.colors, self.group, marker=True)

    def add_legend(self, axes, palette, title, marker=False):
        handles = [Line2D([], [], lw=0, marker="o", color=c, ms=6, label=self.ds.category_label(title,k)) if marker else Patch(facecolor=c, label=self.ds.category_label(title,k))
                   for k,c in palette.items()]
        cols = max(1, ceil(len(handles) / max(8, int(self.fig.get_figheight()*3.7))))
        key = self.fig.legend(handles=handles, title=title, loc="outside right center", ncol=cols,
                              handlelength=1, handletextpad=.6, labelspacing=.8, borderaxespad=.85)
        key.get_title().set_fontweight("bold")
        key._legend_box.align = "left"
        # Leave space for long cell-type names without reducing the plotting area.
        w = key.get_window_extent(self.fig.canvas.get_renderer()).width / self.fig.dpi
        if w > 1.5:
            self.fig.set_figwidth(self.fig.get_figwidth()+w-1.5)

    def record(self, panel, group, gene, vals, field=None):
        valid = vals[np.isfinite(vals)]
        avg = float(valid.mean()) if valid.size else np.nan
        pct = float((valid>0).mean()*100) if valid.size else np.nan
        self.rows.append(dict(panel_field=self.split, panel=panel, group_field=field or self.group, group=group,
                              feature=gene, source=self.source if self.view!="cluster" else self.group,
                              cells=len(vals), measured=len(valid), mean=avg, median=np.median(valid) if len(valid) else np.nan,
                              positive_cells=int((valid>0).sum()), percent_above_zero=pct))
        return avg, pct

    def bars(self):
        xkey = self.o.get("sample", self.ds.defaults["sample"])
        x, categories = self.cats(xkey, 120)
        if xkey == self.group:
            self.info["notes"].append("横轴与堆叠字段相同，可分别选择样本和细胞类型")
        percent = self.o.get("percent", True)
        table = pd.crosstab(x[self.mask], self.vals[self.mask]).reindex(index=categories, columns=self.groups, fill_value=0)
        totals = table.sum(axis=1).to_numpy()
        ax, = self.grid(1, max(7.5, 2.5+.58*len(categories)), max(5, min(9, len(self.groups)*.33)))
        xpos = np.arange(len(categories))
        axes_style(ax)
        bottom = np.zeros(len(categories))
        for g in self.groups:
            counts = table[g].to_numpy()
            pct = counts/totals*100
            h = pct if percent else counts
            ax.bar(xpos, h, width=.68, bottom=bottom, color=self.colors[g], edgecolor="white", linewidth=.38)
            for i, name in enumerate(categories):
                self.rows.append(dict(x_field=xkey, x=name, group_field=self.group, group=g, cells=int(counts[i]),
                                      total=int(totals[i]), percent=pct[i]))
                if self.o.get("barLabels") and h[i] > .045*(100 if percent else totals.max()):
                    color = mpl.colors.to_rgb(self.colors[g])
                    ax.text(i, bottom[i]+h[i]/2, f"{h[i]:.1f}%" if percent else str(counts[i]), ha="center", va="center",
                            fontsize=8, color=INK if np.dot(color,[.3,.59,.11])>.65 else "white")
            bottom += h
        ticks(ax, xpos, [self.ds.category_label(xkey,k) for k in categories])
        ax.set_xlabel(xkey, labelpad=10)
        ax.set_ylabel("Cell fraction" if percent else "Cell count", labelpad=8)
        if percent:
            ax.set_ylim(0,100)
            ax.yaxis.set_major_formatter(PercentFormatter(100))
        else:
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        if self.showlegend:
            self.add_legend([ax], self.colors, self.group)

    def violin(self):
        if len(self.groups)>60:
            raise ValueError("小提琴图请筛选至 60 组以内。")
        plans = [(p,j) for p in self.panels for j in range(len(self.genes))]
        axes = self.grid(len(plans), max(5 if len(plans)>1 else 7.6, 1.55+.67*len(self.groups)),
                         4.3 if len(plans)>1 else 5, columns=2)
        rng = np.random.default_rng(72)
        for ax,(panel,j) in zip(axes,plans):
            mask = self.subset(panel)
            xx = np.arange(len(self.groups))
            axes_style(ax)
            for i,g in enumerate(self.groups):
                v = self.mat[mask & (self.vals==g), j]
                self.record(panel, g, self.genes[j], v)
                v = v[np.isfinite(v)]
                col = self.colors[g]
                if not len(v):
                    continue
                if self.o.get("points"):
                    ax.scatter(i + rng.uniform(-.16,.16,len(v)), v, s=1.9, c=INK, lw=0, alpha=.25, zorder=3)
                q1, med, q3 = np.quantile(v, [.25,.5,.75])
                if v.min() == v.max():
                    ax.plot([i-.32,i+.32], [med]*2, color=col, lw=3.5, solid_capstyle="round")
                else:
                    # Gaussian smoothing of a fine histogram avoids quadratic work on large samples.
                    grid = np.linspace(v.min(), v.max(), 256)
                    hist = np.histogram(v, bins=256, range=(v.min(),v.max()))[0]
                    bw = np.std(v,ddof=1) * len(v)**(-.2)
                    density = gaussian_filter1d(hist.astype(float), max(.9, 255*bw/np.ptp(v)), mode="constant")
                    extent = .405*density/density.max()
                    ax.fill_betweenx(grid, i-extent, i+extent, facecolor=col, alpha=.82, edgecolor=col, linewidth=1)
                ax.plot([i,i], [q1,q3], color=INK, lw=2.1, zorder=4)
                ax.scatter([i],[med], s=14, facecolor="white", edgecolor=INK, lw=.7, zorder=5)
            if self.o.get("shared", True):
                v = self.mat[self.mask,j]
                valid = v[np.isfinite(v)]
                if len(valid):
                    pad = .06*(np.ptp(valid) or 1)
                    ax.set_ylim(valid.min()-pad, valid.max()+pad)
            ticks(ax,xx,[self.ds.category_label(self.group,g) for g in self.groups])
            ax.set_xlim(-.65,len(xx)-.35)
            ax.set_xlabel(self.group, labelpad=8)
            ax.set_ylabel(self.ds.source_label(self.source), labelpad=8)
            ax.set_title("  ·  ".join(x for x in [self.genes[j],self.ds.category_label(self.split,panel)] if x), weight="bold", pad=9)

    def dot(self):
        if len(self.groups)>75:
            raise ValueError("气泡图请筛选至 75 组以内。")
        fields, ys = self.genes, self.groups
        axes = self.grid(len(self.panels), max(7, 3.4+.58*len(fields)), max(4, 1.9+.38*len(ys)), columns=2)
        rows = []
        for p in self.panels:
            mask = self.subset(p)
            for i,g in enumerate(ys):
                sub = self.mat[mask & (self.vals==g)]
                for j,gene in enumerate(fields):
                    avg,pct = self.record(p,g,gene,sub[:,j])
                    rows.append((j,i,avg,pct))
        cmap = gradient(self.o)
        data = np.array(rows)
        scale = norm(data[:,2], self.o, self.info["notes"])
        self.report_scale("Mean · " + self.ds.source_label(self.source), scale)
        for ax,panel,block in zip(axes,self.panels,np.split(data,len(self.panels))):
            x,y,m,p = block.T
            ok = np.isfinite(p)
            ax.scatter(x[ok], y[ok], c=m[ok], cmap=cmap, norm=scale, s=p[ok]*2.05, lw=.3, edgecolor="#7b889a")
            ax.scatter(x[~ok], y[~ok], color=GREY, marker="x", s=9)
            ax.set_yticks(range(len(ys)), [self.ds.category_label(self.group,g) for g in ys])
            ticks(ax, np.arange(len(fields)),fields)
            ax.set_xlim(-.6,len(fields)-.4)
            ax.set_ylim(len(ys)-.4,-.6)
            ax.set_axisbelow(True)
            ax.spines[:].set_visible(False)
            ax.grid(color="#e9eef3", lw=.65)
            ax.tick_params(length=0, pad=9)
            if panel:
                ax.set_title(self.ds.category_label(self.split,panel), weight="bold")
            ax.set_ylabel(self.group, labelpad=10)
            cb = colorbar(self.fig, ax, cmap, scale, fraction=.055, shrink=.55, pad=.04, aspect=16)
            cb.set_label("Mean · " + self.ds.source_label(self.source))
        handles = [Line2D([],[],lw=0,marker="o",ms=sqrt(p*2.05),color="#506681",label=f"{p}%") for p in (10,25,50,75,100)]
        self.fig.legend(handles=handles, title="Cells > 0", ncols=5, loc="outside lower center")

    def encode(self, fmt):
        if fmt=="csv":
            if self.view=="spatial":
                from spatial_plot import spatial_table
                return summary_csv(spatial_table(self))
            return summary_csv(self.rows)
        if fmt not in ("png","pdf","svg","tiff"):
            raise ValueError("不支持该格式。")
        if self.preview and fmt=="svg":
            return self.vector_preview()
        w,h = self.fig.get_size_inches()
        dpi = min(155, int(4200/max(w,h))) if self.preview else int(number(self.o,"dpi",300,96,600))
        if fmt in ("png","tiff") and w*h*dpi**2 > 65_000_000:
            raise ValueError("图片像素过多，请降低分辨率或改用矢量 PDF。")
        buf = BytesIO()
        kwargs = {} if self.preview else dict(bbox_inches="tight", pad_inches=.17, transparent=self.o.get("transparent",False))
        if fmt=="tiff":
            kwargs["pil_kwargs"] = {"compression":"tiff_lzw"}
        self.fig.set_dpi(dpi if self.preview else 100)
        self.fig.savefig(buf,format=fmt,dpi=dpi,**kwargs)
        if self.preview:
            self.info["width"], self.info["height"] = self.fig.canvas.get_width_height()
            self.prepare_hits()
        return _clean_svg(buf.getvalue()) if fmt=="svg" else buf.getvalue()

    def vector_preview(self):
        self.fig.set_dpi(72)
        layers = []
        self.locations = []
        output = BytesIO()
        try:
            for i,(cloud,*_) in enumerate(self.hits):
                layer = _PointLayer(i,cloud)
                cloud.axes.add_artist(layer)
                layers.append(layer)
                cloud.set_visible(False)
            self.fig.savefig(output,format="svg",dpi=72)
            doc = _clean_svg(output.getvalue())
        finally:
            for layer in layers:
                layer.scatter.set_visible(True)
                layer.remove()
        box = re.search(rb'\bviewBox="0 0 ([\d.]+) ([\d.]+)"',doc)
        if not box:
            raise RuntimeError("无法读取 SVG 画布尺寸。")
        self.info["width"],self.info["height"] = map(float,box.groups())
        for layer, (_,ids,label,data) in zip(layers,self.hits):
            if len(ids):
                self.locations.append((layer.positions,ids,label,data))
        if layers:
            def inject(match):
                return layers[int(match.group(1))].svg()
            doc,n = re.subn(rb'<g id="cell_layer_(\d+)"\s*/>',inject,doc)
            if n!=len(layers):
                raise RuntimeError("无法定位 SVG 散点图层。")
        return doc

    def prepare_hits(self):
        self.locations = []
        for cloud,indices,label,data in self.hits:
            if len(indices):
                pos = np.asarray(cloud.get_offset_transform().transform(cloud.get_offsets())).copy()
                pos[:,1] = self.info["height"] - pos[:,1]
                self.locations.append((pos,indices,label,data))

    def hover(self,x,y,radius):
        best = radius**2
        result = None
        for panel,(pos,ids,label,data) in enumerate(self.locations):
            diff = pos - (x,y)
            dist = np.einsum("ij,ij->i",diff,diff)
            idx = int(dist.argmin())
            if dist[idx]<best:
                best = dist[idx]
                cell = ids[idx]
                val = data[cell]
                fmt = self.ds.category_label(label,str(val)) if isinstance(val,str) else (f"{val:.5g}" if np.isfinite(val) else "NA")
                result = dict(cell=str(self.ds.meta.index[cell]), label=label, value=fmt, meta=[])
                if self.view=="spatial":
                    name = self.hit_sections[panel]
                    x0,y0 = self.ds.spatial[name]["xy"][cell]
                    result["meta"].extend([[tr("切片"),name],["X / Y",f"{x0:.2f} / {y0:.2f}"]])
                for field in dict.fromkeys([self.group,self.o.get("sample"),self.split]):
                    if field and field!=label and field in self.ds.meta:
                        result["meta"].append([field,str(self.ds.meta[field].iloc[cell])])
        return result

    def close(self):
        if self.fig is not None:
            plt.close(self.fig)
            self.fig = None
        self.hits.clear()
