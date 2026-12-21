import json,subprocess,datetime as dt,concurrent.futures as cf
from pathlib import Path
sources=dict(
brent='https://www.eia.gov/dnav/pet/hist/rbrted.htm',
wti='https://www.eia.gov/dnav/pet/hist/rwtcd.htm',
stock='https://www.eia.gov/dnav/pet/hist/wceSTus1w.htm',
weekly='https://www.eia.gov/petroleum/supply/weekly/',
steo='https://www.eia.gov/outlooks/steo/report/global_oil.php',
fred='https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU',
fx='https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXCHUS',
ndrc='https://www.ndrc.gov.cn/xwdt/xwfb/',
stats='https://www.stats.gov.cn/sj/zxfb/',
sc='https://www.ine.cn/data/tradedata/future/dailydata/20261221dailydatas.dat',
ine='https://www.ine.cn/market/tradedata/dailydata/',
opec='https://www.opec.org/press-releases.html',
iea='https://www.iea.org/reports/oil-market-report-december-2026',
ukmto='https://www.ukmto.org/indian-ocean/recent-incidents',
ofac='https://ofac.treasury.gov/recent-actions',
oilprice='https://oilprice.com/rss/main',
google='https://news.google.com/rss/search?q=crude+oil+when:1d&hl=en-US&gl=US&ceid=US:en',
eianews='https://www.eia.gov/rss/todayinenergy.xml',
github='https://api.github.com/repos/actions/runner/actions/runs?event=schedule&per_page=20',
pages='https://pages.github.com/',
raw='https://raw.githubusercontent.com/actions/runner/main/README.md')
BJ=dt.timezone(dt.timedelta(hours=8))
def fetch(job):
    name,url,mode=job
    path=Path('.lab')/(mode+'-'+name)
    p=subprocess.run(['curl','-LsS','--max-time','22','--connect-timeout','9','--compressed','-o',str(path),'-w','%{http_code} %{size_download} %{time_total}',*(['--noproxy','*'] if mode=='direct' else []),url],capture_output=True)
    line=p.stdout.decode().split()
    print(mode,name,*line,flush=True)
    return dict(name=name,url=url,mode=mode,http=line[0],size=int(line[1]),seconds=float(line[2]),error=p.stderr.decode(errors='replace')[:140],time=dt.datetime.now(BJ).isoformat(timespec='seconds'))
def run(sources,modes=('default','direct')):
    Path('.lab').mkdir(exist_ok=True)
    with cf.ThreadPoolExecutor(8) as pool:
        return list(pool.map(fetch,[(k,v,m) for m in modes for k,v in sources.items()]))
if __name__=='__main__':
    sources.update(json.loads(Path('extra_sources.json').read_text()))
    Path('network.json').write_text(json.dumps(run(sources),indent=2),encoding='utf8')
