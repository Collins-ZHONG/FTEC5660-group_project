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
  const response={algorithm_version:"test-v1",research_question_id:"q1",mode:"explore",results:[{
    supervisor:{supervisor_id:"p1",display_name:"Synthetic Professor",institution:"Example University",department:"CS",profile_url:null},
    E:null,I:0.73,S:0.73,evidence_status:"ok",recruitment:{state:"unknown",checked_at:"2026-01-01"},gaps:[],
    evidence:[{student_input_type:"research_question",student_input_id:"q1",chunk_id:"chunk1",quote:"Graph research",source_url:"https://example.test/p1",source_version:"v1",char_start:3,char_end:17,similarity_r:0.73}]
  }]};
  const api=gateway(async(path,init)=>{
    calls.push({path,...init});
    if(path.endsWith("/account/data"))return new Response(null,{status:204});
    if(path.endsWith("/matches"))return Response.json(response);
    if(path.endsWith("/questionnaire"))return Response.json({questions:[{id:"q1",text:"Graph research?",detail:"Synthetic data."}]});
    return Response.json({facts:[{id:"fact-1",kind:"experience",text:"Synthetic project",location:"Paragraph 1",confirmed:false}]});
  }).http("/api/v1");
  assert.throws(()=>api.resume({text:"fixture"}),/同意/);
  await api.resume({text:"fixture",deepseekConsent:true});
  await api.profile({facts:[{id:"fact-1",kind:"experience",text:"Synthetic project",location:"Paragraph 1",confirmed:true}]});
  assert.throws(()=>api.questionnaire({questions:[]}),/同意/);
  await api.questionnaire({questions:[{id:"q1",text:"Graph research?",detail:"Synthetic data."}],factIds:["fact-1"],goal:"RA",explore:false,methods:"",exclusions:"",deepseekConsent:true});
  const mapped=await api.matches({questionId:"q1"});await api.clear();
  assert.deepEqual(calls.map(c=>c.method+" "+c.path),["POST /api/v1/resumes","PATCH /api/v1/profile","PUT /api/v1/questionnaire","POST /api/v1/matches","DELETE /api/v1/account/data"]);
  assert.equal(calls[0].body.get("text"),"fixture");assert.equal(calls[0].body.get("deepseek_consent"),"true");
  assert.deepEqual(JSON.parse(calls[1].body),{facts:[{id:"fact-1",text:"Synthetic project",location:"Paragraph 1",confirmed:true}]});
  assert.equal(JSON.parse(calls[2].body).deepseek_consent,true);
  assert.deepEqual(JSON.parse(calls[3].body),{questionId:"q1"});
  assert.equal(mapped.mode,"explore");assert.equal(mapped.rows[0].E,null);assert.equal(mapped.rows[0].score,73);
  assert.equal(mapped.rows[0].evidence[0].chunkId,"chunk1");assert.equal(mapped.rows[0].evidence[0].url,"https://example.test/p1");
  assert.ok(calls.every(c=>c.credentials==="same-origin" && c.cache==="no-store"));
  const down=gateway(async()=>new Response(null,{status:410})).http("/api/v1");
  await assert.rejects(down.matches({questionId:"q1"}),/过期/);
});
