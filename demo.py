"""Synthetic heart-like data for UI previews. No measurements or fitted effects."""

import numpy as np
import pandas as pd


# Each path is a collection of (x, y, local spread) control points. Branches
# share a cell type but can have their own local density and cluster label.
_ISLANDS = (
    ("Cardiomyocytes", 0.37, [
        (1010, [(-7.0, 1.2, .27), (-6.3, 2.7, .54), (-5.1, 3.6, .58), (-3.8, 3.5, .64)]),
        (800, [(-3.9, 3.7, .62), (-2.5, 3.0, .66), (-1.2, 1.4, .5), (-.5, .5, .25)]),
        (390, [(-4.4, 3.2, .48), (-3.4, 4.3, .38), (-2.2, 5.3, .33), (-1.6, 5.4, .22)]),
    ]),
    ("Fibroblasts", 0.61, [
        (870, [(.8, 1.3, .24), (1.4, 2.9, .6), (2.4, 3.7, .58), (3.8, 3.9, .5)]),
        (530, [(3.6, 3.9, .54), (4.5, 4.3, .31), (5.5, 5.1, .42), (6.1, 5.0, .25)]),
        (350, [(4.4, 2.0, .24), (3.5, 2.3, .42), (3.1, 3.0, .33), (3.1, 3.7, .34)]),
    ]),
    ("Endothelial", 0.44, [
        (950, [(-4.5, -3.1, .24), (-3.3, -4.1, .52), (-1.8, -4.3, .67), (-.5, -4.1, .59)]),
        (620, [(-.7, -4.0, .46), (.6, -3.5, .43), (1.3, -2.4, .5), (1.1, -1.3, .28)]),
        (230, [(-2.6, -4.1, .4), (-2.3, -3.1, .24), (-1.6, -2.3, .28)]),
    ]),
    ("Macrophages", 0.72, [
        (760, [(3.0, -1.3, .23), (4.0, -2.1, .46), (5.0, -2.2, .48), (6.0, -1.5, .41)]),
        (380, [(5.5, -2.0, .37), (6.2, -1.3, .37), (6.2, -.3, .27), (5.8, .2, .22)]),
    ]),
    ("Pericytes", 0.43, [
        (520, [(1.5, -5.6, .21), (2.4, -5.1, .35), (3.3, -4.8, .23), (4.0, -4.1, .24)]),
    ]),
    ("Smooth muscle", 0.39, [
        (430, [(-5.5, -4.0, .18), (-6.3, -3.1, .31), (-6.7, -2.4, .29), (-6.7, -1.3, .17)]),
    ]),
    ("T cells", 0.59, [
        (360, [(7.1, 1.1, .23), (7.0, 2.0, .32), (7.5, 2.7, .22)]),
    ]),
    ("Epicardial", 0.45, [
        (300, [(-4.0, .1, .2), (-3.4, -.4, .28), (-2.5, -.5, .22), (-2.0, -.9, .13)]),
    ]),
)


def _branch(rng, size, knots):
    points = np.asarray(knots)
    progress = rng.beta(1.24, 1.24, size)
    segment = progress * (len(points) - 1)
    x, y, sd = (np.interp(segment, np.arange(len(points)), col) for col in points.T)
    xy = np.column_stack((x, y)) + sd[:, None] * rng.normal(size=(size, 2))
    # Soft local bends in the synthetic embedding.
    u, v = xy.T
    return np.column_stack((u + .14 * np.cos(2.3 * v) + .08 * np.sin(3 * u),
                            v + .13 * np.sin(2.2 * u) + .07 * np.cos(3.3 * v)))


