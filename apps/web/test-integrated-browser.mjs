// Browser -> same-origin FastAPI -> real matching, with a synthetic DeepSeek stub.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {delimiter, join, resolve} from "node:path";

const root=resolve(fileURLToPath(new URL("../../",import.meta.url)));
const python=process.env.PYTHON_PATH||join(root,".venv","Scripts","python.exe");
const profile=await mkdtemp(join(tmpdir(),"researchfit-i06-"));
const api=spawn(python,[join(root,"tests","live_api_server.py")],{
  cwd:root,stdio:["ignore","pipe","pipe"],windowsHide:true,
  env:{...process.env,PYTHONPATH:[root,process.env.PYTHONPATH].filter(Boolean).join(delimiter)}
});
let apiPort="", apiError="";
api.stdout.setEncoding("utf8");
api.stdout.on("data",chunk=>{apiPort+=(chunk.match(/^\d+/m)||[])[0]||""});
api.stderr.setEncoding("utf8");
api.stderr.on("data",chunk=>{apiError+=chunk.slice(0,1000)});
let browser, socket, browserFailure;
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function until(fn){for(let i=0;i<180;i++){if(api.exitCode!==null)throw Error("Synthetic API stopped: "+apiError);if(browserFailure)throw browserFailure;const value=await fn();if(value)return value;await sleep(100)}throw Error("Timed out waiting for local test service or browser")}
try{
  await until(()=>apiPort);
  const base=`http://127.0.0.1:${apiPort}`;
  assert.equal((await fetch(base+"/app/")).status,200);
  browser=spawn(process.env.CHROME_PATH||"C:/Program Files/Google/Chrome/Application/chrome.exe",[
    "--headless=new","--disable-gpu","--disable-background-networking","--no-first-run",
    "--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"
  ],{stdio:"ignore",windowsHide:true});
  browser.on("error",error=>{browserFailure=error});
  const port=await until(async()=>{try{return (await readFile(join(profile,"DevToolsActivePort"),"utf8")).split("\n")[0]}catch{return false}});
  const tabs=await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  socket=new WebSocket(tabs.find(tab=>tab.type==="page").webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});
  let seq=0;const pending=new Map(), errors=[], requests=[];
  socket.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.id){pending.get(message.id)?.(message);pending.delete(message.id)}
    if(message.method==="Runtime.exceptionThrown")errors.push(message.params.exceptionDetails.text);
    if(message.method==="Network.requestWillBeSent")requests.push(message.params.request.url);
  };
  const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,message=>message.error?reject(Error(message.error.message)):resolve(message.result));socket.send(JSON.stringify({id,method,params}))});
  const js=async expression=>{const value=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(value.exceptionDetails)throw Error(value.exceptionDetails.exception?.description||value.exceptionDetails.text);return value.result.value};
  const click=async selector=>{await js(`document.querySelector(${JSON.stringify(selector)}).click()`);await until(()=>js("!busy"))};
  const act=name=>click(`[data-act="${name}"]`);
  const input=(selector,value)=>js(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  await send("Runtime.enable");await send("Network.enable");await send("Page.enable");
  await send("Page.navigate",{url:base+"/app/"});
  await until(()=>js("!!document.querySelector('[data-act=parse]') && !!window.RESEARCHFIT_API"));
  assert.equal(await js("window.RESEARCHFIT_API"),"/api/v1");
  await input("#cv","Project: Built a synthetic graph database retrieval prototype.\nSynthetic database course");
  await js("window.confirm=()=>false");
  await act("parse");assert.equal(requests.filter(url=>url.endsWith("/resumes")).length,0);
  await js("window.confirm=()=>true");await act("parse");
  assert.deepEqual(await js("s.facts.map(f=>[f.id,f.kind,f.confirmed])"),[
    ["fact-1","experience",false],["fact-2","course",false]
  ]);
  assert.match(await js("document.querySelector('[data-confirm="+JSON.stringify("0")+"]').closest('.fact').textContent"),/Source:/);
  await input("#f0","I built a synthetic graph database retrieval prototype.");
  await click('[data-confirm="0"]');await click('[data-confirm="1"]');await act("savefacts");
  assert.equal(await js("document.querySelectorAll('[data-pick]').length"),1);
  const savedCookies=await send("Network.getCookies",{urls:[base+"/api/v1/matches"]});
  const session=savedCookies.cookies.find(cookie=>cookie.name==="researchfit_session")?.value;
  assert.ok(session);
  const invalidQuestionnaire=async(fields)=>fetch(base+"/api/v1/questionnaire",{
    method:"PUT",headers:{"content-type":"application/json",cookie:`researchfit_session=${session}`},
    body:JSON.stringify({questions:[{id:"q1",text:"How can graph retrieval improve?",detail:"Synthetic records."}],goal:"PhD",deepseek_consent:true,...fields})
  });
  assert.equal((await invalidQuestionnaire({factIds:[],explore:false})).status,422);
  assert.equal((await invalidQuestionnaire({factIds:["fact-2"],explore:false})).status,400);
  assert.equal((await invalidQuestionnaire({factIds:["fact-1"],explore:true})).status,422);
  await click('[data-pick="fact-1"]');
  await input("#q0","How can graph retrieval improve?");await input("#d0","Test on synthetic records.");
  await act("add");await input("#q1","How can database queries scale?");await input("#d1","Evaluate synthetic workloads.");
  await js("window.confirm=()=>false");
  await act("match");assert.equal(requests.filter(url=>url.endsWith("/questionnaire")).length,0);
  await js("window.confirm=()=>true");await act("match");
  assert.equal(await js("s.step"),2);
  assert.equal(await js("s.result.mode"),"normal");
  assert.ok(await js("s.result.rows.length>0"));
  assert.ok(await js("s.result.rows[0].E!==null"));
  const evidenceFlags=await js("s.result.rows.slice(0,5).map(r=>r.evidence.map(e=>({type:e.inputType,url:!!e.url,version:!!e.version,chunk:!!e.chunkId})))");
  assert.ok(await js("s.result.rows.some(r=>r.evidence.some(e=>e.inputType==='research_question'&&e.url?.startsWith('https://')&&e.version&&e.chunkId))"),JSON.stringify(evidenceFlags));
  assert.ok(await js("s.result.rows[0].evidence.some(e=>e.inputType==='experience'&&e.inputId==='fact-1')"));
  assert.equal(await js("document.querySelector('[data-act=draft0]')"),null);
  assert.ok(await js("[...document.querySelectorAll('article details a')].some(a=>a.href.startsWith('https://'))"));
  await act("tab1");
  assert.equal(await js("s.result.rows[0].questionId"),await js("s.questions[1].id"));
  const unknown=await fetch(base+"/api/v1/matches",{method:"POST",headers:{"content-type":"application/json",cookie:`researchfit_session=${session}`},body:JSON.stringify({questionId:"unknown"})});
  assert.equal(unknown.status,404);
  await click('[data-nav="1"]');await click("#explore");await act("match");
  assert.equal(await js("s.result.mode"),"explore");
  assert.equal(await js("s.result.rows[0].E"),null);
  assert.ok(await js("s.result.rows.every(r=>r.E===null && r.score===r.I)"));
  assert.ok(await js("[...document.querySelectorAll('article .tags')].every(el=>!el.textContent.includes('Experience'))"));
  await click("#reset");await click("#erase");
  assert.equal(await js("s.facts.length"),0);
  const old=await fetch(base+"/api/v1/matches",{method:"POST",headers:{"content-type":"application/json",cookie:`researchfit_session=${session}`},body:JSON.stringify({questionId:"q1"})});
  assert.equal(old.status,410);
  assert.deepEqual(errors,[]);
  assert.ok(requests.some(url=>url.endsWith("/resumes")));
  assert.ok(requests.some(url=>url.endsWith("/matches")));
  assert.ok(requests.every(url=>url.startsWith(base)||url==="about:blank"));
  console.log("PASS: real same-origin FastAPI, synthetic model stub, real A matching, review, question switching, explore evidence, and old-session rejection.");
}finally{
  socket?.close();browser?.kill();api.kill();
  await Promise.race([new Promise(resolve=>api.once("exit",resolve)),sleep(1500)]);
  if(browser && browser.exitCode===null)await Promise.race([new Promise(resolve=>browser.once("exit",resolve)),sleep(1500)]);
  await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:300}).catch(()=>{});
}
