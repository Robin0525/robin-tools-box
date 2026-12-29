const fs=require('node:fs'); const path=require('node:path'); const vm=require('node:vm'); const assert=require('node:assert/strict');
const repo='C:/Users/33423/AppData/Local/hermes/cache/scratch/canvas-connect-probe';
const ts=require(path.join(repo,'node_modules/typescript'));
const out='D:/document/Hermes Assistant/ROBIN工具箱/无限画板模板/定制腰封礼盒V1';
const snapshot=JSON.parse(fs.readFileSync(path.join(out,'完整画布快照.json'),'utf8')).result;
const manifest=JSON.parse(fs.readFileSync(path.join(out,'工作流清单.json'),'utf8'));
const cache=new Map();
const stubs={
 '@/i18n':{__esModule:true,default:{t:(key,params)=>`${key}${JSON.stringify(params||{})}`}},
 '@/lib/image-reference-prompt':{imageReferenceLabel:i=>`image ${i+1}`},
 '@/lib/seedance-video':{seedanceReferenceLabel:(kind,i)=>`${kind} ${i+1}`},
 '@/lib/canvas/node-registry':{getNodeDefinition:()=>undefined},
 '@/lib/image-utils':{getDataUrlByteSize:()=>0,readImageMeta:async()=>({})},
 '@/services/image-storage':{imageToDataUrl:async()=>''}
};
function load(file){
 file=path.resolve(file); if(cache.has(file)) return cache.get(file).exports;
 const source=fs.readFileSync(file,'utf8'); const mod={exports:{}};cache.set(file,mod);
 const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText;
 const req=id=>{if(stubs[id])return stubs[id];let p;if(id.startsWith('@/'))p=path.join(repo,'web/src',id.slice(2));else if(id.startsWith('.'))p=path.resolve(path.dirname(file),id);else return require(id);if(!path.extname(p))p+='.ts';return load(p)};
 vm.runInThisContext(`(function(require,module,exports){${js}\n})`,{filename:file})(req,mod,mod.exports);return mod.exports;
}
const {buildNodeGenerationContext}=load(path.join(repo,'web/src/components/canvas/canvas-node-generation.ts'));
let passed=0;const checks=[];
function check(name,fn){fn();passed++;checks.push(name);console.log('PASS '+name)}
const byId=new Map(snapshot.nodes.map(n=>[n.id,n]));
check('live snapshot has all 52 unique nodes',()=>{assert.equal(snapshot.nodes.length,52);assert.equal(byId.size,52)});
check('all 92 connections target existing nodes',()=>{assert.equal(snapshot.connections.length,92);for(const c of snapshot.connections){assert(byId.has(c.fromNodeId));assert(byId.has(c.toNodeId))}});
check('five requested source groups and separate master group',()=>{assert.equal(Object.keys(manifest.input_groups).length,5);assert.equal(snapshot.nodes.filter(n=>n.type==='group').length,6)});
check('group membership and member ordering match live state',()=>{for(const [id,mids] of Object.entries(manifest.group_members)){assert.deepEqual(byId.get(id).metadata.elementOrderIds,mids);for(const m of mids)assert.equal(byId.get(m).metadata.groupId,id)}});
check('all 11 generation nodes are idle single-image non-cartesian configs',()=>{for(const id of manifest.config_ids){const m=byId.get(id).metadata;assert.equal(m.batchEnabled,false);assert.equal(m.status,'idle');assert.equal(Number(m.count),1);assert.equal(m.size,'1:1');assert.equal(m.composerContent,'')}});
check('nine numbered outputs are in visual order',()=>{assert.equal(manifest.shots.length,9);let y=-1;for(const [i,s] of manifest.shots.entries()){assert.equal(s.number,String(i+1).padStart(2,'0'));const n=byId.get(s.config_id);assert(n.position.y>y);y=n.position.y}});
check('actual frontend resolver reads all five source text cards into shots 01-08',()=>{for(const shot of manifest.shots.slice(0,8)){const n=byId.get(shot.config_id);const ctx=buildNodeGenerationContext(n.id,snapshot.nodes,snapshot.connections,n.metadata.composerContent??n.metadata.prompt);for(const groupId of Object.values(manifest.input_groups)){const info=byId.get(manifest.group_members[groupId][0]);assert(ctx.prompt.includes(info.metadata.content),`${shot.number}: missing ${info.title}`)}assert(ctx.prompt.includes(byId.get('giftbox-v1-shot-'+shot.number+'-prompt').metadata.content))}});
check('empty reference placeholders are not passed as real images',()=>{const id=manifest.shots[0].config_id;const ctx=buildNodeGenerationContext(id,snapshot.nodes,snapshot.connections,'');assert.equal(ctx.referenceImages.length,0)});
// Synthetic in-memory unit fixture only: no file/image upload, no model request.
const fixture=structuredClone(snapshot.nodes);for(const n of fixture)if(n.type==='image')n.metadata.content='data:image/png;base64,UNIT_TEST_ONLY';
check('actual frontend resolver collects all 12 image references, not one per group',()=>{const ctx=buildNodeGenerationContext(manifest.shots[0].config_id,fixture,snapshot.connections,'');assert.equal(ctx.referenceImages.length,12)});
check('new group images are dynamically included without rewiring',()=>{const nodes=structuredClone(fixture);nodes.push({id:'unit-test-added-image',type:'image',title:'UNIT TEST',position:{x:0,y:0},width:1,height:1,metadata:{groupId:manifest.input_groups['product-a'],content:'data:image/png;base64,UNIT_TEST_ONLY'}});const ctx=buildNodeGenerationContext(manifest.shots[0].config_id,nodes,snapshot.connections,'');assert.equal(ctx.referenceImages.length,13)});
check('flat sleeve output excludes box/product/master image references',()=>{const ctx=buildNodeGenerationContext(manifest.shots[8].config_id,fixture,snapshot.connections,'');assert.equal(ctx.referenceImages.length,2);assert(ctx.referenceImages.every(x=>x.id.startsWith('giftbox-v1-sleeve-image-')))});
check('dimensions and print limitations are explicitly recorded',()=>{assert(byId.get('giftbox-v1-shot-08-prompt').metadata.content.includes('不从照片推算尺寸'));assert(byId.get('giftbox-v1-shot-09-prompt').metadata.content.includes('不声称是可直接交付印厂'))});
const report={passed,checks,liveNodeCount:snapshot.nodes.length,liveConnectionCount:snapshot.connections.length,source:'actual upstream frontend TypeScript resolver, dependency stubs only for i18n/storage/registry',imageGenerationPerformed:false,syntheticFixtures:'in-memory unit reference markers only; never uploaded or submitted to model'};
fs.writeFileSync(path.join(out,'验证报告.json'),JSON.stringify(report,null,2));console.log(`ALL ${passed} CHECKS PASSED; no image-generation calls made.`);
