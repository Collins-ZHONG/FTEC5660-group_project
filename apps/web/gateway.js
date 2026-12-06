/* Draft contract for integration. The UI consumes the same asynchronous API in both modes. */
const ResearchAPI = (() => {
  const samples = [
    {
      name: "量化金融",
      detail: "金融工程本科 · 固定收益实习和毕业项目 · PhD",
      education: "BSc in Financial Engineering | Final year\nRelevant coursework: Fixed Income, Stochastic Calculus, Numerical Methods",
      experiences: [
        {
          title: "Fixed-income research intern | Summer 2025",
          text: "Built a Python workflow to price government bonds and reconcile model prices with market quotes. Cleaned a small panel of daily yield curves and documented dates with thin trading. Presented a maturity-by-maturity error breakdown to the research team."
        },
        {
          title: "Capstone | Yield curve stress scenarios | 2025–2026",
          text: "Estimated level, slope, and curvature factors from historical yields. Repriced a simulated portfolio under parallel and nonparallel shocks. Compared scenario losses against duration-based estimates and documented where the approximation broke down."
        }
      ],
      questions: [
        {text: "How can interest rate models improve bond pricing?", detail: "Compare model performance across maturities when market observations are sparse."}
      ],
      goal: "PhD"
    },
    {
      name: "跨方向比较",
      detail: "数据科学本科 · 数据工程实习和排队模拟 · MPhil",
      education: "BSc in Data Science | Final year\nRelevant coursework: Data Management, Probability, Statistical Computing",
      experiences: [
        {
          title: "Data engineering intern | Summer 2025",
          text: "Analysed streaming database queries for an internal reporting pipeline. Replayed a week of anonymized events, compared exact results with sampling estimates, and documented the trade-off between runtime and error for small cohorts."
        },
        {
          title: "Operations simulation project | Spring 2026",
          text: "Simulated waiting times in service networks using Python. Fit arrival patterns from aggregated counts, compared staffing schedules under peak demand, and reported both median and tail delays in a reproducible notebook."
        }
      ],
      questions: [
        {text: "How can sampling accelerate database queries?", detail: "Measure runtime and error on skewed inputs with different batch sizes."},
        {text: "How does stochastic modeling improve service operations?", detail: "Evaluate peak waiting times under uncertainty and compare alternative staffing rules."},
        {text: "How sensitive are credit derivatives to interest rates?", detail: "Compare credit derivative exposures over short and long maturities using bond pricing scenarios."}
      ],
      goal: "MPhil"
    },
    {
      name: "转方向探索",
      detail: "经济学本科 · 调查分析和活动运营 · 探索运筹 RA",
      education: "BA in Economics | Final year\nRelevant coursework: Econometrics, Introductory Statistics, Public Economics",
      experiences: [
        {
          title: "Student society survey analyst | 2025",
          text: "Analysed post-event survey responses in R. Removed duplicate submissions, compared participation across event formats, and summarized uncertainty from small response groups in a two-page briefing."
        },
        {
          title: "Volunteer operations coordinator | Spring 2026",
          text: "Organized sign-in and desk coverage for four campus events. Tracked arrival counts in fifteen-minute intervals and used the results to adjust shift schedules for the busiest sessions."
        }
      ],
      questions: [
        {text: "How can stochastic optimization reduce waiting times?", detail: "I want to learn how queueing models guide staffing decisions under variable demand."}
      ],
      goal: "RA",
      explore: true
    }
  ].map(sample=>({
    ...sample,
    text: [sample.education,...sample.experiences.map(item=>item.title+"\n"+item.text)].join("\n\n")
  }));
  const sources = [
    ["wu","Li-Xin Wu","数学系","Fixed-Income and Credit Derivatives Modeling","https://mafm.hkust.edu.hk/node/77","HKUST-Wu, Lixin.txt · S2",/bond|pricing|finance|credit|derivative|interest rate|利率|定价|金融|债券/gi],
    ["yi","Ke Yi","计算机科学与工程学系","Database theory and algorithms; Data security and privacy; Parallel and distributed algorithms; Sampling; Data streams","https://cse.hkust.edu.hk/admin/people/faculty/profile/yike","HKUST-Yi, Ke.txt · S1",/database|stream|sampling|quer(y|ies)|privacy|数据流|数据库|采样/gi],
    ["zhang","Jiheng Zhang","数学系","Applied Probability, Stochastic Modeling and Optimization, Data Analysis, Numerical Methods and Algorithms, With applications in Service Operations Management, Large Communication Networks, Healthcare","https://www.math.hkust.edu.hk/people/faculty/profile/jiheng/","HKUST-Zhang, Jiheng.txt · S1",/stochastic|optimi[sz]ation|service|waiting|network|运筹|优化|排队/gi]
  ];
  const version="2026-12-02";
  const englishOnly=text=>! /\p{Script=Han}/u.test(text);
  function mock(){
    let facts=[], form=null, rows=[], revision=0;
    const invalidate=()=>{rows=[];revision++};
    const fail=msg=>{throw Error(msg)};
    return {
      async resume({text,file,sample}){
        if(file && !/\.txt$/i.test(file.name)) fail("离线模式支持 UTF-8 TXT；PDF 可复制文字后粘贴。");
        const lines=(file?await file.text():text).split(/\r?\n/).map((s,i)=>({id:"f"+i,kind:"experience",text:s.trim(),location:"第 "+(i+1)+" 行",confirmed:false})).filter(f=>f.text);
        if(!lines.length) fail("请先输入简历经历。");
        invalidate();form=null;
        facts=sample?sample.experiences.map((item,i)=>({
          id:"f"+i,kind:"experience",title:item.title,text:item.title+"\n"+item.text,
          location:"示例经历 "+(i+1),confirmed:false
        })):lines;
        return {facts:structuredClone(facts)};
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
          const I=questionId==="experience-only"?null:score(q.text+" "+q.detail,re), E=form.explore?null:input?.score||0;
          if(!I && !E) return [];
          return [{id,name,school:"HKUST",dept,quote,url,profileUrl:url,location,version,chunkId:id+"-research",sessionId:"mock-"+revision+"-"+questionId,questionId,recruitment:"unknown",E,I,score:E===null?I:I===null?E:Math.round((E+I)/2),factIds:input?.score?[input.id]:[],intentHit:I>0,gaps:["仅收录一条研究方向摘录"]}];
        }).sort((a,b)=>b.score-a.score||a.id.localeCompare(b.id));
        return {algorithmVersion:"local-keywords-demo",mode:form.explore?"explore":"regular",rows:structuredClone(rows)};
      },
      async draft(req){
        const p=rows.find(r=>r.id===req.professorId && r.sessionId===req.sessionId && r.questionId===req.questionId);
        if(!p || p.version!==req.sourceVersion || p.chunkId!==req.chunkId) fail("来源或会话已过期，请重新匹配。");
        const used=req.factIds.map(id=>facts.find(f=>f.confirmed && f.id===id && p.factIds.includes(id)));
        if(used.some(f=>!f)) fail("经历尚未确认或依据已过期。");
        const q=req.questionId==="experience-only"?"":form.questions.find(q=>q.id===req.questionId).text;
        // Keep source quotations and user-entered facts verbatim in both templates.
        const en=["Dear Professor "+p.name+",","I am interested in a "+form.goal+" opportunity."+(q&&englishOnly(q)?" My research question is: "+q:""),
          ...used.filter(f=>englishOnly(f.text)).map(f=>f.text),'Your profile lists “'+p.quote+'”. Could we discuss whether my interests fit your group?', "Best regards,\n[Your name]"].join("\n\n");
        const zh=[p.name+" 教授您好，","我希望了解 "+form.goal+" 机会。"+(q?"我想研究的问题是："+q:""),
          ...used.map(f=>"我的相关经历："+f.text),"您的资料中列有“"+p.quote+"”。请问是否方便交流我的研究兴趣与课题组的契合度？","感谢您的时间！\n[你的姓名]"].join("\n\n");
        return {en,zh,claims:[...(q?[{text:q,source:req.questionId}]:[]),...used.map(f=>({text:f.text,source:f.location})),{text:p.quote,source:p.location+" · "+p.version}]};
      },
      async translate(){fail("离线模式可生成双语模板。自由编辑后的翻译需接入翻译服务；当前修改已保留。")},
      async clear(){facts=[];form=null;invalidate()}
    };
  }
  const score=value=>value==null?null:Math.round(value*100);
  function matchRows(data){
    return {algorithmVersion:data.algorithm_version,mode:data.mode,rows:data.results.map(result=>{
      const evidence=(result.evidence||[]).map(edge=>({
        inputType:edge.student_input_type,inputId:edge.student_input_id,chunkId:edge.chunk_id,
        quote:edge.quote,url:edge.source_url,version:edge.source_version,
        location:`${edge.char_start}–${edge.char_end}`,similarity:score(edge.similarity_r)
      }));
      const supported=evidence.filter((edge,i)=>result.evidence[i].similarity_r>0.5 && edge.quote && /^https?:\/\//i.test(edge.url));
      const primary=supported.find(edge=>edge.inputType==="research_question")||supported[0];
      return {
        id:result.supervisor.supervisor_id,name:result.supervisor.display_name,
        school:result.supervisor.institution,dept:result.supervisor.department,
        position:result.supervisor.position,education:result.supervisor.education,
        career:result.supervisor.career_excerpt,researchAreas:result.supervisor.research_areas||[],
        profileUrl:result.supervisor.profile_url,personalUrl:result.supervisor.personal_url,
        questionId:data.research_question_id,sessionId:null,
        chunkId:primary?.chunkId||null,quote:primary?.quote||"",
        url:primary?.url||result.supervisor.profile_url||null,
        location:primary?.location||"",version:primary?.version||"",
        recruitment:result.recruitment.state,recruitmentCheckedAt:result.recruitment.checked_at,
        E:score(result.E),I:score(result.I),score:score(result.S),
        factIds:[...new Set(supported.filter(edge=>edge.inputType==="experience").map(edge=>edge.inputId))].slice(0,2),
        intentHit:evidence.some(edge=>edge.inputType==="research_question"),
        gaps:result.gaps||[],evidenceStatus:result.evidence_status,evidence
      };
    })};
  }
  function http(base){
    async function call(path,method,body,signal){
      const multipart=body instanceof FormData;
      const res=await fetch(base+path,{method,signal,credentials:"same-origin",cache:"no-store",headers:body&&!multipart?{"Content-Type":"application/json"}:{},body:body===undefined?undefined:multipart?body:JSON.stringify(body)});
      if(!res.ok){
        let detail={};try{detail=(await res.json()).detail||{}}catch{}
        const code=typeof detail==="object"?detail.code:"";
        const messages={invalid_resume:"无法读取简历文字。请使用文字版 PDF、DOCX 或 UTF-8 TXT，或直接粘贴经历。",unsupported_resume_format:"请选择 PDF、DOCX 或 TXT 文件。",resume_extraction_failed:"简历提取服务暂时失败，请重试。",translation_unavailable:"翻译服务暂不可用，已保留修改。",source_version_stale:"证据已过期，请重新匹配。",session_required:"请先导入简历。",session_expired:"会话已过期，请重新导入简历。",resume_review_required:"请先核对并保存简历事实。",questionnaire_incomplete:"每个研究问题都需要背景说明，并请选择申请目标。",question_set_changed:"模型未保留原有研究问题，请重试。",contact_purpose_changed:"模型修改了申请目标，请重试。",research_question_not_found:"研究问题已失效，请重新保存。",deepseek_consent_required:"须同意本次 DeepSeek 处理才能继续。",invalid_experience_id:"请选择已确认的经历。",unconfirmed_fact:"请先确认所选经历。"};
        throw Error((messages[code]||({401:"会话未建立，请先导入简历。",403:"当前操作未获授权。",410:"会话已过期，请重新导入简历。",422:"输入数据未通过校验。"}[res.status]||"服务请求失败，请重试。"))+" ("+res.status+")");
      }
      return res.status===204?null:await res.json();
    }
    return {resume:({file,text,deepseekConsent})=>{
        if(deepseekConsent!==true)throw Error("须同意本次 DeepSeek 处理才能继续。");
        const data=new FormData();if(file)data.append("file",file);else data.append("text",text);
        data.append("deepseek_consent","true");return call("/resumes","POST",data);
      },
      profile:b=>call("/profile","PATCH",{facts:b.facts.map(({id,text,location,confirmed})=>({id,text,location,confirmed}))}),
      questionnaire:b=>{
        if(!b.experienceOnly&&b.deepseekConsent!==true)throw Error("须同意本次 DeepSeek 处理才能继续。");
        const {questions,factIds,goal,explore,methods,exclusions,experienceOnly}=b;
        return call("/questionnaire","PUT",{questions,factIds,goal,explore,methods,exclusions,...(experienceOnly?{experienceOnly:true}:{}),deepseek_consent:!experienceOnly});
      },
      matches:async b=>matchRows(await call("/matches","POST",{questionId:b.questionId})),
      draft:({professorId,questionId,factIds,chunkId,sourceVersion,polishConsent})=>call("/drafts","POST",{professorId,questionId,factIds,chunkId,sourceVersion,polishConsent}),
      translate:(b,signal)=>call("/drafts/translate","POST",b,signal),
      clear:()=>call("/account/data","DELETE")};
  }
  return {samples,mock,http};
})();
