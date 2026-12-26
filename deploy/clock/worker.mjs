// Public downloads and private scheduled dispatch are separate.
const target = 'https://api.github.com/repos/436and251/crude-oil-monitor/actions/workflows/daily.yml/dispatches';

export async function tick(ms, env, send = fetch, now = Date.now()) {
  const beijing = new Date(ms + 8 * 3600000).toISOString();
  const day = beijing.slice(0, 10);
  const smoke = env.SMOKE_AT !== undefined;
  const slot = smoke ? 'test' : beijing.slice(11, 16);
  const slots = ['23:43','00:17','02:17','04:17','06:17','07:17','07:43','08:00','08:17'];
  if (ms > now || now-ms > 10*60000) return 'skip';
  if (smoke ? Math.floor(ms / 60000) !== Math.floor(Date.parse(env.SMOKE_AT) / 60000) : !slots.includes(slot)) return 'skip';
  if (!env.GITHUB_DISPATCH_TOKEN) throw new Error('Missing GitHub secret');
  const resp = await send(target, {
    method:'POST',redirect:'manual',
    headers:{Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10',
      'User-Agent':'oil-monitor-clock','Content-Type':'application/json',
      Authorization:'Bearer '+env.GITHUB_DISPATCH_TOKEN},
    body:JSON.stringify({ref:'main',inputs:{day,slot}})
  });
  if (![200,204].includes(resp.status)) throw new Error('Dispatch failed HTTP '+resp.status);
  return day+' '+slot+' accepted';
}
const api = 'https://api.github.com/repos/436and251/crude-oil-monitor/actions';
export async function serve(request, env, send=fetch, now=Date.now()) {
  const u = new URL(request.url);
  const found = /^\/oil\/(\d{4}-\d{2}-\d{2})\/(2343|0017|0217|0417|0617|0717|0743|0800|0817)\.zip$/.exec(u.pathname);
  const none=()=>new Response('Not found',{status:404});
  if (request.method!=='GET' || !found || u.search || request.body) return none();
  const when = Date.parse(found[1]+'T'+found[2].slice(0,2)+':'+found[2].slice(2)+':00+08:00')-(found[2]==='2343'?86400000:0);
  if (!Number.isFinite(when)||when>now||now-when>=259200000) return none();
  const name='oil-'+found[1]+'-'+found[2];
  const opt={redirect:'manual', headers:{'User-Agent':'oil-monitor-clock',Authorization:'Bearer '+env.GITHUB_DISPATCH_TOKEN}};
  const list=await send(api+'/artifacts?name='+name+'&per_page=3',opt);
  if (!list.ok) return new Response('Unavailable',{status:503});
  const a=(await list.json()).artifacts.find(x=>x.name===name && !x.expired && x.size_in_bytes>0 &&
    x.size_in_bytes<4000000 && x.workflow_run?.head_branch==='main' &&
    x.workflow_run.repository_id===1505743843 && x.workflow_run.head_repository_id===1505743843 &&
    Number.isSafeInteger(x.workflow_run.id) && Number.isSafeInteger(x.id));
  if(!a) return none();
  const run=await send(api+'/runs/'+a.workflow_run.id,opt);
  if(!run.ok) return none();
  const info=await run.json();
  if(info.workflow_id!==463866286 || info.event!=='workflow_dispatch' || info.conclusion!=='success') return none();
  const redirect=await send(api+'/artifacts/'+a.id+'/zip',opt);
  if(redirect.status!==302) return none();
  const url=new URL(redirect.headers.get('location'));
  if(url.protocol!=='https:' || !['.blob.core.windows.net','.actions.githubusercontent.com','.githubusercontent.com'].some(s=>url.hostname.endsWith(s))) return none();
  const zip=await send(url.href,{redirect:'manual'});
  if(!zip.ok) return none();
  return new Response(zip.body,{headers:{'Content-Type':'application/zip','Cache-Control':'public,max-age=120','X-Content-Type-Options':'nosniff'}});
}
export default {
  async fetch(request,env,ctx){
    try {
      if(request.method!=='GET'||request.body) return new Response('Not found',{status:404});
      const cached=await caches.default.match(request.url);
      if(cached) return cached;
      const resp=await serve(request,env);
      if(resp.ok) ctx.waitUntil(caches.default.put(request.url,resp.clone()));
      return resp;
    }catch{return new Response('Unavailable',{status:503});}
  },
  async scheduled(event,env) { console.log(await tick(event.scheduledTime,env)); }
};
