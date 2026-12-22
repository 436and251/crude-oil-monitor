// No HTTP handler. Credentials live only in the maintainer's Worker secret.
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
export default {
  async scheduled(event,env) { console.log(await tick(event.scheduledTime,env)); }
};
