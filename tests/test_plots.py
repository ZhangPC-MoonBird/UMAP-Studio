import csv
from io import StringIO
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import numpy as np
import pandas as pd

from dataset import Dataset, open_data
from plots import Plot


class FixtureReader:
    """Unsorted barcodes, non-natural factor levels and three kinds of missing data."""

    def __init__(self):
        self.meta = pd.DataFrame({
            "RNA_snn_res.0.8": ["C10", "C2", "C2", "C2", "C2", "C10", "C10", "C10"],
            "celltype": pd.Categorical(["A", "A", "B", "B", "B", "A", "A", "A"],
                                        ["B", "unused", "A"], ordered=True),
            "orig.ident": ["S1"] * 4 + ["S2"] * 4,
            "score": [2, np.nan, -2, 0, 0, 1, 0, 1],
            "status": ["(缺失)", None, "ok", "ok", "ok", "ok", "ok", "ok"],
        }, index=list("HEBGACDF"))
        self.embeddings = {"X_umap": np.array([[0., 0], [1, 2], [2, 2], [3, 1],
                                                [4, np.nan], [5, 4], [6, 2], [7, 3]])}
        self.sources = ["X", "raw.X"]
        self.values = np.array([[4., 0], [0, 3], [np.nan, 0], [2, 8],
                                [-1, np.nan], [0, 4], [3, 1], [6, 0]])

    def genes(self, source):
        return ["Tnnt2", "Clu"]

    def expression(self, source, genes):
        cols = [self.genes(source).index(g) for g in genes]
        return self.values[:, cols] * (10 if source == "raw.X" else 1)

    def close(self):
        pass


