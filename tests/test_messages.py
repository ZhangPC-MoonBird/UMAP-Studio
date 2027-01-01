"""Language changes must never alter input identifiers, filters, or color keys."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from xml.etree import ElementTree

import numpy as np
import pandas as pd

from dataset import Dataset
from messages import english, set_language, tr
from plots import Plot


class Example:
    def __init__(self):
        self.meta = pd.DataFrame({"分组": ["心肌", "切片", None, "(缺失)", "(Missing)"]})
        xy = np.arange(10).reshape(-1, 2)
        self.embeddings = {"umap": xy}
        self.sources = ["空间 / data.* (合并)", "空间 / data.一", "空间 / data.二"]
        self.warnings = ["切片 未处理 未匹配到底图，只显示原始坐标。"]
        self.spatial = {"切片": dict(xy=xy, hasImage=False, diameter=1.)}

    def genes(self, source):
        return ["基因"]

    def expression(self, source, genes):
        return np.array([[0.], [1.], [np.nan], [1.], [0.]])

    def close(self):
        pass


class TranslationTests(unittest.TestCase):
    def setUp(self):
        set_language("zh")
        self.addCleanup(set_language, "zh")
        self.ds = Dataset(Example(), "心脏细胞图谱.rds", "RDS")
        self.addCleanup(self.ds.close)

    def test_messages_and_nested_reader_errors(self):
        cases = [
            ("原文件未修改", "原文件未修改"),
            ("Some h5py error", "Some h5py error"),
            ("读取 H5AD 失败。obs 未包含可读取的细胞。", "Could not read the H5AD file. No readable cells in obs."),
            ("在 胚胎 RNA 中找不到基因 Clu。", "Gene Clu not found in 胚胎 RNA."),
            ("切片 3 个坐标未匹配或无效。缺少有效的图像缩放系数，仅显示坐标。",
             "切片 · Skipped 3 unmatched or invalid coordinates. Missing image scale factor. Showing coordinates only."),
            ("“组别” 的分量编号应为 1 至 20 的整数。", "Choose an integer from 1 to 20 for a component of “组别”."),
            ("1,200 个点存在缺失值，缺失以灰色表示",
             "Gray marks missing values in 1,200 spots."),
        ]
        for original, expected in cases:
            with self.subTest(original=original):
                self.assertEqual(english(original), expected)
                self.assertEqual(tr(original), original)
        self.assertIn("Clu、Tnnt2", english("当前矩阵找不到 Clu、Tnnt2，请检查名称或切换表达矩阵。"))

    def test_languages_are_isolated(self):
        barrier = threading.Barrier(2)

        def in_thread(language):
            set_language(language)
            barrier.wait(timeout=5)
            return tr("切片")
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(in_thread, ["en", "zh"])), ["Section", "切片"])
        self.assertEqual(tr("切片"), "切片")

    def test_labels_and_stable_missing_key(self):
        zh = self.ds.info()
        levels = self.ds.levels("分组")
        missing = levels[-1]["value"]
        self.assertEqual(missing, "(缺失)*")
        set_language("en")
        info = self.ds.info()
        self.assertEqual(info["name"], "心脏细胞图谱.rds")
        self.assertEqual(info["sourceLabels"][info["sources"][0]], "空间 / data.* (merged)")
        self.assertIn("No matching image", info["warnings"][0])
        for k in ("sources","fields","sections","defaults"):
            self.assertEqual(info[k], zh[k])
        self.assertEqual(self.ds.levels("分组")[-1]["label"], "(Missing)*")
        opts = dict(view="cluster",group="分组",filter="分组",keep=[missing],colors={missing:"#ff0000"})
        plot = Plot(self.ds, opts)
        self.addCleanup(plot.close)
        plot.draw()
        self.assertEqual(plot.info["legend"], [dict(value=missing,label="(Missing)*",count=1,color="#ff0000")])
        np.testing.assert_array_equal(self.ds.select(opts), [False,False,True,False,False])

    def test_generated_text_does_not_translate_data(self):
        set_language("en")
        opts = dict(view="spatial",section="切片",group="分组",genes=["基因"],title="心脏细胞图谱")
        plot = Plot(self.ds,opts)
        self.addCleanup(plot.close)
        plot.draw()
        self.assertIn("missing values",plot.info["notes"][0])
        svg = ElementTree.fromstring(plot.encode("svg"))
        self.assertIn("基因  ·  切片","".join(svg.itertext()))
        self.assertIn("心脏细胞图谱","".join(svg.itertext()))
        hit = plot.hover(*plot.locations[0][0][0],radius=.1)
        self.assertEqual(hit["meta"][0],["Section","切片"])
        self.assertEqual(hit["label"],"基因")


if __name__ == "__main__":
    unittest.main()
