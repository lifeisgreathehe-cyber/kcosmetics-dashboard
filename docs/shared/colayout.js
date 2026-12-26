/* 회사 화면 배치 — "실적이 최근 어떻게 변하고 있고, 지금이 투자 기회인가"를 먼저 보이게 (2026-12-25, 채진 12/6·12/8·12/14 요청 재실행)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 아무것도 추가할 필요 없음.
   1) 맨 위 '투자 판단 한눈에': 시가총액 · PER(현재 시총 ÷ 최근 4분기 순이익) · 실적 방향 · 기준 적정가와 괴리율 · 5년 기대수익률 · 배당 ·
      리뷰 판단과 최근 뉴스 3건, 그리고 아래 칸으로 바로 가는 단추.
   2) 카드 순서: 이름 → 투자 판단 한눈에 → 실적 한눈에 보기 → 연간 실적표 → 연간 추이(8칸) → 분기 실적표 → 분기 추이 → 실적이 오르내린 이유
      → 리뷰·뉴스 → 증권사 리포트 → (지주 NAV) → 내재가치 리포트 → 리포트식 추가 점검 → 동종 이익률 비교 → 배당 → 수주공시 → IR → 사업보고서 요약 → 원가 지표.
      (12/4 기준: 실적표가 내재가치 리포트보다 위. 11/29의 '내재가치 리포트 맨 위'는 12/4에 채진이 원치 않는다고 해서 따르지 않음)
   3) 리뷰 본문 오른쪽에 뉴스 해석을 나란히(가로 공간 낭비 줄이기).
   4) 열이 적은 표(리포트식 추가 점검·내재가치 리포트 안)는 표 폭을 내용만큼 줄이고 설명 문단을 표 오른쪽에.
   5) 연간·분기 실적표에 영업현금흐름 · CAPEX · FCF · 감가상각비 행(11/23 요청). 연간은 report/data/c/<코드>.json(OpenDART 현금흐름표),
      분기는 data/qcf.json(scripts/qcf.py, 분기·반기·사업보고서 누적값 차이). */