def _demo_sections(cell, injury):
    """Assign simulated rows to two schematic tissue sections, independent of UMAP."""
    rng = np.random.default_rng(18731)
    row, col = np.mgrid[-55:56, -60:61]
    gx = (col + .5 * (row % 2)).ravel()
    gy = (row * np.sqrt(.75)).ravel()
    result = {}
    for k, name in enumerate(("Demo A · Sham", "Demo B · Injury")):
        ids = np.flatnonzero(injury == k)
        # Evaluate a two-cavity template on a fixed, 6-pixel hexagonal lattice.
        # Rank signed distances to fit the exact number of observations.
        angle = -.32 + .19 * k
        x = (gx * np.cos(angle) + gy * np.sin(angle)) / 44
        y = (gy * np.cos(angle) - gx * np.sin(angle)) / 38
        x += .025 * np.sin(6*y + k) + .03 * y
        y += .035 * np.sin(5*x + k)
        edge = 1 - np.hypot(x, y * (1 + .11*x)) + .014 * np.cos(18*x + y)
        theta = np.arctan2(y, x+.29)
        cavity = np.hypot(x+.29, .84*y) - .295 + .022*np.cos(7*theta + k)
        crescent = np.maximum(np.hypot(x-.19, .88*y) - .578, .57-np.hypot(x+.20, y))
        distance = np.minimum(np.minimum(edge, cavity), crescent)
        points = np.argpartition(-distance, len(ids))[:len(ids)]
        x, y, edge, cavity, crescent = (a[points] for a in (x, y, edge, cavity, crescent))

        # Use smooth local motifs and small random offsets to illustrate how
        # different marker patterns can look on the same section. This is not
        # a fitted tissue model, and no expression values are edited.
        vessel = np.minimum(abs(x + .12*np.sin(5*y) - .15),
                            abs(y + .28*np.sin(4*x) + .44))
        lumen = np.minimum(cavity, crescent)
        patch = np.minimum(np.hypot(x+.47, y-.62), np.hypot(x-.70, y-.12)+.24)
        strands = np.sin(14*x + 4*y) * np.cos(10*y - 2*x)
        niches = (
            (7, edge, .012),                          # outer rim
            (2, np.minimum(lumen, vessel + .048), .026),
            (5, vessel, .023),
            (4, np.minimum(lumen, vessel), .051),
            (6, patch - .16*strands, .19),
            (3, patch - .20*strands, .14),
            (1, edge - .19*strands - .11*y, .09),
            (0, np.zeros(len(ids)), 1.),
        )
        positions = np.full((len(cell), 2), np.nan)
        free = np.ones(len(ids), dtype=bool)
        for kind, score, noise in niches:
            members = ids[cell[ids] == kind]
            rank = np.where(free, score + rng.normal(0, noise, len(ids)), np.inf)
            chosen = np.argpartition(rank, len(members)-1)[:len(members)]
            free[chosen] = False
            idx = points[chosen]
            positions[members] = np.column_stack((gx[idx]*6+360, gy[idx]*6+300))
        result[name] = {"xy": positions, "diameter": 4.8, "hasImage": False}
    return result


