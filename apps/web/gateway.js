/* Draft contract for integration. The UI consumes the same asynchronous API in both modes. */
const ResearchAPI = (() => {
  const samples = [
    {name:"量化金融",detail:"一段经历 · 一个研究问题",text:"I implemented a bond pricing model in Python.",questions:["How can interest rate models improve bond pricing?"],goal:"PhD"},
    {name:"跨方向比较",detail:"两段经历 · 三个研究问题",text:"I analysed streaming database queries.\nI simulated waiting times in service networks.",questions:["How can sampling accelerate database queries?","How does stochastic modeling improve service operations?","How sensitive are credit derivatives to interest rates?"],goal:"MPhil"},
    {name:"转方向探索",detail:"按兴趣发现导师",text:"I analysed survey responses for a student society.",questions:["How can stochastic optimization reduce waiting times?"],goal:"RA",explore:true}
  ];
  const sources = [
    ["wu","Li-Xin Wu","数学系","Fixed-Income and Credit Derivatives Modeling","https://mafm.hkust.edu.hk/node/77","HKUST-Wu, Lixin.txt · S2",/bond|pricing|finance|credit|derivative|interest rate|利率|定价|金融|债券/gi],
    ["yi","Ke Yi","计算机科学与工程学系","Database theory and algorithms; Data security and privacy; Parallel and distributed algorithms; Sampling; Data streams","https://cse.hkust.edu.hk/admin/people/faculty/profile/yike","HKUST-Yi, Ke.txt · S1",/database|stream|sampling|quer(y|ies)|privacy|数据流|数据库|采样/gi],
    ["zhang","Jiheng Zhang","数学系","Applied Probability, Stochastic Modeling and Optimization, Data Analysis, Numerical Methods and Algorithms, With applications in Service Operations Management, Large Communication Networks, Healthcare","https://www.math.hkust.edu.hk/people/faculty/profile/jiheng/","HKUST-Zhang, Jiheng.txt · S1",/stochastic|optimi[sz]ation|service|waiting|network|运筹|优化|排队/gi]
  ];
  const version="2026-12-02";
  function mock(){
    let facts=[], form=null, rows=[], revision=0;
    const invalidate=()=>{rows=[];revision++};
    const fail=msg=>{throw Error(msg)};
    return {
      async resume({text,file}){
        if(file && !/\.txt$/i.test(file.name)) fail("离线模式支持 UTF-8 TXT；PDF 可复制文字后粘贴。");
        const lines=(file?await file.text():text).split(/\r?\n/).map((s,i)=>({id:"f"+i,text:s.trim(),location:"第 "+(i+1)+" 行",confirmed:false})).filter(f=>f.text);
        if(!lines.length) fail("请先输入简历经历。");
        invalidate();form=null;facts=lines;return {facts:structuredClone(facts)};
      },
      async profile(body){invalidate();facts=structuredClone(body.facts);return {facts:structuredClone(facts)}},
      async questionnaire(body){invalidate();form=structuredClone(body);return form},
      async matches({questionId}){
        const q=form?.questions.find(q=>q.id===questionId);
        if(!q) fail("研究问题已失效，请重新保存。");
        const selected=facts.filter(f=>f.confirmed && form.factIds.includes(f.id));
        const score=(s,re)=>Math.min(95,(s.match(re)||[]).length*23);
        rows=sources.flatMap(([id,name,dept,quote,url,location,re])=>{
          const input=selected.map(f=>({...f,score:score(f.text,re)})).sort((a,b)=>b.score-a.score)[0];
          const I=score(q.text+" "+q.detail,re), E=form.explore?null:input?.score||0;
          if(!I && !E) return [];
          return [{id,name,school:"HKUST",dept,quote,url,location,version,chunkId:id+"-research",sessionId:"mock-"+revision+"-"+questionId,questionId,recruitment:"unknown",E,I,score:E===null?I:Math.round((E+I)/2),factIds:input?.score?[input.id]:[],intentHit:I>0,gaps:["仅收录一条研究方向摘录"]}];
        }).sort((a,b)=>b.score-a.score||a.id.localeCompare(b.id));
        return {algorithmVersion:"local-keywords-demo",mode:form.explore?"explore":"regular",rows:structuredClone(rows)};
      },
      async draft(req){
        const p=rows.find(r=>r.id===req.professorId && r.sessionId===req.sessionId && r.questionId===req.questionId);
        if(!p || p.version!==req.sourceVersion || p.chunkId!==req.chunkId) fail("来源或会话已过期，请重新匹配。");
        const used=req.factIds.map(id=>facts.find(f=>f.confirmed && f.id===id && p.factIds.includes(id)));
        if(used.some(f=>!f)) fail("经历尚未确认或依据已过期。");
        const q=form.questions.find(q=>q.id===req.questionId).text;
        // Keep source quotations and user-entered facts verbatim in both templates.
        const en=["Dear Professor "+p.name+",","I am interested in a "+form.goal+" opportunity. My research question is: "+q,
          ...used.map(f=>f.text),'Your profile lists “'+p.quote+'”. Could we discuss whether my interests fit your group?', "Best regards,\n[Your name]"].join("\n\n");
        const zh=[p.name+" 教授您好，","我希望了解 "+form.goal+" 机会。我想研究的问题是："+q,
          ...used.map(f=>"我的相关经历："+f.text),"您的资料中列有“"+p.quote+"”。请问是否方便交流我的研究兴趣与课题组的契合度？","感谢您的时间！\n[你的姓名]"].join("\n\n");
        return {en,zh,claims:[{text:q,source:req.questionId},...used.map(f=>({text:f.text,source:f.location})),{text:p.quote,source:p.location+" · "+p.version}]};
      },
      async translate(){fail("离线模式可生成双语模板。自由编辑后的翻译需接入翻译服务；当前修改已保留。")},
      async clear(){facts=[];form=null;invalidate()}
    };
  }
  function http(base){
    async function call(path,method,body){
      const multipart=body instanceof FormData;
      const res=await fetch(base+path,{method,credentials:"same-origin",cache:"no-store",headers:body&&!multipart?{"Content-Type":"application/json"}:{},body:multipart?body:JSON.stringify(body)});
      if(!res.ok) throw Error(({401:"登录已失效，请重新登录。",403:"当前操作未获授权。",410:"证据已过期，请重新匹配。",422:"输入数据未通过校验。"}[res.status]||"服务请求失败，请重试。")+" ("+res.status+")");
      return res.status===204?null:res.json();
    }
    return {resume:({file,text})=>{const data=new FormData();if(file)data.append("file",file);else data.append("text",text);return call("/resumes","POST",data)},
      profile:b=>call("/profile","PATCH",b),questionnaire:b=>call("/questionnaire","PUT",b),matches:b=>call("/matches","POST",b),draft:b=>call("/drafts","POST",b),translate:b=>call("/drafts/translate","POST",b),clear:()=>call("/account/data","DELETE")};
  }
  return {samples,mock,http};
})();
