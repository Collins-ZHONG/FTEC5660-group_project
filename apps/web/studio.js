"use strict";
const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const source=url=>/^https?:\/\//i.test(url)?esc(url):"#";
const live=Boolean(window.RESEARCHFIT_API);
function pageLanguage(){
  document.documentElement.lang=locale==="en"?"en":"zh-Hans";
  document.title="ResearchFit · "+t("导师匹配工作台");
  all("[data-ui]").forEach(el=>el.textContent=t(el.dataset.ui));
  $("nav").setAttribute("aria-label",t("工作流程"));
  all("[data-lang]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.lang===locale)));
  if(live){$("#reset").textContent=t("清除本次资料");$("#confirm h2").textContent=t("清除本次资料？");$("#confirm p").textContent=t("简历、问卷、匹配结果和草稿将一并清除。")}
}
const api=live?ResearchAPI.http(window.RESEARCHFIT_API):ResearchAPI.mock();
const steps=["简历资料","研究偏好","导师匹配","联系草稿"];
const initial=()=>({step:0,limit:0,text:"",facts:[],questions:[{id:"q1",text:"",detail:""}],factIds:[],goal:"PhD",explore:false,methods:"",exclusions:"",result:null,index:0,chosen:null,draft:null});
let s=initial(), busy=false, file=null;
let statusMessage="";
const msg=value=>{statusMessage=value;$("#status").textContent=t(value)};
const btn=(action,title,cls="")=>`<button type="button" data-act="${action}" class="${cls}">${title}</button>`;
const hero=(title,sub)=>`<section class="hero"><div class="hero-art" aria-hidden="true"><span></span><i></i><b></b></div><p class="eyebrow">${t(steps[s.step])}</p><h1>${title}</h1><p>${sub}</p></section>`;
function render(){
  $("nav").innerHTML=steps.map((label,i)=>`<button data-nav="${i}" ${i===s.step?'aria-current="step"':""} ${i>s.limit?"disabled":""}><b>0${i+1}</b>${t(label)}</button>`).join("");
  $("#screen").innerHTML=[profile,questions,results,editor][s.step]();
  $("#mode").textContent=t(live?"服务联调":"本地演示");msg("");
}
function go(i){s.step=i;s.limit=Math.max(i,s.limit);render();$("#main").focus()}
function profile(){
  const upload=`<section class="card"><h2>${t("导入简历经历")}</h2><p class="muted">${t("每行填写一段经历，导入后可逐条修改和确认。")}</p><label for="cv">${t("简历文本")}</label><textarea id="cv" rows="4" placeholder="${t("例如：I implemented a bond pricing model in Python.")}">${esc(s.text)}</textarea><label for="file">${t("或选择文件")}${live?"（PDF / DOCX / TXT）":"（UTF-8 TXT）"}</label><input id="file" type="file" accept="${live?".pdf,.docx,.txt":".txt"}">${live?`<p class="muted">${t("提取时会将简历文本发送给 DeepSeek；脱敏仅尽力处理，不能保证完全去标识化。提交前会再次询问。")}</p>`:""}<div class="actions">${btn("parse",t("提取经历"),"primary")}</div></section>`;
  const facts=s.facts.length?`<section class="card"><h2>${t("核对经历")}</h2>${s.facts.map((f,i)=>`<div class="fact"><label for="f${i}">${esc(t(f.location))} · ${esc(f.kind||"experience")}</label><textarea id="f${i}" data-fact="${i}">${esc(f.text)}</textarea><label class="check"><input type="checkbox" data-confirm="${i}" ${f.confirmed?"checked":""}>${t("确认这段经历")}</label></div>`).join("")}${btn("savefacts",t("保存并填写研究偏好"),"primary")}</section>`:"";
  return hero(t("从你的研究经历开始"),t("导入一段简历，确认哪些经历可以作为匹配导师和起草邮件的依据。"))+`<div class="grid"><div>${upload}${facts}</div><section class="card side"><h2>${t("体验示例")}</h2><p class="muted">${t("选择一份合成简历和配套研究问题。")}</p>${ResearchAPI.samples.map((p,i)=>btn("sample"+i,esc(t(p.name))+"<small>"+esc(t(p.detail))+"</small>","sample")).join("")}<hr class="rule"><small>${live?t("联调模式将按配置调用项目服务。"):t("本地模式在当前页面处理，刷新即清空。")}</small></section></div>`;
}
function questions(){
  const confirmed=s.facts.filter(f=>f.confirmed&&(!live||f.kind==="experience"));
  return hero(t("确定你想研究的问题"),t("将已有经历和希望探索的问题分开填写，每个问题都可以单独查看匹配结果。"))+`<section class="card"><h2>${t("研究问题与优先顺序")}</h2>${s.questions.map((q,i)=>`<label for="q${i}">${t("问题")} ${i+1}${i===0?(" · "+t("优先")):""}</label><input id="q${i}" data-question="${i}" value="${esc(q.text)}"><label for="d${i}">${t(live?"背景说明（必填）":"背景说明（可选）")}</label><input id="d${i}" data-detail="${i}" value="${esc(q.detail)}">${i?btn("remove"+i,t("移除此问题"),"quiet"):""}`).join("")}${s.questions.length<3?btn("add",t("添加研究问题"),"quiet"):""}<hr class="rule"><h2>${t("可用于匹配的经历")}</h2><label class="check"><input id="explore" type="checkbox" ${s.explore?"checked":""}>${t("我想转方向或暂无相关经历")}</label>${confirmed.map(f=>`<label class="check"><input type="checkbox" data-pick="${esc(f.id)}" ${s.factIds.includes(f.id)?"checked":""} ${s.explore?"disabled":""}>${esc(f.text)}</label>`).join("")}<hr class="rule"><label for="goal">${t("申请目标")}</label><select id="goal">${["PhD","MPhil","RA"].map(v=>`<option ${s.goal===v?"selected":""}>${v}</option>`).join("")}</select><label for="methods">${t("偏好方法（可选）")}</label><input id="methods" value="${esc(s.methods)}"><label for="exclusions">${t("明确排除项（可选）")}</label><input id="exclusions" value="${esc(s.exclusions)}">${!live?("<small>"+t("本地演示记录偏好与排除项。正式筛选由 A 服务执行。")+"</small>"):`<p class="muted">${t("问卷问题、说明、目标、偏好和排除项将发送给 DeepSeek 整理；提交前会再次询问。")}</p>`}<div class="actions">${btn("match",t("查看匹配导师"),"primary")}</div></section>`;
}
function results(){
  const rows=s.result.rows;
  const facultyLink=url=>source(url)!=="#"?`<a target="_blank" rel="noreferrer" href="${source(url)}">${t("查看导师原始来源")}</a>`:"";
  const evidenceCard=edge=>{
    const student=edge.inputType==="experience"?s.facts.find(f=>f.id===edge.inputId)?.text:s.questions.find(q=>q.id===edge.inputId)?.text;
    return `<div class="evidence"><p>${t(edge.inputType==="experience"?"已确认经历":"研究问题")} · ${esc(student||edge.inputId)}</p><p>${esc(edge.quote)}</p><small>${esc(edge.chunkId)} · ${esc(edge.location)} · ${esc(edge.version)} · ${esc(edge.similarity)}</small><br>${facultyLink(edge.url)}</div>`;
  };
  return hero(t("查看导师匹配"),t("逐个研究问题比较候选人，展开依据即可核对学生输入与导师资料。"))+
    `<div class="card"><h2>${t("当前研究问题")}</h2><div class="tabs">${s.questions.map((q,i)=>`<button data-act="tab${i}" aria-pressed="${i===s.index}">${t("问题")} ${i+1}</button>`).join("")}</div><p>${esc(s.questions[s.index].text)}</p><small>${s.result.mode==="explore"?t("探索模式 · 仅参考研究兴趣"):t("常规模式 · 经历与意向")} · ${esc(s.result.algorithmVersion)}${live?" · "+t("当前导师语料有限，排序分仅用于本次比较。"):(" · "+t("HKUST 3 位样例导师，关键词演示分"))}</small></div>`+
    (rows.length?"":`<div class="card"><h2>${t("暂无足够依据")}</h2><p>${t("可调整研究问题后重试。")}</p>${btn("backq",t("修改研究偏好"))}</div>`)+
    rows.map((p,i)=>`<article class="card"><div class="faculty"><span class="avatar" aria-hidden="true">${esc(p.name.split(" ").map(n=>n[0]).join(""))}</span><div><h2>${esc(p.name)}</h2><small>${esc(p.school)} · ${esc(t(p.dept))}</small></div><div class="score">${esc(p.score)}<small>${t("排序分")}</small></div></div><div class="tags"><span class="tag">${t("意向")} ${esc(p.I)}</span>${p.E==null?"":`<span class="tag">${t("经历")} ${esc(p.E)}</span>`}<span class="tag">${t("招募")} · ${esc(({confirmed_closed:t("已注明关闭"),confirmed_open:t("已注明开放")})[p.recruitment]||t("待核实"))}${p.recruitmentCheckedAt?" · "+esc(p.recruitmentCheckedAt):""}</span></div><p class="muted">${esc((p.gaps||[]).map(t).join(" · "))}${p.evidenceStatus==="insufficient_evidence"?" · "+t("证据不足，请核查来源。"):""}</p><details><summary>${t("核查匹配依据")}</summary>${live?(p.evidence||[]).map(evidenceCard).join(""):`${p.intentHit?`<p>${t("研究问题")} · ${esc(s.questions[s.index].text)}</p>`:""}${p.factIds.map(id=>`<p>${t("已确认经历")} · ${esc(s.facts.find(f=>f.id===id)?.text)}</p>`).join("")}<div class="evidence"><p>${esc(p.quote)}</p><small>${esc(p.location)} · ${esc(p.version)}</small></div>${facultyLink(p.url)}`}</details>${live?`<small>${t("草稿服务尚未接入；请先核查并自行联系导师。")}</small>`:p.quote&&source(p.url)!=="#"?btn("draft"+i,t("起草联系邮件"),"primary"):t("来源不足，无法起草。")}</article>`).join("");
}
function editor(){
  const p=s.chosen,d=s.draft;
  return hero(t("编辑联系草稿"),t("对照两个语言版本。修改会保留在当前栏，复制或下载前请核对依据。"))+`<section class="card"><div class="faculty"><div><h2>${esc(p.name)}</h2><small>${esc(p.school)} · ${esc(s.goal)} · ${esc(p.version)}</small></div></div><div class="pair">${["en","zh"].map(lang=>`<div><label for="${lang}">${lang==="en"?"English":t("中文")}</label><textarea id="${lang}" lang="${lang}">${esc(d[lang])}</textarea><small id="state-${lang}">${d[lang]===d.original[lang]?t("原始草稿"):t("已编辑 · 需人工核对")}</small><details><summary>${t("对照初稿")}</summary><p class="baseline">${esc(d.original[lang])}</p></details><div class="actions">${btn("copy"+lang,t("复制"))}${btn("download"+lang,t("下载 TXT"))}</div></div>`).join("")}</div><details><summary>${t("核对草稿中的事实（")}${d.claims.length}${t(" 条）")}</summary>${d.claims.map(c=>`<p class="evidence">${esc(c.text)}<br><small>${esc(t(c.source))}</small></p>`).join("")}</details><label class="check"><input id="verified" type="checkbox" ${d.verified?"checked":""}>${t("我已核对当前两个版本的内容")}</label><div class="actions">${btn("translate",t("预览中文修改的英文翻译"))}${btn("backresults",t("返回导师列表"))}</div>${d.preview?`<div class="evidence"><h3>${t("英文替换预览")}</h3><p>${esc(d.preview)}</p>${btn("apply",t("采用此版本"))}</div>`:""}</section>`;
}
function dropAfter(step){s.limit=Math.min(s.limit,step);all("[data-nav]").forEach(b=>b.disabled=Number(b.dataset.nav)>s.limit);s.draft=null;s.chosen=null;if(step<2)s.result=null}
function readQ(){
  s.questions.forEach((q,i)=>{q.text=$("#q"+i).value.trim();q.detail=$("#d"+i).value.trim()});
  s.goal=$("#goal").value;s.explore=$("#explore").checked;s.methods=$("#methods").value.trim();s.exclusions=$("#exclusions").value.trim();
  s.factIds=s.explore?[]:all("[data-pick]:checked").map(el=>el.dataset.pick);
}
async function run(a){
  if(a.startsWith("sample")||a==="parse"){
    const sample=a.startsWith("sample")?ResearchAPI.samples[Number(a.slice(6))]:null;
    const text=sample?sample.text:$("#cv").value;
    if(live&&!window.confirm(t("同意将本次简历文本发送给 DeepSeek 提取事实？脱敏仅尽力处理，不能保证完全去标识化。")))return;
    const data=await api.resume({text,file:sample?null:file,deepseekConsent:live});
    s=initial();s.text=text;s.facts=data.facts;file=null;
    if(sample){s.questions=sample.questions.map((text,i)=>({id:"q"+(i+1),text,detail:""}));s.goal=sample.goal;s.explore=!!sample.explore}
    render();$(".fact textarea")?.focus();return;
  }
  if(a==="savefacts"){
    if(s.facts.some(f=>f.confirmed&&!f.text.trim()))throw Error("已确认的经历不能为空。");
    const data=await api.profile({facts:s.facts});s.facts=data.facts;
    const valid=s.facts.filter(f=>f.confirmed&&(!live||f.kind==="experience")).map(f=>f.id);
    s.factIds=s.factIds.filter(id=>valid.includes(id));
    if(!live){if(!s.factIds.length&&!s.explore)s.factIds=valid.slice(0,2);if(!valid.length)s.explore=true}
    go(1);return;
  }
  if(a==="add"||a.startsWith("remove")){readQ();if(a==="add")s.questions.push({id:"q"+Date.now(),text:"",detail:""});else s.questions.splice(Number(a.slice(6)),1);render();return}
  if(a==="match"||a.startsWith("tab")){
    const i=a==="match"?0:Number(a.slice(3));
    if(a==="match"){
      readQ();
      if(s.questions.some(q=>!q.text))throw Error("请填写每个研究问题，或移除空白问题。");
      if(live&&s.questions.some(q=>!q.detail))throw Error("请填写每个研究问题的背景说明。");
      if(!s.explore && (s.factIds.length<1||s.factIds.length>2))throw Error("请选择 1–2 段已确认经历，或选择转方向探索。");
      if(live&&!window.confirm(t("同意将本次研究问题、说明、申请目标、偏好和排除项发送给 DeepSeek 整理？")))return;
      const {questions,factIds,goal,explore,methods,exclusions}=s;
      const saved=await api.questionnaire({questions,factIds,goal,explore,methods,exclusions,deepseekConsent:live});
      if(live){s.questions=saved.questions;s.factIds=saved.factIds;s.goal=saved.goal;s.explore=saved.explore;s.methods=saved.methods;s.exclusions=saved.exclusions}
    }
    const data=await api.matches({questionId:s.questions[i].id});s.result=data;s.index=i;dropAfter(2);go(2);return;
  }
  if(a==="backq"){go(1);return}if(a==="backresults"){go(2);return}
  if(a.startsWith("draft")){
    const p=s.result.rows[Number(a.slice(5))];
    if(live&&!window.confirm(t("同意本次草稿服务处理所选经历、研究问题和导师证据？")))return;
    const d=await api.draft({sessionId:p.sessionId,professorId:p.id,questionId:p.questionId,factIds:p.factIds,chunkId:p.chunkId,sourceVersion:p.version,purpose:s.goal,languages:["en","zh"],consent:live});
    s.chosen=p;s.draft={...d,original:{en:d.en,zh:d.zh},verified:false};go(3);return;
  }
  if(a==="translate"){
    if(live&&!window.confirm(t("同意将当前中文草稿提交给翻译服务？")))return;
    const out=await api.translate({text:s.draft.zh,target:"en",consent:live});s.draft.preview=out.text;render();return;
  }
  if(a==="apply"){s.draft.en=s.draft.preview;s.draft.preview=null;s.draft.verified=false;render();return}
  if(a.startsWith("copy")||a.startsWith("download")){
    if(!s.draft.verified)throw Error("请先核对草稿，并勾选下方确认框。");
    const lang=a.slice(-2),text=s.draft[lang];
    if(a.startsWith("copy")){await navigator.clipboard.writeText(text);msg("已复制当前版本。")}
    else{const url=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"})),link=document.createElement("a");link.href=url;link.download="ResearchFit-"+lang+".txt";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);msg("已下载当前版本。")}return;
  }
}
document.addEventListener("input",e=>{
  const el=e.target;if(el.id==="cv"){s.text=el.value;file=null;$("#file").value=""}
  if(el.dataset.fact!==undefined){const i=Number(el.dataset.fact);s.facts[i].text=el.value;s.facts[i].confirmed=false;$("[data-confirm='"+i+"']").checked=false;dropAfter(0)}
  if(el.dataset.confirm!==undefined){s.facts[Number(el.dataset.confirm)].confirmed=el.checked;dropAfter(0)}
  if(s.step===1){readQ();dropAfter(1);if(el.id==="explore")render()}
  if(el.id==="en"||el.id==="zh"){s.draft[el.id]=el.value;s.draft.verified=false;s.draft.preview=null;$("#verified").checked=false;$("#state-"+el.id).textContent=t("已编辑 · 需人工核对");document.querySelector('[data-act="apply"]')?.parentElement.remove()}
  if(el.id==="verified")s.draft.verified=el.checked;
});
$("#screen").addEventListener("change",e=>{if(e.target.id==="file")file=e.target.files[0]});
async function task(fn){
  if(busy)return;busy=true;$("#screen").inert=true;$("aside").inert=true;msg("处理中…");
  try{await fn()}catch(err){msg(err.message||"操作失败，请重试。")}finally{if(statusMessage==="处理中…")msg("");busy=false;$("#screen").inert=false;$("aside").inert=false}
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button");if(!b||b.disabled||busy)return;
  if(b.dataset.act)task(()=>run(b.dataset.act));
  if(b.dataset.nav!==undefined&&Number(b.dataset.nav)<=s.limit)go(Number(b.dataset.nav));
});
$("#reset").onclick=()=>$("#confirm").showModal();$("#cancel").onclick=()=>$("#confirm").close();
$("#erase").onclick=()=>{$("#confirm").close();task(async()=>{await api.clear();s=initial();file=null;go(0);msg("本次资料已清除。")})};
function switchLanguage(next){
  if(next===locale || busy)return;
  const status=statusMessage;
  const open=all("#screen details").map(el=>el.open);
  // Keep the actual controls, including file selection and unsaved input values.
  const controls=new Map(all("#screen input,#screen textarea,#screen select").map((el,i)=>[i,el]));
  setLocale(next);pageLanguage();render();
  all("#screen input,#screen textarea,#screen select").forEach((el,i)=>{
    const prev=controls.get(i);
    if(prev && prev.type===el.type){
      if(el.hasAttribute("placeholder"))prev.placeholder=el.placeholder;
      el.replaceWith(prev);
    }
  });
  all("#screen details").forEach((el,i)=>el.open=open[i]);
  msg(status);
}
all("[data-lang]").forEach(b=>b.onclick=()=>switchLanguage(b.dataset.lang));
pageLanguage();render();
