import subprocess,json,os,shutil
with subprocess.Popen([shutil.which('codex'),'app-server'],stdin=-1,stdout=-1,text=True,encoding='utf8') as p:
    try:
        for req in [dict(id=1,method='initialize',params=dict(clientInfo=dict(name='probe',version='1'))),dict(method='initialized'),dict(id=2,method='skills/list',params=dict(cwds=[os.getcwd()],forceReload=True))]:
            p.stdin.write(json.dumps(req)+'\n')
            p.stdin.flush()
        for line in p.stdout:
            a=json.loads(line)
            if a.get('id')==2:
                print([s for t in a['result']['data'] for s in t['skills'] if s['name']=='crude-oil-monitor' and s['enabled']])
                assert any(s['name']=='crude-oil-monitor' and s['enabled'] for t in a['result']['data'] for s in t['skills'])
                break
        else: raise RuntimeError("No skills response")
    finally:
        p.terminate()
