"""Synthetic regression tests. Run from any working directory."""
from pathlib import Path
import tempfile,unittest,copy
from draw import fields,check
from evidence import verify,read,patch
from diagram import render,write
from chart import chart

EX=Path(__file__).resolve().parents[1]/'examples'

class Illustration(unittest.TestCase):
    def setUp(self):
        self.spec=read(EX/'spec.json')
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name)
    def test_evidence(self):
        issues=[]
        verify(self.spec,EX,issues)
        self.assertFalse(issues)
        self.spec['refs']['e']['quote']='S definitely inhibits R'
        verify(self.spec,EX,issues)
        self.assertIn('quote not found',str(issues))
    def test_routing(self):
        issues=[]
        fig,m=render(self.spec,issues)
        self.assertFalse(issues)
        self.assertEqual(m,render(self.spec,issues)[1])
        self.assertEqual(6,len(m['routes']))
        self.assertEqual(1,len(fig.findall(".//g[@id='e5']/line")))
        self.assertFalse(fig.findall(".//g[@id='e6']/polygon"))
        self.assertFalse(fig.findall(".//g[@id='e1']/polygon"))
        self.assertTrue(fig.findall(".//g[@id='e2']/polygon"))
        self.assertEqual(1,len(fig.findall(".//g[@id='compartments']")))
    def test_duplicate(self):
        self.spec['nodes'][1]['id']='L'
        with self.assertRaises(ValueError):render(self.spec,[])
    def test_scale(self):
        self.spec['scale']={'domain':[0,1],'label':'fraction'}
        self.spec['nodes'][0]['value']=2
        with self.assertRaises(ValueError):render(self.spec,[])
    def test_edit(self):
        src=self.d/'one.svg';dst=self.d/'two.svg'
        raw=b'<svg>\r\n<text id="a">X</text><text id="b">X</text></svg>'
        src.write_bytes(raw)
        with self.assertRaises(ValueError):patch(src,[dict(id='b',old='X',new='Y')],dst)
        patch(src,[dict(id='b',old='b">X',new='b">Y')],dst)
        self.assertEqual(src.read_bytes(),raw)
        self.assertEqual(dst.read_bytes(),raw.replace(b'b">X',b'b">Y'))
    def test_cell(self):
        f=self.d/'a.csv'
        f.write_text('id,level\nK,1.8\n',encoding='utf8')
        self.spec['refs']['data']=dict(file=str(f),loc='K',cell=dict(node='K',record=1,column='level'))
        n=self.spec['nodes'][2]
        n['refs']=['b','data']
        issues=[]
        verify(self.spec,EX,issues)
        self.assertEqual(n['value'],1.8)
        self.assertFalse(issues)
        n['value']=42
        verify(self.spec,EX,issues)
        self.assertIn('contradicts',str(issues))
    def test_swapped_row(self):
        f=self.d/'values.csv'
        f.write_text('id,time,level\nK,0,3\nS,1,8\n',encoding='utf8')
        c=dict(node='K',record=2,column='level',where={'time':0})
        self.spec['refs']['v']=dict(file=str(f),loc='table',cell=c)
        self.spec['nodes'][2]['refs']=['b','v']
        issues=[]
        verify(self.spec,EX,issues)
        self.assertIn('does not match',str(issues))
        self.assertNotIn('value',self.spec['nodes'][2])
        c.update(record=1,where={'time':1})
        issues=[]
        verify(self.spec,EX,issues)
        self.assertIn('condition mismatch',str(issues))
    def test_contract(self):
        c={'required':['case_id','evidence'],'properties':{'case_id':{},'evidence':{}}}
        self.assertTrue(check(c,{'case_id':'x'}))
        self.assertFalse(check(c,{'case_id':'x','evidence':['file']}))
        self.assertEqual(fields([{'name':'chart'}]),['chart'])
    def test_chart(self):
        (self.d/'t.csv').write_text('time,y\n0,2\n3,NA\n10,-4\n')
        self.spec['chart']=dict(file='t.csv',x='time',y='y',kind='line',xlabel='hours',ylabel='change')
        root,m=chart(self.spec,self.d,[])
        self.assertEqual([2,None,-4],[v['value'] for v in m['observations']])
        self.assertFalse(root.findall(".//g[@id='series-0']//line"))
        self.assertEqual(len(root.findall('.//circle')),2)
if __name__=='__main__':unittest.main(verbosity=2)
