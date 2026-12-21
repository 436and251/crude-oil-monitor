import unittest,tempfile,datetime as dt
from monitor import publish,save,read,ROOT,BJ,render,prices,Path,archive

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
    def test_cloud_replay(self):
        sample=read(sorted((ROOT/'observations').glob('*/*.json'))[-1])
        folder=self.root/'observations/2026-12-22'
        item=['eianews','2026-12-22T06:00:00+08:00','https://www.eia.gov/test']
        save(folder/'early.json',dict(sample,time='2026-12-22T06:17:00+08:00',news=[item]))
        save(folder/'last.json',dict(sample,time=self.data['time'],news=[item]))
        save(folder/'late.json',dict(self.data,time='2026-12-22T08:01:00+08:00'))
        self.assertTrue(archive(self.root,self.now+dt.timedelta(minutes=17)))
        result=read(self.root/'latest.json')
        self.assertEqual((result['snapshots'],result['news'],result['time']),(2,[item],self.data['time']))
        self.assertEqual(result['stock'],sample['stock'])
        self.assertFalse(archive(self.root,self.now+dt.timedelta(minutes=18)))
    def test_validation_page(self):
        self.assertEqual(prices('<title>WEB 应用防火墙</title>'),[])
    def test_skill(self):
        self.assertEqual(*[Path(p+'/skills/crude-oil-monitor/SKILL.md').read_bytes() for p in ['.agents','.claude']])
    def test_blank_day(self):
        s="<tr>2026 Dec-14 to Dec-18<td class='B3'>81.10</td><td class='B3'></td><td class='B3'>82.22</td>"
        self.assertEqual(prices(s)[1][0],'2026-12-16')
if __name__=='__main__':unittest.main()
