import {FileSystemSkillProvider as S} from './.lab/skill/node_modules/@deepseek-ai/dsh-skill-filesystem/lib/index.js';
const p=new S({inject(){},get(){}},{signal:new AbortController().signal},{watch:false,dshHome:'.lab/no',agentsHome:'.lab/no'});
const options={cwd:process.cwd()};
const list=await p.list(options);
const skill=await p.get(list.find(s=>s.name==='crude-oil-monitor'),options);
if(!JSON.stringify(skill).includes('monitor.py latest')) throw Error('Skill body missing');
console.log('DeepSeek Harness loaded crude-oil-monitor body');
await p.dispose();
