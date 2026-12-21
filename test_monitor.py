import unittest,tempfile,datetime as dt
from monitor import publish,save,read,ROOT,BJ,render,prices,Path

class Archive(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.now=dt.datetime(2026,12,22,8,tzinfo=BJ)
        self.data=dict(brent=[],wti=[],stock=[],news=[],time="2026-12-22T07:17:00+08:00")
    def test_boundary(self):
        self.assertFalse(publish(self.root,self.data,self.now-dt.timedelta(seconds=1)))
        self.assertTrue(publish(self.root,self.data,self.now))
        self.assertEqual(read(self.root/'latest.json'),read(self.root/'daily/2026-12-22.json'))
        self.assertFalse(publish(self.root,self.data,self.now+dt.timedelta(minutes=17)))
        self.assertIn('数据缺失',(self.root/'latest.md').read_text(encoding='utf8'))
    def test_recovery(self):
        self.assertTrue(publish(self.root,self.data,self.now+dt.timedelta(minutes=17)))
    def test_future(self):
        self.assertFalse(publish(self.root,dict(self.data,time='2026-12-22T08:00:01+08:00'),self.now))
    def test_validation_page(self):
        self.assertEqual(prices('<title>WEB 应用防火墙</title>'),[])
    def test_skill(self):
        self.assertEqual(*[Path(p+'/skills/crude-oil-monitor/SKILL.md').read_bytes() for p in ['.agents','.claude']])
    def test_blank_day(self):
        s="<tr>2026 Dec-14 to Dec-18<td class='B3'>81.10</td><td class='B3'></td><td class='B3'>82.22</td>"
        self.assertEqual(prices(s)[1][0],'2026-12-16')
if __name__=='__main__':unittest.main()
