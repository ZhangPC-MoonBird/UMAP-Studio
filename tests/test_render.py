"""Vector previews, selectable projections and expression colour scales."""
import json
import unittest
from xml.etree import ElementTree as Tree

from matplotlib.colors import to_hex
import numpy as np
import pandas as pd

from dataset import Dataset
from plots import Plot, gradient, norm


class Reader:
    def __init__(self):
        self.meta = pd.DataFrame({
            "group": ["A", "B", "C", "A", "B", "C"],
            "sample": ["s1"]*3 + ["s2"]*3,
            "score": [.001, .002, .003, .004, .005, .006]
        }, index=list("abcdef"))
        values = np.array([[0., 100, -2, 3], [1., 150, 0, 9], [2., 90, -1, 4],
                           [3., 80, -1.6, 0], [4., 140, 5, 1], [5., 120, 2, 2]])
        self.embeddings = {"X_pca": values, "umap": values[:,[0,3]].copy()}
        self.sources = ["X"]
        self.data = {"low": np.arange(6)*.00001,
                     "high": np.arange(6)*10.,
                     "zero": np.zeros(6),
                     "sparse": np.array([0,0,0,0,0,1.])}

    def expression(self, source, genes):
        return np.column_stack([self.data[g] for g in genes])

    def genes(self, source):
        return list(self.data)


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.ds = Dataset(Reader(),"fixture","TEST")

    def render(self, view="cluster", preview=True, **kwargs):
        options = {"group": "group", "view": view, "genes": ["low","high"], **kwargs}
        p = Plot(self.ds, options, preview)
        self.addCleanup(p.close)
        return p.draw()

    def svg(self, p):
        doc = p.encode("svg")
        self.assertNotIn(b"<!DOCTYPE",doc)
        root = Tree.fromstring(doc)
        self.assertFalse(root.findall(".//{*}image"))
        for el in root.iter():
            for key,value in el.attrib.items():
                if key.endswith("href"):
                    self.assertTrue(value.startswith("#"))
        if p.preview:
            self.assertEqual([0,0,p.info["width"],p.info["height"]],
                             list(map(float,root.get("viewBox").split())))
            json.dumps(p.info,allow_nan=False)
        return root

    def test_each_view_is_vector(self):
        for kind in ["cluster","feature","composition","dot","violin"]:
            with self.subTest(kind=kind):
                root = self.svg(self.render(kind, title="标注 <script> & 标签"))
                self.assertFalse(root.findall(".//{*}script"))
                self.assertIn("标注 <script> & 标签","".join(root.itertext()))

    def test_selected_coordinates_hover_text_and_legend(self):
        p = self.render(embedding="X_pca",xDim=4,yDim=3,split="sample",labels=False)
        root = self.svg(p)
        self.assertIn("PC 4","".join(root.itertext()))
        self.assertIn("PC 3","".join(root.itertext()))
        labels = {r["value"]:r["color"] for r in p.info["legend"]}
        self.assertEqual(len(root.findall(".//{*}circle")),6)
        for panel,(pos,indices,label,data) in enumerate(p.locations):
            markers = root.find(".//{*}g[@id='cell_layer_%d']" % panel)
            self.assertEqual(len(markers),3)
            xy = np.array([[float(c.get("cx")),float(c.get("cy"))] for c in markers])
            np.testing.assert_array_equal(xy,pos)
            original = self.ds.embeddings["X_pca"][indices][:,[3,2]]
            np.testing.assert_array_equal(np.argsort(xy[:,0]), np.argsort(original[:,0]))
            np.testing.assert_array_equal(np.argsort(-xy[:,1]), np.argsort(original[:,1]))
            for point,idx,circle in zip(xy,indices,markers):
                hit = p.hover(*point,.01)
                self.assertEqual(hit["cell"],self.ds.meta.index[idx])
                self.assertEqual(labels[hit["value"]],circle.get("fill"))
        # Saving the same object twice must neither hide nor duplicate points.
        self.assertEqual(len(self.svg(p).findall(".//{*}circle")),6)

    def test_empty_panel_and_legacy_png(self):
        self.ds.embeddings["umap"][3:,0] = np.nan
        for kind in ("cluster","feature"):
            with self.subTest(kind=kind):
                p = self.render(kind, split="sample",genes=["low"])
                root = self.svg(p)
                self.assertEqual(len(root.findall(".//{*}circle")),3)
                self.assertEqual(p.info["n"],3)
                self.assertTrue(p.encode("png").startswith(b"\x89PNG"))
                self.assertEqual(len(p.locations),1)

    def test_colours_and_actual_range_do_not_modify_statistics(self):
        opts = dict(genes=["high"],rampColors=["#000000","#ee5500","#ffffff"],
                    midpoint=.25,gamma=.6,reverse=True,scaleMode="manual",vmin=10,vmax=50)
        p = self.render("feature",**opts)
        doc = self.svg(p)
        points = doc.findall(".//{*}circle")
        self.assertEqual([c.get("fill") for c in points[:2]],["#ffffff"]*2)
        self.assertEqual(points[-1].get("fill"),"#000000")
        self.assertEqual(to_hex(gradient(opts)(.25)), "#ee5500")
        self.assertEqual(p.info["scales"],[dict(label="high",low=10,high=50)])
        self.assertEqual(p.rows[0]["mean"],25.)
        export = self.render("feature",preview=False,**opts)
        self.assertEqual(p.rows,export.rows)
        self.assertEqual(p.info["scales"], export.info["scales"])
        np.testing.assert_array_equal(p.fig.axes[0].collections[0].get_facecolors(),
                                      export.fig.axes[0].collections[0].get_facecolors())
        self.svg(export)
        self.assertNotRegex(export.encode("pdf"),rb"/Subtype\s*/Image\b")

    def test_shared_panel_ranges_and_sparse_genes(self):
        p = self.render("feature",split="sample",shared=True)
        self.assertEqual([s["high"] for s in p.info["scales"]],[50,50])
        self.assertEqual(len(self.svg(p).findall(".//{*}circle")),12)
        for pos,indices,label,data in p.locations:
            for xy,idx in zip(pos,indices):
                hit = p.hover(*xy,.001)
                self.assertEqual((hit["cell"],hit["label"]),(self.ds.meta.index[idx],label))
        q = self.render("feature",genes=["low","zero","sparse"],scaleMode="quantile",
                        lowQ=0,highQ=70)
        np.testing.assert_allclose([s["high"] for s in q.info["scales"]],[.000035,1,1])
        self.assertTrue(q.info["notes"])
        self.svg(q)

    def test_numeric_and_dot_range_controls(self):
        p = self.render(group="score",continuous=True,scaleMode="quantile",lowQ=20,highQ=80)
        self.assertEqual(p.info["scales"],[dict(label="score",low=.002,high=.005)])
        self.assertIn("0.002","".join(self.svg(p).itertext()))
        q = self.render("dot",scaleMode="manual",vmin=0,vmax=12)
        self.assertEqual(q.info["scales"][0]["high"],12.)
        self.assertIn("12","".join(self.svg(q).itertext()))
        a = norm(np.zeros(4),dict(scaleMode="manual",vmin=0,vmax=""))
        self.assertEqual((a.vmin,a.vmax),(0.,1.))
        for opts in [dict(scaleMode="manual",vmin=3,vmax=2),dict(scaleMode="quantile",lowQ=80,highQ=10)]:
            with self.assertRaises(ValueError):
                norm(np.arange(10.),opts)
        with self.assertRaises(ValueError):
            gradient({"rampColors":["#000000","red","invalid"]})


if __name__ == "__main__":
    unittest.main()
