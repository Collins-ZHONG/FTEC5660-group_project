// Exercise the live page and gateway against a same-origin synthetic API.
// No real CV, DeepSeek request, or student output file is used.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {readFile, mkdtemp, rm} from "node:fs/promises";
import {createServer} from "node:http";
import {tmpdir} from "node:os";
import {join} from "node:path";

const webRoot=new URL("./",import.meta.url);
const profile=await mkdtemp(join(tmpdir(),"researchfit-live-ui-"));
const browser=spawn(process.env.CHROME_PATH||"C:/Program Files/Google/Chrome/Application/chrome.exe",[
  "--headless=new","--disable-gpu","--disable-background-networking","--no-first-run",
  "--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"
],{stdio:"ignore",windowsHide:true});
let failure, socket;
browser.on("error",error=>{failure=error});
const calls=[];
let currentSession=null, nextSession=0, form=null, facts=null;
const json=(res,status,data,headers={})=>{res.writeHead(status,{"content-type":"application/json",...headers});res.end(JSON.stringify(data))};
const server=createServer(async(req,res)=>{
  const path=new URL(req.url,"http://localhost").pathname;
  if(path==="/app/"){
    res.writeHead(200,{"content-type":"text/html"});res.end(await readFile(new URL("index.html",webRoot)));return;
  }
  const assets={".js":"text/javascript",".css":"text/css"};
  if(/^\/app\/[a-z-]+\.(js|css)$/.test(path)){
    res.writeHead(200,{"content-type":assets[path.slice(path.lastIndexOf("."))]});
    res.end(await readFile(new URL(path.slice(5),webRoot)));return;
  }
  if(!path.startsWith("/api/v1/")){res.writeHead(404);res.end();return}
  const body=Buffer.concat(await Array.fromAsync(req)).toString("utf8");
  calls.push({path,method:req.method,body});
  if(path==="/api/v1/resumes" && req.method==="POST"){
    assert.match(body,/deepseek_consent/);assert.match(body,/true/);
    currentSession=String(++nextSession);form=null;
    facts=[
      {id:"fact-1",kind:"experience",text:"Synthetic graph retrieval project",location:'Paragraph 1 · Source: "Synthetic graph retrieval"',confirmed:false},
      {id:"fact-2",kind:"course",text:"Synthetic database course",location:'Paragraph 2 · Source: "Synthetic database course"',confirmed:false}
    ];
    json(res,200,{facts},{"set-cookie":`researchfit_session=${currentSession}; HttpOnly; SameSite=Lax; Path=/api/v1`});return;
  }
  if(path==="/api/v1/account/data" && req.method==="DELETE"){
    currentSession=null;form=null;facts=null;res.writeHead(204,{"set-cookie":"researchfit_session=; Max-Age=0; Path=/api/v1"});res.end();return;
  }
  if(!currentSession || !req.headers.cookie?.includes(`researchfit_session=${currentSession}`)){
    json(res,410,{detail:{code:"session_expired"}});return;
  }
  if(path==="/api/v1/profile" && req.method==="PATCH"){
    const updates=JSON.parse(body).facts;
    facts=facts.map(f=>({...f,...updates.find(u=>u.id===f.id),kind:f.kind}));
    json(res,200,{facts});return;
  }
  if(path==="/api/v1/questionnaire" && req.method==="PUT"){
    form=JSON.parse(body);assert.equal(form.deepseek_consent,true);
    assert.deepEqual(form.factIds,form.explore?[]:["fact-1"]);
    form.questions=form.questions.map(q=>({...q,text:q.text+" [normalized]"}));
    json(res,200,{...form,ready_for_matching:true});return;
  }
  if(path==="/api/v1/matches" && req.method==="POST"){
    const {questionId}=JSON.parse(body);
    if(!form?.questions.some(q=>q.id===questionId)){json(res,404,{detail:{code:"research_question_not_found"}});return}
    const explore=form.explore;
    const evidence=[{student_input_type:"research_question",student_input_id:questionId,chunk_id:"chunk-1",quote:"Synthetic graph research",source_url:"https://example.test/faculty",source_version:"v1",char_start:10,char_end:34,similarity_r:0.75}];
    if(!explore)evidence.push({...evidence[0],student_input_type:"experience",student_input_id:"fact-1",similarity_r:0.8});
    json(res,200,{algorithm_version:"synthetic-v1",research_question_id:questionId,mode:explore?"explore":"normal",results:[{
      supervisor:{supervisor_id:"prof-1",display_name:"Synthetic Professor",institution:"Example University",department:"CS",profile_url:"https://example.test/faculty"},
      E:explore?null:0.8,I:0.75,S:explore?0.75:0.785,
      recruitment:{state:"unknown",checked_at:null},evidence_status:"ok",gaps:[],evidence
    }]});return;
  }
  json(res,404,{detail:{code:"unknown_route"}});
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function until(fn){for(let i=0;i<150;i++){if(failure)throw failure;const value=await fn();if(value)return value;await sleep(100)}throw Error("Timed out waiting for browser state")}
try{
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  const port=await until(async()=>{try{return (await readFile(join(profile,"DevToolsActivePort"),"utf8")).split("\n")[0]}catch{return false}});
  const tabs=await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  socket=new WebSocket(tabs.find(tab=>tab.type==="page").webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});
  let seq=0;const pending=new Map(),errors=[];
  socket.onmessage=event=>{const msg=JSON.parse(event.data);if(msg.id){pending.get(msg.id)?.(msg);pending.delete(msg.id)}if(msg.method==="Runtime.exceptionThrown")errors.push(msg.params.exceptionDetails.text)};
  const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,msg=>msg.error?reject(Error(msg.error.message)):resolve(msg.result));socket.send(JSON.stringify({id,method,params}))});
  const js=async expression=>{const out=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(out.exceptionDetails)throw Error(out.exceptionDetails.exception?.description||out.exceptionDetails.text);return out.result.value};
  const click=async selector=>{await js(`document.querySelector(${JSON.stringify(selector)}).click()`);await until(()=>js("!busy"))};
  const act=action=>click(`[data-act="${action}"]`);
  const input=(selector,value)=>js(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await send("Runtime.enable");await send("Page.enable");
  await send("Page.navigate",{url:`http://127.0.0.1:${server.address().port}/app/`});
  await until(()=>js("!!document.querySelector('[data-act=parse]') && !!window.RESEARCHFIT_API"));
  assert.equal(await js("window.RESEARCHFIT_API"),"/api/v1");
  assert.match(await js("document.querySelector('#file').accept"),/\.docx/);
  await js("window.confirm=()=>false");
  await input("#cv","Synthetic graph retrieval\nSynthetic database course");
  await act("parse");assert.equal(calls.length,0);
  await js("window.confirm=()=>true");await act("parse");
  assert.equal(await js("s.facts.length"),2);
  await click('[data-confirm="0"]');await click('[data-confirm="1"]');await act("savefacts");
  assert.equal(await js("document.querySelectorAll('[data-pick]').length"),1);
  await click('[data-pick="fact-1"]');
  await input("#q0","How can graph retrieval improve?");await input("#d0","Use synthetic records.");
  await act("add");await input("#q1","How can database queries scale?");await input("#d1","Measure synthetic throughput.");
  await js("window.confirm=()=>false");const count=calls.length;await act("match");assert.equal(calls.length,count);
  await js("window.confirm=()=>true");await act("match");
  assert.equal(await js("s.step"),2);assert.match(await js("s.questions[0].text"),/\[normalized\]/);
  assert.equal(await js("s.result.rows[0].E"),80);
  assert.equal(await js("document.querySelectorAll('article .evidence').length"),2);
  assert.ok(await js("document.querySelector('article details a').href==='https://example.test/faculty'"));
  assert.equal(await js("document.querySelector('[data-act=draft0]')"),null);
  await act("tab1");assert.equal(await js("s.index"),1);
  assert.equal(await js("s.result.rows[0].questionId"),await js("s.questions[1].id"));
  await click('[data-nav="1"]');await click("#explore");await act("match");
  assert.equal(await js("s.result.mode"),"explore");assert.equal(await js("s.result.rows[0].E"),null);
  assert.equal(await js("document.querySelectorAll('article .tags .tag').length"),2);
  await click("#reset");await click("#erase");
  assert.equal(await js("s.facts.length"),0);assert.equal(currentSession,null);
  assert.deepEqual(calls.map(call=>call.method+" "+call.path),[
    "POST /api/v1/resumes","PATCH /api/v1/profile","PUT /api/v1/questionnaire",
    "POST /api/v1/matches","POST /api/v1/matches","PUT /api/v1/questionnaire",
    "POST /api/v1/matches","DELETE /api/v1/account/data"
  ]);
  assert.deepEqual(errors,[]);
  console.log("PASS: same-origin live page, both consent gates, review, normalization, question switch, evidence, explore mode, and clear.");
}finally{
  socket?.close();browser.kill();server.close();
  if(browser.exitCode===null)await Promise.race([new Promise(resolve=>browser.once("exit",resolve)),sleep(1500)]);
  await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:300}).catch(()=>{});
}