class DemoReader:
    """A deterministic demo with a marker panel drawn from a simulated library."""

    def __init__(self):
        rng = np.random.default_rng(20261229)
        blocks, types, clusters, probabilities = [], [], [], []
        for index, (_, probability, branches) in enumerate(_ISLANDS):
            for size, knots in branches:
                blocks.append(_branch(rng, size, knots))
                types.extend([index] * size)
                clusters.extend([len(blocks) - 1] * size)
                probabilities.extend([probability] * size)
        n = len(types)
        permutation = rng.permutation(n)
        xy = np.vstack(blocks)[permutation]
        cell = np.array(types)[permutation]
        cluster = np.array(clusters)[permutation]
        injury = rng.random(n) < np.array(probabilities)[permutation]
        replicate = rng.integers(1, 4, n)
        conditions = np.where(injury, "Injury", "Sham")
        sample = [f"{c}_{i}" for c, i in zip(conditions, replicate)]
        depth = np.round(rng.lognormal(8.45, .39, n) * np.where(cell == 0, 1.55, 1.)).astype(int)

        # Simulated genes are a small subset. Depth includes unmodelled genes.
        rates = {}
        for k, markers in enumerate((
            "Tnnt2 Myh6 Myh7 Actc1 Tnni3 Myl2 Ryr2",
            "Col1a1 Col1a2 Dcn Pdgfra Lum Postn",
            "Pecam1 Cdh5 Kdr Vwf Emcn Klf2",
            "Lyz2 Adgre1 C1qa Cd68 Spp1",
            "Rgs5 Pdgfrb Cspg4",
            "Acta2 Myh11 Tagln",
            "Cd3d Cd3e Trac",
            "Wt1 Upk3b Msln",
        )):
            for j, gene in enumerate(markers.split()):
                rates[gene] = .04 + (cell == k) * (11 / (1 + .56 * j))
        rates.update({
            "Nppa": .025 + (cell == 0) * (.24 + 3.4 * injury + 5.3 * (cluster == 1)),
            "Nppb": .035 + (cell == 0) * (.1 + injury * 4.3),
            "Clu": .12 + .32 * injury + 2.1 * (cell == 1) + 4.5 * (cluster == 1),
            "Ptprc": .025 + 4.3 * np.isin(cell, [3, 6]),
            "Mki67": .008 + 2.4 * (rng.random(n) < (.025 + .04 * injury)),
            "Gapdh": np.full(n, 4.7),
            "Actb": np.full(n, 7.2),
        })
        rates["Postn"] *= .15 + 2.3 * injury
        rates["Spp1"] *= .35 + 3.8 * (cluster == 10)
        rates["Myh7"] *= .35 + 2.2 * (cluster == 2)
        mu = np.column_stack(list(rates.values())) * (depth[:, None] / 5500)
        counts = rng.poisson(rng.gamma(1.5, mu / 1.5))
        self._panel = pd.Index(rates.keys())
        self.sources = ["RNA / data", "RNA / counts"]
        self._matrices = {
            self.sources[0]: np.log1p(counts * 10000 / depth[:, None]),
            self.sources[1]: counts.astype(float),
        }
        # For the demo only, compute PCA from the simulated log-expression
        # panel. File-backed objects always use the caller's saved projections.
        data = self._matrices[self.sources[0]]
        centered = data - data.mean(axis=0)
        _, loadings = np.linalg.eigh(centered.T @ centered)
        self._pca = centered @ loadings[:, ::-1]
        self.embeddings = {"umap": xy, "pca": self._pca[:, :2]}
        self.dimensions = {"umap": 2, "pca": self._pca.shape[1]}
        self.meta = pd.DataFrame({
            "celltype": pd.Categorical.from_codes(cell, [row[0] for row in _ISLANDS]),
            "seurat_clusters": pd.Categorical(cluster.astype(str), categories=list(map(str, range(len(blocks))))),
            "sample": pd.Categorical(sample),
            "condition": pd.Categorical(conditions, categories=["Sham", "Injury"]),
            "orig.ident": pd.Categorical(sample),
            "nCount_RNA": depth,
            "nFeature_RNA": np.minimum(depth, np.round(22 * np.sqrt(depth) * rng.uniform(.8, 1.2, n)).astype(int)),
            "percent.mt": np.round(rng.gamma(3, 1.8, n), 2),
        }, index=[f"DEMO_{i:05d}" for i in range(1, n + 1)])
        self.spatial = _demo_sections(cell, injury)

    def spatial_image(self, name):
        if name not in self.spatial:
            raise ValueError("找不到模拟切片")
        return None

    def projection(self, key, x, y):
        data = self._pca if key == "pca" else self.embeddings[key]
        return data[:, [x - 1, y - 1]]

    def genes(self, source):
        if source not in self._matrices:
            raise ValueError("找不到该表达矩阵")
        return self._panel.tolist()

    def expression(self, source, genes):
        indices = self._panel.get_indexer(genes)
        if np.any(indices < 0):
            raise ValueError("模拟数据中没有该基因")
        return self._matrices[source][:, indices]

    def close(self):
        pass
