import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import vm from "node:vm";
const code=await readFile(new URL("gateway.js",import.meta.url),"utf8");
function gateway(fetch){return vm.runInNewContext(code+"\nResearchAPI",{fetch,FormData,structuredClone})}
test("mock verifies selected evidence, source version and session lifetime",async()=>{
  const api=gateway().mock();
  await assert.rejects(api.resume({file:new File(["oops"],"x.pdf")}),/TXT/);
  const {facts}=await api.resume({file:new File(["I studied bond pricing."],"example.txt")});
  await api.profile({facts:facts.map(f=>({...f,confirmed:true}))});
  await api.questionnaire({questions:[{id:"q",text:"bond pricing",detail:""}],goal:"RA",factIds:[facts[0].id],explore:false});
  const {rows:[p]}=await api.matches({questionId:"q"});
  const req={questionId:"q",sessionId:p.sessionId,professorId:p.id,sourceVersion:p.version,chunkId:p.chunkId,factIds:p.factIds};
  assert.match((await api.draft(req)).en,/I studied bond pricing/);
  await assert.rejects(api.draft({...req,sourceVersion:"expired"}),/过期/);
  await assert.rejects(api.draft({...req,factIds:["invented"]}),/确认/);
  await api.clear();await assert.rejects(api.draft(req),/过期/);
});
test("HTTP adapter sends expected routes, methods, credentials and formats",async()=>{
  const calls=[];
  const api=gateway(async(path,init)=>{calls.push({path,...init});return new Response(null,{status:204})}).http("/api/v1");
  await api.resume({text:"fixture"});await api.profile({facts:[]});await api.questionnaire({goal:"RA"});await api.matches({questionId:"q1"});await api.draft({sessionId:"s1"});await api.translate({target:"en"});await api.clear();
  assert.deepEqual(calls.map(c=>c.method+" "+c.path),["POST /api/v1/resumes","PATCH /api/v1/profile","PUT /api/v1/questionnaire","POST /api/v1/matches","POST /api/v1/drafts","POST /api/v1/drafts/translate","DELETE /api/v1/account/data"]);
  assert.equal(calls[0].body.get("text"),"fixture");assert.deepEqual(JSON.parse(calls[3].body),{questionId:"q1"});
  assert.ok(calls.every(c=>c.credentials==="same-origin" && c.cache==="no-store"));
  const down=gateway(async()=>new Response(null,{status:410})).http("/api/v1");
  await assert.rejects(down.matches({questionId:"q1"}),/过期/);
});
