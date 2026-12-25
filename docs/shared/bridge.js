/* 실적이 오르내린 이유 — 국면별 원인 분해(이익 브리지). 모든 업종 대시보드 공용 (2026-11-29).
   계산은 scripts/bridge/build.py → docs/<업종>/data/bridge/<code>.json. 여기서는 보여 주기만 한다.
   - 회사 상세의 'TTM 추이' 카드 바로 아래에 카드 하나를 넣는다(#co-bridge).
   - TTM 차트(#c-ttm)에도 같은 국면을 옅은 띠로 표시한다(Chart.js 전역 플러그인, c-ttm 캔버스에만 작동).
   사용: <script src="../shared/bridge.js"></script> (Chart.js 뒤, 화장품 루트는 shared/bridge.js) */
(function(){
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const root=src.replace(/shared\/bridge\.js.*$/,'');
  const m=location.pathname.match(/\/([a-z]+)\/(?:index\.html)?$/);
  const IND=(m&&root==='../')?m[1]:'cosmetics';
  const DATA=root+(IND==='cosmetics'?'':IND+'/')+'data/bridge/';
  const $=q=>document.querySelector(q);
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const fmt=(v,d=0)=>v==null||isNaN(v)?'–':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d});
  const eok=v=>v==null?'–':(Math.abs(v)>=10000?fmt(v/10000,1)+'조':fmt(v)+'억');
  const sg=v=>v==null?'–':(v>0?'+':v<0?'−':'')+eok(Math.abs(v));
  const pc=(v,d=1)=>v==null?'–':(v>0?'+':v<0?'−':'')+fmt(Math.abs(v),d)+'%';
  const pp=(v,d=1)=>v==null?'–':(v>0?'+':v<0?'−':'')+fmt(Math.abs(v),d)+'%p';
  const col=v=>v==null?'':v>0?'color:var(--up)':v<0?'color:var(--down)':'';
  const esc=t=>String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const NM={vol:'물량(매출 규모)',ma:'인수·합병 편입',margin:'판가·원가·제품 구성',sga:'판관비'};
  const NUM=['①','②','③','④','⑤','⑥','⑦','⑧','⑨','⑩','⑪','⑫','⑬','⑭','⑮'];
  const cache={};
  const J=code=>cache[code]||(cache[code]=fetch(DATA+code+'.json?v='+Math.floor(Date.now()/6e5)).then(r=>r.ok?r.json():null).catch(()=>null));
  let cur=null, sel=null, rec=null, chA=null, chW=null;
  window.__bridgeBands=null;

  // ---------- TTM 차트에 국면 띠
  if(typeof Chart!=='undefined'){
    Chart.register({id:'bridgeBands',beforeDatasetsDraw(chart){
      if(!chart.canvas||!['c-ttm','c-bridge'].includes(chart.canvas.id)||!window.__bridgeBands) return;
      const B=window.__bridgeBands, x=chart.scales.x, a=chart.chartArea; if(!x||!a) return;
      const labels=chart.data.labels||[]; const ctx=chart.ctx;
      ctx.save();
      B.forEach((p,i)=>{
        let i0=labels.indexOf(p.q0), i1=labels.indexOf(p.q1);
        if(i1<0&&labels.length&&p.q1>labels[labels.length-1]) return;
        if(i0<0){ if(labels.length&&p.q0<labels[0]) i0=0; else return; }
        if(i1<0) return;
        const x0=x.getPixelForValue(i0), x1=x.getPixelForValue(i1);
        ctx.fillStyle=p.t==='up'?'rgba(15,122,58,.07)':'rgba(192,57,43,.07)';
        ctx.fillRect(x0,a.top,x1-x0,a.bottom-a.top);
        ctx.fillStyle=p.t==='up'?'rgba(15,122,58,.75)':'rgba(192,57,43,.8)';
        ctx.font='600 12px sans-serif'; ctx.textAlign='center';
        ctx.fillText(p.n+(p.t==='up'?'↑':'↓'),(Math.max(x0,a.left)+Math.min(x1,a.right))/2,a.top+12);
      });
      ctx.restore();
    }});
  }

  function bigPhases(r){return r.phases.filter(p=>!p.small)}

  // ---------- 국면 설명 문장(자동)
  function auto(p,r){
    const b=p.bridge, gp=p.mk==='gp', L=[];
    const orgRev0=p.rev0, orgRev1=p.rev1-(p.ma_rev||0);
    L.push(`<li><b>${NM.vol}</b> ${sg(b.vol)}: ${p.ma_rev?'인수·합병으로 들어온 매출을 뺀 ':''}매출이 ${eok(orgRev0)} → ${eok(orgRev1)}(${pc((orgRev1/orgRev0-1)*100)})로 바뀌었고, 시작 때 ${gp?'매출총이익률':'영업이익률'} ${fmt(p.m0,1)}%를 그대로 곱한 몫이에요. 판매량·점포·수주가 늘거나 판가 인상으로 매출이 커지면 여기에 잡혀요.</li>`);
    if(p.ma_rev) L.push(`<li><b>${NM.ma}</b> ${sg(b.ma)}: 연결로 들어온 회사 매출 약 ${eok(p.ma_rev)}(최근 4개 분기 기준)에 그 회사 영업이익률을 곱한 몫이에요(${(p.ma_names||[]).map(esc).filter(Boolean).join(', ')}).</li>`);
    if(p.step_hint&&p.step_hint.length) L.push(`<li><b>확인 필요</b>: ${p.step_hint.map(x=>`${x.q} 분기 매출이 업종보다 약 ${eok(x.qrev)} 더 계단식으로 뛰고 유지됐어요`).join(', ')}. 이익률은 크게 안 변해서 인수·연결 편입이나 대형 계약일 수 있어요. 확인되면 물량 효과에서 따로 떼어 낼게요.</li>`);
    const dm=Math.abs(p.m1-p.m0); const dl=(p.drivers||[]).filter(x=>x.strong&&Math.abs(x.pp)>=0.3&&Math.abs(x.pp)<=Math.max(1.5*dm,1)).sort((x,y)=>Math.abs(y.pp)-Math.abs(x.pp)).slice(0,2);
    L.push(`<li><b>${gp?NM.margin:'이익률 변화'}</b> ${sg(b.margin)}: ${gp?'매출총이익률':'영업이익률'}이 ${fmt(p.m0,1)}% → ${fmt(p.m1,1)}%(${pp(p.m1-p.m0)})로 바뀐 몫이에요. 원재료값·환율·판가·제품 구성(믹스)이 여기에 모여요.${dl.length?' 같은 기간 '+dl.map(x=>`${x.label} ${pc(x.chg)}${x.lag?`(${x.lag}분기 시차)`:''}`).join(', ')+'가 과거 관계로 보면 이익률을 '+dl.map(x=>pp(x.pp)).join('·')+' 움직였을 만한 크기예요.':''}</li>`);
    if(gp&&b.sga!=null) L.push(`<li><b>${NM.sga}</b> ${sg(b.sga)}: 판관비가 ${eok(p.sga0)} → ${eok(p.sga1)}${p.rev0&&p.rev1?`(매출 대비 ${fmt(p.sga0/p.rev0*100,1)}% → ${fmt(p.sga1/p.rev1*100,1)}%)`:''}로 바뀐 몫이에요. 인건비·광고비·운반비·수수료${p.ma_rev?', 인수 회사의 판관비':''}가 여기에 잡혀요.</li>`);
    return L.join('');
  }

  function verBox(p){
    if(!p.ver||!p.ver.length) return '';
    return p.ver.map(v=>`<div style="border-left:3px solid var(--accent);background:var(--accent-soft);border-radius:6px;padding:10px 12px;margin:8px 0">
      <div style="font-weight:600;margin-bottom:4px">✔ 확인된 원인 (${esc(v.from)}~${esc(v.to)})${v.title?' — '+esc(v.title):''}</div>
      <ul style="margin:0 0 0 18px;padding:0;font-size:13.5px;line-height:1.65">${(v.causes||[]).map(c=>`<li><b style="${c.s>0?'color:var(--up)':c.s<0?'color:var(--down)':''}">${c.s>0?'＋':c.s<0?'－':'·'} ${esc(c.k)}</b>${c.amt?` <b>${esc(c.amt)}</b>`:''}: ${esc(c.t)}</li>`).join('')}</ul>
      ${v.cyc?`<p style="margin:6px 0 0;font-size:13px"><b>사이클인가 경쟁력인가:</b> ${esc(v.cyc)}</p>`:''}
      ${v.src&&v.src.length?`<p class="src" style="margin:6px 0 0">출처: ${v.src.map(x=>`<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>`).join(' · ')}</p>`:''}
    </div>`).join('');
  }

  // ---------- 애널리스트식 해설(config/drivers → p.story / r.story)
  const paras=t=>String(t||'').split(/\n\s*\n/).map(x=>x.trim()).filter(Boolean).map(x=>`<p style="margin:0 0 8px">${esc(x)}</p>`).join('');
  const chain=a=>a&&a.length?`<div style="display:flex;flex-wrap:wrap;align-items:center;gap:4px;margin:6px 0 10px">${a.map((x,i)=>`${i?'<span style="color:var(--ink-3)">→</span>':''}<span style="border:1px solid var(--line);border-radius:6px;padding:3px 8px;font-size:12.5px;background:var(--accent-soft)">${esc(x)}</span>`).join('')}</div>`:'';
  const srcs=a=>a&&a.length?`<p class="src" style="margin:6px 0 0">참고한 리포트·자료: ${a.map(x=>x.u?`<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>`:esc(x.t)).join(' · ')}</p>`:'';
  function storyBox(n){
    return `<div style="border-left:3px solid var(--accent);padding:4px 0 4px 12px;margin:8px 0 12px;font-size:14px;line-height:1.8">
      <div style="font-weight:700;font-size:15px">${esc(n.title||'')}</div>
      ${chain(n.chain)}
      ${paras(n.story)}
      ${n.facts&&n.facts.length?`<ul style="margin:2px 0 8px 18px;padding:0;font-size:13px;line-height:1.65;color:var(--ink-2)">${n.facts.map(f=>`<li>${esc(f)}</li>`).join('')}</ul>`:''}
      ${n.stock?`<p style="margin:0 0 8px"><b>주가는 이렇게 반응했어요.</b> ${esc(n.stock)}</p>`:''}
      ${n.persist?`<p style="margin:0 0 8px"><b>이 흐름은 이어질까.</b> ${esc(n.persist)}</p>`:''}
      ${srcs(n.src)}
    </div>`;
  }
  const pxLine=p=>p.px0&&p.px1?` · 주가(분기말) ${fmt(p.px0)}원 → ${fmt(p.px1)}원 <span style="${col(p.px1-p.px0)}">${pc((p.px1/p.px0-1)*100,0)}</span>`:'';

  function phaseHtml(p,r,i){
    const ch=p.op1-p.op0;
    const oneoff=(p.oneoff||[]).filter(x=>x.q>p.q0&&x.q<=p.q1);
    const ev=(p.ev||[]);
    const dr=(p.drivers||[]);
    const st=p.story&&p.story.length;
    const nums=`<p class="sub" style="margin:2px 0 4px">막대 분해는 재무제표 숫자만으로 계산했어요(가운데 막대들의 합 = 영업이익 변화):</p>
      <ul style="margin:0 0 8px 18px;padding:0;font-size:13.5px;line-height:1.7">${auto(p,r)}</ul>
      ${dr.length?`<div class="tbl" style="overflow-x:auto"><table><thead><tr><th style="text-align:left">같은 기간 지표</th><th>변화(4분기 평균)</th><th>시차</th><th>과거 관계(상관)</th><th>이익률 영향(추정)</th></tr></thead><tbody>${dr.map(x=>`<tr><td style="text-align:left">${esc(x.label)}${x.strong?'':' <span class="sub">(관계 약함, 참고)</span>'}</td><td style="text-align:right;${col(x.chg)}">${pc(x.chg)}</td><td style="text-align:right">${x.lag}분기</td><td style="text-align:right">${fmt(x.r,2)}</td><td style="text-align:right;${col(x.pp)}">${pp(x.pp,2)}</td></tr>`).join('')}</tbody></table></div>`:''}
      ${oneoff.length?`<p style="font-size:13.5px;margin:8px 0 4px"><b>영업 밖(순이익) 요인:</b> ${oneoff.map(x=>`${x.q} 순이익 ${eok(x.ni)} (영업이익 ${eok(x.op)}로 보면 예상보다 ${sg(x.gap)})`).join(' · ')}. 과징금·손상차손·지분법·환차손익·자산 매각 같은 일회성인지 확인이 필요해요.</p>`:''}
      ${ev.length?`<details style="margin:6px 0"><summary style="cursor:pointer;font-size:13px">이 기간 실적 관련 뉴스·리포트 제목 ${ev.length}건</summary><ul style="margin:4px 0 0 18px;font-size:13px">${ev.map(x=>`<li>${esc(x.d)} ${x.u?`<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>`:esc(x.t)} <span class="sub">${esc(x.o)}</span></li>`).join('')}</ul></details>`:''}`;
    return `<h4 style="margin:14px 0 4px">${NUM[i]||''} ${p.q0} → ${p.q1}${p.open?' (진행 중)':''}: 영업이익(최근 4개 분기 합) ${eok(p.op0)} → ${eok(p.op1)} <span style="${col(ch)}">${sg(ch)}</span><span style="font-weight:400;font-size:13px">${pxLine(p)}</span></h4>
      <div class="br-2"><div><div class="chart" style="height:300px;margin:6px 0"><canvas id="c-bridge-w"></canvas></div>
      ${st?`<details style="margin:4px 0 8px"><summary style="cursor:pointer;font-size:13px">숫자로 쪼갠 분해·지표 상관 보기</summary>${nums}${p.ver&&p.ver.length?verBox(p):''}</details>`:''}</div>
      <div class="br-txt">${st?p.story.map(storyBox).join(''):verBox(p)+nums}</div></div>`;
  }

  function sensHtml(r){
    const S=(r.sens||[]);
    const w=(r.watch||[]);
    if(!S.length&&!w.length) return '';
    return `<h4 style="margin:16px 0 4px">앞으로 이 변수가 움직이면</h4>
      <p class="sub" style="margin:0 0 6px">과거 분기마다 지표의 1년 변화율과 이 회사 ${r.mk==='gp'?'매출총이익률':'영업이익률'}의 1년 변화를 맞춰 본 관계예요(시차 0~3분기 중 가장 잘 맞는 것). 상관이 약하면 참고만 하세요. 상관은 인과와 다를 수 있어요(예: 반도체는 업황이 나쁠 때 환율이 오르는 경향이 있어 환율이 원인처럼 보일 수 있음). 연 영업이익은 지금 매출 규모 기준이에요.</p>
      ${S.length?`<div class="tbl" style="overflow-x:auto"><table><thead><tr><th style="text-align:left">변수</th><th>시차</th><th>상관</th><th>10% 오르면 이익률</th><th>연 영업이익</th><th>최근 1년 변화</th></tr></thead><tbody>${S.map(x=>`<tr><td style="text-align:left">${esc(x.label)}${x.strong?'':' <span class="sub">(약함)</span>'}</td><td style="text-align:right">${x.lag}분기</td><td style="text-align:right">${fmt(x.r,2)}</td><td style="text-align:right;${col(x.pp10)}">${pp(x.pp10,2)}</td><td style="text-align:right;${col(x.op10)}">${sg(x.op10)}</td><td style="text-align:right">${pc(x.now)}</td></tr>`).join('')}</tbody></table></div>`:''}
      ${w.length?`<ul style="margin:8px 0 0 18px;font-size:13.5px;line-height:1.7">${w.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}`;
  }

  function summary(r){
    const S=r.story;
    if(S&&S.thesis) return `<div style="font-size:14.5px;line-height:1.8;margin:6px 0 10px"><div style="font-weight:700;margin-bottom:2px">이 회사 이익을 움직이는 힘</div>${chain(S.engine)}${paras(S.thesis)}${S.now?`<div style="font-weight:700;margin:8px 0 2px">지금은 · 앞으로</div>${paras(S.now)}`:''}${(S.extra||[]).map(x=>`<div style="border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:8px 0"><div style="font-weight:700;margin-bottom:2px">${esc(x.h)}</div>${paras(x.p)}${x.img?`<img src="${esc(x.img)}" alt="" style="max-width:100%;height:auto;margin-top:4px">`:''}</div>`).join('')}<p class="sub" style="margin:2px 0 0">${S.asof?esc(S.asof)+' 작성':''}${S.basis?' · '+esc(S.basis)+' 실적까지 반영':''}</p>${srcs(S.src)}</div>`;
    if(r.summary) return `<p style="font-size:14px;line-height:1.75;margin:4px 0 8px">${esc(r.summary)}</p>`;
    const a=r.agg||{}, tot=Object.values(a).reduce((x,y)=>x+y,0);
    if(!tot) return '';
    const ks=Object.keys(a).filter(k=>a[k]>0).sort((x,y)=>a[y]-a[x]);
    return `<p style="font-size:14px;line-height:1.75;margin:4px 0 8px">큰 국면들을 합쳐 보면 이 회사 영업이익을 가장 크게 움직인 건 ${ks.slice(0,3).map((k,i)=>`${NUM[i]} ${NM[k]}(${fmt(a[k]/tot*100)}%)`).join(', ')}이에요. ${a.margin/tot>=.4?'이익률(판가·원가) 변화가 크다는 건 원재료·환율·판가 사이클에 민감하다는 뜻이라 아래 지표를 같이 보세요.':a.vol/tot>=.4?'매출 규모가 이익을 좌우하는 회사라 판매량·수주·점포 같은 물량 지표가 먼저 움직여요.':''}</p>`;
  }

  function drawMain(r){
    const cv=document.getElementById('c-bridge'); if(!cv||typeof Chart==='undefined') return;
    if(chA){chA.destroy();chA=null}
    const T=r.ttm||[]; const labels=T.map(x=>x[0]); const big=bigPhases(r);
    const ds=[{label:'영업이익(최근 4개 분기 합, 억원)',data:T.map(x=>x[1]),borderColor:css('--accent')||'#9a4a12',backgroundColor:css('--accent')||'#9a4a12',pointRadius:2.5,tension:.2,yAxisID:'y',borderWidth:2.5},
      {label:(r.mk==='gp'?'매출총이익률':'영업이익률')+'(%)',data:T.map(x=>x[2]),borderColor:'#1f4e8c',backgroundColor:'#1f4e8c',borderDash:[5,4],pointRadius:0,tension:.2,yAxisID:'y2'}];
    if(r.mk==='gp') ds.push({label:'판관비율(%)',data:T.map(x=>x[3]),borderColor:'#7c3aed',backgroundColor:'#7c3aed',borderDash:[2,3],pointRadius:0,tension:.2,yAxisID:'y2'});
    chA=new Chart(cv,{type:'line',data:{labels,datasets:ds},
      options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
        onClick:(e,els)=>{if(!els.length)return;const l=labels[els[0].index];const i=big.findIndex(p=>p.q0<l&&l<=p.q1);if(i>=0)pick(i)},
        plugins:{legend:{position:'bottom',labels:{boxWidth:10,font:{size:11.5}}},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${c.datasetIndex?fmt(c.raw,1)+'%':eok(c.raw)}`}}},
        scales:{x:{ticks:{color:css('--ink-3'),maxRotation:0,autoSkip:true}},y:{title:{display:true,text:'영업이익(억원)'},ticks:{color:css('--ink-3'),callback:v=>eok(v)}},y2:{position:'right',grid:{display:false},title:{display:true,text:'이익률 %'},ticks:{color:css('--ink-3')}}}}});
  }

  function drawW(p){
    const cv=document.getElementById('c-bridge-w'); if(!cv||typeof Chart==='undefined') return;
    if(chW){chW.destroy();chW=null}
    const b=p.bridge, keys=['vol','ma','margin','sga'].filter(k=>b[k]!=null&&(k!=='ma'||b.ma));
    const labels=['시작 '+p.q0,...keys.map(k=>NM[k]),'끝 '+p.q1];
    let run=p.op0; const data=[[0,p.op0]], colors=['rgba(120,120,120,.55)'];
    keys.forEach(k=>{const v=b[k]||0;data.push([run,run+v]);run+=v;colors.push(v>=0?(css('--up')||'#0f7a3a'):(css('--down')||'#c0392b'))});
    data.push([0,p.op1]);colors.push('rgba(120,120,120,.55)');
    chW=new Chart(cv,{type:'bar',data:{labels,datasets:[{data,backgroundColor:colors,borderRadius:3}]},
      options:{maintainAspectRatio:false,plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>{const [a,z]=c.raw;const i=c.dataIndex;return i===0||i===labels.length-1?`영업이익 ${eok(z)}`:`${sg(z-a)}`}}}},
        scales:{x:{ticks:{color:css('--ink-2'),font:{size:11.5}}},y:{ticks:{color:css('--ink-3'),callback:v=>eok(v)}}}}});
  }

  function pick(i){
    sel=i; const big=bigPhases(rec); const p=big[i]; if(!p) return;
    document.querySelectorAll('#co-bridge .bp').forEach((b,j)=>{b.style.background=j===i?'var(--accent-soft)':'transparent';b.style.fontWeight=j===i?'600':'400'});
    $('#bridge-phase').innerHTML=phaseHtml(p,rec,i);
    drawW(p);
  }

  // 12/25 채진 요청(12/6): 차트 가로를 절반으로 줄이고 오른쪽에 설명을 놓아 공간을 효율적으로
  if(!document.getElementById('br-css')){const st=document.createElement('style');st.id='br-css';
    st.textContent='.br-2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px 24px;align-items:start}.br-2 .br-txt{min-width:0}.br-2 .br-txt>div:first-child,.br-2 .br-txt>p:first-child{margin-top:6px!important}@media(max-width:900px){.br-2{grid-template-columns:minmax(0,1fr)}}';
    document.head.appendChild(st);}
  async function render(code){
    const r=await J(code); if(code!==cur) return;
    let box=$('#co-bridge');
    const ttm=document.getElementById('c-ttm'); const fc=document.getElementById('fc'); const anchor=(fc&&fc.closest('.card'))||(ttm?ttm.closest('.card'):null);
    if(!r||!r.phases||!bigPhases(r).length){ if(box) box.hidden=true; window.__bridgeBands=null; return; }
    if(!box){ box=document.createElement('div'); box.className='card full'; box.id='co-bridge';
      if(anchor) anchor.after(box); else { const d=$('#co-detail'); if(!d) return; d.appendChild(box); } }
    else if(anchor&&box.previousElementSibling!==anchor) anchor.after(box);
    rec=r; box.hidden=false;
    const big=bigPhases(r);
    window.__bridgeBands=big.map((p,i)=>({q0:p.q0,q1:p.q1,t:p.t,n:NUM[i]||''}));
    const tc=ttm&&Chart.getChart&&Chart.getChart(ttm); if(tc) tc.update('none');
    const nm=($('#co-select')&&$('#co-select').selectedOptions[0]&&$('#co-select').selectedOptions[0].textContent)||code;
    box.innerHTML=`<h2>실적이 오르내린 이유 — 국면별 원인 분해</h2>
      <p class="sub">최근 4개 분기 합 영업이익이 10% 넘게(또는 매출의 0.5% 넘게) 방향을 바꾼 지점으로 국면을 나눴어요. 차트의 띠나 아래 버튼을 누르면 그 국면의 원인이 열려요. 국면마다 무엇이 이익을 움직였는지(수요·가격·원가·인수 등)를 증권사 리포트·사업보고서·기사로 확인해 설명하고, 그 시기 주가가 어떻게 반응했는지와 흐름이 이어질지를 적었어요. 막대 차트는 영업이익 변화를 물량·판가·원가·판관비로 쪼갠 숫자예요. ✔ 표시는 자료로 확인한 국면이에요.</p>
      <div class="br-2"><div><div class="chart" style="height:340px"><canvas id="c-bridge"></canvas></div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 2px">${big.map((p,i)=>`<button class="bp" data-i="${i}" style="border:1px solid var(--line);border-radius:999px;padding:4px 10px;background:transparent;color:var(--ink);cursor:pointer;font-size:12.5px">${NUM[i]||''} ${p.q0}→${p.q1} <span style="${col(p.op1-p.op0)}">${sg(p.op1-p.op0)}</span>${(p.ver&&p.ver.length)||(p.story&&p.story.length)?' ✔':''}</button>`).join('')}</div></div>
      <div class="br-txt">${summary(r)}</div></div>
      <div id="bridge-phase"></div>
      ${sensHtml(r)}
      ${r.segments?`<h4 style="margin:16px 0 4px">사업부별로 보면</h4><div style="font-size:13.5px;line-height:1.7">${r.segments.map(x=>`<p style="margin:0 0 6px"><b>${esc(x.h)}</b>: ${esc(x.p)}</p>`).join('')}</div>`:''}
      <p class="src">계산: 회사 분기 실적(DART) · 원재료·운임·환율 지표(KOSIS·한국은행) · 뉴스·리포트 제목(네이버) · 매일 17:30 자동 갱신 (${esc(r.updated||'')})${r.src&&r.src.length?' · 확인 자료: '+r.src.map(x=>`<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>`).join(' · '):''}. 물량 효과는 시작 이익률을 곱한 근사라 판가 인상으로 늘어난 매출도 일부 포함돼요.</p>`;
    box.querySelectorAll('.bp').forEach(b=>b.addEventListener('click',()=>pick(+b.dataset.i)));
    drawMain(r);
    // 기본: 가장 최근 큰 국면
    pick(big.length-1);
  }

  function current(){const s=$('#co-select');return s&&s.value}
  function tick(){const c=current(); if(c&&c!==cur){cur=c;render(c)} else if(c&&rec&&!$('#co-bridge')){render(c)}}
  function start(){
    const det=$('#co-detail'); if(!det) return;
    tick();
    new MutationObserver(()=>setTimeout(tick,60)).observe(det,{subtree:true,childList:true,characterData:true});
    const s=$('#co-select'); if(s) s.addEventListener('change',()=>setTimeout(tick,60));
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
