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
  const upload=`<section class="card"><h2>${t("导入简历经历")}</h2><p class="muted">${t("每行填写一段经历，导入后可逐条修改和确认。")}</p><label for="cv">${t("简历文本")}</label><textarea id="cv" rows="4" placeholder="${t("例如：I implemented a bond pricing model in Python.")}">${esc(s.text)}</textarea><p class="file-formats">${t("或选择文件")} ${live?"(PDF / DOCX / TXT)":"(UTF-8 TXT)"}</p>
    <div class="file-picker"><label class="file-button" for="file">${t("选择文件")}
      <input id="file" type="file" accept="${live?".pdf,.docx,.txt":".txt"}" aria-describedby="selected-file">
    </label><span id="selected-file">${file?esc(file.name):t("未选择文件")}</span></div>${live?`<p class="muted">${t("提取时会将简历文本发送给 DeepSeek；脱敏仅尽力处理，不能保证完全去标识化。提交前会再次询问。")}</p>`:""}<div class="actions">${btn("parse",t("提取经历"),"primary")}</div></section>`;
  const factCards=predicate=>s.facts.flatMap((f,i)=> predicate(f)?[`<div class="fact"><label for="f${i}">${esc(f.title||f.text.split("\n")[0])}</label><textarea id="f${i}" data-fact="${i}">${esc(f.text)}</textarea><label class="check"><input type="checkbox" data-confirm="${i}" ${f.confirmed?"checked":""}>${t("确认这段经历")}</label><details><summary>${t("查看简历原文")}</summary><p class="muted">${esc(t(f.location))}</p></details></div>`]:[]).join("");
  const facts=s.facts.length?`<section id="review" class="card"><h2 id="review-heading" tabindex="-1">${t("核对经历")}</h2>${live?`<p class="muted">${t("已默认勾选。可取消不需要的条目，最后点击保存。")}</p>`:""}${factCards(f=>!live||f.kind==="experience")}${live&&s.facts.some(f=>f.kind!=="experience")?`<details><summary>${t("查看教育、课程和技能")}</summary>${factCards(f=>f.kind!=="experience")}</details>`:""}${btn("savefacts",t("保存并填写研究偏好"),"primary")}</section>`:"";
  return hero(t("从你的研究经历开始"),t("导入一段简历，确认哪些经历可以作为匹配导师和起草邮件的依据。"))+`<div class="grid"><div>${upload}${facts}</div><section class="card side"><h2>${t("体验示例")}</h2><p class="muted">${t("选择一份合成简历和配套研究问题。")}</p>${ResearchAPI.samples.map((p,i)=>btn("sample"+i,esc(t(p.name))+"<small>"+esc(t(p.detail))+"</small>","sample")).join("")}<hr class="rule"><small>${live?t("联调模式将按配置调用项目服务。"):t("本地模式在当前页面处理，刷新即清空。")}</small></section></div>`;
}
function experienceChoice(f){
  const [first,...detailLines]=f.text.trim().split(/\r?\n/).filter(line=>line.trim());
  const title=f.title||first||t("经历");
  const detail=(first===title?detailLines:[first,...detailLines]).filter(Boolean);
  return `<article class="experience-choice"><label class="experience-choice-title">
    <input type="checkbox" data-pick="${esc(f.id)}" ${s.factIds.includes(f.id)?"checked":""} ${s.explore?"disabled":""}>
    <span>${esc(title)}</span></label>
    ${detail.length?`<details><summary>${t("查看经历详情")}</summary>${detail.map(line=>`<p>${esc(line)}</p>`).join("")}</details>`:""}
  </article>`;
}
function questions(){
  const confirmed=s.facts.filter(f=>f.confirmed&&(!live||f.kind==="experience"));
  return hero(t("确定你想研究的问题"),t("将已有经历和希望探索的问题分开填写，每个问题都可以单独查看匹配结果。"))+`<section class="card"><h2>${t("研究问题（可选）")}</h2><p class="muted">${t("可以留空，直接按已确认的经历找导师。")}</p>${s.questions.map((q,i)=>`<label for="q${i}">${t("问题")} ${i+1}${i===0?(" · "+t("优先")):""}</label><input id="q${i}" data-question="${i}" value="${q.id==="experience-only"?"":esc(q.text)}"><label for="d${i}">${t(live?"背景说明（必填）":"背景说明（可选）")}</label><input id="d${i}" data-detail="${i}" value="${q.id==="experience-only"?"":esc(q.detail)}">${i?btn("remove"+i,t("移除此问题"),"quiet"):""}`).join("")}${s.questions.length<3?btn("add",t("添加研究问题"),"quiet"):""}<hr class="rule"><h2>${t("可用于匹配的经历")}</h2><label class="check"><input id="explore" type="checkbox" ${s.explore?"checked":""}>${t("我想转方向或暂无相关经历")}</label>${confirmed.length&&!s.explore?btn("selectAll",t("全选已确认经历"),"quiet"):""}<div class="experience-options">${confirmed.map(experienceChoice).join("")}</div><hr class="rule"><label for="goal">${t("申请目标")}</label><select id="goal">${["PhD","MPhil","RA"].map(v=>`<option ${s.goal===v?"selected":""}>${v}</option>`).join("")}</select><label for="methods">${t("偏好方法（可选）")}</label><input id="methods" value="${esc(s.methods)}"><label for="exclusions">${t("明确排除项（可选）")}</label><input id="exclusions" value="${esc(s.exclusions)}">${!live?("<small>"+t("本地演示记录偏好与排除项。正式筛选由 A 服务执行。")+"</small>"):`<p class="muted">${t("问卷问题、说明、目标、偏好和排除项将发送给 DeepSeek 整理；提交前会再次询问。")}</p>`}<div class="actions">${btn("match",t("查看匹配导师"),"primary")}</div></section>`;
}
function facultyOverview(p, facultyLink){
  const research = p.researchAreas ?? (p.quote ? [p.quote] : []);
  const background = [p.position,p.education,p.career].filter(Boolean);
  return `<div class="faculty-overview">
    ${research.length?`<section><h3>${t("研究方向")}</h3><ul>${research.map(area=>`<li>${esc(area)}</li>`).join("")}</ul></section>`:""}
    ${background.length?`<section><h3>${t("导师履历")}</h3>${background.map(item=>`<p>${esc(item)}</p>`).join("")}</section>`:""}
    <div class="faculty-links">
      ${facultyLink(p.personalUrl,"个人主页")}
      ${p.profileUrl!==p.personalUrl?facultyLink(p.profileUrl,"导师档案"):""}
    </div>
  </div>`;
}
function results(){
  const rows=s.result.rows;
  const facultyLink=(url,label="查看导师原始来源")=>source(url)!=="#"?`<a target="_blank" rel="noreferrer" href="${source(url)}">${t(label)}</a>`:"";
  const evidenceCard=edge=>{
    const student=edge.inputType==="experience"?s.facts.find(f=>f.id===edge.inputId)?.text:s.questions.find(q=>q.id===edge.inputId)?.text;
    return `<div class="evidence"><p>${t(edge.inputType==="experience"?"已确认经历":"研究问题")} · ${esc(student||edge.inputId)}</p><p>${esc(edge.quote)}</p><small>${esc(edge.chunkId)} · ${esc(edge.location)} · ${esc(edge.version)} · ${esc(edge.similarity)}</small><br>${facultyLink(edge.url)}</div>`;
  };
  return hero(t("查看导师匹配"),t("逐个研究问题比较候选人，展开依据即可核对学生输入与导师资料。"))+
    `<div class="card"><h2>${t("当前研究问题")}</h2><div class="tabs">${s.questions.filter(q=>q.id!=="experience-only").map((q,i)=>`<button data-act="tab${i}" aria-pressed="${i===s.index}">${t("问题")} ${i+1}</button>`).join("")}</div><p>${esc(t(s.questions[s.index].text))}</p><small>${s.questions[s.index].id==="experience-only"?t("按简历经历匹配"):s.result.mode==="explore"?t("探索模式 · 仅参考研究兴趣"):t("常规模式 · 经历与意向")} · ${esc(s.result.algorithmVersion)}${live?" · "+t("当前导师语料有限，排序分仅用于本次比较。"):(" · "+t("HKUST 3 位样例导师，关键词演示分"))}</small></div>`+
    (rows.length?"":`<div class="card"><h2>${t("暂无足够依据")}</h2><p>${t("可调整研究问题后重试。")}</p>${btn("backq",t("修改研究偏好"))}</div>`)+
    rows.map((p,i)=>`<article class="card"><div class="faculty"><span class="avatar" aria-hidden="true">${esc(p.name.split(" ").map(n=>n[0]).join(""))}</span><div><h2>${esc(p.name)}</h2><small>${esc(p.school)} · ${esc(t(p.dept))}</small></div><div class="score">${esc(p.score)}<small>${t("排序分")}</small></div></div><div class="tags">${p.I==null?"":`<span class="tag">${t("意向")} ${esc(p.I)}</span>`}${p.E==null?"":`<span class="tag">${t("经历")} ${esc(p.E)}</span>`}<span class="tag">${t("招募")} · ${esc(({confirmed_closed:t("已注明关闭"),confirmed_open:t("已注明开放")})[p.recruitment]||t("待核实"))}${p.recruitmentCheckedAt?" · "+esc(p.recruitmentCheckedAt):""}</span></div><p class="muted">${esc((p.gaps||[]).map(t).join(" · "))}${p.evidenceStatus==="insufficient_evidence"?" · "+t("证据不足，请核查来源。"):""}</p>${facultyOverview(p, facultyLink)}<details><summary>${t("核查匹配依据")}</summary>${live?(p.evidence||[]).map(evidenceCard).join(""):`${p.intentHit?`<p>${t("研究问题")} · ${esc(s.questions[s.index].text)}</p>`:""}${p.factIds.map(id=>`<p>${t("已确认经历")} · ${esc(s.facts.find(f=>f.id===id)?.text)}</p>`).join("")}<div class="evidence"><p>${esc(p.quote)}</p><small>${esc(p.location)} · ${esc(p.version)}</small></div>${facultyLink(p.url)}`}</details>${(live||p.quote&&source(p.url)!=="#")?(btn("draft"+i,t("起草联系邮件"),"primary")+(live&&!p.quote?`<p class="draft-context muted">${t("将根据你的经历写初次联系邮件，暂不引用导师研究。")}</p>`:"")):t("来源不足，无法起草。")}</article>`).join("");
}
function editor(){
  const p=s.chosen,d=s.draft;
  const bilingual=locale==="zh";
  const reviewed=bilingual?d.verified.en&&d.verified.zh:d.verified.en;
  const syncControl=bilingual&&live?`<div class="draft-sync">
    <label class="check"><input id="auto-sync" type="checkbox" ${d.autoSync?"checked":""} aria-describedby="sync-help">${t("自动同步英文稿")}</label>
    <small id="sync-help">${t("开启后，中文改稿会发送给 DeepSeek 翻译。")}</small>
    <small id="sync-status" role="status">${t(d.syncStatus||"")}</small>
  </div>`:"";
  return hero(t("编辑联系草稿"),t(bilingual?"对照两个语言版本。修改会保留在当前栏，复制或下载前请核对依据。":"请在复制或下载前核对英文草稿。"))+`<section class="card"><div class="faculty"><div><h2>${esc(p.name)}</h2><small>${esc(p.school)} · ${esc(s.goal)} · ${esc(p.version)}</small></div></div>${d.style==="polished"?`<p class="muted">${t("DeepSeek 已润色。请对照下方依据核对事实。")}</p>`:d.style==="fallback"?`<p class="muted">${t("润色未能生成合格的双语版本，已保留基础稿。")}</p>`:""}${syncControl}<div class="pair ${bilingual?"":"single-draft"}">${["en","zh"].map(lang=>`<div ${lang==="zh"&&!bilingual?"hidden":""}><label for="${lang}">${lang==="en"?"English":t("中文")}</label><textarea id="${lang}" lang="${lang}">${esc(d[lang])}</textarea><small id="state-${lang}">${d[lang]===d.original[lang]?t("原始草稿"):t("已编辑 · 需人工核对")}</small><details><summary>${t("对照初稿")}</summary><p class="baseline">${esc(d.original[lang])}</p></details><div class="actions">${btn("copy"+lang,t("复制"))}${btn("download"+lang,t("下载 TXT"))}</div></div>`).join("")}</div><details><summary>${t("核对草稿中的事实（")}${d.claims.length}${t(" 条）")}</summary>${d.claims.map(c=>`<p class="evidence">${esc(c.text)}<br><small>${esc(t(c.source))}</small></p>`).join("")}</details><label class="check"><input id="verified" type="checkbox" ${reviewed?"checked":""}>${t(bilingual?"已核对中英文草稿，可以复制或下载":"已核对英文草稿，可以复制或下载")}</label><div class="actions">${bilingual?`<span id="manual-translation" ${d.autoSync?"hidden":""}>${btn("translate",t("翻译并更新英文稿"))}</span>`:""}${btn("backresults",t("返回导师列表"))}</div></section>`;
}
function syncStatus(draft,message){
  draft.syncStatus=message;
  if(s.draft===draft && $("#sync-status"))$("#sync-status").textContent=t(message);
}
function updateEnglishDraft(draft,text,sourceText){
  draft.syncedZh=sourceText;
  draft.en=text;
  draft.verified.en=false;
  if(s.draft===draft && s.step===3){
    $("#en").value=text;
    $("#state-en").textContent=t("已编辑 · 需人工核对");
    $("#verified").checked=false;
  }
}
function cancelSync(draft){
  if(!draft?.syncJob)return;
  clearTimeout(draft.syncJob.timer);
  draft.syncJob.controller.abort();
  draft.syncJob=null;
}
function queueSync(draft){
  cancelSync(draft);
  if(!draft.zh.trim() || draft.syncedZh===draft.zh){
    syncStatus(draft,"");return;
  }
  const job={text:draft.zh,controller:new AbortController()};
  draft.syncJob=job;
  syncStatus(draft,"正在等待中文输入完成…");
  job.timer=setTimeout(async()=>{
    if(s.draft!==draft || draft.syncJob!==job)return;
    syncStatus(draft,"正在同步英文稿…");
    try{
      const out=await api.translate({text:job.text,target:"en",consent:true},job.controller.signal);
      if(s.draft!==draft || draft.syncJob!==job)return;
      updateEnglishDraft(draft,out.text,job.text);
      syncStatus(draft,"英文稿已同步，请核对。");
    }catch{
      if(s.draft===draft && draft.syncJob===job)syncStatus(draft,"英文同步失败，已保留原稿。可关闭后重新开启同步重试。");
    }finally{
      if(draft.syncJob===job)draft.syncJob=null;
    }
  },850);
}
function dropAfter(step){cancelSync(s.draft);s.limit=Math.min(s.limit,step);all("[data-nav]").forEach(b=>b.disabled=Number(b.dataset.nav)>s.limit);s.draft=null;s.chosen=null;if(step<2)s.result=null}
function readQ(){
  if(s.questions[0]?.id==="experience-only")s.questions=initial().questions;
  s.questions.forEach((q,i)=>{q.text=$("#q"+i).value.trim();q.detail=$("#d"+i).value.trim()});
  s.goal=$("#goal").value;s.explore=$("#explore").checked;s.methods=$("#methods").value.trim();s.exclusions=$("#exclusions").value.trim();
  s.factIds=s.explore?[]:all("[data-pick]:checked").map(el=>el.dataset.pick);
}
async function run(a){
  if(a.startsWith("sample")||a==="parse"){
    const sample=a.startsWith("sample")?ResearchAPI.samples[Number(a.slice(6))]:null;
    const text=sample?sample.text:$("#cv").value;
    if(!text.trim() && (sample || !file))throw Error("请先选择简历文件或粘贴文本。");
    if(live&&!window.confirm(t("同意将本次简历文本发送给 DeepSeek 提取事实？脱敏仅尽力处理，不能保证完全去标识化。"))){
      msg("已取消提取。可再次点击提取经历。");return;
    }
    msg("正在提取简历经历，请稍候…");
    const data=await api.resume({text,file:sample?null:file,sample,deepseekConsent:live});
    s=initial();s.text=text;s.facts=live?data.facts.map(f=>({...f,confirmed:true})):data.facts;file=null;
    if(sample){s.questions=sample.questions.map((question,i)=>({id:"q"+(i+1),...question}));s.goal=sample.goal;s.explore=!!sample.explore}
    render();
    if(!s.facts.length){msg("未找到可核对的经历。请检查简历是否有可选中的文字，或粘贴项目和实习经历后重试。");return;}
    requestAnimationFrame(()=>{
      const heading=$("#review-heading");
      heading?.focus({preventScroll:true});
      $("#review")?.scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth",block:"start"});
    });
    msg("提取完成，请核对下方经历。");return;
  }
  if(a==="savefacts"){
    if(s.facts.some(f=>f.confirmed&&!f.text.trim()))throw Error("已确认的经历不能为空。");
    const data=await api.profile({facts:s.facts});s.facts=data.facts;
    const valid=s.facts.filter(f=>f.confirmed&&(!live||f.kind==="experience")).map(f=>f.id);
    s.factIds=s.factIds.filter(id=>valid.includes(id));
    if(!live){if(!s.factIds.length&&!s.explore)s.factIds=valid.slice(0,2);if(!valid.length)s.explore=true}
    go(1);return;
  }
  if(a==="selectAll"){all("[data-pick]").forEach(input=>input.checked=true);readQ();dropAfter(1);return;}
  if(a==="add"||a.startsWith("remove")){readQ();if(a==="add")s.questions.push({id:"q"+Date.now(),text:"",detail:""});else s.questions.splice(Number(a.slice(6)),1);render();return}
  if(a==="match"||a.startsWith("tab")){
    const i=a==="match"?0:Number(a.slice(3));
    if(a==="match"){
      readQ();
      const questions=s.questions.filter(q=>q.text || q.detail);
      const experienceOnly=!questions.length && !s.explore;
      if(s.explore&&!questions.length)throw Error("探索模式请填写一个感兴趣的方向。");
      if(questions.some(q=>!q.text))throw Error("请填写每个研究问题，或移除空白问题。");
      if(live&&questions.some(q=>!q.detail))throw Error("请填写每个研究问题的背景说明。");
      if(!s.explore && !s.factIds.length)throw Error("请至少选择一段已确认经历，或选择转方向探索。");
      if(live&&!experienceOnly&&!window.confirm(t("同意将本次研究问题、说明、申请目标、偏好和排除项发送给 DeepSeek 整理？")))return;
      const {factIds,goal,explore,methods,exclusions}=s;
      const submitted=!live&&experienceOnly?[{id:"experience-only",text:"按简历经历匹配",detail:""}]:questions;
      const saved=await api.questionnaire({questions:submitted,factIds,goal,explore,methods,exclusions,experienceOnly,deepseekConsent:live&&!experienceOnly});
      if(!live)s.questions=submitted;
      if(live){s.questions=saved.questions;s.factIds=saved.factIds;s.goal=saved.goal;s.explore=saved.explore;s.methods=saved.methods;s.exclusions=saved.exclusions}
    }
    const data=await api.matches({questionId:s.questions[i].id});s.result=data;s.index=i;dropAfter(2);go(2);return;
  }
  if(a==="backq"){go(1);return}if(a==="backresults"){go(2);return}
  if(a.startsWith("draft")){
    const p=s.result.rows[Number(a.slice(5))];
    const polishConsent=live&&window.confirm(t("允许把相关经历、研究问题和导师依据交给 DeepSeek 润色邮件？取消可使用本地基础稿。"));
    if(polishConsent)msg("正在润色邮件…");
    const d=await api.draft({polishConsent,sessionId:p.sessionId,professorId:p.id,questionId:p.questionId,factIds:live&&!p.factIds.length?s.factIds.slice(0,2):p.factIds,chunkId:p.chunkId,sourceVersion:p.version,purpose:s.goal,languages:["en","zh"],consent:live});
    cancelSync(s.draft);s.chosen=p;s.draft={...d,syncedZh:d.zh,original:{en:d.en,zh:d.zh},verified:{en:false,zh:false}};go(3);return;
  }
  if(a==="translate"){
    if(live&&!window.confirm(t("同意将当前中文草稿提交给翻译服务？")))return;
    const draft=s.draft;
    const text=draft.zh;
    if(!text.trim())throw Error("请先填写中文草稿。");
    const out=await api.translate({text,target:"en",consent:live});
    updateEnglishDraft(draft,out.text,text);
    msg("英文稿已同步，请核对。");return;
  }
  if(a.startsWith("copy")||a.startsWith("download")){
    const lang=a.slice(-2),text=s.draft[lang];
    if(lang==="en"&&s.draft.syncJob)throw Error("英文稿正在同步，请稍候。");
    if(!s.draft.verified[lang] || (locale==="zh" && !(s.draft.verified.en && s.draft.verified.zh)))throw Error("请先核对草稿，并勾选下方确认框。");
    if(a.startsWith("copy")){await navigator.clipboard.writeText(text);msg("已复制当前版本。")}
    else{const url=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"})),link=document.createElement("a");link.href=url;link.download="ResearchFit-"+lang+".txt";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);msg("已下载当前版本。")}return;
  }
}
document.addEventListener("input",e=>{
  const el=e.target;if(el.id==="cv"){s.text=el.value;file=null;$("#file").value="";$("#selected-file").textContent=t("未选择文件")}
  if(el.dataset.fact!==undefined){const i=Number(el.dataset.fact);s.facts[i].text=el.value;s.facts[i].confirmed=false;$("[data-confirm='"+i+"']").checked=false;dropAfter(0)}
  if(el.dataset.confirm!==undefined){s.facts[Number(el.dataset.confirm)].confirmed=el.checked;dropAfter(0)}
  if(s.step===1){readQ();dropAfter(1);if(el.id==="explore")render()}
  if(el.id==="en"||el.id==="zh"){
    const draft=s.draft;
    draft[el.id]=el.value;draft.verified[el.id]=false;
    $("#verified").checked=false;
    $("#state-"+el.id).textContent=t("已编辑 · 需人工核对");
    if(draft.autoSync && el.id==="zh"){
      if(e.isComposing)cancelSync(draft);
      else queueSync(draft);
    }
    if(el.id==="en" && draft.syncJob){
      cancelSync(draft);
      syncStatus(draft,"已保留你手动修改的英文稿。下次修改中文时会重新同步。");
    }
  }
  if(el.id==="auto-sync"){
    s.draft.autoSync=el.checked;
    $("#manual-translation").hidden=el.checked;
    if(el.checked){

      queueSync(s.draft);
    }else{
      cancelSync(s.draft);
      syncStatus(s.draft,"");
    }
  }
  if(el.id==="verified"){s.draft.verified.en=el.checked;if(locale==="zh")s.draft.verified.zh=el.checked;}
});
document.addEventListener("compositionend",e=>{if(e.target.id==="zh"&&s.draft?.autoSync)queueSync(s.draft)});
$("#screen").addEventListener("change",e=>{if(e.target.id==="file"){
  file=e.target.files[0];
  $("#selected-file").textContent=file?.name||t("未选择文件");
  msg(file?"已选中文件。点击提取经历开始。":"");
}});
async function task(fn){
  if(busy)return;busy=true;$("#screen").inert=true;$("aside").inert=true;msg("处理中…");
  try{await fn()}catch(err){msg(err.message||"操作失败，请重试。")}finally{if(["处理中…","正在提取简历经历，请稍候…"].includes(statusMessage))msg("");busy=false;$("#screen").inert=false;$("aside").inert=false}
}
document.addEventListener("click",e=>{
  const b=e.target.closest("button");if(!b||b.disabled||busy)return;
  if(b.dataset.act)task(()=>run(b.dataset.act));
  if(b.dataset.nav!==undefined&&Number(b.dataset.nav)<=s.limit)go(Number(b.dataset.nav));
});
$("#reset").onclick=()=>$("#confirm").showModal();$("#cancel").onclick=()=>$("#confirm").close();
$("#erase").onclick=()=>{$("#confirm").close();task(async()=>{await api.clear();cancelSync(s.draft);s=initial();file=null;go(0);msg("本次资料已清除。")})};
function switchLanguage(next){
  if(next===locale || busy)return;
  const status=statusMessage;
  const open=all("#screen details").map(el=>el.open);
  // Keep the actual controls, including file selection and unsaved input values.
  const controls=new Map(all("#screen input,#screen textarea,#screen select").map((el,i)=>[el.id||el.dataset.pick||i,el]));
  setLocale(next);pageLanguage();render();
  all("#screen input,#screen textarea,#screen select").forEach((el,i)=>{
    const prev=controls.get(el.id||el.dataset.pick||i);
    if(prev && prev.type===el.type && el.id!=="verified"){
      if(el.hasAttribute("placeholder"))prev.placeholder=el.placeholder;
      el.replaceWith(prev);
    }
  });
  all("#screen details").forEach((el,i)=>el.open=open[i]);
  msg(status);
}
all("[data-lang]").forEach(b=>b.onclick=()=>switchLanguage(b.dataset.lang));
pageLanguage();render();
