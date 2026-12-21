"""Inspect advertised skills at a loopback HTTP stub. No model inference."""
import http.server,threading,subprocess,os,tempfile
seen=[]
class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        data=self.rfile.read(int(self.headers['Content-Length']))
        if '/messages' in self.path:
            seen.append(b'crude-oil-monitor' in data)
        self.send_error(400)
with tempfile.TemporaryDirectory() as home, http.server.HTTPServer(('127.0.0.1',0),Handler) as srv:
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    env=dict(PATH=os.environ['PATH'],HOME=home,CLAUDE_CONFIG_DIR=home,ANTHROPIC_BASE_URL='http://127.0.0.1:'+str(srv.server_port),ANTHROPIC_API_KEY='local-dummy',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
    if os.name=='nt':
        env.update(TEMP=home,TMP=home,USERPROFILE=home,LOCALAPPDATA=home,APPDATA=home,SystemRoot=os.environ['SystemRoot'])
    try:
        p=subprocess.run(['claude','-p','hello','--output-format','stream-json','--verbose'],capture_output=True,env=env,timeout=50)
    finally:
        srv.shutdown()
    print('skill in init',b'crude-oil-monitor' in p.stdout,'skill advertised',any(seen))
    if not any(seen) and b'crude-oil-monitor' not in p.stdout:
        print(p.stderr[:300],p.stdout[:300])
        raise SystemExit(1)
