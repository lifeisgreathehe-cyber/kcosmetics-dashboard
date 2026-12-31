/* 회사 해부 — 넥센타이어 AI 기업분석 리포트(2026-11-29) 역엔지니어링 (채진 12/3·12/26 요청)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 손댈 것 없음.
   colayout.js가 'co-an-'으로 시작하는 카드를 '비즈니스 모델' 바로 아래에 둔다.

   카드 (자료가 있는 회사에만 보인다)
   #co-an-reg   매출 구성 — 지역별(또는 내수·수출) 누적 막대 + 핵심 지역 비중 선 + 비중이 바뀐 이유 문단
   #co-an-pq    판매가격(ASP)과 판매량 — 매출 = 가격 × 물량, 판매량은 매출 ÷ 매출평균가격으로 역산
   #co-an-cap   생산능력과 가동률 — 공장(사업장)별 생산능력 누적 막대 + 가동률(생산실적 ÷ 생산능력) 선
   #co-an-pl    손익과 비용 구조 — 매출원가율·판관비율 10년 + 판관비 큰 항목·급변 항목 + 연구개발비
   #co-an-ana   과거 비슷한 국면과 비교 — 분기 영업이익률이 꺾인 지금을 과거 하락·회복 경로와 겹쳐 본다
   #co-an-raw   회사가 산 원재료 가격 — 사업보고서 '주요 원재료 가격변동추이'
   #co-an-ir    IR 자료로 보는 회사 — 최신 IR 자료에서 고른 쪽 그림 + 'IR 자료 N쪽' 출처

   자료: ../report/data/anat/<코드>.json (scripts/report/anatomy.py: 사업보고서 'II. 사업의 내용' 표와 연결재무제표 주석)
         ../report/data/c/<코드>.json (DART 10년 재무·분기) · data/ir_web.json (scripts/ir/irgo_fetch.py, IR 쪽 그림) */
