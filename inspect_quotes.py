"""Print availability metadata only. No third-party quote redistribution."""
from probe import *
for k in ['scq','bq','wtiq','fxq','ine','wpsr','news2']:
    p=Path('.lab/default-'+k)
    if not p.exists(): continue
    s=p.read_text('utf8',errors='replace')
    if k.endswith('q'):
        try:
            row=json.loads(s)['data']
            print(k,repr(row['f58'])[:28],row['f57'],dt.datetime.fromtimestamp(row['f86'],BJ).isoformat(),'numeric',isinstance(row['f43'],(int,float)))
        except Exception:print(k,'unusable')
    else:print(k,'challenge', '防火墙' in s, 'stock key','WCESTUS1' in s,'oil','原油' in s)