(function(){
  if(window.__coLayout) return; window.__coLayout=true;
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const ROOT=src.replace(/shared\/colayout\.js.*$/,'');
  const $=q=>document.querySelector(q);
  const C={};
  const J=u=>C[u]||(C[u]=fetch(u).then(r=>r.ok?r.json():null).catch(()=>null));
  const T=()=>Math.floor(Date.now()/6e5);
  const fin=x=>x!=null&&isFinite(x);
  const f0=n=>fin(n)?Math.round(n).toLocaleString('ko-KR'):'–';
  const eok=v=>{if(!fin(v))return '–';const e=v/100,a=Math.abs(e);return a>=10000?(e/10000).toLocaleString('ko-KR',{maximumFractionDigits:a>=100000?1:2})+'조':f0(e)+'억'};
  const sg=(x,d=1)=>fin(x)?(x>=0?'+':'')+x.toFixed(d)+'%':'–';
  const cl=x=>fin(x)?(x>=0?'up':'down'):'';
  const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const qn=k=>+k.slice(0,4)*4+(+k.slice(5)-1);

  const css=document.createElement('style');
  css.textContent=`
#co-sum h2{margin:0 0 2px}
.cs-v{border-left:4px solid var(--ink-3);border-radius:6px;padding:8px 12px;margin:8px 0 10px;background:var(--panel);font-size:14.5px;line-height:1.6}
.cs-v.pos{border-left-color:var(--up)}.cs-v.neg{border-left-color:var(--down)}.cs-v.mid{border-left-color:var(--s4,#c98500)}
.cs-v b{color:var(--ink)}.cs-v .chip{display:inline-block;font-size:11.5px;font-weight:600;padding:0 8px;border-radius:99px;border:1px solid currentColor;margin-right:6px;vertical-align:1px}
.cs-v.pos .chip{color:var(--up)}.cs-v.neg .chip{color:var(--down)}.cs-v.mid .chip{color:var(--s4,#c98500)}
.cs-k{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}
.cs-k .k{border:1px solid var(--line);border-radius:8px;padding:8px 10px;background:var(--panel);min-width:0}
.cs-k .l{font-size:11.5px;color:var(--ink-2)}
.cs-k .x{font-family:var(--font-mono,ui-monospace,monospace);font-size:19px;font-weight:500;color:var(--ink);margin:2px 0 1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cs-k .x small{font-size:12px;margin-left:4px}
.cs-k .s{font-size:11px;color:var(--ink-3);line-height:1.45}
.cs-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px 22px;margin-top:10px}
.cs-row h4{margin:0 0 4px;font-size:13px;color:var(--ink-2)}
.cs-row ul{margin:0;padding-left:0;list-style:none}.cs-row li{font-size:13px;line-height:1.55;margin:0 0 5px}
.cs-row .tone{font-size:11px;padding:0 6px;border-radius:99px;border:1px solid var(--line);margin-right:5px;white-space:nowrap}
.cs-row .tone.pos{color:var(--up);border-color:currentColor}.cs-row .tone.neg{color:var(--down);border-color:currentColor}
.cs-nav{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.cs-nav button{border:1px solid var(--line);border-radius:999px;padding:3px 11px;background:transparent;color:var(--ink-2);cursor:pointer;font-size:12.5px}
.cs-nav button:hover{background:var(--accent-soft);color:var(--ink)}
#cs-float{position:fixed;top:0;left:0;right:0;z-index:50;background:var(--panel);border-bottom:1px solid var(--line);box-shadow:0 2px 8px rgba(0,0,0,.08);padding:6px 16px;display:flex;align-items:center;gap:10px;transform:translateY(-110%);transition:transform .15s}
#cs-float.on{transform:none}
#cs-float .nm{font-weight:700;font-size:13.5px;white-space:nowrap;color:var(--ink)}
#cs-float .cs-nav{margin:0;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:thin;min-width:0}
#cs-float .cs-nav button{white-space:nowrap;flex:none}
#cs-float .cs-nav button.cur{background:var(--accent-soft);color:var(--ink);border-color:var(--accent)}
#co-detail > *{scroll-margin-top:56px}
#co-filter{flex-wrap:wrap}
@media(max-width:640px){#cs-float{padding:4px 8px;gap:6px}#cs-float .nm{display:none}#cs-float .cs-nav button{padding:2px 9px;font-size:12px}}
.cs-n{font-size:11px;color:var(--ink-3);margin:8px 0 0}
.rv2{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:8px 26px;align-items:start}
.rv2>div{min-width:0}.rv2 p{max-width:none!important}
.rv2>div:last-child{max-height:960px;overflow-y:auto;padding-right:6px;border-top:0}
.sbs{display:grid;grid-template-columns:fit-content(62%) minmax(260px,1fr);gap:6px 24px;align-items:start;margin:4px 0 10px}
.sbs>.sbs-t{min-width:0;overflow-x:auto}.sbs>.sbs-t table{width:auto!important;min-width:0}
.sbs>.sbs-t th,.sbs>.sbs-t td{padding-left:10px!important;padding-right:10px!important}
.sbs>.sbs-x>*:first-child{margin-top:0!important}.sbs>.sbs-x p{max-width:none!important}
tr.cfx td{background:rgba(127,127,127,.045)}
#t-annual td.gu,#t-quarter td.gu,#t-annual td.gu .up,#t-quarter td.gu .up{color:#d0312d}
#t-annual td.gd,#t-quarter td.gd,#t-annual td.gd .down,#t-quarter td.gd .down{color:#1c5fc4}
:root[data-theme="dark"] #t-annual td.gu,:root[data-theme="dark"] #t-quarter td.gu,:root[data-theme="dark"] #t-annual td.gu .up,:root[data-theme="dark"] #t-quarter td.gu .up{color:#ff7b72}
:root[data-theme="dark"] #t-annual td.gd,:root[data-theme="dark"] #t-quarter td.gd,:root[data-theme="dark"] #t-annual td.gd .down,:root[data-theme="dark"] #t-quarter td.gd .down{color:#79b8ff}
.yc-n{font-size:11px;color:var(--ink-3);margin:4px 0 0}
@media(max-width:1100px){.cs-k{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:900px){.rv2,.cs-row,.sbs{grid-template-columns:minmax(0,1fr)}}
@media(max-width:560px){.cs-k{grid-template-columns:repeat(2,minmax(0,1fr))}}`;
  document.head.appendChild(css);

  // ---------- 1) 카드 순서
  // 12/25 채진 요청: 사업보고서 요약 → IR 자료 분석 → 최근 4개 분기 리뷰 순서 (rs·an은 main에서 추가된 카드)
  const ORDER=['head','sum','op1','fc','at','al','qt','ql','rq','br','d7','biz','ir','rv','rs','bm','an','cfa','px','nav','val','dc','peer','pg','div','ord','who','other','ttm','cost'];
  function key(c,head){
    if(c===head) return 'head';
    const id=c.id, h2=c.querySelector('h2'), h=h2?h2.textContent.trim():'';
    if(id==='co-sum') return 'sum';
    if(id==='co-op1') return 'op1'; if(id==='co-rq') return 'rq'; if(id==='co-bm') return 'bm'; if(id==='co-cfa') return 'cfa';
    if(id&&id.startsWith('co-an-')) return 'an';   // anatomy.js(넥센타이어 리포트식 회사 해부)
    if(id==='co-px') return 'px'; if(id==='co-peer') return 'peer'; if(id==='co-who') return 'who';   // profile.js(한섬 리포트식 카드)
    if(id==='co-fc'||h.startsWith('실적 한눈에')) return 'fc';
    if(h.startsWith('연간 실적표')) return 'at';
    if(h.startsWith('연간 실적 추이')||/^연간 (매출액|영업이익)/.test(h)) return 'al';
    if(h.startsWith('분기 실적표')) return 'qt';
    if(h.includes('TTM 추이')) return 'ttm';
    if(/^최근 \d+개 분기 (실적 추이|매출액|영업이익)/.test(h)) return 'ql';
    if(id==='co-bridge') return 'br';
    if(id==='co-d7') return 'd7';   // deep7.js(7단계 심층 분석 탭, 12/26)
    if(id==='co-review') return 'rv';
    if(id==='co-research') return 'rs';   // research.js(증권사 리포트)
    if(id==='co-nav') return 'nav';
    if(id==='co-value') return 'val';
    if(id==='co-dc') return 'dc';
    if(id==='co-peergap') return 'pg';
    if(c.classList.contains('div-card')||h.startsWith('배당')) return 'div';
    if(id==='co-orders') return 'ord';
    if(id==='co-ir') return 'ir';
    if(id==='co-biz') return 'biz';
    if(id==='co-cost') return 'cost';
    return 'other';
  }
  function order(){
    const det=$('#co-detail'); if(!det) return;
    const kids=[...det.children]; if(kids.length<3) return;
    const head=kids.find(c=>c.querySelector('#co-name'))||kids[0];
    const ks=kids.map(c=>key(c,head));
    const want=kids.map((c,i)=>({c,k:ks[i],i})).sort((a,b)=>ORDER.indexOf(a.k)-ORDER.indexOf(b.k)||a.i-b.i).map(x=>x.c);
    if(want.every((c,i)=>c===kids[i])) return;
    want.forEach(c=>det.appendChild(c));
  }
  const cardOf=k=>{const det=$('#co-detail');if(!det)return null;const kids=[...det.children];const head=kids.find(c=>c.querySelector('#co-name'))||kids[0];return kids.find(c=>key(c,head)===k&&!c.hidden)||null};

  // ---------- 2) 투자 판단 한눈에
  let sumCode=null, sumSig='';
  function newsSig(){const r=$('#co-review');return r?(r.querySelectorAll('.nread > div, .newsread > li').length+'|'+((r.querySelector('h3')||{}).textContent||'')):''}
  async function summary(code){
    const det=$('#co-detail'); if(!det) return;
    let box=$('#co-sum');
    if(!box){box=document.createElement('div');box.className='card full';box.id='co-sum';det.appendChild(box);order();}
    const sig=code+'|'+newsSig();
    if(sumCode===code&&sumSig===sig) return;
    sumCode=code; sumSig=sig;
    const [V,CO,DV]=await Promise.all([J('data/valuation.json?v='+T()),J('data/companies.json?v='+T()),J('data/dividends.json?t='+Math.floor(Date.now()/3600e3))]);
    if(sumCode!==code) return;
    const v=(V&&V.companies&&V.companies[code])||{};
    const list=(CO&&(CO.companies||CO))||[];
    const c=(Array.isArray(list)?list.find(x=>x.code===code):list[code])||{};
    const Q=c.quarterly||{}, qk=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort();
    const l4=qk.slice(-4), p4=qk.slice(-8,-4);
    const consec=ks=>ks.length===4&&ks.every((k,i)=>!i||qn(k)===qn(ks[i-1])+1);
    const sum=(ks,m)=>{const xs=ks.map(k=>(Q[k]||{})[m]);return xs.every(fin)?xs.reduce((a,b)=>a+b,0):null};
    const T4={},P4={};['rev','op','ni'].forEach(m=>{T4[m]=consec(l4)?sum(l4,m):null;P4[m]=consec(p4)&&consec(l4)&&qn(p4[3])+1===qn(l4[0])?sum(p4,m):null});
    const g=(a,b)=>fin(a)&&fin(b)&&b!==0?(a-b)/Math.abs(b)*100:null;
    const gOp=g(T4.op,P4.op), gRev=g(T4.rev,P4.rev);
    const lq=qk[qk.length-1], pq=lq&&`${+lq.slice(0,4)-1}${lq.slice(4)}`, L=Q[lq]||{}, LP=Q[pq]||{};
    const qOp=g(L.op,LP.op), qRev=g(L.rev,LP.rev);
    const mc=v.mcap_eff||v.mcap;
    const ni4=fin(T4.ni)?T4.ni:(v.ttm&&v.ttm.ni), op4=fin(T4.op)?T4.op:(v.ttm&&v.ttm.op);
    const per=mc&&fin(ni4)?(ni4>0?mc/ni4:null):null, por=mc&&fin(op4)&&op4>0?mc/op4:null;
    const base=v.dcf&&v.dcf.scenarios&&v.dcf.scenarios.base;
    const up=base&&fin(base.upside)?base.upside:(v.alt&&fin(v.alt.upside)?v.alt.upside:null);
    const fair=base&&fin(base.per_share)?base.per_share:null;
    const er=window.ERC?(ERC.avg(v)!=null?ERC.avg(v):(ERC.dcf(v)!=null?ERC.dcf(v):ERC.lens(v))):null;
    // 배당수익률: 배당 카드와 같은 값(최근 사업연도 주당배당금 ÷ 현재가), 없으면 밸류에이션 값
    const dvc=DV&&DV.companies&&DV.companies[code], dys=dvc&&dvc.years?Object.keys(dvc.years).sort():[], dl=dys.length?dvc.years[dys[dys.length-1]]:null;
    // 배당 점검(dvc.warn: 현재가 기준이 이례적으로 높음)에 걸리면 공시 배당수익률을 쓴다(scripts/divadjust.py warn_yield)
    const dy=dvc&&dvc.warn&&dl&&fin(dl.yield)?dl.yield:dl&&fin(dl.dps)&&v.price>0?dl.dps/v.price*100:(fin(v.dividend_yield)?v.dividend_yield:(v.metrics&&fin(v.metrics.div_yield)?v.metrics.div_yield:null));
    const nc=v.dcf&&fin(v.dcf.net_cash_added)?v.dcf.net_cash_added:v.net_cash;
    // 실적 방향 · 가격 판정
    let dir='정체', dirT='mid';
    if(fin(T4.op)&&T4.op<=0) {dir=fin(P4.op)&&T4.op>P4.op?'적자 축소':'적자';dirT=fin(P4.op)&&T4.op>P4.op?'mid':'neg'}
    else if(fin(gOp)) {if(gOp>=5){dir='개선';dirT='pos'}else if(gOp<=-5){dir='악화';dirT='neg'}}
    let px='–', pxT='mid';
    if(fin(up)){if(up>=30){px='저평가';pxT='pos'}else if(up<=-10){px='고평가';pxT='neg'}else{px='적정 범위';pxT='mid'}}
    const M={
      'pos|pos':['기회 후보','이익이 늘고 있는데 주가는 적정가보다 크게 낮아요. 아래 원인 분해와 리뷰로 개선이 이어질지 확인해 보세요.','pos'],
      'pos|mid':['개선 일부 반영','이익이 늘고 있지만 주가가 이미 적정가 근처예요. 개선이 예상보다 클 때만 추가 상승 여지가 있어요.','mid'],
      'pos|neg':['개선이 가격에 반영됨','이익은 늘고 있지만 주가가 적정가보다 높아요. 기대가 앞서 있으니 다음 실적이 기대를 채우는지 보세요.','neg'],
      'neg|pos':['싸지만 이익 감소 중','적정가보다 싸 보이지만 이익이 줄고 있어요. 업황(사이클) 탓인지 경쟁력 문제인지가 핵심이에요. 아래 원인 분해를 보세요.','mid'],
      'neg|mid':['주의','이익이 줄고 있고 가격도 싸지 않아요. 이익 감소가 멈추는 신호를 먼저 확인하세요.','neg'],
      'neg|neg':['주의','이익이 줄고 있는데 주가는 적정가보다 높아요. 하락 위험이 큰 조합이에요.','neg'],
      'mid|pos':['가격 매력','이익은 제자리지만 주가가 적정가보다 크게 낮아요. 이익이 다시 늘기 시작하는 계기가 있는지 보세요.','pos'],
      'mid|mid':['관망','이익도 가격도 뚜렷한 방향이 없어요. 다음 실적의 방향을 보고 판단해도 늦지 않아요.','mid'],
      'mid|neg':['비싼 편','이익은 제자리인데 주가가 적정가보다 높아요.','neg']
    };
    const vk=(dirT==='pos'?'pos':dirT==='neg'?'neg':'mid')+'|'+pxT;
    const vd=fin(up)?M[vk]:[dir==='개선'?'실적 개선':dir==='악화'?'실적 악화':'판단 보류','적정가를 계산하지 못한 회사예요. 실적 방향과 아래 리포트를 함께 보세요.',dirT];
    const plan=v.lens&&v.lens.plan&&v.lens.plan.zone;
    const nm=(($('#co-select')||{}).selectedOptions||[])[0];
    const why=[`최근 4분기 영업이익 ${fin(T4.op)?eok(T4.op):'–'}${fin(gOp)?` (직전 4분기 대비 <span class="${cl(gOp)}">${sg(gOp)}</span>)`:''}`,
      lq&&fin(qOp)?`${lq} 영업이익 전년 같은 분기 대비 <span class="${cl(qOp)}">${sg(qOp)}</span>`:null,
      fin(up)?`기준 적정가 ${f0(fair)}원 대비 현재가 괴리 <span class="${cl(up)}">${sg(up)}</span>`:null,
      plan?`리포트식 점검: ${esc(plan)}`:null].filter(Boolean).join(' · ');
    const K=(l,x,s2,c2)=>`<div class="k"><div class="l">${l}</div><div class="x ${c2||''}">${x}</div><div class="s">${s2||''}</div></div>`;
    const tiles=[
      K('시가총액',mc?eok(mc):'–',v.price?`현재가 ${f0(v.price)}원${v.price_date?' · '+esc(String(v.price_date).slice(5,16)):''}`:''),
      K('PER · 최근 4분기',per?per.toFixed(1)+'배':(fin(ni4)&&ni4<=0?'적자':'–'),`시총 ÷ ${l4.length===4?l4[0]+'~'+l4[3]:'최근 4분기'} 순이익 ${eok(ni4)}${por?` · POR ${por.toFixed(1)}배`:''}`),
      K('실적 방향',`${dir}${fin(gOp)?`<small class="${cl(gOp)}">${sg(gOp,0)}</small>`:''}`,`영업이익 4분기 합 · 매출 ${sg(gRev)}${fin(qRev)?` · ${lq} 매출 YoY ${sg(qRev)}`:''}`,dirT==='pos'?'up':dirT==='neg'?'down':''),
      K('괴리율 · 기준 적정가',fin(up)?sg(up):'–',fair?`적정가 ${f0(fair)}원 · ${px}`:(v.alt?'대체 적정가':'계산 보류'),cl(up)),
      K('5년 연 기대수익률',fin(er)?sg(er):'–',fin(er)?'리포트·점검 평균(회사 표와 같은 값)':''),
      K('배당수익률 · 순현금',fin(dy)?dy.toFixed(2)+'%':'–',fin(nc)&&mc?`순현금 ${eok(nc)} (시총의 ${Math.round(nc/mc*100)}%)`:'')
    ].join('');
    // 리뷰·뉴스(화면의 리뷰 카드에서 읽음)
    const rv=$('#co-review');
    const tone=rv&&rv.querySelector('h3 .tone'), head3=rv&&rv.querySelector('h3');
    const rvHead=head3?head3.textContent.replace(tone?tone.textContent:'','').trim():'';
    const items=rv?[...rv.querySelectorAll('.nread > div, .newsread > li')].slice(0,3).map(d=>{const a=d.querySelector('.nt a, a'), t=d.querySelector('.tone'), dt=d.querySelector('.nh .sub, .sub');
      return a?`<li>${t?`<span class="tone ${[...t.classList].includes('pos')?'pos':[...t.classList].includes('neg')?'neg':''}">${esc(t.textContent)}</span>`:''}<a href="${esc(a.href)}" target="_blank" rel="noopener">${esc(a.textContent.trim())}</a> <span class="sub" style="font-size:11px">${esc(dt?dt.textContent.trim():'')}</span></li>`:''}).join(''):'';
    const jump=[['op1','한 장 요약'],['fc','실적 한눈에'],['at','실적표'],['al','연간 추이'],['br','오르내린 이유'],['rv','리뷰·뉴스'],['val','내재가치'],['dc','추가 점검'],['div','배당'],['bm','비즈니스 모델'],['cfa','현금·환원'],['px','20년 주가'],['peer','경쟁사 비교'],['who','어떤 회사'],['biz','사업 설명']].filter(([k])=>cardOf(k));
    box.innerHTML=`<h2>투자 판단 한눈에</h2><p class="sub">최근 실적이 어느 쪽으로 가고 있는지, 지금 가격이 적정가 대비 어디인지를 먼저 보여 줘요 · 자세한 근거는 아래 칸에 있어요</p>
      <div class="cs-v ${vd[2]}"><span class="chip">${esc(vd[0])}</span>${vd[1]}<br><span style="font-size:12.5px;color:var(--ink-2)">${why}</span></div>
      <div class="cs-k">${tiles}</div>
      ${rvHead||items?`<div class="cs-row"><div><h4>최근 4개 분기 리뷰 판단</h4><p style="margin:0;font-size:13.5px;line-height:1.6">${tone?`<span class="tone ${[...tone.classList].includes('pos')?'pos':[...tone.classList].includes('neg')?'neg':''}" style="font-size:11px;padding:0 6px;border-radius:99px;border:1px solid currentColor;margin-right:5px">${esc(tone.textContent)}</span>`:''}${esc(rvHead)}</p></div>
        <div><h4>최근 뉴스</h4><ul>${items||'<li class="sub">뉴스 해석을 불러오는 중이거나 없어요</li>'}</ul></div></div>`:''}
      <div class="cs-nav">${jump.map(([k,l])=>`<button data-k="${k}">${l} ↓</button>`).join('')}</div>
      <p class="cs-n">판정 기준: 실적 방향 = 최근 4분기 합 영업이익이 직전 4분기 대비 +5% 이상 개선 · −5% 이하 악화 · 가격 = 기준 적정가 괴리율 +30% 이상 저평가 · −10% 이하 고평가. 판단 보조용이며 매수·매도 추천이 아니에요.</p>`;
    box.querySelectorAll('.cs-nav button').forEach(b=>b.onclick=()=>{const c2=cardOf(b.dataset.k);if(c2)c2.scrollIntoView({behavior:'smooth',block:'start'})});
    floatNav(box, nm?nm.textContent:'');
  }

  // ---------- 2-1) 바로가기 줄을 화면 위에 고정(12/26 채진 요청): 원래 줄이 화면 밖으로 올라가면 맨 위에 같은 줄을 띄운다
  let fl=null, flKeys=[];
  function floatNav(box,name){
    const src=box.querySelector('.cs-nav'); if(!src) return;
    if(!fl){fl=document.createElement('div');fl.id='cs-float';fl.setAttribute('role','navigation');fl.setAttribute('aria-label','회사 화면 바로가기');document.body.appendChild(fl);
      let raf=0;window.addEventListener('scroll',()=>{if(!raf)raf=requestAnimationFrame(()=>{raf=0;flUpdate()})},{passive:true});window.addEventListener('resize',flUpdate);}
    fl.innerHTML=`<span class="nm">${esc(name)}</span><div class="cs-nav">${src.innerHTML}</div>`;
    flKeys=[...fl.querySelectorAll('button')].map(b=>b.dataset.k);
    fl.querySelectorAll('button').forEach(b=>b.onclick=()=>{const c2=cardOf(b.dataset.k);if(c2)c2.scrollIntoView({behavior:'smooth',block:'start'})});
    flUpdate();
  }
  function flUpdate(){
    if(!fl) return;
    const src=$('#co-sum .cs-nav'), det=$('#co-detail');
    const vis=src&&det&&det.offsetParent!==null&&!det.closest('[hidden]');
    const on=!!vis&&src.getBoundingClientRect().bottom<0&&det.getBoundingClientRect().bottom>120;
    fl.classList.toggle('on',on);
    if(!on) return;
    let cur=null;
    flKeys.forEach(k=>{const c=cardOf(k);if(c&&c.getBoundingClientRect().top<=90)cur=k});
    fl.querySelectorAll('button').forEach(b=>{const a=b.dataset.k===cur;if(a!==b.classList.contains('cur')){b.classList.toggle('cur',a);if(a){const nv=b.parentElement;nv.scrollLeft=Math.max(0,b.offsetLeft-nv.offsetLeft-nv.clientWidth/3)}}});
  }

  // ---------- 3) 리뷰 본문 | 뉴스
  function reviewSplit(){
    const r=$('#co-review'); if(!r||r.querySelector(':scope > .rv2')) return;
    const nr=r.querySelector(':scope > .nread, :scope > ul.newsread, :scope > .newsread'); if(!nr) return;
    let start=nr.previousElementSibling; if(!start||start.tagName!=='H4') start=nr;
    const kids=[...r.children], i0=kids.indexOf(start);
    const h3=r.querySelector(':scope > h3'), i1=h3?kids.indexOf(h3):-1;
    if(i0<=0) return;
    const srcP=kids.filter(k=>k.classList.contains('src')&&kids.indexOf(k)>i0);
    const left=kids.slice(i1>=0?i1:2,i0), right=kids.slice(i0).filter(k=>!srcP.includes(k));
    if(!left.length) return;
    const g=document.createElement('div');g.className='rv2';
    const L=document.createElement('div'), R=document.createElement('div');
    left.forEach(k=>L.appendChild(k)); right.forEach(k=>R.appendChild(k));
    g.append(L,R);
    if(srcP[0]) r.insertBefore(g,srcP[0]); else r.appendChild(g);
  }

  // ---------- 4) 열이 적은 표 + 오른쪽 설명
  function sideBySide(card){
    if(!card) return;
    card.querySelectorAll('table').forEach(t=>{
      if(t.closest('.sbs,.rv2,.ml-grid,.fc-tbl,.dv-g,details,.biz-card,.sjs-card')) return;
      const cols=(t.tHead&&t.tHead.rows[0]?t.tHead.rows[0].cells.length:(t.rows[0]?t.rows[0].cells.length:0));
      if(cols<2||cols>5) return;
      let wrap=t; while(wrap.parentElement&&wrap.parentElement!==card&&wrap.parentElement.children.length===1) wrap=wrap.parentElement;
      if(wrap.parentElement!==card&&!wrap.parentElement) return;
      const par=wrap.parentElement;
      // 바로 앞 문단(표를 소개하는 설명)과 바로 뒤 설명들
      const txt=[];
      let p=wrap.previousElementSibling;
      if(p&&p.tagName==='P'&&!p.querySelector('table')) txt.push(p);
      let n=wrap.nextElementSibling;
      const isT=e=>e&&(e.tagName==='TABLE'||(e.tagName!=='P'&&e.querySelector&&e.querySelector('table')));
      while(n&&n.tagName==='P'&&!n.querySelector('table')&&txt.length<4&&!isT(n.nextElementSibling)){txt.push(n);n=n.nextElementSibling}
      if(!txt.length) return;
      const g=document.createElement('div');g.className='sbs';
      const a=document.createElement('div');a.className='sbs-t';
      const b=document.createElement('div');b.className='sbs-x';
      par.insertBefore(g,wrap);
      a.appendChild(wrap); txt.forEach(x=>b.appendChild(x)); g.append(a,b);
    });
  }

  // ---------- 5) 실적표에 현금흐름 행
  async function cfRows(code){
    const at=$('#t-annual table'), qt=$('#t-quarter table');
    const need=(at&&at.dataset.cf!==code)||(qt&&qt.dataset.cf!==code);
    if(!need) return;
    const [d,qc]=await Promise.all([J(ROOT+'report/data/c/'+code+'.json'),J('data/qcf.json?v='+Math.floor(Date.now()/36e5))]);
    const sel=$('#co-select'); if(!sel||sel.value!==code) return;
    const QC=qc&&qc.companies&&qc.companies[code];
    const lab=(a,b)=>`<td style="font-size:12.5px">${a}${b?`<br><span style="font-size:10.5px;color:var(--ink-3)">${b}</span>`:''}</td>`;
    const cell=(x,extra)=>`<td class="num"${extra||''}>${fin(x)?f0(x/100):'–'}</td>`;
    const add=(t,colKey,get,ttmGet)=>{
      if(!t||t.dataset.cf===code) return;
      t.dataset.cf=code;
      t.querySelectorAll('tr.cfx').forEach(r=>r.remove());
      const hr=t.tHead&&t.tHead.rows[0]; if(!hr) return;
      const hs=[...hr.cells].slice(1).map(th=>(th.firstChild&&th.firstChild.textContent||th.textContent).trim());
      const ttmIdx=hs.findIndex(h=>h.startsWith('최근 4분기'));
      const M=[['ocf','영업현금흐름',''],['capex','CAPEX','유형자산 취득'],['fcf','FCF','영업현금흐름 − CAPEX'],['dep','감가상각비','현금흐름표 기준']];
      const val=(k,m)=>{const r=get(k);if(!r)return null;if(m==='fcf')return fin(r.ocf)&&fin(r.capex)?r.ocf-r.capex:null;if(m==='dep')return fin(r.dep)?r.dep+(fin(r.amort)?r.amort:0):null;return r[m]};
      const any=M.some(([m])=>hs.some((h,i)=>i!==ttmIdx&&fin(val(h,m))));
      const body=t.tBodies[0]; if(!body) return;
      if(!any){
        if(colKey==='q') body.insertAdjacentHTML('beforeend',`<tr class="cfx">${lab('현금흐름','분기 자료 수집 중')}<td class="num" colspan="${hs.length}" style="text-align:left;color:var(--ink-3);font-size:12px">분기 영업현금흐름·CAPEX·FCF·감가상각비는 OpenDART 자동 수집(scripts/qcf.py)이 이 회사를 마치면 채워져요.</td></tr>`);
        return;
      }
      M.forEach(([m,l,sub])=>{
        const tds=hs.map((h,i)=>{
          if(i===ttmIdx){const x=ttmGet?ttmGet(m):null;return x?`<td class="num" style="background:var(--bg-2,rgba(0,0,0,.03))" title="${esc(x.t)}">${f0(x.v/100)}${x.s?`<br><span style="font-size:10px;color:var(--ink-3)">${esc(x.s)}</span>`:''}</td>`:'<td class="num" style="background:var(--bg-2,rgba(0,0,0,.03))">–</td>'}
          const x=val(h,m);return cell(x,fin(x)&&x<0?' style="color:var(--down)"':'');
        }).join('');
        body.insertAdjacentHTML('beforeend',`<tr class="cfx">${lab(l,sub)}${tds}</tr>`);
      });
    };
    const A=(d&&d.annual)||{};
    const Qk=QC?Object.keys(QC).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort():[];
    const ttmA=m=>{
      if(Qk.length>=4){const l4=Qk.slice(-4);if(l4.every((k,i)=>!i||qn(k)===qn(l4[i-1])+1)){
        const v=l4.map(k=>{const r=QC[k]||{};return m==='fcf'?(fin(r.ocf)&&fin(r.capex)?r.ocf-r.capex:null):r[m]});
        if(v.every(fin))return {v:v.reduce((a,b)=>a+b,0),t:`${l4[0]}~${l4[3]} 4개 분기 합`}}}
      const L=d&&d.latest;if(!L)return null;
      const x=m==='fcf'?(fin(L.ocf)&&fin(L.capex)?L.ocf-L.capex:null):m==='dep'?(fin(L.dep)?L.dep+(fin(L.amort)?L.amort:0):null):L[m];
      if(!fin(x))return null;const q=+String(L.period||'').slice(-1);
      return {v:x,s:q?`${String(L.period).slice(2,4)}년 1~${q}Q 누적`:'',t:'4개 분기 합 대신 올해 누적값(분기 현금흐름 수집 전)'};
    };
    add(at,'a',y=>A[y],ttmA);
    add(qt,'q',k=>QC&&QC[k],null);
  }

  // ---------- 6) 매출·이익 증감 색(12/25 채진 요청): 전년(분기는 전년 같은 분기)보다 늘면 붉은색, 줄면 파란색
  function growthColor(){
    ['#t-annual','#t-quarter'].forEach(sel=>{
      const w=$(sel), t=w&&w.querySelector('table'); if(!t||!t.tBodies[0]) return;
      [...t.tBodies[0].rows].forEach(r=>{
        const lab=(r.cells[0]&&r.cells[0].textContent||'').trim();
        if(!/^(매출액|매출총이익|영업이익|영업수익|.*순이익)$/.test(lab)) return;
        [...r.cells].slice(1).forEach(td=>{
          if(td.dataset.yc) return; td.dataset.yc='1';
          const u=td.querySelector('.up'), d=td.querySelector('.down');
          if(u&&!d) td.classList.add('gu'); else if(d&&!u) td.classList.add('gd');
        });
      });
      if(!w.querySelector('.yc-n')) w.insertAdjacentHTML('beforeend','<p class="yc-n">붉은색 = '+(sel==='#t-annual'?'전년':'전년 같은 분기')+'보다 증가 · 파란색 = 감소 (매출액·매출총이익·영업이익·순이익)</p>');
    });
  }

  // ---------- 실행
  let busy=false;
  function tick(){
    if(busy) return; busy=true;
    try{
      const sel=$('#co-select'), code=sel&&sel.value;
      order();
      reviewSplit();
      sideBySide($('#co-dc')); sideBySide($('#co-value'));
      growthColor();
      if(code){summary(code); cfRows(code);}
      order();
    }finally{setTimeout(()=>{busy=false},0)}
  }
  let tm=null;
  function start(){
    const det=$('#co-detail'); if(!det) return;
    tick();
    new MutationObserver(()=>{clearTimeout(tm);tm=setTimeout(tick,120)}).observe(det,{subtree:true,childList:true});
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>{clearTimeout(tm);tm=setTimeout(tick,150)});
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
