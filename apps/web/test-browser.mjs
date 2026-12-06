// Run with Node 22+ and Chrome/Edge. Uses a disposable profile and local synthetic data.
import { spawn } from "node:child_process";
import { mkdtemp, rm, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import assert from "node:assert/strict";
const dir=await mkdtemp(join(tmpdir(),"researchfit-ui-"));
const browser=spawn(process.env.CHROME_PATH||"C:/Program Files/Google/Chrome/Application/chrome.exe",["--headless=new","--disable-gpu","--disable-background-networking","--no-first-run","--remote-debugging-port=0","--user-data-dir="+dir,"about:blank"],{stdio:"ignore",windowsHide:true});
let socket, failure;
browser.on("error",e=>{failure=e});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn){for(let i=0;i<120;i++){if(failure)throw failure;const r=await fn();if(r)return r;await sleep(100)}throw Error("Timed out: "+String(fn).slice(0,120))}
try{
  const port=await until(async()=>{try{return (await readFile(join(dir,"DevToolsActivePort"),"utf8")).split("\n")[0]}catch{return false}});
  const tabs=await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
  socket=new WebSocket(tabs.find(t=>t.type==="page").webSocketDebuggerUrl);
  await new Promise((r,j)=>{socket.onopen=r;socket.onerror=j});
  let seq=0;const pending=new Map(), errors=[];
  socket.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){pending.get(m.id)?.(m);pending.delete(m.id)}if(m.method==="Runtime.exceptionThrown")errors.push(m.params.exceptionDetails.text)};
  const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,m=>m.error?reject(Error(m.error.message)):resolve(m.result));socket.send(JSON.stringify({id,method,params}))});
  const js=async expression=>{const out=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(out.exceptionDetails)throw Error(out.exceptionDetails.exception?.description||out.exceptionDetails.text);return out.result.value};
  const click=async sel=>{await js("document.querySelector("+JSON.stringify(sel)+").click()");await until(()=>js("!busy"))};
  const act=a=>click('[data-act="'+a+'"]');
  const input=(sel,val)=>js("(()=>{const e=document.querySelector("+JSON.stringify(sel)+");e.value="+JSON.stringify(val)+";e.dispatchEvent(new Event('input',{bubbles:true}))})()");
  await send("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:dir});await send("Runtime.enable");await send("Page.enable");
  await send("Page.navigate",{url:new URL("index.html",import.meta.url).href});
  await until(()=>js("!!document.querySelector('[data-act=sample0]')"));
  const language=lang=>click('[data-lang="'+lang+'"]');
  assert.equal(await js("document.documentElement.lang"),"en");
  assert.equal(await js("document.querySelector('h1').textContent"),"Start with your experience");
  await input("#cv","待核实");await language("zh");assert.equal(await js("$('#cv').value"),"待核实");
  assert.equal(await js("document.querySelector('h1').textContent"),"从你的研究经历开始");
  await send("Page.reload");await until(()=>js("document.documentElement.lang==='zh-Hans' && !!document.querySelector('[data-act=sample0]')"));
  for(let n=0;n<3;n++){
    await act("sample"+n);
    if(n!==2)for(const id of await js("all('[data-confirm]').map(e=>e.dataset.confirm)"))await click('[data-confirm="'+id+'"]');
    await act("savefacts");await language("en");const question=await js("$(\x27#q0\x27).value");await language("zh");assert.equal(await js("$(\x27#q0\x27).value"),question);await act("match");
    assert.equal(await js("s.step"),2);assert.ok(await js("s.result.rows.length"));
    if(n===1){await act("tab1");assert.equal(await js("s.result.rows[0].name"),"Jiheng Zhang");await act("tab2");assert.equal(await js("s.result.rows[0].name"),"Li-Xin Wu")}
    if(n===2)assert.equal(await js("s.result.rows[0].E"),null);
    await click("summary");assert.ok(await js("document.querySelector('details a').href.startsWith('https://')"));
    await language("en");assert.ok(await js("document.querySelector(\x27details\x27).open"));await act("draft0");assert.equal(await js("s.step"),3);
    assert.ok(await js("$('#zh').parentElement.hidden && !document.querySelector('[data-act=translate]')"));
    await input("#en","Edited English draft");
    await click("#verified");
    await language("zh");
    assert.ok(await js("!$('#zh').parentElement.hidden && !!document.querySelector('[data-act=translate]')"));
    assert.equal(await js("$('#verified').checked"),false);
    await input("#zh","已编辑的合成草稿");
    await language("en");
    assert.equal(await js("$('#en').value"),"Edited English draft");
    assert.equal(await js("$('#verified').checked"),true);
    await language("zh");assert.equal(await js("$(\x27#zh\x27).value"),"已编辑的合成草稿");await act("copyen");assert.match(await js("$('#status').textContent"),/先核对/);
    await act("translate");assert.equal(await js("s.draft.zh"),"已编辑的合成草稿");
    await click("#verified");await act("downloadzh");assert.match(await js("$('#status').textContent"),/已下载/);
    assert.equal(await until(async()=>{try{return await readFile(join(dir,"ResearchFit-zh.txt"),"utf8")}catch{return false}}),"已编辑的合成草稿");await rm(join(dir,"ResearchFit-zh.txt"));await click("#reset");await click("#erase");assert.equal(await js("s.limit"),0);assert.equal(await js("s.facts.length"),0)
  }
  await act("parse");assert.match(await js("$('#status').textContent"),/选择简历文件或粘贴文本/);
  await input("#cv","An unrelated example");await act("parse");await act("savefacts");await input("#q0","Unrelated topic");await act("match");assert.equal(await js("s.result.rows.length"),0);
  await act("backq");await input("#q0","database queries");await act("match");assert.ok(await js("s.result.rows.length"));
  await language("en");for(const width of [390,1280]){
    await send("Emulation.setDeviceMetricsOverride",{width,height:850,deviceScaleFactor:1,mobile:false});
    assert.ok(await js("document.documentElement.scrollWidth<=innerWidth"),"Horizontal overflow at "+width);
    await act("draft0");assert.ok(await js("document.documentElement.scrollWidth<=innerWidth"));await act("backresults")
  }
  assert.deepEqual(errors,[]);
  console.log("PASS: 3 journeys, question switching, evidence links, bilingual edits, export guard, download, translation fallback, deletion, empty results, recovery, mobile/desktop overflow; no browser exceptions.")
}finally{
  socket?.close();browser.kill();
  if(browser.exitCode===null)await Promise.race([new Promise(r=>browser.once("exit",r)),sleep(1500)]);
  await rm(dir,{recursive:true,force:true,maxRetries:4,retryDelay:300}).catch(()=>{});
}
