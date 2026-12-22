import assert from 'node:assert/strict';
import {tick} from './worker.mjs';
const token={GITHUB_DISPATCH_TOKEN:'fake-test-only'};
const t=Date.parse('2026-12-22T00:00:00Z');
const log=[];
const fake=async(url,opts)=>{
  assert.ok(url.endsWith('/daily.yml/dispatches'));
  assert.equal(opts.method,'POST');
  assert.equal(opts.redirect,'manual');
  log.push(JSON.parse(opts.body).inputs);
  return {status:200};
};
for (const [hour,min] of [[15,43],[16,17],[18,17],[20,17],[22,17],[23,17],[23,43],[24,0],[24,17]]) {
  const when=Date.UTC(2026,11,21,hour,min);
  await tick(when,token,fake,when);
}
assert.deepEqual(log.map(x=>x.slot),['23:43','00:17','02:17','04:17','06:17','07:17','07:43','08:00','08:17']);
assert.equal(log[0].day,'2026-12-21');
assert.ok(log.slice(1).every(x=>x.day==='2026-12-22'));
assert.equal(await tick(t,token,fake,t+700000),'skip');
const smoke={...token,SMOKE_AT:new Date(t).toISOString()};
await tick(t,smoke,fake,t);
assert.equal(log.at(-1).slot,'test');
assert.match(await tick(t+23001,smoke,fake,t+23001), /test accepted/);
assert.equal(await tick(t+60000,smoke,fake,t+60000),'skip');
assert.equal(await tick(t,{...token,SMOKE_AT:'disabled'},fake,t),'skip');
assert.equal(await tick(t+86400000,smoke,fake,t+86400000),'skip');
await assert.rejects(tick(t,{},fake,t),/secret/);
await assert.rejects(tick(t,token,async()=>({status:403}),t),/403/);
console.log('9 Beijing slots, rollover, late callback, missing secret and HTTP error passed. No network.');