class PlotTests(unittest.TestCase):
    def setUp(self):
        self.reader = FixtureReader()
        self.ds = Dataset(self.reader, "test", "fixture")
        self.addCleanup(self.ds.close)

    def plot(self, view, preview=True, **kwargs):
        obj = Plot(self.ds, {"view": view, **kwargs}, preview=preview)
        self.addCleanup(obj.close)
        return obj.draw()

    def test_demo_defaults_and_expression(self):
        ds = open_data()
        self.addCleanup(ds.close)
        self.assertEqual(ds.defaults, {"group": "celltype", "sample": "sample", "embedding": "umap",
                                       "source": "RNA / data"})
        self.assertEqual(len(ds.levels("celltype")), 8)
        self.assertGreater(len(ds.levels("seurat_clusters")), 8)
        genes = ["Pecam1", "Tnnt2", "Clu"]
        depth = ds.meta["nCount_RNA"].to_numpy()[:, None]
        np.testing.assert_allclose(ds.expression("RNA / data", genes),
                                   np.log1p(ds.expression("RNA / counts", genes) * 10000 / depth))

    def test_field_names_category_order_and_missing_label(self):
        self.assertEqual(self.ds.defaults["sample"], "orig.ident")
        self.assertEqual([f["name"] for f in self.ds.fields], list(self.reader.meta))
        self.assertEqual(self.ds.levels("celltype"), [{"value": "B", "count": 3}, {"value": "A", "count": 5}])
        self.assertEqual(self.ds.categories("RNA_snn_res.0.8")[1], ["C2", "C10"])
        vals, levels = self.ds.categories("status")
        self.assertEqual(vals[0], "(缺失)")
        self.assertNotEqual(vals[0], vals[1])
        self.assertIn(vals[1], levels)
        np.testing.assert_array_equal(np.flatnonzero(self.ds.select({"filter": "status", "keep": [vals[1]]})), [1])
        with self.assertRaises(ValueError):
            self.ds.select({"filter": "status", "keep": []})

    def test_numeric_factor_with_na(self):
        self.ds.meta["factor"] = pd.Categorical([1, None, 3, 1, 1, 1, 1, 3], [3, 2, 1], ordered=True)
        vals, levels = self.ds.categories("factor")
        self.assertEqual(levels[:2], ["3", "1"])
        self.assertEqual(vals[:3].tolist(), ["1", levels[-1], "3"])
        self.assertEqual(len(levels), 3)

    def test_cache_keeps_cell_gene_and_source_alignment(self):
        expected = self.reader.values
        with patch.object(self.reader, "expression", wraps=self.reader.expression) as get:
            first = self.ds.expression("X", ["Clu"])
            first[0, 0] = -999
            np.testing.assert_equal(self.ds.expression("X", ["Tnnt2", "Clu"]), expected)
            np.testing.assert_equal(self.ds.expression("X", ["Clu", "Tnnt2", "Clu"]), expected[:, [1, 0, 1]])
            np.testing.assert_equal(self.ds.expression("raw.X", ["Tnnt2", "Clu"]), expected * 10)
            self.assertEqual([call.args for call in get.call_args_list],
                             [("X", ["Clu"]), ("X", ["Tnnt2"]), ("raw.X", ["Tnnt2", "Clu"])])
        with self.assertRaises(ValueError):
            self.ds.expression("X", ["unknown"])
        with patch.object(self.reader, "expression", return_value=np.ones((1, 1))):
            self.ds.cache.clear()
            with self.assertRaises(ValueError):
                self.ds.expression("X", ["Clu"])

    def test_filtered_split_scatter_and_hover(self):
        p = self.plot("cluster", split="orig.ident", filter="celltype", keep=["A"])
        self.assertEqual([(row["panel"], row["group"], row["cells"]) for row in p.rows],
                         [("S1", "A", 2), ("S2", "A", 3)])
        self.assertEqual(p.info["n"], 5)
        self.assertEqual(p.info["legend"][0]["color"], self.plot("cluster").colors["A"])
        self.assertTrue(p.encode("png").startswith(b"\x89PNG"))
        for points, indices, *_ in p.locations:
            for xy, i in zip(points, indices):
                hit = p.hover(*xy, radius=2)
                self.assertEqual(hit["cell"], self.ds.meta.index[i])
                self.assertEqual(hit["value"], "A")
        self.assertIsNone(p.hover(-10, -10, 2))

    def test_scatter_valid_coordinates_and_continuous_values(self):
        p = self.plot("cluster", split="orig.ident")
        self.assertEqual((p.info["total"], p.info["n"]), (8, 7))
        self.assertEqual({(row["panel"], row["group"]): row["cells"] for row in p.rows},
                         {("S1", "A"): 2, ("S1", "B"): 2, ("S2", "A"): 3})
        numeric = self.plot("cluster", group="score", continuous=True)
        self.assertEqual(numeric.rows[0]["measured"], 6)
        feature = self.plot("feature", genes=["Tnnt2", "Clu"], split="orig.ident")
        self.assertEqual([(r["panel"], r["feature"], r["cells"], r["measured"]) for r in feature.rows],
                         [("S1", "Tnnt2", 4, 3), ("S1", "Clu", 4, 4),
                          ("S2", "Tnnt2", 3, 3), ("S2", "Clu", 3, 3)])
        self.assertAlmostEqual(feature.rows[0]["mean"], 2)

    def test_composition_uses_all_selected_cells_in_each_sample(self):
        for percent in [True, False]:
            p = self.plot("composition", percent=percent)
            by_sample = {(row["x"], row["group"]): row for row in p.rows}
            self.assertEqual(by_sample["S2", "B"]["cells"], 1)
            self.assertEqual(by_sample["S2", "B"]["percent"], 25)
            self.assertEqual(by_sample["S2", "A"]["total"], 4)
            self.assertEqual(sum(r["cells"] for r in p.rows), 8)
            np.testing.assert_allclose([bar.get_height() for bar in p.fig.axes[0].patches],
                                       np.array([2, 1, 2, 3]) * (25 if percent else 1))
        filtered = self.plot("composition", filter="celltype", keep=["B"])
        self.assertEqual([(r["total"], r["percent"]) for r in filtered.rows], [(2, 100), (1, 100)])

    def test_violin_dot_means_strictly_positive_and_missing(self):
        for view in ("violin", "dot"):
            with self.subTest(view=view):
                p = self.plot(view, genes=["Tnnt2", "Clu"])
                rows = {(r["group"], r["feature"]): r for r in p.rows}
                r = rows["B", "Tnnt2"]
                self.assertEqual((r["cells"], r["measured"], r["positive_cells"]), (3, 2, 1))
                self.assertEqual((r["mean"], r["median"], r["percent_above_zero"]), (.5, .5, 50))
                self.assertEqual(rows["A", "Tnnt2"]["percent_above_zero"], 60)
                self.assertEqual(rows["B", "Clu"]["mean"], 4)
                q = self.plot(view, genes=["Clu"], split="orig.ident")
                empty = next(r for r in q.rows if r["group"] == "B" and r["panel"] == "S2")
                self.assertEqual((empty["cells"], empty["measured"]), (1, 0))
                self.assertTrue(np.isnan(empty["mean"]) and np.isnan(empty["percent_above_zero"]))
                data = list(csv.DictReader(StringIO(q.encode("csv").decode("utf-8-sig"))))
                self.assertEqual(len(data), 4)
                self.assertEqual(next(r for r in data if r["measured"] == "0")["mean"], "")

    def test_vector_formats_contain_no_raster_images(self):
        for view in ("cluster", "feature", "violin", "composition", "dot"):
            with self.subTest(view=view):
                p = self.plot(view, preview=False, genes=["Tnnt2"], dpi=100)
                svg = ET.fromstring(p.encode("svg"))
                self.assertTrue(svg.findall(".//{*}path"))
                self.assertTrue(svg.findall(".//{*}text"))
                self.assertFalse(svg.findall(".//{*}image"))
                pdf = p.encode("pdf")
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertNotRegex(pdf, rb"/Subtype\s*/Image\b")

    def test_missing_embedding_still_allows_statistical_plots(self):
        self.ds.embeddings.clear()
        with self.assertRaises(ValueError):
            self.plot("cluster")
        self.assertEqual(sum(r["cells"] for r in self.plot("violin", genes=["Clu"]).rows), 8)


if __name__ == "__main__":
    unittest.main()
