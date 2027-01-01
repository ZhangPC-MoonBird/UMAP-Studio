"""Registration, per-section selection, rotation and vector export."""
import unittest
import io
from xml.etree import ElementTree as ET
import pandas as pd
import numpy as np
from dataset import Dataset
from plots import Plot


class Slides:
    def __init__(self):
        self.meta=pd.DataFrame(dict(zone=['L','R','R','L','R','R'],batch=['a','b']*3),
                               index=['s'+str(i) for i in range(6)])
        self.embeddings={}
        self.sources=["Spatial / data"]
        self.spatial={}
        self.pixels=np.full((64,86,3),255,dtype=np.uint8)
        self.pixels[13:18,18:23]=[255,0,0]
        self.reads=0
        for i,k in enumerate(('a','b')):
            points=np.full((6,2),np.nan)
            points[i::2]=[[20,15],[45,15],[20,40]]
            self.spatial[k]=dict(xy=points,hasImage=i==0,diameter=6.)
    def spatial_image(self,name):
        self.reads+=1
        return self.pixels
    def genes(self,source):
        return ['A','B']
    def expression(self,source,genes):
        data={'A':[0,4,1,5,2,6],'B':[4,0,0,1,8,3]}
        return np.array([data[k] for k in genes],dtype=float).T
    def close(self):
        pass


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.reader=Slides()
        self.ds=Dataset(self.reader,'tissue','RDS')
        self.addCleanup(self.ds.close)

    def render(self,preview=True,**opts):
        p=Plot(self.ds,dict(view='spatial',**opts),preview)
        self.addCleanup(p.close)
        return p.draw()

    def test_single_multi_barcodes_scales(self):
        self.assertEqual([item['n'] for item in self.ds.info()['sections']],[3,3])
        p=self.render(genes=['A','B'],section='',rotations={'a':90})
        self.assertEqual(p.info['n'],6)
        self.assertEqual(p.info['images'],1)
        self.assertEqual([scale['high'] for scale in p.info['scales']],[6,8])
        doc=ET.fromstring(p.encode('svg'))
        self.assertEqual(len(doc.findall('.//{*}circle')),12)
        self.assertEqual(len(doc.findall('.//{*}image')),2)
        self.assertEqual(self.reader.reads,1)
        frame=pd.read_csv(io.BytesIO(p.encode("csv")))
        self.assertEqual(frame.barcode.tolist(),['s0','s2','s4','s1','s3','s5'])
        self.assertEqual(frame["gene:A"].tolist(),[0,1,2,4,5,6])
        self.assertEqual(frame.clockwise_degrees.tolist(),[90,90,90,0,0,0])
        np.testing.assert_allclose(frame.display_x,[45,45,20,20,45,20])
        np.testing.assert_allclose(frame.display_y,[15,40,15,15,15,40])
        for i,(pos,ids,label,_) in enumerate(p.locations):
            for cell,pt in zip(ids,pos):
                hit=p.hover(*pt,.1)
                self.assertEqual(hit["cell"],"s"+str(cell))
                self.assertEqual(hit["meta"][0][1],'a' if i<2 else 'b')
        q=self.render(genes=['A'],section='b')
        self.assertEqual(q.info['images'],0)
        self.assertEqual(q.info['n'],3)
        self.assertEqual(q.info['scales'][0]['low'],4)
        shared=self.render(genes=['A'],section='b',allSliceScale=True)
        self.assertEqual(shared.info['scales'][0]['low'],0)
        self.assertEqual(shared.info['n'],3)
        self.assertEqual(self.reader.reads,1)

    def test_registration(self):
        for angle in [0,90,-45,138.5]:
            with self.subTest(angle=angle):
                p=self.render(genes=['A'],section='a',rotations={'a':angle},imageAlpha=1,cropImage=False)
                p.encode('svg')
                pos,ids,*_=p.locations[0]
                self.assertEqual(ids[0],0)
                # A red calibration mark lives under spot 0. Hide only the
                # vector layer and check the rendered base image at the hit.
                cloud=p.hits[0][0]
                cloud.set_visible(False)
                p.fig.canvas.draw()
                rgba=np.array(p.fig.canvas.buffer_rgba())
                cx,cy=np.rint(pos[0]).astype(int)
                np.testing.assert_array_equal(rgba[cy,cx,:3],[255,0,0])
                center=cloud.get_offset_transform().transform(cloud.get_offsets()[0])
                np.testing.assert_allclose([center[0],p.fig.bbox.height-center[1]],pos[0],atol=1.5)

    def test_exports_filters_and_zeroes(self):
        p=self.render(False,section='a',genes=['A'],hideZero=True,showImage=False)
        self.assertNotIn(b'/Subtype /Image',p.encode('pdf'))
        self.assertNotIn(b'<image',p.encode('svg'))
        self.assertEqual(len(pd.read_csv(io.BytesIO(p.encode('csv')))),3)
        q=self.render(False,section='a',genes=['A'])
        self.assertIn(b'/Subtype /Image',q.encode('pdf'))
        self.assertTrue(q.encode('png').startswith(b'\x89PNG'))
        x=self.render(section='a',spatialMode='group',group='zone',filter='zone',keep=['R'])
        self.assertEqual(x.info['n'],2)
        self.assertEqual(x.info['legend'][0]['value'],'R')
        with self.assertRaisesRegex(ValueError,"筛选"):
            self.render(section='a',genes=['B'],filter='batch',keep=['b'])
        with self.assertRaisesRegex(ValueError,"切片"):
            self.render(section='X',genes=['A'])

    def test_coverage_and_single_clicks(self):
        p=self.render(section='a')
        doc=ET.fromstring(p.encode("svg"))
        self.assertEqual(len(doc.findall('.//{*}circle')),3)
        self.assertTrue(p.info['overview'])
        self.assertFalse(p.info['scales'])
        q=self.render(section='a',genes=['A'],rotations={'a':-29},hideZero=True)
        self.assertEqual(len(ET.fromstring(q.encode("svg")).findall('.//{*}circle')),2)
        np.testing.assert_allclose(self.ds.spatial['a']['xy'][0],[20,15])


if __name__=="__main__":
    unittest.main()
