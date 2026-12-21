"""Free-source verification. Python 3.11+ and curl."""
import csv, html, json, re, sys, os, datetime as dt, xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin
from probe import run, sources, BJ
from email.utils import parsedate_to_datetime

ROOT=Path('reports')
NOW=lambda:dt.datetime.now(BJ)
def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def read(p):
    return json.loads(p.read_text(encoding='utf8'))
def clean(s):
    return ''.join(html.unescape(re.sub('<[^>]+>','',s)).split())
def prices(s):
    out={}
    for row in s.split('<tr>'):
        m=re.search(r'(\d{4} [A-Z][a-z]{2}- *\d+) to',row)
        if not m: continue
        d=dt.datetime.strptime(m[1].replace('- ','-'),'%Y %b-%d').date()
        for i,num in enumerate(re.findall(r"class='B3'>(.*?)</td>",row)[:5]):
            if re.fullmatch(r'\d+\.\d+',num):
                out[str(d+dt.timedelta(days=i))]=float(num)
    return sorted(out.items())[-2:]

def collect(root):
    now=NOW()
    urls={k:sources[k] for k in ['brent','wti','stats','ndrc','steo','eianews','ofac']}
    urls['wpsr']='https://ir.eia.gov/wpsr/psw00.csv'
    urls['iea']='https://www.iea.org/reports/oil-market-report-'+now.strftime('%B-%Y').lower()
    urls['oilprice']=sources['oilprice']
    state={}
    def pull(batch):
        for row in run(batch,['default']):
            state[row['name']]=row['http']
    def raw(k):
        if state.get(k)!='200':return ''
        return Path('.lab/default-'+k).read_text('utf8','replace')
    pull(urls)
    for k,pattern in [('stats','能源生产情况'),('ndrc','国内成品油价格')]:
        m=re.search(r'href="(\./\d{6}/t\d+_\d+\.html)"[^>]*title=.([^<>]*?'+pattern+r'[^<>]*?)[\'"]',raw(k))
        if m:
            key=k+'doc'
            urls[key]=urljoin(urls[k],m[1])
            pull({key:urls[key]})
    data={'http':state,'urls':urls,'run':os.getenv('GITHUB_RUN_ID'),'trigger':os.getenv('GITHUB_EVENT_NAME')}
    for k in ['brent','wti']:
        data[k]=prices(raw(k))
    rows=csv.DictReader(raw('wpsr').splitlines())
    data['stock']=sorted((r['Date'],int(float(r['Value']))) for r in rows if r.get('Sourcekey')=='WCESTUS1' and not r.get('Suppression_Flag') and re.fullmatch(r'\d+(\.0+)?',r['Value']))[-2:]
    cn=clean(raw('statsdoc'))
    m=re.search(r'(\d{4}年\d+月份)能源生产情况.*?规上工业原油产量(\d+)万吨，同比(增长|下降)([\d.]+%)',cn)
    n=re.search(r'规上工业原油加工量(\d+)万吨，同比(增长|下降)([\d.]+%)',cn)
    if m and n:data['cn']=[*m.groups(),*n.groups()]
    m=re.search(r'\d+年\d+月\d+日国内成品油价格(?:不作调整|调整|上调|下调)',clean(raw('ndrcdoc')))
    if m:data['policy']=m[0]
    m=re.search(r'global oil inventories are building at a rate of more than ([\d.]+) million b/d in the (\w+) quarter of (\d{4})',raw('steo'))
    if m and m[2]=='fourth' and now.month==12 and str(now.year)==m[3]:data['build']=float(m[1])*100
    m=re.search(r'Global oil demand is set to contract by ([\d.]+) mb/d both in 4Q26 and for 2026',raw('iea'))
    if m:data['demand']=float(m[1])*100
    news=[]
    for key in ['eianews','oilprice']:
        if not raw(key):continue
        try:
            for item in ET.fromstring(raw(key)).iter('item'):
                t=parsedate_to_datetime(item.findtext('pubDate')).astimezone(BJ)
                url=item.findtext('link') or ''
                if not re.fullmatch(r'https://(?:www\.eia\.gov|oilprice\.com)/[\w./?=&%-]+',url):continue
                if dt.timedelta()<=NOW()-t<dt.timedelta(days=1):
                    news.append([key,t.isoformat(),url])
        except (ValueError,TypeError,ET.ParseError):pass
    data['news']=sorted(news,key=lambda item:item[1],reverse=True)
    data['time']=NOW().isoformat(timespec='seconds')
    save(root/'observations'/(now.strftime('%Y-%m-%d/%H%M%S')+'.json'),data)
    return data

