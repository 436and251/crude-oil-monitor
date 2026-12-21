"""Public availability check. Emit only dates, structure and status. No model or credentials."""
from pathlib import Path
import csv, json, re, sys, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from xml.etree import ElementTree
from urllib.parse import quote
from pypdf import PdfReader

BJ=timezone(timedelta(hours=8))
now=datetime.now(BJ)
day=f'{now.year}_{now.month}_{now.day}'
global_k='https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_S'+day+'=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol='
urls={
    'br':global_k+'OIL&_='+day+'&source=web',
    'cl':global_k+'CL&_='+day+'&source=web',
    'sc':'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_SC0=/InnerFuturesNewService.getDailyKLine?symbol=SC0',
    'cfets':'https://www.chinamoney.com.cn/ags/ms/cm-u-bk-ccpr/CcprHisNew?currency=USD%2FCNY&pageSize=5',
    'ecb':'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml',
    'fx':'https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY',
    'ofindex':'https://ofac.treasury.gov/recent-actions/index.json',
    'usnews':f'https://home.treasury.gov/news-data/press-releases/search/{now.year}.json',
    'wall':'https://api-one-wscn.awtmt.com/apiv1/content/lives?channel=global-channel&client=pc&limit=50',
    'oil':'https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv',
    'wti':'https://raw.githubusercontent.com/datasets/oil-prices/main/data/wti-daily.csv',
    'eia3':'https://www.eia.gov/outlooks/steo/pdf/steo_tables.pdf',
    'jodicsv':f'https://www.jodidata.org/_resources/files/downloads/oil-data/annual-csv/primary/primaryyear{now.year}.csv',
    'hormuz':'https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/query?where='+quote(f"portname LIKE '%Hormuz%' AND year={now.year} AND month={now.month}")+'&outFields=portname,portid,date,n_tanker&resultRecordCount=31&returnGeometry=false&f=json'
}

for file in ('transits.csv','events.csv','oil.csv'):
    urls[file]='https://raw.githubusercontent.com/jasonhjohnson/strait-of-hormuz-data/main/data/'+file

def parse(k,p):
    if k=='eia3':
        for page in PdfReader(p).pages:
            t=page.extract_text()
            if 'Table 3d.' in t and 'World Crude Oil Production' in t:
                row=next(r for r in t.splitlines() if r.startswith('OPEC+ total'))
                return 'Table 3d, numeric fields='+str(len(re.findall(r'\d+\.\d+',row)))
        raise ValueError()
    if k=='jodicsv':
        with p.open(encoding='utf-8-sig',newline='') as f:
            rows=[r for r in csv.DictReader(f) if r['ENERGY_PRODUCT']=='CRUDEOIL' and
                  (r['REF_AREA'],r['FLOW_BREAKDOWN'],r['UNIT_MEASURE']) in
                  [('CN','TOTIMPSB','KTONS'),('SA','INDPROD','KBD')] and re.fullmatch(r'\d+(\.\d+)?',r['OBS_VALUE'])]
        return ' '.join(country+'='+max(r['TIME_PERIOD'] for r in rows if r['REF_AREA']==country) for country in ['CN','SA'])
    text=p.read_text('utf-8-sig')
    if k.endswith('.csv'):
        rows=list(csv.DictReader(text.splitlines()))
        if k=='events.csv':
            return max(r['occurred_at_iso'] for r in rows if r['source_url'].startswith('https://'))
        if k=='transits.csv':
            return max(r['date'] for r in rows if r['n_tanker'].isdigit() and r['n_total'].isdigit())
        return max(r['timestamp_iso'] for r in rows if r['brent_symbol'] and r['wti_symbol']
                   and float(r['brent_usd'] or 0)>0 and float(r['wti_usd'] or 0)>0)
    if k in ('oil','wti'):
        r=list(csv.DictReader(text.splitlines()))[-1]
        float(r['Price'])
        return r['Date']
    if k=='ecb':
        tree=ElementTree.fromstring(text)
        rates={x.get('currency'):float(x.get('rate')) for x in tree.iter() if x.get('rate')}
        if rates['CNY']/rates['USD']<=0:raise ValueError()
        return next(x.get('time') for x in tree.iter() if x.get('time'))
    if k in ('cl','br','sc'):
        rows=json.loads(text[text.index('['):text.rindex(']')+1])
        date,price=('d','c') if k=='sc' else ('date','close')
        if float(rows[-1][price])<=0 or rows[-2][date]>=rows[-1][date]:raise ValueError()
        return rows[-1][date]
    d=json.loads(text)
    if k=='cfets':
        if d['data']['searchlist']!=['USD/CNY']:raise ValueError()
        float(d['records'][0]['values'][0])
        return d['records'][0]['date']
    if k=='fx':
        if d['base']!='USD' or float(d['rates']['CNY'])<=0:raise ValueError()
        return d['date']
    if k=='wall':
        rows=d['data']['items']
        return str(len(rows))+' posts, latest '+datetime.fromtimestamp(max(i['display_time'] for i in rows),BJ).isoformat()
    if k=='hormuz':
        if 'error' in d:return 'API error '+str(d['error']['code'])
        return str(max(x['attributes']['date'] for x in d['features'] if x['attributes']['n_tanker'] is not None))
    rows=d if k=='ofindex' else d['items']
    return max(x['date'] for x in rows if x.get('title') or x.get('searchText'))

def check(k):
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/k
            if '--cached' in sys.argv:
                p=Path('.lab')/('jodi-full.csv' if k=='jodicsv' else 'alt-'+('sinafx' if k=='cfets' else k))
            else:
                r=subprocess.run(['curl','-LsS','--max-time','90','--max-filesize','30000000','--compressed','-o',str(p),'-w','%{http_code}',urls[k]],capture_output=True,text=True)
                if r.returncode or r.stdout!='200':return f'curl={r.returncode} HTTP={r.stdout}'
            return parse(k,p)
    except Exception as e:
        return 'parse failed: '+type(e).__name__
if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:
        for k,result in zip(urls,pool.map(check,urls)):
            print(k,repr(result)[:105],flush=True)