(function(){
  if(window.__coAnat) return; window.__coAnat=true;
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const ROOT=src.replace(/shared\/anatomy\.js.*$/,'');
  const RP=ROOT+'report/data/';
  const $=q=>document.querySelector(q);
  const C={};
  const J=u=>C[u]||(C[u]=fetch(u).then(r=>r.ok?r.json():null).catch(()=>null));
  const H=()=>Math.floor(Date.now()/36e5);
  const fin=x=>x!=null&&isFinite(x);
  const f0=n=>fin(n)?Math.round(n).toLocaleString('ko-KR'):'–';
  const f1=n=>fin(n)?(+n).toLocaleString('ko-KR',{maximumFractionDigits:1,minimumFractionDigits:1}):'–';
  const pc=(n,d=1)=>fin(n)?(+n).toFixed(d)+'%':'–';
  const sg=(x,d=1)=>fin(x)?(x>=0?'+':'')+(+x).toFixed(d)+'%':'–';
  const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const COL=()=>[css('--s1')||'#2a78d6',css('--s2')||'#eb6834',css('--s3')||'#1baf7a',css('--s4')||'#eda100',css('--s7')||'#6250d6',css('--s5')||'#c64d8f',css('--s6')||'#3aa6b9','#8a8f98','#b08a5a','#5f7d3a'];
  const INK=()=>css('--ink-2')||'#444', LINE=()=>css('--line')||'#ddd';
  // 조사: 받침에 따라 이/가, 은/는, 으로/로, 과/와, 이에요/예요
  const JS=(w,pair)=>{const t=String(w).replace(/\([^)]*\)\s*$/,'').replace(/[^가-힣0-9A-Za-z]+$/,'');const ch=t.charCodeAt(t.length-1);let bat=null,rieul=false;
    if(ch>=0xAC00&&ch<=0xD7A3){const jj=(ch-0xAC00)%28;bat=jj>0;rieul=jj===8}else if(/[0-9]$/.test(t)){bat=/[013678]$/.test(t);rieul=/[178]$/.test(t)}else bat=false;
    const [a,b]=pair.split('/');if(pair==='으로/로')return w+(bat&&!rieul?'으로':'로');return w+(bat?a:b)};
  const eokT=e=>{if(!fin(e))return '–';const a=Math.abs(e);return a>=10000?(e/10000).toLocaleString('ko-KR',{maximumFractionDigits:2})+'조원':f0(e)+'억원'};

  const st=document.createElement('style');
  st.textContent=`
.an-lead{font-size:14px;line-height:1.75;margin:4px 0 10px;max-width:none}
.an-2c{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:12px 24px}
.an-2c>div{min-width:0}.an-ch{position:relative;height:420px}
.an-cap{font-size:12px;color:var(--ink-3);margin:6px 0 0;font-style:italic;line-height:1.5}
.an-tbl{border-collapse:collapse;font-size:13px;margin-top:10px;width:100%}
.an-tbl th,.an-tbl td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
.an-tbl th:first-child,.an-tbl td:first-child{text-align:left}.an-tbl thead th{border-bottom:2px solid var(--ink-2);color:var(--ink-2);font-weight:600}
.an-tbl td.an-why{white-space:normal;text-align:left;color:var(--ink-3);font-size:12px;min-width:180px}
.an-ir{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:14px 22px;align-items:start;margin:12px 0 18px}
.an-ir img{width:100%;border:1px solid var(--line);border-radius:6px;background:#fff}
.an-ir h4{margin:0 0 4px;font-size:14px}.an-ir p{margin:0 0 6px;font-size:13.5px;line-height:1.65}
.an-tag{display:inline-block;font-size:11px;padding:0 7px;border-radius:99px;border:1px solid var(--line);color:var(--ink-2);margin-right:6px}
@media(max-width:820px){.an-2c,.an-ir{grid-template-columns:minmax(0,1fr)}.an-ch{height:360px}}`;
  document.head.appendChild(st);

  // ---------- 공통
  const charts={};
  function chart(id,cv,cfg){
    if(charts[id]){try{charts[id].destroy()}catch(e){}}
    const o=cfg.options=cfg.options||{};
    o.responsive=true;o.maintainAspectRatio=false;o.animation=false;
    o.plugins=Object.assign({legend:{labels:{boxWidth:12,font:{size:11.5}}}},o.plugins||{});
    o.layout={padding:{top:22,right:10}};
    cfg.plugins=(cfg.plugins||[]).concat([LBL]);
    return charts[id]=new Chart(cv,cfg);
  }
  // 모든 점·막대에 값 표시(채진 12/4: 등락을 숫자로 읽게)
  const LBL={id:'anLbl',afterDatasetsDraw(ch){
    const ctx=ch.ctx, font=getComputedStyle(document.body).fontFamily;ctx.save();ctx.font=`500 10.5px ${font}`;ctx.textAlign='center';
    const stacked=ch.options.scales&&ch.options.scales.x&&ch.options.scales.x.stacked;
    ch.data.datasets.forEach((ds,di)=>{
      const m=ch.getDatasetMeta(di); if(m.hidden||ds._nolbl) return;
      const fmt=ds._fmt||(v=>f0(v));
      m.data.forEach((el,i)=>{const v=ds.data[i]; const y=v&&typeof v==='object'?v.y:v; if(!fin(y)) return;
        if(stacked&&ds.type!=='line'&&m.type==='bar'){ if(el.height<14) return; ctx.fillStyle='#fff';ctx.textBaseline='middle';ctx.fillText(fmt(y),el.x,el.y+el.height/2); }
        else { ctx.fillStyle=INK();ctx.textBaseline='bottom';ctx.fillText(fmt(y),el.x,el.y-5); }
      });
    });
    if(stacked&&ch._tot){ctx.fillStyle=INK();ctx.textBaseline='bottom';const m0=ch.getDatasetMeta(ch.data.datasets.length-1);
      ch._tot.forEach((t,i)=>{if(!fin(t))return;let top=1e9;ch.data.datasets.forEach((ds,di)=>{const e=ch.getDatasetMeta(di).data[i];if(e&&ds.type!=='line')top=Math.min(top,e.y)});if(top<1e9)ctx.fillText(ch._totFmt(t),m0.data[i].x,top-4)})}
    ctx.restore();}};
  function card(id,title,sub){
    const det=$('#co-detail'); if(!det) return null;
    let c=document.getElementById(id);
    if(!c){c=document.createElement('div');c.className='card full';c.id=id;det.appendChild(c);}
    c.hidden=false;
    c.innerHTML=`<h2>${title}</h2>${sub?`<p class="sub">${sub}</p>`:''}<div class="an-body"></div>`;
    return c.querySelector('.an-body');
  }
  const hide=id=>{const c=document.getElementById(id);if(c)c.hidden=true};
  // 단위 → 억원 배수
  function toEok(unit){const u=(unit||'').replace(/\s/g,'');if(/백만원/.test(u))return 1/100;if(/천원/.test(u))return 1/1e5;if(/억원/.test(u))return 1;if(/^원$|^\(원\)$/.test(u))return 1/1e8;return null}
  const yrs=obj=>Object.keys(obj||{}).filter(y=>/^\d{4}$/.test(y)).sort();
  const srcLine=a=>(a&&a.src&&a.src.length)?'자료: '+a.src.slice(0,3).map(s=>s.url?`<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.nm||'사업보고서')}</a>`:esc(s.nm)).join(' · ')+(a.src.length>3?` 외 ${a.src.length-3}개 연도`:''):'자료: 각 연도 사업보고서(DART)';

  // ---------- 1) 매출 구성 — 지역별
  function regions(code,a,d){
    let R=null,kind='';
    if(a.region&&Object.keys(a.region.series).length>=2){R=a.region;kind='연결재무제표 주석 지역별 정보'}
    else if(a.sales&&Object.keys(a.sales.series).length>=2){R=a.sales;kind='사업보고서 매출실적'}
    if(!R){hide('co-an-reg');return}
    const k=toEok(R.unit); if(!k){hide('co-an-reg');return}
    const names=Object.keys(R.series);
    let Y=[...new Set(names.flatMap(n=>yrs(R.series[n])))].sort().slice(-10);
    Y=Y.filter(y=>names.filter(n=>fin(R.series[n][y])).length>=2);
    if(Y.length<2){hide('co-an-reg');return}
    const val=(n,y)=>fin(R.series[n][y])?R.series[n][y]*k:null;
    const tot=Y.map(y=>names.reduce((s,n)=>s+(val(n,y)||0),0));
    const last=Y[Y.length-1], li=Y.length-1;
    names.sort((p,q)=>(val(q,last)||0)-(val(p,last)||0));
    const share=(n,i)=>tot[i]?(val(n,Y[i])||0)/tot[i]*100:null;
    // 핵심 지역: 비중이 가장 많이 바뀐 지역(같으면 가장 큰 지역)
    let key=names[0],best=-1;names.forEach(n=>{const fi=Y.findIndex(y=>fin(val(n,y)));if(fi<0)return;const ch=Math.abs((share(n,li)||0)-(share(n,fi)||0));if(ch>best+0.5){best=ch;key=n}});
    const fi=Y.findIndex(y=>fin(val(key,y)));
    // 직전 해 대비 증가분 기여
    let contrib='';
    if(Y.length>=2){const dT=tot[li]-tot[li-1];if(dT>0){const top=names.map(n=>({n,d:(val(n,last)||0)-(val(n,Y[li-1])||0)})).sort((p,q)=>q.d-p.d)[0];if(top.d>0)contrib=` ${Y[li-1]}→${last}년 매출 증가분 ${eokT(dT)}의 <b>${f0(top.d/dT*100)}%</b>가 ${esc(top.n)}에서 나왔어요.`}
      else if(dT<0){const top=names.map(n=>({n,d:(val(n,last)||0)-(val(n,Y[li-1])||0)})).sort((p,q)=>p.d-q.d)[0];if(top.d<0)contrib=` ${last}년 매출 감소분 ${eokT(-dT)}의 ${f0(top.d/dT*100)}%가 ${esc(top.n)}에서 줄었어요.`}}
    const comp=names.filter(n=>fin(val(n,last))).map(n=>`${esc(n)} ${f0(share(n,li))}%`).join(', ');
    const grow=n=>{const f=Y.findIndex(y=>fin(val(n,y)));const v0=val(n,Y[f]),v1=val(n,last);return f<li&&v0>0?(Math.pow(v1/v0,1/(li-f))-1)*100:null};
    const gs=names.map(n=>({n,g:grow(n)})).filter(x=>fin(x.g)).sort((p,q)=>q.g-p.g);
    const body=card('co-an-reg','매출 구성 — '+(kind.startsWith('연결')?'지역별':'내수 · 수출(지역)')+' 매출과 비중','어디서 파는지가 바뀌면 회사의 위험과 성장이 바뀐다 · '+kind);
    body.innerHTML=`<p class="an-lead">${last}년 매출은 ${comp}로 구성돼요. ${esc(key)} 비중은 ${Y[fi]}년 ${f0(share(key,fi))}%에서 ${last}년 <b>${f0(share(key,li))}%</b>로 ${(share(key,li)||0)>=(share(key,fi)||0)?'커졌어요':'작아졌어요'}.${contrib}${gs.length>=2?` 연평균 성장률은 ${JS(esc(gs[0].n),'이/가')} ${sg(gs[0].g)}로 가장 빠르고 ${JS(esc(gs[gs.length-1].n),'이/가')} ${sg(gs[gs.length-1].g)}로 가장 느려요.`:''}</p>
      <div class="an-2c"><div><div class="an-ch"><canvas data-k="a"></canvas></div></div><div><div class="an-ch"><canvas data-k="b"></canvas></div></div></div>
      <p class="an-cap">${kind} · 억원 환산 · ${srcLine(a)}. 표에 없는 해는 비워 두었어요. 일회성 매출이 섞인 해는 사업보고서 주석을 확인하세요.</p>`;
    const K=COL();
    const big=tot[li]>=10000, F=v=>big?(v/10000).toFixed(1):f0(v);
    const ch=chart('reg',body.querySelector('canvas[data-k="a"]'),{type:'bar',data:{labels:Y,datasets:names.slice(0,8).map((n,i)=>({label:n,data:Y.map(y=>val(n,y)),backgroundColor:K[i%K.length],_fmt:F}))},
      options:{plugins:{title:{display:true,text:'지역별 매출('+(big?'조원':'억원')+')',font:{size:13,weight:'500'}}},scales:{x:{stacked:true,grid:{display:false}},y:{stacked:true,ticks:{callback:F},grid:{color:LINE()}}}}});
    ch._tot=tot;ch._totFmt=F;ch.update();
    chart('regs',body.querySelector('canvas[data-k="b"]'),{type:'line',data:{labels:Y,datasets:[{label:key+' 비중',data:Y.map((y,i)=>fin(val(key,y))?+share(key,i).toFixed(1):null),borderColor:K[names.indexOf(key)%K.length],backgroundColor:K[names.indexOf(key)%K.length],pointRadius:4,borderWidth:2.2,tension:0,_fmt:v=>f0(v)+'%'}]},
      options:{plugins:{legend:{display:false},title:{display:true,text:esc(key)+' 매출 비중(%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>v+'%'},grid:{color:LINE()}}}}});
  }

  // ---------- 2) 가격 × 물량
  function priceQty(code,a,d){
    const P=a.asp; if(!P){hide('co-an-pq');return}
    const items=Object.keys(P.series).filter(n=>yrs(P.series[n]).length>=3&&!/합\s*계|원재료|매입/.test(n));
    if(!items.length){hide('co-an-pq');return}
    items.sort((p,q)=>yrs(P.series[q]).length-yrs(P.series[p]).length);
    const unit=P.unit||'';
    const A=d.annual||{};
    // 판매량 역산: 품목 하나, 원 단위 가격, 매출이 있을 때만
    let mult=null; const u=unit.replace(/\s/g,'');
    if(/^천원/.test(u))mult=1000;else if(/^원/.test(u)||u==='')mult=1;else if(/^백만원/.test(u))mult=1e6;
    const one=items.length===1||(()=>{const y=yrs(P.series[items[0]]).slice(-1)[0];return false})();
    const den=(u.match(/\/\s*([^)\s,]+)/)||[])[1]||(items[0].match(/\(([^)]+)\)/)||[])[1]||'개';
    const it=items[0], S=P.series[it];
    const Y=yrs(S).filter(y=>fin(A[y]&&A[y].rev)).slice(-11);
    const canQ=one&&mult&&Y.length>=3&&/원|^$/.test(u);
    const qv=y=>canQ&&fin(S[y])&&S[y]>0?A[y].rev*1e6/(S[y]*mult):null;   // 매출(백만원) × 1e6 ÷ 원
    const qs=Y.map(qv); const qmax=Math.max(...qs.filter(fin));
    const qdiv=qmax>=1e8?1e8:qmax>=1e4?1e4:1, qlab=qdiv===1e8?'억 '+den:qdiv===1e4?'만 '+den:den;
    const body=card('co-an-pq','판매가격(ASP)과 판매량 — 매출을 가격과 물량으로 나눠 보기','매출 = 평균판매가격 × 판매량 · 무엇이 매출을 키웠나 · 출처: 사업보고서 「주요 제품 등의 가격변동추이」'+(P.basis?'('+esc(P.basis)+')':''));
    const y0=Y[0], y1=Y[Y.length-1];
    let lead='';
    if(canQ&&fin(qv(y0))&&fin(qv(y1))){
      const rr=A[y1].rev/A[y0].rev, pr=S[y1]/S[y0], qr=qv(y1)/qv(y0);
      let jump=null;Y.forEach((y,i)=>{if(i&&fin(S[Y[i-1]])){const g=(S[y]/S[Y[i-1]]-1)*100;if(!jump||Math.abs(g)>Math.abs(jump.g))jump={y,g}}});
      lead=`${y0}년에서 ${y1}년까지 매출은 ${rr.toFixed(2)}배가 됐어요. 판매량(매출 ÷ 평균판매가격으로 역산)은 ${sg((qr-1)*100,0)} ${qr>=1?'늘었고':'줄었고'}, 평균판매가격은 ${f0(S[y0])}${esc(unit)}에서 ${JS(f0(S[y1])+esc(unit),'으로/로')} ${sg((pr-1)*100,0)} 움직였어요. 매출 증가의 <b>${Math.abs(Math.log(pr))>=Math.abs(Math.log(qr))?'대부분은 가격':'대부분은 물량'}</b>에서 왔다는 뜻이에요.${jump&&Math.abs(jump.g)>=8?` 가격이 가장 크게 움직인 해는 ${jump.y}년(${sg(jump.g,0)})이에요. 원가 상승을 판가로 넘겼는지, 제품 구성(MIX)이나 환율 때문인지 사업보고서의 '가격변동원인'에서 확인하세요.`:''}`;
    } else {
      const ser=items.slice(0,5).map(n=>{const ys=yrs(P.series[n]);const a0=P.series[n][ys[0]],a1=P.series[n][ys[ys.length-1]];return `${esc(n)} ${f0(a0)}→${f0(a1)}(${sg((a1/a0-1)*100,0)})`});
      lead=`사업보고서에 적힌 주요 제품 가격은 ${ser.join(', ')}이에요(${esc(unit)}). 품목이 여럿이거나 단위가 매출과 맞지 않아 판매량은 역산하지 않았어요.`;
    }
    body.innerHTML=`<p class="an-lead">${lead}</p><div class="an-2c"><div><div class="an-ch"><canvas data-k="p"></canvas></div></div><div><div class="an-ch"><canvas data-k="q"></canvas></div></div></div>
      <p class="an-cap">평균판매가격 = 사업보고서 가격변동추이(${esc(unit)})${canQ?` · 판매량 = 연결 매출 ÷ 평균판매가격(역산값, 렌탈·용역 등 다른 매출이 섞이면 과대)`:''} · ${srcLine(a)}</p>`;
    const K=COL();
    const PY=[...new Set(items.slice(0,5).flatMap(n=>yrs(P.series[n])))].sort().slice(-11);
    chart('pqp',body.querySelector('canvas[data-k="p"]'),{type:'line',data:{labels:PY,datasets:items.slice(0,5).map((n,i)=>({label:n,data:PY.map(y=>P.series[n][y]??null),borderColor:K[i],backgroundColor:K[i],pointRadius:4,borderWidth:2.2,spanGaps:true,_fmt:v=>v>=10000?f1(v/1000)+'천':f0(v)}))},
      options:{plugins:{legend:{display:items.length>1},title:{display:true,text:'평균판매가격('+esc(unit)+')',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>f0(v)},grid:{color:LINE()}}}}});
    if(canQ){
      chart('pqq',body.querySelector('canvas[data-k="q"]'),{type:'bar',data:{labels:Y,datasets:[{label:'판매량',data:qs.map(v=>fin(v)?v/qdiv:null),backgroundColor:K[2],_fmt:v=>v>=100?f0(v):f1(v)}]},
        options:{plugins:{legend:{display:false},title:{display:true,text:'판매량('+qlab+', 매출 ÷ ASP 역산)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{beginAtZero:true,grid:{color:LINE()}}}}});
    } else {
      const base=items.slice(0,5).map(n=>{const ys=yrs(P.series[n]);return P.series[n][ys[0]]});
      chart('pqq',body.querySelector('canvas[data-k="q"]'),{type:'line',data:{labels:PY,datasets:items.slice(0,5).map((n,i)=>({label:n,data:PY.map(y=>fin(P.series[n][y])&&base[i]?+(P.series[n][y]/base[i]*100).toFixed(0):null),borderColor:K[i],pointRadius:3,spanGaps:true,_fmt:v=>f0(v)}))},
        options:{plugins:{legend:{display:items.length>1},title:{display:true,text:'첫 해 = 100으로 본 가격 변화',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{grid:{color:LINE()}}}}});
    }
  }

  // ---------- 3) 생산능력과 가동률
  function capacity(code,a){
    const Cp=a.capacity, Pr=a.production;
    if(!Cp){hide('co-an-cap');return}
    const plants=Object.keys(Cp.series).filter(n=>!/^\s*(합\s*계|계)\s*$/.test(n));
    let Y=[...new Set(plants.flatMap(n=>yrs(Cp.series[n])))].sort().slice(-10);
    if(Y.length<2||!plants.length){hide('co-an-cap');return}
    const money=/원/.test(Cp.unit||''), oneUnit=!!(Cp.unit||'').trim()&&!/,|·/.test(Cp.unit||'')&&!money;
    const capT=y=>Cp.total&&fin(Cp.total[y])?Cp.total[y]:plants.reduce((s,n)=>s+(Cp.series[n][y]||0),0);
    const prodT=y=>{if(!Pr)return null;if(Pr.total&&fin(Pr.total[y]))return Pr.total[y];const ks=Object.keys(Pr.series);return ks.length?ks.reduce((s,n)=>s+(Pr.series[n][y]||0),0):null};
    const sameU=Pr&&(Pr.unit||'')===(Cp.unit||'');
    const util=Y.map(y=>{const tb=a.util&&a.util[y];if(tb&&fin(tb.total))return tb.total;if(sameU&&oneUnit){const p=prodT(y),c=capT(y);return p&&c?p/c*100:null}if(tb&&tb.plants){const v=Object.values(tb.plants).filter(fin);return v.length?v.reduce((x,z)=>x+z,0)/v.length:null}return null});
    // 품목·단위가 섞인 표: 품목별 가동률(생산실적 ÷ 생산능력)
    const perItem=!oneUnit&&Pr?plants.filter(n=>Pr.series[n]).map(n=>({n,u:Y.map(y=>fin(Pr.series[n][y])&&Cp.series[n][y]?Pr.series[n][y]/Cp.series[n][y]*100:null)})).filter(x=>x.u.some(fin)):[];
    if(!oneUnit&&!util.some(fin)&&!perItem.length){hide('co-an-cap');return}
    const y0=Y[0],y1=Y[Y.length-1];
    const body=card('co-an-cap','생산능력과 가동률 — '+(oneUnit?'공장(사업장)별':'품목별'),'공장을 얼마나 채워 돌리는지가 원가와 증설 시점을 정한다 · 출처: 각 연도 사업보고서 「생산능력·생산실적·가동률」');
    let lead='';
    if(oneUnit){
      const g=plants.map(n=>({n,d:(Cp.series[n][y1]||0)-(Cp.series[n][y0]||0)})).sort((p,q)=>q.d-p.d);
      const dT=capT(y1)-capT(y0);
      const ul=util.filter(fin);
      lead=`생산능력은 ${y0}년 ${f0(capT(y0))}${esc(Cp.unit)}에서 ${y1}년 <b>${f0(capT(y1))}${esc(Cp.unit)}</b>${JS(esc(Cp.unit),'으로/로').slice(esc(Cp.unit).length)} ${sg((capT(y1)/capT(y0)-1)*100,0)} 바뀌었어요.`+(dT>0&&g[0].d>0?` 늘어난 몫의 ${f0(Math.min(100,g[0].d/dT*100))}%가 ${JS(esc(g[0].n),'이에요/예요')}.`:'')+(g.length>1&&g[g.length-1].d<0?` ${JS(esc(g[g.length-1].n),'은/는')} 오히려 ${f0(-g[g.length-1].d)}${esc(Cp.unit)} 줄었어요.`:'')+
        (ul.length?` 가동률은 ${y1}년 <b>${f0(util[util.length-1])}%</b>${ul.length>=3?`, ${Y.length}년 동안 ${f0(Math.min(...ul))}~${f0(Math.max(...ul))}% 범위`:''}예요. ${util[util.length-1]>=90?'공장을 거의 꽉 채워 돌리고 있어 판매량을 더 늘리려면 증설이 필요하고, 수요보다 원가·운임이 이익을 더 흔드는 구조예요.':util[util.length-1]<70?'가동률에 여유가 있어 추가 투자 없이 물량을 늘릴 수 있지만, 고정비 부담으로 이익률이 눌릴 수 있어요.':''}`:'');
      const lu=a.util&&a.util[y1]&&a.util[y1].plants; if(lu&&Object.keys(lu).length>1){const e=Object.entries(lu).sort((p,q)=>q[1]-p[1]);lead+=` ${y1}년 공장별 가동률은 ${e.map(([k,v])=>esc(k)+' '+f0(v)+'%').join(', ')}예요.`}
    } else {
      lead=(money?`이 회사는 생산능력을 금액(${esc(Cp.unit)})으로 공시해서 공장별로 쌓아 보지 않고 가동률 중심으로 보여 줘요.`:`이 회사 사업보고서의 생산능력은 품목마다 단위가 달라(${esc(Cp.unit||'단위 없음')}) 공장별로 쌓지 않고 품목별 가동률(생산실적 ÷ 생산능력)로 보여 줘요.`)+(util.some(fin)?` ${y1}년 평균 가동률은 <b>${f0(util[util.length-1])}%</b>예요.`:'')+(perItem.length?' '+perItem.slice(0,5).map(x=>{const v=x.u.filter(fin);return `${esc(x.n)} ${f0(v[v.length-1])}%`}).join(', ')+`(${y1}년).`:'');
    }
    body.innerHTML=`<p class="an-lead">${lead}</p><div class="an-2c"><div><div class="an-ch"><canvas data-k="c"></canvas></div></div><div><div class="an-ch"><canvas data-k="u"></canvas></div></div></div>
      <p class="an-cap">생산능력·생산실적 단위: ${esc(Cp.unit||'-')} · 가동률은 사업보고서 평균가동률이 있으면 그 값, 없으면 생산실적 ÷ 생산능력 · ${srcLine(a)}</p>`;
    const K=COL();
    if(oneUnit){
      const ch=chart('capc',body.querySelector('canvas[data-k="c"]'),{type:'bar',data:{labels:Y,datasets:plants.slice(0,9).map((n,i)=>({label:n,data:Y.map(y=>Cp.series[n][y]??null),backgroundColor:K[i%K.length],_fmt:v=>f0(v)}))},
        options:{plugins:{title:{display:true,text:'공장별 생산능력('+esc(Cp.unit)+')',font:{size:13,weight:'500'}}},scales:{x:{stacked:true,grid:{display:false}},y:{stacked:true,ticks:{callback:v=>f0(v)},grid:{color:LINE()}}}}});
      ch._tot=Y.map(capT);ch._totFmt=f0;ch.update();
    } else {
      chart('capc',body.querySelector('canvas[data-k="c"]'),{type:'line',data:{labels:Y,datasets:perItem.slice(0,6).map((x,i)=>({label:x.n,data:x.u.map(v=>fin(v)?+v.toFixed(0):null),borderColor:K[i],backgroundColor:K[i],pointRadius:3.5,spanGaps:true,_fmt:v=>f0(v)+'%'}))},
        options:{plugins:{title:{display:true,text:'품목별 가동률(생산실적 ÷ 생산능력, %)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>v+'%'},grid:{color:LINE()}}}}});
    }
    if(util.some(fin)) chart('capu',body.querySelector('canvas[data-k="u"]'),{type:'line',data:{labels:Y,datasets:[{label:'가동률',data:util.map(v=>fin(v)?+v.toFixed(1):null),borderColor:K[4],backgroundColor:K[4],pointRadius:4,borderWidth:2.2,spanGaps:true,_fmt:v=>f1(v)}]},
      options:{plugins:{legend:{display:false},title:{display:true,text:'가동률(%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{suggestedMax:100,ticks:{callback:v=>v+'%'},grid:{color:LINE()}}}}});
    else body.querySelector('canvas[data-k="u"]').parentNode.parentNode.innerHTML='<p class="an-cap">가동률 자료가 없어요.</p>';
  }

  // ---------- 4) 손익과 비용 구조
  function costStruct(code,a,d){
    const A=d.annual||{};
    const Y=Object.keys(A).filter(y=>/^\d{4}$/.test(y)&&fin(A[y].rev)&&A[y].rev>0&&fin(A[y].cogs)&&fin(A[y].sga)).sort().slice(-10);
    if(Y.length<4){hide('co-an-pl');return}
    const r=(y,k)=>fin(A[y][k])?A[y][k]/A[y].rev*100:null;
    const cg=Y.map(y=>r(y,'cogs')), sa=Y.map(y=>r(y,'sga')), om=Y.map(y=>r(y,'op'));
    const rng=v=>{v=v.filter(fin);return v.length?[Math.min(...v),Math.max(...v)]:null};
    const gm=Y.map((y,i)=>fin(cg[i])?100-cg[i]:null);
    const G=rng(gm.slice(-5)), S=rng(sa.slice(-5));
    const SG=a.sga, ys=SG?SG.series:null;
    let itemTxt='', tbl='';
    if(ys){
      const k=toEok(SG.unit)||null;
      const sy=[...new Set(Object.values(ys).flatMap(o=>yrs(o)))].sort();
      const l=sy[sy.length-1], p=sy[sy.length-2];
      const rev=A[l]&&A[l].rev;
      if(l&&k&&rev){
        const it=Object.keys(ys).filter(n=>fin(ys[n][l])&&!/합계|^계$/.test(n)).map(n=>({n,v:ys[n][l]*k,pv:fin(ys[n][p])?ys[n][p]*k:null}));
        it.sort((x,z)=>z.v-x.v);
        const big=it.slice(0,4).map(x=>`${esc(x.n)}(매출의 ${f1(x.v/(rev/100)*100)}%)`);
        const mv=it.filter(x=>fin(x.pv)&&x.pv>0&&x.v>rev/100*0.005).map(x=>({...x,g:(x.v/x.pv-1)*100})).sort((x,z)=>Math.abs(z.g)-Math.abs(x.g));
        itemTxt=` 판관비 가운데 큰 항목은 ${big.join(', ')}예요.`+(mv.length&&Math.abs(mv[0].g)>=20?` 최근 눈에 띄게 바뀐 항목은 <b>${esc(mv[0].n)}</b>${JS(esc(mv[0].n),'으로/로').slice(esc(mv[0].n).length)} ${p}년 ${eokT(mv[0].pv)}에서 ${l}년 ${JS(eokT(mv[0].v),'으로/로')} ${sg(mv[0].g,0)} 변했어요. 왜 바뀌었는지(유통 방식·운임·광고·인건비) 사업보고서와 IR에서 확인할 부분이에요.`:'');
        tbl=`<table class="an-tbl"><thead><tr><th>판관비 항목(${l}년)</th><th>금액</th><th>매출 대비</th><th>${p||''}년 대비</th></tr></thead><tbody>${it.slice(0,8).map(x=>`<tr><td>${esc(x.n)}</td><td>${eokT(x.v)}</td><td>${f1(x.v/(rev/100)*100)}%</td><td>${fin(x.pv)&&x.pv>0?sg((x.v/x.pv-1)*100,0):'–'}</td></tr>`).join('')}</tbody></table>`;
      }
    }
    let rnd='';
    if(a.rnd&&a.rnd.years){const ry=yrs(a.rnd.years);const l=ry[ry.length-1];const o=a.rnd.years[l];const k=toEok(a.rnd.unit);if(o&&fin(o.cost)&&k){const rr=fin(o.ratio)?o.ratio:(A[l]&&A[l].rev?o.cost*k/(A[l].rev/100)*100:null);rnd=` 연구개발비는 ${l}년 ${eokT(o.cost*k)}${fin(rr)?`${JS(eokT(o.cost*k),'으로/로').slice(eokT(o.cost*k).length)} 매출의 ${f1(rr)}%`:''}예요.`}}
    // 감가상각 10년(이엔에프 리포트 9쪽: '감가상각비 164억 → 525억, 세 배 — 고정비가 이미 들어와 물량이 늘면 이익률이 빠르게 오를 구조')
    const DY=Object.keys(A).filter(y=>/^\d{4}$/.test(y)&&fin(A[y].dep)&&A[y].dep>0&&A[y].rev>0).sort().slice(-10);
    let depTxt='',depHtml='';
    if(DY.length>=4){const d0=A[DY[0]].dep/100,d1=A[DY[DY.length-1]].dep/100,r0=A[DY[0]].dep/A[DY[0]].rev*100,r1=A[DY[DY.length-1]].dep/A[DY[DY.length-1]].rev*100,mul=d1/d0;
      depTxt=` 감가상각비는 ${DY[0]}년 ${eokT(d0)}에서 ${DY[DY.length-1]}년 ${JS(eokT(d1),'으로/로')} ${mul>=1.5?f1(mul)+'배가 됐어요':mul<=0.8?'줄었어요':'비슷해요'}(매출의 ${f1(r0)}% → ${f1(r1)}%).${mul>=1.5&&r1>r0?' 설비 투자로 고정비가 먼저 들어온 상태라, 물량이 늘면 추가 투자 없이 이익률이 빠르게 오를 수 있는 구조예요(영업레버리지).':''}`;
      depHtml='<div class="an-ch" style="height:240px"><canvas data-k="d"></canvas></div>'}
    const body=card('co-an-pl','손익과 비용 구조 — 매출원가율 · 판관비율 · 판관비 큰 항목','매출총이익률과 판관비율의 차이가 영업이익률 · 출처: DART 연결 손익계산서, 연결재무제표 주석 「판매비와관리비」');
    body.innerHTML=`<p class="an-lead">${G&&S?`최근 5년 매출총이익률은 ${f0(G[0])}~${f0(G[1])}%, 판관비율은 ${f0(S[0])}~${f0(S[1])}%로, 둘 사이 차이가 영업이익률이에요. `:''}${Y[Y.length-1]}년 매출원가율은 ${pc(cg[cg.length-1])}, 판관비율은 ${pc(sa[sa.length-1])}, 영업이익률은 <b>${pc(om[om.length-1])}</b>예요.${(()=>{const v=cg.filter(fin);if(v.length<4)return '';const sw=Math.max(...v)-Math.min(...v);return sw>=8?` 매출원가율이 10년 동안 ${f0(sw)}%포인트 넘게 움직여, 원재료·운임 같은 원가 변수가 이익을 크게 흔드는 회사예요.`:sw<=3?' 매출원가율이 10년 내내 좁은 범위에 있어 원가 충격에 강한 편이에요.':''})()}${itemTxt}${rnd}${depTxt}</p>
      <div class="an-2c"><div><div class="an-ch"><canvas data-k="c"></canvas></div></div><div><div class="an-ch"><canvas data-k="s"></canvas></div></div></div>${depHtml}${tbl}
      <p class="an-cap">매출원가율 = 매출원가 ÷ 매출, 판관비율 = 판매비와관리비 ÷ 매출(연결) · 판관비 항목은 연결재무제표 주석${a.sga?'':'(10년치 수집 중이라 아직 없음)'} · ${srcLine(a)}</p>`;
    const K=COL();
    if(depHtml) chart('pld',body.querySelector('canvas[data-k="d"]'),{type:'bar',data:{labels:DY,datasets:[{label:'감가상각비(억원)',data:DY.map(y=>Math.round(A[y].dep/100)),backgroundColor:K[6]+'aa',_fmt:f0},{type:'line',label:'매출 대비(%)',data:DY.map(y=>+(A[y].dep/A[y].rev*100).toFixed(1)),borderColor:K[1],backgroundColor:K[1],yAxisID:'y2',pointRadius:3.5,_fmt:f1}]},options:{plugins:{title:{display:true,text:'감가상각비와 매출 대비 비율',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{grid:{color:LINE()},beginAtZero:true},y2:{position:'right',grid:{display:false},beginAtZero:true}}}});
    chart('plc',body.querySelector('canvas[data-k="c"]'),{type:'line',data:{labels:Y,datasets:[{label:'매출원가율',data:cg.map(v=>fin(v)?+v.toFixed(1):null),borderColor:K[0],backgroundColor:K[0],pointRadius:4,borderWidth:2.2,_fmt:f1},{label:'영업이익률',data:om.map(v=>fin(v)?+v.toFixed(1):null),borderColor:K[2],backgroundColor:K[2],pointRadius:3,borderWidth:1.6,yAxisID:'y2',_fmt:f1}]},
      options:{plugins:{title:{display:true,text:'매출원가율 · 영업이익률(오른쪽) (%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>v+'%'},grid:{color:LINE()}},y2:{position:'right',ticks:{callback:v=>v+'%'},grid:{display:false}}}}});
    chart('pls',body.querySelector('canvas[data-k="s"]'),{type:'line',data:{labels:Y,datasets:[{label:'판관비율',data:sa.map(v=>fin(v)?+v.toFixed(1):null),borderColor:K[1],backgroundColor:K[1],pointRadius:4,borderWidth:2.2,_fmt:f1}]},
      options:{plugins:{legend:{display:false},title:{display:true,text:'판관비율(%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>v+'%'},grid:{color:LINE()}}}}});
  }

  // ---------- 5) 과거 비슷한 국면
  function analog(code,d){
    const Q=d.quarterly||{};
    const ks=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)&&fin(Q[k].rev)&&Q[k].rev>0&&fin(Q[k].op)).sort();
    if(ks.length<16){hide('co-an-ana');return}
    const m=ks.map(k=>Q[k].op/Q[k].rev*100);
    const n=m.length, now=m[n-1];
    // 지금: 최근 6분기 고점 대비 하락폭
    let pk=n-1;for(let i=Math.max(0,n-7);i<n;i++)if(m[i]>m[pk])pk=i;
    const drop=m[pk]-now;
    if(!(drop>=2||(m[pk]>0&&drop/m[pk]>=0.35))||pk===n-1){hide('co-an-ana');return}
    // 과거: 고점 → (6분기 안) 저점 하락이 지금 하락폭의 60% 이상인 국면
    const eps=[];
    for(let i=0;i<pk-6;i++){
      let lo=i;for(let j=i+1;j<=Math.min(i+6,pk-1);j++)if(m[j]<m[lo])lo=j;
      const dd=m[i]-m[lo];
      const isPk=m[i]>=Math.max(...m.slice(Math.max(0,i-2),i+3));
      if(isPk&&lo>i&&dd>=drop*0.6){
        let rec=null;for(let j=lo+1;j<Math.min(n,lo+13);j++)if(m[j]>=m[i]-0.3*dd){rec=j;break}
        eps.push({i,lo,dd,rec});i=lo;
      }
    }
    if(!eps.length){hide('co-an-ana');return}
    const e=eps.sort((x,z)=>Math.abs(x.dd-drop)-Math.abs(z.dd-drop))[0];
    const L=Math.max(n-pk, (e.rec?e.rec-e.i:Math.min(n-e.i,12)))+1;
    const lab=Array.from({length:Math.min(L,14)},(_,i)=>i===0?'고점':i+'분기 뒤');
    const past=lab.map((_,i)=>e.i+i<n?+m[e.i+i].toFixed(1):null), cur=lab.map((_,i)=>pk+i<n?+m[pk+i].toFixed(1):null);
    const body=card('co-an-ana','과거 비슷한 국면과 비교 — 분기 영업이익률 경로','지금처럼 이익률이 꺾였던 과거에 회복까지 얼마나 걸렸나 · 출처: DART 분기 실적(연결)');
    const recTxt=e.rec?`바닥(${ks[e.lo]}, ${f1(m[e.lo])}%)에서 고점 수준의 70%를 되찾기까지 ${e.rec-e.lo}분기, 고점부터 따지면 ${e.rec-e.i}분기가 걸렸어요.`:`그때는 12분기 안에 고점 수준을 되찾지 못했어요.`;
    body.innerHTML=`<p class="an-lead">분기 영업이익률이 ${ks[pk]} ${f1(m[pk])}%에서 ${ks[n-1]} <b>${f1(now)}%</b>로 ${f1(drop)}%포인트 내려왔어요. 가장 비슷했던 과거는 ${ks[e.i]}(${f1(m[e.i])}%)부터 ${ks[e.lo]}(${f1(m[e.lo])}%)까지 ${f1(e.dd)}%포인트 빠진 국면이에요. ${recTxt} 이번에도 같은 속도로 회복한다고 단정할 수는 없어요. 그때 회복을 이끈 원인(원가 하락, 판가 인상, 환율)이 지금도 작동하는지 확인해야 해요.</p>
      <div class="an-ch"><canvas></canvas></div><p class="an-cap">x축 = 이익률 고점 이후 경과 분기 · 영업이익률 = 분기 영업이익 ÷ 분기 매출</p>`;
    const K=COL();
    chart('ana',body.querySelector('canvas'),{type:'line',data:{labels:lab,datasets:[{label:`과거 ${ks[e.i]}~`,data:past,borderColor:K[7],backgroundColor:K[7],pointRadius:3.5,borderDash:[5,4],borderWidth:2,_fmt:f1},{label:`지금 ${ks[pk]}~`,data:cur,borderColor:K[1],backgroundColor:K[1],pointRadius:4,borderWidth:2.6,_fmt:f1}]},
      options:{plugins:{title:{display:true,text:'분기 영업이익률(%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:v=>v+'%'},grid:{color:LINE()}}}}});
  }

  // ---------- 6) 원재료 가격(회사가 실제로 산 값)
  function rawPrice(code,a){
    const R=a.rawprice; if(!R){hide('co-an-raw');return}
    const items=Object.keys(R.series).filter(n=>yrs(R.series[n]).length>=3&&!/합\s*계|^수\s*입$|^국\s*내$/.test(n)).slice(0,6);
    if(!items.length){hide('co-an-raw');return}
    const Y=[...new Set(items.flatMap(n=>yrs(R.series[n])))].sort().slice(-10);
    const ch=items.map(n=>{const ys=yrs(R.series[n]);const a0=R.series[n][ys[0]],a1=R.series[n][ys[ys.length-1]];return {n,a0,a1,y0:ys[0],y1:ys[ys.length-1],g:a0?(a1/a0-1)*100:null}}).sort((x,z)=>Math.abs(z.g||0)-Math.abs(x.g||0));
    const body=card('co-an-raw','회사가 산 원재료 가격 — 사업보고서 기준','국제 시세가 아니라 회사가 실제로 사들인 단가 · 출처: 사업보고서 「주요 원재료 가격변동추이」');
    body.innerHTML=`<p class="an-lead">${ch.map(x=>`${JS(esc(x.n),'은/는')} ${x.y0}년 ${f0(x.a0)}에서 ${x.y1}년 ${JS(f0(x.a1),'으로/로')} ${sg(x.g,0)}`).join(', ')}(${esc(R.unit||'')}) 움직였어요. 가장 크게 움직인 ${JS(esc(ch[0].n),'이/가')} 원가에 3~4개월 시차로 들어오는지, 위의 '원가 지표' 카드의 국제 시세와 함께 보세요.</p>
      <div class="an-ch"><canvas></canvas></div><p class="an-cap">첫 해 = 100 · 단위 ${esc(R.unit||'-')} · ${srcLine(a)}</p>`;
    const K=COL();
    chart('raw',body.querySelector('canvas'),{type:'line',data:{labels:Y,datasets:items.map((n,i)=>{const ys=yrs(R.series[n]);const b=R.series[n][ys[0]];return {label:n,data:Y.map(y=>fin(R.series[n][y])&&b?+(R.series[n][y]/b*100).toFixed(0):null),borderColor:K[i],backgroundColor:K[i],pointRadius:3.5,spanGaps:true,_fmt:v=>f0(v)}})},
      options:{plugins:{title:{display:true,text:'원재료 매입 단가(첫 해 = 100)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{grid:{color:LINE()}}}}});
  }

  // ---------- 7) IR 자료 그림
  function irFigs(code,W){
    const its=(W&&W.companies&&W.companies[code])||[];
    const top=its.find(i=>i.figs&&i.figs.length);
    if(!top){hide('co-an-ir');return}
    const q=(()=>{const m=(top.title||'').match(/(20\d\d)\s*년?\s*([1-4])\s*(Q|분기)/i);return m?`${m[1]}년 ${m[2]}분기 `:''})();
    const nm=($('#co-name')&&$('#co-name').textContent||'').trim().split(/\s/)[0]||'회사';
    const body=card('co-an-ir','IR 자료로 보는 회사 — '+esc(top.date)+' '+esc(top.title||''),'회사가 직접 밝힌 그림을 본문 옆에 · 주제별로 가장 맞는 쪽을 자동으로 골랐어요 · 원문: IRGO');
    body.innerHTML=top.figs.map(f=>`<div class="an-ir"><div><img loading="lazy" src="${esc(f.img)}" alt="${esc(f.title||f.topic)}"><p class="an-cap">${esc(f.title||f.topic)}. 자료: ${esc(nm)} ${q}IR 자료 ${f.p}쪽 (${esc(top.date)}).</p></div>
      <div><h4><span class="an-tag">${esc(f.topic)}</span>${esc(f.title||'')}</h4><p>${esc(f.topic)}에 대해 회사가 IR에서 밝힌 내용이에요. 그림 속 숫자를 위의 실적·원가 카드와 대조해 보세요.</p>
      <p><a href="${esc(top.pdf)}#page=${f.p}" target="_blank" rel="noopener">IR 원문 ${f.p}쪽 열기 ↗</a></p></div></div>`).join('');
  }

  // ---------- 8) 경쟁 구도와 이익률 격차(넥센 리포트 12~17쪽): 사업보고서 시장점유율 표 + 동종사 이익률 격차의 원인별 비교
  const IND=(()=>{const m=location.pathname.match(/\/([a-z0-9]+)\/(?:index\.html)?$/);return m?m[1]:'cosmetics'})();
  async function compete(code,a,d){
    const PG=await J(ROOT+'shared/peergap/'+IND+'.json?v='+H());
    const pairs=((PG&&PG.pairs)||[]).filter(p=>p.a===code||p.b===code).slice(0,2);
    const sh=a.share&&a.share.tables||[];
    if(!pairs.length&&!sh.length){hide('co-an-comp');return}
    const body=card('co-an-comp','경쟁 구도와 경쟁사 대비 이익률 — 왜 차이가 나나','시장점유율은 사업보고서가 밝힌 표 · 이익률 격차는 같은 업종 회사와 비용 구조·설비·가격·수출 비중을 나란히 놓고 원인을 찾아요');
    let h='';
    if(sh.length){
      h+=`<h4>시장점유율 (사업보고서 ${a.share.fy}년)</h4>`+sh.slice(0,3).map(t=>{const ys=t.years;return `<div style="overflow-x:auto"><table class="an-tbl"><tr><th>${esc(t.ctx&&!/^\d{4}/.test(t.ctx)?t.ctx:'구분')}</th>${ys.map(y=>`<th>${y}</th>`).join('')}</tr>${t.rows.map(([n,v])=>`<tr><td>${esc(n)}</td>${v.map(x=>`<td>${fin(x)?f1(x)+'%':'–'}</td>`).join('')}</tr>`).join('')}</table></div>${t.note?`<p class="an-cap">※ ${esc(t.note)}</p>`:''}`}).join('');
      const t0=sh[0],r0=t0.rows[0];if(r0&&r0[1].length>=2){const v=r0[1],o=t0.years[0]>t0.years[t0.years.length-1];const nw=o?v[0]:v[v.length-1],ol=o?v[v.length-1]:v[0];
        h=`<p class="an-lead">${esc(r0[0])} 점유율은 ${f1(ol)}%에서 ${f1(nw)}%로 ${nw>ol+0.3?'올라 경쟁에서 자리를 넓히고 있어요':nw<ol-0.3?'내려 경쟁사에 자리를 내주고 있어요':'거의 그대로예요'}. 점유율이 오르면서 이익률도 오르면 경쟁력, 점유율만 오르고 이익률이 내리면 가격을 깎아 산 점유율일 수 있어요.</p>`+h}
    }
    for(const p of pairs){
      const me=p.a===code, oc=me?p.b:p.a, mn=me?p.an:p.bn, on=me?p.bn:p.an;
      const [oa,od]=await Promise.all([J(RP+'anat/'+oc+'.json?v='+H()),J(RP+'c/'+oc+'.json')]);
      const ann=x=>{const A=x&&x.annual||{};const y=yrs(A).filter(k=>A[k].rev>0).pop();return y?{y,...A[y]}:null};
      const ex=(an)=>{if(!an||!an.sales)return null;const S=an.sales.series,k=Object.keys(S).find(n=>/수출|해외/.test(n));if(!k)return null;const y=yrs(S[k]).pop();const tot=Object.keys(S).filter(n=>!/합\s*계|총\s*계|^계$/.test(n)).reduce((t,n)=>t+(S[n][y]||0),0);return tot?S[k][y]/tot*100:null};
      const ut=an=>{if(!an||!an.util)return null;const y=Object.keys(an.util).sort().pop();return an.util[y].total};
      const rd=an=>{if(!an||!an.rnd)return null;const y=Object.keys(an.rnd.years).sort().pop();return an.rnd.years[y].ratio};
      const X=[{nm:mn,c:code,f:ann(d),an:a},{nm:on,c:oc,f:ann(od),an:oa}];
      const hi=p.a; // 이익률 높은 쪽
      const R=[
        ['매출 규모(최근 연도)',x=>x.f?x.f.rev/100:null,v=>eokT(v),'규모가 크면 고정비(공장·연구·광고)가 나뉘어 이익률이 높아져요'],
        ['매출총이익률',x=>x.f&&x.f.gp!=null?x.f.gp/x.f.rev*100:null,v=>pc(v),'제품 구성(고가 제품 비중)·판가·원가 경쟁력'],
        ['판관비율',x=>x.f&&x.f.sga!=null?x.f.sga/x.f.rev*100:null,v=>pc(v),'운반비·광고·수수료·인건비 부담, 판매 경로 차이'],
        ['영업이익률',x=>x.f&&x.f.op!=null?x.f.op/x.f.rev*100:null,v=>pc(v),''],
        ['유형자산 ÷ 매출',x=>x.f&&x.f.ppe?x.f.ppe/x.f.rev*100:null,v=>pc(v,0),'높으면 감가상각 부담이 크고 가동률에 이익이 크게 흔들려요'],
        ['연구개발비 ÷ 매출',x=>rd(x.an),v=>pc(v),'기술·브랜드에 쓰는 돈'],
        ['수출(해외) 비중',x=>ex(x.an),v=>pc(v,0),'환율·운임·관세에 노출된 정도, 해외 공장 위치'],
        ['평균 가동률',x=>ut(x.an),v=>pc(v),'공장이 얼마나 꽉 돌아가는지(고정비 흡수)'],
      ].map(([n,g,fm,why])=>({n,v:X.map(g),fm,why})).filter(r=>r.v.some(fin));
      const K={structural:'구조적 격차 — 오래 이어진 차이라 제품·고객·공장·규모 같은 바탕이 달라요',"structural+":'구조적 격차인데 이번 분기에 더 벌어졌어요',temporary:'이번 분기에 벌어진 일시적 격차일 가능성이 커요',mixed:'순위가 자주 바뀌어 일시적 요인이 커요'};
      const big=R.filter(r=>r.v.every(fin)&&r.n!=='영업이익률').map(r=>({...r,dlt:r.n.includes('규모')?Math.log(r.v[0]/r.v[1]):(r.v[0]-r.v[1])})).sort((x,z)=>Math.abs(z.dlt)-Math.abs(x.dlt));
      h+=`<h4>${esc(X[0].nm)} vs ${esc(X[1].nm)} — ${p.q} 영업이익률 격차 ${f1(p.gap)}%p</h4>
        <p class="an-lead"><b>${esc(K[p.kind]||'')}</b>. ${esc((p.text||[])[0]||'')} ${esc((p.text||[])[2]||'')}</p>
        <div style="overflow-x:auto"><table class="an-tbl"><tr><th>원인 후보</th><th>${esc(X[0].nm)}</th><th>${esc(X[1].nm)}</th><th>읽는 법</th></tr>${R.map(r=>`<tr><td>${r.n}</td>${r.v.map(v=>`<td>${fin(v)?r.fm(v):'–'}</td>`).join('')}<td class="an-why">${esc(r.why)}</td></tr>`).join('')}</table>
        <p class="an-cap">연간 수치는 각 사 최근 사업연도(${esc((X[0].f||{}).y||'')}·${esc((X[1].f||{}).y||'')}) · 격차 판정: 최근 12개 분기 영업이익률 비교(scripts/peergap.py) · 가동률·수출·연구개발비는 사업보고서. ${big.length?'두 회사 차이가 가장 큰 항목은 '+big.slice(0,2).map(r=>r.n).join('·')+'이에요.':''}</p>`;
    }
    body.innerHTML=h;
  }

  // ---------- 9) 고객 집중도(이엔에프 리포트 8쪽: '매출 10% 넘는 고객 세 곳, 상위 3곳이 매출의 약 52%')
  function customers(code,a,d){
    let rows=[],ys=[],kind='';
    if(a.customers&&a.customers.rows&&a.customers.rows.length){const C=a.customers;ys=C.years;rows=C.rows.map(([n,v])=>[n,v]);kind=`사업보고서 「주요 매출처」(${C.fy}년)`}
    else if(a.custnote&&a.custnote.series){const S=a.custnote.series,m=toEok(a.custnote.unit),A=d.annual||{};if(m!=null){ys=[...new Set(Object.values(S).flatMap(o=>Object.keys(o)))].sort().reverse().slice(0,5);
      rows=Object.keys(S).map(n=>[n,ys.map(y=>{const v=S[n][y],r=A[y]&&A[y].rev;return fin(v)&&r?+(v*m/(r/100)*100).toFixed(1):null})]).filter(r=>r[1].some(fin));kind='연결재무제표 주석 「주요 고객에 대한 정보」(매출의 10% 이상 고객, 금액 ÷ 그해 연결 매출)'}}
    rows=rows.filter(r=>r[1].some(v=>fin(v)&&v<=100));
    if(!rows.length){hide('co-an-cust');return}
    const i0=0, top=rows.map(r=>r[1][i0]).filter(fin).sort((x,z)=>z-x);
    const t3=top.slice(0,3).reduce((s,v)=>s+v,0), n10=top.filter(v=>v>=10).length;
    const body=card('co-an-cust','고객 집중도 — 매출을 누구에게 기대나','고객 몇 곳이 매출의 얼마를 차지하는지 · 이름을 밝히지 않는 회사는 A사·B사로 적어요 · 출처: '+esc(kind));
    const lvl=t3>=60?'매우 높아요. 한 고객의 발주·단가 협상·내재화 결정이 실적을 크게 흔들 수 있어요':t3>=35?'높은 편이에요. 상위 고객의 증설·감산 일정이 곧 이 회사의 물량이에요':'낮은 편이라 특정 고객에 덜 휘둘려요';
    body.innerHTML=`<p class="an-lead">${ys[i0]}년 매출의 10% 넘는 고객이 <b>${n10}곳</b>이고, 상위 ${Math.min(3,top.length)}곳이 매출의 <b>${f1(t3)}%</b>를 차지해 집중도가 ${lvl}. 고객 비중이 커지면 가격 결정력은 약해지지만, 고객 공정에 한 번 들어가면 잘 바뀌지 않는 공급사 지위(전환 비용)의 증거이기도 해요.</p>
      <div style="overflow-x:auto"><table class="an-tbl"><thead><tr><th>고객</th>${ys.map(y=>`<th>${y}</th>`).join('')}</tr></thead><tbody>${rows.map(([n,v])=>`<tr><td>${esc(n)}</td>${v.map(x=>`<td>${fin(x)?f1(x)+'%':'–'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <p class="an-cap">${srcLine(a)}</p>`;
  }

  // ---------- 10) 해외 법인·종속기업 손익(이엔에프 리포트 8~9쪽: '미국 법인 손실이 한국 사업 영업이익의 약 19%')
  function subsidiaries(code,a,d){
    let rows=[],kind='',fy='';
    const A=d.annual||{};
    if(a.subs&&a.subs.items){const m=toEok(a.subs.unit);if(m!=null){fy=a.subs.fy;kind='연결재무제표 주석 「종속기업 요약재무정보」';
      rows=Object.entries(a.subs.items).map(([n,v])=>{const h=(a.subs.hist||{})[n]||{};const py=String(+fy-1),pu=toEok((a.subs.units||{})[py]||a.subs.unit);return {n,rev:fin(v.rev)?v.rev*m:null,ni:fin(v.ni)?v.ni*m:null,pni:h[py]&&fin(h[py].ni)&&pu!=null?h[py].ni*pu:null}})}}
    else if(a.api&&a.api.otrCprInvstmntSttus){fy=a.api.fy;kind='OpenDART 타법인출자현황(피투자회사 최근 사업연도 순손익)';
      const nm=v=>{const x=String(v==null?'':v).replace(/,/g,'').trim();if(!x||x==='-')return null;const n=parseFloat(x);return isFinite(n)?n:null};
      rows=a.api.otrCprInvstmntSttus.filter(r=>/종속|경영/.test(String(r.invstmnt_purps||''))).map(r=>({n:String(r.inv_prm||'').trim(),ni:nm(r.recent_bsns_year_fnnr_sttus_thstrm_ntpf),qr:nm(r.trmend_blce_qota_rt),assets:nm(r.recent_bsns_year_fnnr_sttus_tot_assets)})).filter(r=>r.n&&fin(r.ni)&&r.ni!==0&&!/합\s*계/.test(r.n)).map(r=>({...r,ni:r.ni/1e8}))}  // 원 → 억원(경영참여·종속 목적만)
    rows=rows.filter(r=>fin(r.ni)||fin(r.rev));
    if(!rows.length){hide('co-an-subs');return}
    rows.sort((x,z)=>Math.abs(z.ni||0)-Math.abs(x.ni||0));
    const op=A[fy]&&fin(A[fy].op)?A[fy].op/100:null;
    const loss=rows.filter(r=>fin(r.ni)&&r.ni<0), lsum=loss.reduce((s,r)=>s+r.ni,0);
    const body=card('co-an-subs','해외 법인·자회사 손익 — 어디서 벌고 어디서 잃나','본사 밖 법인의 매출·순손익 · 큰 적자 법인이 연결 이익을 얼마나 깎는지 · 출처: '+esc(kind));
    body.innerHTML=`<p class="an-lead">${fy}년 순손익이 가장 큰 법인은 ${rows.slice(0,3).map(r=>`${esc(r.n)}(${r.ni>=0?'+':''}${eokT(r.ni)})`).join(', ')}이에요.${loss.length?` 적자 법인 ${loss.length}곳의 손실 합계는 ${eokT(-lsum)}${op&&op>0?`${JS(eokT(-lsum),'으로/로').slice(eokT(-lsum).length)} 그해 연결 영업이익(${eokT(op)})의 <b>${f0(-lsum/op*100)}%</b>에 해당해요. 이 적자가 줄면 그만큼 연결 이익이 늘어요`:''}.`:' 큰 적자 법인은 없어요.'}</p>
      <div style="overflow-x:auto"><table class="an-tbl"><thead><tr><th>법인</th>${rows.some(r=>fin(r.rev))?'<th>매출</th>':''}<th>순손익</th>${rows.some(r=>fin(r.pni))?'<th>전년 순손익</th>':''}${rows.some(r=>fin(r.qr))?'<th>지분율</th>':''}</tr></thead><tbody>${rows.slice(0,12).map(r=>`<tr><td>${esc(r.n)}</td>${rows.some(x=>fin(x.rev))?`<td>${fin(r.rev)?eokT(r.rev):'–'}</td>`:''}<td style="color:${r.ni<0?'var(--down)':'inherit'}">${fin(r.ni)?eokT(r.ni):'–'}</td>${rows.some(x=>fin(x.pni))?`<td>${fin(r.pni)?eokT(r.pni):'–'}</td>`:''}${rows.some(x=>fin(x.qr))?`<td>${fin(r.qr)?f1(r.qr)+'%':'–'}</td>`:''}</tr>`).join('')}</tbody></table></div>
      <p class="an-cap">순손익은 각 법인 기준(지분율 반영 전) · ${srcLine(a)}</p>`;
  }

  // ---------- 11) 대주주 계열 거래(이엔에프 리포트 4쪽: '계열사에서 1,180억원 매입 — 매출원가의 23%')
  function related(code,a,d){
    const R=a.related; if(!R||!R.items){hide('co-an-rel');return}
    const m=toEok(R.unit); const A=d.annual||{}; const y=String(R.fy); const f=A[y]||{};
    if(m==null){hide('co-an-rel');return}
    const it=Object.entries(R.items).map(([n,v])=>({n,s:fin(v.sale)?v.sale*m:0,b:fin(v.buy)?v.buy*m:0})).filter(x=>x.s||x.b).sort((x,z)=>(z.s+z.b)-(x.s+x.b));
    if(!it.length){hide('co-an-rel');return}
    const sb=it.reduce((t,x)=>t+x.b,0), ss=it.reduce((t,x)=>t+x.s,0), cogs=fin(f.cogs)?f.cogs/100:null, rev=fin(f.rev)?f.rev/100:null;
    const rb=cogs?sb/cogs*100:null, rs=rev?ss/rev*100:null;
    const body=card('co-an-rel','특수관계자(대주주 계열·관계사) 거래','계열사에서 사 오거나 계열사에 파는 비중 · 크면 거래 가격이 이익을 어느 쪽에 남기는지 지켜볼 부분 · 출처: 연결재무제표 주석 「특수관계자와의 거래」');
    body.innerHTML=`<p class="an-lead">${y}년 특수관계자에게서 산 금액은 ${eokT(sb)}${fin(rb)?`로 매출원가의 <b>${f0(rb)}%</b>`:''}, 판 금액은 ${eokT(ss)}${fin(rs)?`로 매출의 <b>${f0(rs)}%</b>`:''}예요. ${(rb||0)>=15||(rs||0)>=15?'비중이 커서 사업상 이유(원료 조달·판매망)와 거래 가격이 공정한지가 중요해요. 연결 대상 자회사와의 거래는 연결에서 지워지지만 대주주 계열 거래는 그대로 남아요.':'비중이 크지 않아 실적에 주는 영향은 제한적이에요.'}</p>
      <div style="overflow-x:auto"><table class="an-tbl"><thead><tr><th>상대방</th><th>매출(판매)</th><th>매입(구입)</th></tr></thead><tbody>${it.slice(0,10).map(x=>`<tr><td>${esc(x.n)}</td><td>${x.s?eokT(x.s):'–'}</td><td>${x.b?eokT(x.b):'–'}</td></tr>`).join('')}</tbody></table></div>
      <p class="an-cap">${srcLine(a)}</p>`;
  }

  // ---------- 12) 빚의 만기(넥센 리포트 18쪽 '1년 내 만기', 이엔에프 16쪽 순차입금)
  function debtMat(code,a,d){
    const M=a.debtmat, api=a.api||{};
    let bond=(api.cprndNrdmpBlce||[]).find(r=>/합\s*계/.test(String(r.remndr_exprtn2||''))||/합\s*계/.test(String(r.remndr_exprtn1||'')))||null;
    // 신용등급: 사업보고서 '회사의 개요' 신용평가 표(평가일 | 대상 | 등급 | 평가회사)
    const ov=String((d.dart_sections||{}).overview||''); const rt={};
    for(const m of ov.matchAll(/(20\d\d)\.(\d\d)\.(\d\d)\s*\n?\s*\|\s*(회사채|기업어음|전자단기사채|단기사채|기업신용등급)[^|]*\|\s*([A-D][A-D+\-0-9]*)\s*\n?\s*\|\s*([가-힣A-Za-z]+)/g)){const k=m[4];const dt=m[1]+'.'+m[2]+'.'+m[3];if(!rt[k]||rt[k].dt<dt)rt[k]={dt,g:m[5],who:m[6]}}
    const rtTxt=Object.entries(rt).map(([k,v])=>`${k} ${v.g}(${v.who.replace(/신용평가|평가/,'')} ${v.dt})`).join(', ');
    const bs=d.bs_latest||{};
    if(!M&&!bond&&!rtTxt&&!fin(bs.debt)){hide('co-an-debt');return} const cash=fin(bs.cash)?(bs.cash+(bs.st_fin||0))/100:null;
    const nd=fin(bs.debt)&&cash!=null?bs.debt/100-cash:null;
    let h='',lead='';
    if(M){const m=toEok(M.unit);const tot=[...(M.rows.find(r=>/합\s*계|총\s*계/.test(r[0]))||M.rows.find(r=>/차입/.test(r[0]))||M.rows[0])];
      const i1=M.cols.findIndex(c=>/1년\s*(이내|미만|이하)|3개월|6개월/.test(c));
      const debtRows=M.rows.filter(r=>/차입|사채/.test(r[0])&&!/합\s*계|총\s*계/.test(r[0]));
      const nearOf=v=>M.cols.reduce((t,c,i)=>/1년\s*(이내|미만|이하)|3개월|6개월/.test(c)&&!/초과/.test(c)?t+(v[i]||0):t,0);
      const near=debtRows.length?debtRows.reduce((t,r)=>t+nearOf(r[1]),0):nearOf(tot[1]);
      if(debtRows.length) tot[0]='차입금·사채';
      if(m!=null&&near){lead=`${M.fy}년 말 1년 안에 갚아야 할 ${esc(tot[0])}${JS(esc(tot[0]),'은/는').slice(esc(tot[0]).length)} ${JS(eokT(near*m),'이에요/예요')}${cash?`. 지금 현금성자산 ${eokT(cash)}${cash>=near*m?'으로 충분히 갚을 수 있어요':'보다 많아 차환(새로 빌려 갚기)이 필요해요'}`:''}.`}
      h+=`<div style="overflow-x:auto"><table class="an-tbl"><thead><tr><th>구분</th>${M.cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${(M.rows.some(r=>/차입|사채/.test(r[0])&&!/합\s*계/.test(r[0]))?M.rows.filter(r=>/차입|사채|리스/.test(r[0])&&!/합\s*계|총\s*계/.test(r[0])):M.rows).map(([n,v])=>`<tr><td>${esc(n)}</td>${v.map(x=>`<td>${fin(x)&&m!=null?eokT(x*m):'–'}</td>`).join('')}</tr>`).join('')}</tbody></table></div><p class="an-cap">연결재무제표 주석(차입금 상환 계획·유동성 위험) · 단위 ${esc(M.unit)}를 억원으로 바꿈</p>`}
    if(bond&&!(String(bond.sm||'').replace(/[-,\s]/g,''))) bond=null;
    if(bond){const K=[['yy1_below','1년 이하'],['yy1_excess_yy2_below','1~2년'],['yy2_excess_yy3_below','2~3년'],['yy3_excess_yy4_below','3~4년'],['yy4_excess_yy5_below','4~5년'],['yy5_excess_yy10_below','5~10년'],['yy10_excess','10년 초과'],['sm','합계']];
      const nm=v=>{const x=String(v==null?'':v).replace(/,/g,'');const n=parseFloat(x);return isFinite(n)?n/1e8:null};
      h+=`<h4>회사채 미상환 잔액(잔여 만기별, 억원)</h4><div style="overflow-x:auto"><table class="an-tbl"><tr>${K.map(k=>`<th>${k[1]}</th>`).join('')}</tr><tr>${K.map(k=>`<td>${fin(nm(bond[k[0]]))?f0(nm(bond[k[0]])):'–'}</td>`).join('')}</tr></table></div><p class="an-cap">OpenDART 회사채 미상환 잔액(${esc(api.fy)}년 사업보고서)</p>`;
      if(!lead&&fin(nm(bond.yy1_below)))lead=`1년 안에 만기가 오는 회사채는 ${JS(eokT(nm(bond.yy1_below)),'이에요/예요')}${cash?`(현금성자산 ${eokT(cash)})`:''}.`}
    const body=card('co-an-debt','빚의 만기 — 언제 얼마를 갚아야 하나','만기가 1년 안에 몰려 있으면 금리가 오르거나 실적이 꺾일 때 부담이 커져요');
    const head=`${bs.period?bs.period+' 말 ':''}${fin(bs.debt)?`차입금 ${eokT(bs.debt/100)}, 현금성자산(단기금융 포함) ${eokT(cash)}${fin(nd)?`, 순차입금 <b>${nd>=0?eokT(nd):'없음(순현금 '+eokT(-nd)+')'}</b>`:''}. `:''}${rtTxt?`신용등급은 ${esc(rtTxt)}이에요. `:''}`;
    body.innerHTML=`<p class="an-lead">${head}${lead||(M||bond?'':'만기별 표는 10년치 주석 수집 뒤 보여요.')}</p>${h}<p class="an-cap">신용등급: 사업보고서 「회사의 개요 · 신용평가에 관한 사항」 · 차입금·현금: 최근 분기 재무상태표</p>`;
  }

  // ---------- 실행
  let cur=null, run=0;
  const IDS=['co-an-reg','co-an-pq','co-an-cap','co-an-pl','co-an-ana','co-an-raw','co-an-comp','co-an-cust','co-an-subs','co-an-rel','co-an-debt','co-an-ir'];
  async function render(code){
    const my=++run;
    const [a,d,W]=await Promise.all([J(RP+'anat/'+code+'.json?v='+H()),J(RP+'c/'+code+'.json'),J('data/ir_web.json?v='+H())]);
    if(my!==run) return;
    if(!d){IDS.forEach(hide);return}
    const A=a||{};
    const safe=(f,...x)=>{try{f(...x)}catch(e){console.warn('[anatomy]',f.name,e)}};
    safe(regions,code,A,d); safe(priceQty,code,A,d); safe(capacity,code,A); safe(costStruct,code,A,d); safe(analog,code,d); safe(rawPrice,code,A); safe(customers,code,A,d); safe(subsidiaries,code,A,d); safe(related,code,A,d); safe(debtMat,code,A,d); compete(code,A,d).catch(e=>console.warn('[anatomy] compete',e)); safe(irFigs,code,W);
  }
  function tick(){
    const sel=$('#co-select'); const code=sel&&sel.value; if(!code||!$('#co-detail')) return;
    if(code===cur&&document.getElementById('co-an-pl')) return;
    cur=code; render(code);
  }
  function start(){
    const det=$('#co-detail'); if(!det) return;
    const go=()=>{if(window.Chart) tick(); else setTimeout(go,300)};
    go();
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(()=>{cur=null;go()},250));
    new MutationObserver(()=>{if(!IDS.some(i=>document.getElementById(i))){cur=null;setTimeout(go,250)}}).observe(det,{childList:true});
    setInterval(()=>{const v=sel&&sel.value;if(v&&v!==cur&&window.Chart)tick()},1500);   // 값만 바꾸고 change를 안 쏘는 화면(화장품 첫 화면)
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