def render(d,label):
    lines=['# 原油晨报 · '+label,'北京时间采集于 '+d['time']+'。规则生成，未调用模型。']
    if 'build' in d and len(d['stock'])==2 and d['stock'][1][1]<d['stock'][0][1]:
        lines.append('**先看结论**　美国最新一周商业原油库存下降，EIA 却预计全球本季度库存增加。两者覆盖的地区和时间不同，不能从美国一周的降幅推断全球缺油。')
    lines.append('## 油价与库存')
    def line(k,s):lines.append(s+' [来源]('+d['urls'][k]+')')
    for k,title in [('brent','布伦特'),('wti','WTI')]:
        if len(d[k])!=2:lines.append(title+' 数据缺失。');continue
        (a,x),(b,y)=d[k]
        line(k,f'{title} 在 {b} 的现货报价为 {y:.2f} 美元/桶，比 {a} 变化 {(y/x-1)*100:+.2f}%。')
    lines.append('以上是已发布的历史报价。隔夜实时价格数据缺失，不能据此判断昨晚涨跌。')
    if len(d['stock'])==2:
        (a,x),(b,y)=d['stock']
        line('wpsr',f'{b} 美国商业原油库存（不含战略储备）为 {y/10:,.1f} 万桶，比 {a} 变化 {(y-x)/10:+,.1f} 万桶。美国一周的变化不能代表全球。')
    else:lines.append('美国库存数据缺失。')
    if 'build' in d:line('steo',f"EIA 估计今年第四季度全球石油库存平均每天增加超过 {d['build']:g} 万桶，意味着供应多于当期消耗。")
    else:lines.append('全球库存预测数据缺失。')
    if 'demand' in d:line('iea',f"IEA 预计 2026 年第四季度全球石油需求同比每天减少 {d['demand']:g} 万桶。")
    else:lines.append('IEA 需求预测数据缺失。')
    lines.append('## 中国大陆')
    if 'cn' in d:
        month,p,z,v,q,w,u=d['cn']
        line('statsdoc',f'{month}，规上工业原油产量 {p} 万吨，同比{z} {v}。原油加工量 {q} 万吨，同比{w} {u}。加工量反映炼厂用油，无法单独推断居民用油需求。')
    else:lines.append('国内产量、加工量数据缺失。')
    if 'policy' in d:line('ndrcdoc',d['policy']+'。这是已发布公告，下一轮幅度数据缺失。')
    lines.append('## 事件与判断')
    tags=[('航运','hormuz|tanker|red-sea|shipping'),('供应安全','refiner|attack|drone|houthi'),('产量政策','opec|production'),('制裁','sanction'),('油市','crude|oil-')]
    leads=[]
    for key,t,url in d['news']:
        for label,pattern in tags:
            if re.search(pattern,url,re.I):
                leads.append((label,t,key,url))
                break
    if leads:lines.append('以下链接按网址关键词分类，未经独立核实，不计入涨跌判断。')
    else:lines.append('近 24 小时可分类的新闻线索数据缺失。')
    topics=[('red-sea','红海港口'),('iraq','伊拉克附近'),('hormuz','霍尔木兹海峡'),('saudi','沙特'),('iran','伊朗'),('russia','俄罗斯')]
    for label,t,key,url in sorted(leads,key=lambda item:item[0]=='油市')[:5]:
        topic=next((name for token,name in topics if token in url.lower()),'')
        lines.append(f'- [{topic}{label} · {key} · {t[5:16].replace("T"," ")}]({url})')
    lines.append('OPEC+ 实际产量、中东航运中断及制裁影响数据缺失。不能把没有收到消息理解为风险低。')
    lines.append('**全球**　1–3 天数据缺失。'+('未来 1–3 个月若库存继续增加，油价可能承压。若出口中断，判断可能反转。' if 'build' in d else '1–3 个月数据缺失。'))
    lines.append('**中国大陆**　1–3 天上海原油和同期汇率数据缺失。1–3 个月缺少进口、库存和汇率依据，数据缺失，暂不判断。')
    return '\n\n'.join(lines)+'\n'

def publish(root,d,now):
    day=str(now.date())
    stem=root/'daily'/day
    if now.hour<8 or stem.with_suffix('.md').exists():return False
    if not day+'T00:00'<=d['time']<day+'T08:00':return False
    doc=render(d,day)+'\n实际归档于 '+now.isoformat(timespec='seconds')+'\n'
    for p in [stem,root/'latest']:
        save(p.with_suffix('.json'),dict(d,published=now.isoformat()))
        save(p.with_suffix('.md'),doc)
    return True

def archive(root,now):
    day=str(now.date())
    if now.hour<8 or (root/'daily'/f'{day}.md').exists():return False
    snapshots=[read(p) for p in sorted((root/'observations'/day).glob('*.json'))]
    snapshots=[d for d in snapshots if day+'T00:00'<=d['time']<day+'T08:00']
    if not snapshots:raise ValueError('No pre-08 snapshot')
    d=max(snapshots,key=lambda x:x['time']).copy()
    cutoff=now.replace(hour=8,minute=0,second=0,microsecond=0)
    unique={url:(key,t,url) for row in snapshots for key,t,url in row['news']
            if dt.timedelta()<cutoff-dt.datetime.fromisoformat(t)<=dt.timedelta(days=1)}
    d['news']=sorted(unique.values(),key=lambda x:x[1],reverse=True)
    d['snapshots']=len(snapshots)
    return publish(root,d,now)

if __name__=='__main__':
    cmd=sys.argv[1]
    root=ROOT if cmd=='cloud' else Path('local')
    if cmd=='latest':
        print(next((p.read_text(encoding='utf8') for p in [ROOT/'latest.md',root/'preview.md',ROOT/'preview.md'] if p.exists()),'数据缺失'))
    elif cmd in ['cloud','collect','preview']:
        now=NOW()
        if cmd=='cloud' and 8<=now.hour<18:
            archive(ROOT,now)
        else:
            d=collect(root) if cmd!='preview' else read(sorted((root/'observations').glob('*/*.json'))[-1])
            save(root/'preview.md',render(d,'采集预览，非历史晨报'))
    else:raise SystemExit('collect | preview | latest | cloud')
