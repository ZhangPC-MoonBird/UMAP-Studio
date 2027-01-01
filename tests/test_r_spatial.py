"""Round-trip Seurat's full barcode matching, pixel orientation and spot scaling."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from r_reader import RReader, find_rscript


FIXTURE = r"""
if (!requireNamespace("Seurat", quietly=TRUE) ||
    !requireNamespace("SeuratObject", quietly=TRUE)) quit(status=77)
suppressPackageStartupMessages(library(Seurat))
ids <- c("S1_A1", "S2_A1", "S2_A2", "S1_A2")
mat <- matrix(1:8, nrow=2, dimnames=list(c("Clu","Tnnt2"), ids))
obj <- CreateSeuratObject(counts=mat, assay="Spatial")
image <- array(0, c(10,14,4))
image[,,4] <- 1
image[4,8,1] <- 1
image[8,2,2] <- 0.4
image[1,10,3:4] <- c(1, 0.2)
sf <- Seurat:::scalefactors(spot=4, fiducial=6, lowres=0.5, hires=1)
coords <- data.frame(imagecol=c(18, 8), imagerow=c(6, 4), row.names=ids[c(4,1)])
v1 <- new("VisiumV1", image=image, scale.factors=sf, assay="Spatial",
          coordinates=coords, key="vone_", spot.radius=0.01)
obj@images[["切片一"]] <- v1
bad <- v1
rownames(bad@coordinates) <- c("A1","A2")
obj@images[["unmatched"]] <- bad
out <- v1
out@coordinates$imagecol[[1]] <- 300
obj@images[["out"]] <- out
if (methods::isClass("VisiumV2") && "coords_x_orientation" %in% slotNames("VisiumV2")) {
  xy <- data.frame(x=c(2,10),y=c(16,8),row.names=ids[c(3,2)])
  fov <- CreateFOV(xy, type="centroids", radius=4, assay="Spatial", key="fov_")
  obj@images[["coord_only"]] <- fov
  v2 <- new("VisiumV2", boundaries=fov@boundaries, molecules=fov@molecules,
            image=image, scale.factors=sf, key="vtwo_", assay="Spatial",
            coords_x_orientation="horizontal")
  obj@images[["切片二"]] <- v2
  attr(v2,"coords_x_orientation") <- NULL
  obj@images[["legacy"]] <- v2
}
saveRDS(obj, "slides.rds")
"""


class TestRSpatial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            exe = find_rscript()
        except FileNotFoundError as exc:
            raise unittest.SkipTest(str(exc))
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        path = Path(work.name)
        (path / "fixture.R").write_text(FIXTURE, encoding="utf-8")
        env = os.environ.copy()
        for key in ("LANG", "LC_ALL", "LC_CTYPE"):
            env.pop(key, None)
        result = subprocess.run([exe, "--vanilla", "fixture.R"], cwd=path, env=env, timeout=180)
        if result.returncode == 77:
            raise unittest.SkipTest("Seurat required")
        result.check_returncode()
        cls.reader = RReader(path / "slides.rds")
        cls.addClassCleanup(cls.reader.close)

    def test_v1_subsets_and_image(self):
        r = self.reader
        xy = r.spatial["切片一"]["xy"]
        self.assertEqual(r.spatial["切片一"]["diameter"], 2.)
        np.testing.assert_equal(xy, [[4, 2], [np.nan]*2, [np.nan]*2, [9, 3]])
        self.assertTrue(r.spatial["切片一"]["hasImage"])
        pixels = r.spatial_image("切片一")
        self.assertEqual((pixels.shape, pixels.dtype), ((10,14,4), np.uint8))
        np.testing.assert_array_equal(pixels[3,7], [255,0,0,255])
        np.testing.assert_array_equal(pixels[7,1], [0,102,0,255])
        np.testing.assert_array_equal(pixels[0,9], [0,0,255,51])
        np.testing.assert_array_equal(r.expression("Spatial / counts",["Clu"]).ravel(), [1,3,5,7])

    def test_mismatched_barcodes_and_bounds(self):
        r = self.reader
        self.assertNotIn("unmatched", r.spatial)
        self.assertFalse(r.spatial["out"]["hasImage"])
        self.assertIsNone(r.spatial_image("out"))
        self.assertEqual(len(r.warnings),2)
        with self.assertRaises(ValueError):
            r.spatial_image("missing")

    def test_v2_centroids_and_fov(self):
        r = self.reader
        if "coord_only" not in r._slides and not any("coord_only" in s for s in r.warnings):
            self.skipTest("Seurat version without axis-orientation slot")
        xy = np.array([[np.nan]*2,[5.,4.],[1.,8.],[np.nan]*2])
        np.testing.assert_equal(r.spatial["切片二"]["xy"], xy)
        np.testing.assert_equal(r.spatial["coord_only"]["xy"], 2*xy)
        np.testing.assert_equal(r.spatial["legacy"]["xy"], xy[:,::-1])
        self.assertIsNone(r.spatial_image("coord_only"))
        np.testing.assert_array_equal(r.spatial_image("切片二"),r.spatial_image("切片一"))


if __name__ == "__main__":
    unittest.main()
