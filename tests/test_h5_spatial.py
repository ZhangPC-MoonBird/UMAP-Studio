"""Synthetic Visium-style AnnData fixtures with known pixel registration."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import anndata as ad
import h5py
import numpy as np
import pandas as pd
from scipy import sparse

from h5_reader import H5Reader


def make_fixture(path):
    """Two interleaved sections, synthetic spatial gradients, distinct pixel scales."""
    sections = {}
    xy, values, obs = [], [], []
    for i, (name, scale) in enumerate((("Slice_A", .5), ("Slice_B", .25))):
        yy, xx = np.mgrid[:216, :300]
        image = np.full((216,300,3), 248, dtype=np.uint8)
        dx, dy = (xx-144-i*12)/124, (yy-106)/86
        tissue = dx**2 + dy**2 < .96 + .065 * np.sin(yy/15+i)
        image[tissue] = [230,179,202] if i else [207,196,229]
        image[tissue & (np.cos(xx/12+yy/7)>.5)] -= np.array([15,19,4],np.uint8)
        for row in range(8,216,10):
            for col in range(6+5*((row//10)%2),300,11):
                if tissue[row,col]:
                    obs.append((name,"left" if col<150 else "right"))
                    xy.append([col/scale,row/scale])
                    values.append([round(4 * (col/300 if i else 1-col/300),3),
                                   round(3 * row/216,3)])
        sections[name] = {"images":{"hires": image.astype(np.float32) / 255 if i else image},
                          "scalefactors":{"tissue_hires_scalef":scale, "spot_diameter_fullres":8/scale}}
    ix = np.random.default_rng(243).permutation(len(values))
    frame = pd.DataFrame(obs, columns=["library_id","region"], index=[f"SPOT-{n:04d}" for n in range(len(values))])
    obj = ad.AnnData(sparse.csr_matrix(np.array(values,dtype=np.float32)[ix]),
                     obs=frame.iloc[ix],var=pd.DataFrame(index=["Clu","Tnnt2"]))
    obj.obsm["spatial"] = np.asarray(xy)[ix]
    obj.uns["spatial"] = sections
    obj.write_h5ad(path,compression="gzip")
    return obj


class SpatialTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"空间样例.h5ad"
        self.obs = pd.DataFrame({"library_id":["右","左","右","左"]},
                                index=pd.Index(["D","C","A","B"], name="spot"))
        self.xy = np.array([[40,8],[8,2],[80,20],[8,6]], dtype=float)
        self.libraries = {
            "左":{"images":{"hires": np.zeros((7,9,3),np.uint8),
                           "lowres": np.full((3,5,3),1,np.uint8)},
                  "scalefactors":{"tissue_hires_scalef":.5,"tissue_lowres_scalef":.25,
                                  "spot_diameter_fullres":3.}},
            "右":{"images":{"lowres":np.full((12,25,4),.5,np.float32)},
                  "scalefactors":{"tissue_lowres_scalef":.25,"spot_diameter_fullres":8.}}
        }

    def save(self, key="spatial", xy=None):
        obj = ad.AnnData(np.arange(8).reshape(4,2).astype(float),
                         obs=self.obs,var=pd.DataFrame(index=["Clu","Tnnt2"]))
        obj.obsm[key] = self.xy if xy is None else xy
        if self.libraries is not None:
            obj.uns["spatial"]=self.libraries
        obj.write_h5ad(self.path)

    def load(self):
        reader = H5Reader(self.path)
        self.addCleanup(reader.close)
        return reader

    def test_interleaved_sections_keep_image_and_expression_aligned(self):
        make_fixture(self.path)
        stamp = self.path.stat().st_mtime_ns
        with patch("h5_reader._image_pixels", side_effect=AssertionError("eager read")):
            reader=self.load()
        self.assertEqual(set(reader.spatial),{"Slice_A","Slice_B"})
        self.assertFalse(reader.warnings)
        for name, section in reader.spatial.items():
            image=reader.spatial_image(name)
            self.assertTrue(section["hasImage"])
            self.assertEqual(section["diameter"],8)
            self.assertEqual(image.dtype,np.uint8)
            self.assertEqual(image.shape,(216,300,3))
            match=(reader.meta.library_id==name).to_numpy()
            xy=section["xy"]
            self.assertTrue(np.isnan(xy[~match]).all())
            col,row=xy[match].astype(int).T
            self.assertTrue((image[row,col] < 248).all())
            expr=reader.expression("X",["Tnnt2"])[match,0]
            np.testing.assert_allclose(expr,3*row/216,atol=.00051)
        reader.close()
        self.assertEqual(stamp,self.path.stat().st_mtime_ns)
        with self.assertRaisesRegex(ValueError,"关闭"):
            reader.spatial_image("Slice_A")

    def test_two_scales_no_mixing_alias_embedding(self):
        self.obs.rename(columns={"library_id":"sample"},inplace=True)
        self.save("X_spatial",sparse.csr_matrix(self.xy))
        reader=self.load()
        left,right=reader.spatial["左"],reader.spatial["右"]
        np.testing.assert_equal(left["xy"],[[np.nan]*2,[4,1],[np.nan]*2,[4,3]])
        np.testing.assert_equal(right["xy"],[[10,2],[np.nan]*2,[20,5],[np.nan]*2])
        np.testing.assert_equal(reader.embeddings["X_spatial"],self.xy)
        self.assertEqual((left["diameter"],right["diameter"]),(1.5,2))
        self.assertEqual(reader.spatial_image("左").shape,(7,9,3))
        np.testing.assert_equal(reader.spatial_image("右"),np.full((12,25,4),128,np.uint8))

    def test_coordinate_only_and_single_library(self):
        self.obs=self.obs.drop(columns="library_id")
        self.libraries=None
        self.save()
        reader=self.load()
        np.testing.assert_equal(reader.spatial["spatial"]["xy"],self.xy)
        self.assertFalse(reader.spatial["spatial"]["hasImage"])
        self.assertIsNone(reader.spatial_image("spatial"))
        reader.close()
        self.libraries={"A":{"images":{"fullres":np.full((24,82),65535,np.uint16)}}}
        self.save()
        reader=self.load()
        np.testing.assert_equal(reader.spatial["A"]["xy"],self.xy)
        np.testing.assert_equal(reader.spatial_image("A"),np.full((24,82,3),255,np.uint8))

    def test_bad_scale_only_disables_invalid_background(self):
        self.libraries["右"]["scalefactors"]["tissue_lowres_scalef"]=0
        self.save()
        reader=self.load()
        self.assertIsNone(reader.spatial_image("右"))
        self.assertTrue(reader.warnings)
        np.testing.assert_equal(reader.spatial["右"]["xy"][[0,2]],self.xy[[0,2]])
        self.assertTrue(reader.spatial["左"]["hasImage"])
        self.assertEqual(reader.spatial["右"]["diameter"],8)

    def test_without_assignment_multiple_images_are_not_superimposed(self):
        self.obs=self.obs.drop(columns="library_id")
        self.save()
        reader=self.load()
        self.assertFalse(reader.spatial)
        self.assertTrue(reader.warnings)
        np.testing.assert_equal(reader.embeddings["spatial"],self.xy)

    def test_conflicting_assignments_leave_image_disabled(self):
        self.obs.rename(columns={"library_id":"sample"},inplace=True)
        self.obs["slice"]=["左","右","左","右"]
        self.save()
        reader=self.load()
        self.assertFalse(reader.spatial)
        self.assertTrue(any("不一致" in warning for warning in reader.warnings))
        np.testing.assert_equal(reader.expression("X",["Clu"]).ravel(),[0,2,4,6])

    def test_coordinate_only_multiple_libraries_and_unassigned_rows(self):
        self.libraries=None
        self.obs["library_id"]=["甲","乙",None,"甲"]
        self.save()
        reader=self.load()
        self.assertEqual(set(reader.spatial),{"甲","乙"})
        self.assertTrue(reader.warnings)
        self.assertTrue(all(not v["hasImage"] for v in reader.spatial.values()))
        np.testing.assert_equal(reader.spatial["甲"]["xy"][[0,3]],self.xy[[0,3]])
        self.assertTrue(np.isnan(reader.spatial["甲"]["xy"][[1,2]]).all())
        self.assertTrue(np.isnan(reader.spatial["乙"]["xy"][[0,2,3]]).all())

    def test_column_names_and_dataframe_row_order(self):
        xy=pd.DataFrame(self.xy[:,::-1],index=self.obs.index,
                        columns=["pxl_row_in_fullres","pxl_col_in_fullres"])
        self.save(xy=xy)
        with h5py.File(self.path,"r+") as file:
            for element in file["obsm/spatial"].values():
                element[:] = element[:][[2,0,3,1]]
        reader=self.load()
        np.testing.assert_equal(reader.spatial["左"]["xy"][[1,3]],[[4,1],[4,3]])
        np.testing.assert_equal(reader.spatial["右"]["xy"][[0,2]],[[10,2],[20,5]])


if __name__=="__main__":
    unittest.main()
