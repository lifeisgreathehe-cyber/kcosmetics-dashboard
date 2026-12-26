/* 회사 분석 화면: 최근 사업연도 배당수익률 + 최근 10개년 주당배당금(보통주).
   데이터: 같은 대시보드의 data/dividends.json (scripts/dividends.py, OpenDART '배당에 관한 사항').
   배당수익률은 두 가지를 보여 준다.
     - 공시 기준: 회사가 사업보고서에 적은 현금배당수익률(배당기준일 전 일정 기간 평균주가 기준)
     - 현재가 기준: 최근 사업연도 주당배당금 ÷ 지금 주가 (지금 사면 받는 배당률에 가까운 값)
   사용: Dividend.render(annualTableEl, code, {price: 현재가})
   연간 실적표 카드 바로 아래에 카드를 하나 끼워 넣는다(이미 있으면 내용만 바꾼다). */
(function(){
  let P=null, DATA=null;
  function load(){
    if(!P)P=fetch('data/dividends.json?t='+Math.floor(Date.now()/3600e3)).then(r=>r.ok?r.json():null).catch(()=>null).then(j=>DATA=j);
    return P;
  }
  const f0=n=>n==null?'–':Math.round(n).toLocaleString('ko-KR');
  const f1=(n,d=2)=>n==null?'–':(+n).toFixed(d)+'%';
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

  function card(tbl){
    const host=tbl&&tbl.closest('.card');if(!host)return null;
    let el=host.parentNode.querySelector(':scope > .div-card');
    if(!el){el=document.createElement('div');el.className='card full div-card';host.after(el)}
    return el;
  }

  function body(d,o){
    const ys=Object.keys(d.years||{}).sort().slice(-10);
    if(!ys.length)return '<p class="sub">배당 공시 자료가 없어요.</p>';
    const Y=y=>d.years[y]||{};
    const last=ys[ys.length-1], L=Y(last);
    const price=o.price>0?o.price:null;
    const cur=price&&L.dps!=null?L.dps/price*100:null;
    const paid=ys.filter(y=>Y(y).dps>0||(Y(y).dps==null&&Y(y).total>0));
    // 주식수 변경 보정(scripts/divadjust.py)이 안 된 회사만: 액면분할·무상증자로 주당배당금이 1/5 아래로 떨어진 해는 '감액'이 아니라 분할로 보고, 증감률은 그 뒤부터 계산
    const split=d.adj_note?[]:ys.filter((y,i)=>i&&Y(y).dps>0&&Y(ys[i-1]).dps>0&&Y(y).dps<Y(ys[i-1]).dps*0.2);
    const ys2=split.length?ys.slice(ys.indexOf(split[split.length-1])):ys;
    const first=ys2.find(y=>Y(y).dps>0);
    const n=first?(+last-+first):0;
    const cagr=n>0&&L.dps>0?(Math.pow(L.dps/Y(first).dps,1/n)-1)*100:null;
    const kp=(l,v,s)=>`<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
    const kpis=`<div class="dv-k">${
      kp(`${last}년 배당수익률 (공시)`,f1(L.yield),L.dps>0?`주당 ${f0(L.dps)}원 · 회사가 사업보고서에 적은 값`:L.dps==null?(L.total>0?`배당금 총액 ${f0(L.total)}백만원 · 주당 금액은 아직 못 받았어요`:'공시 값을 못 받았어요'):'이 해에는 현금배당이 없었어요')}${
      kp('현재가 기준 배당수익률',cur==null?'–':(d.warn?'⚠ ':'')+f1(cur),price?`${last}년 주당배당금 ÷ 현재가 ${f0(price)}원${d.warn&&cur>15?' · <b style="color:var(--down)">이례적으로 높아요, 아래 점검 참고</b>':''}`:'현재가를 불러오지 못했어요')}${
      kp(`${ys.length}년간 배당`,`${paid.length}/${ys.length}년`,cagr!=null?`${first}→${last} 주당배당금 연평균 ${cagr>=0?'+':''}${cagr.toFixed(1)}%`:(paid.length?'증감률을 계산할 수 없어요':ys.every(y=>Y(y).dps==null)?'주당배당금 공시 값을 못 받았어요':`최근 ${ys.length}년 현금배당 없음`))}</div>`;
    // 막대: 주당배당금
    const mx=Math.max(...ys.map(y=>Y(y).dps||0),1);
    const bars=`<div style="display:flex;gap:6px;align-items:flex-end;height:170px;padding:6px 2px 0;border-bottom:1px solid var(--line)">${ys.map(y=>{
      const v=Y(y).dps, h=v>0?Math.max(4,v/mx*130):0;
      return `<div style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%">
        <div style="font:11px var(--font-mono);color:var(--ink-2);margin-bottom:4px;white-space:nowrap;writing-mode:horizontal-tb">${v==null?'–':v>0?f0(v)+'원':'무배당'}</div>
        <div title="${y}년 주당배당금 ${f0(v)}원" style="width:72%;max-width:56px;height:${h}px;background:${y===last?'var(--accent)':'var(--s1)'};border-radius:4px 4px 0 0;opacity:${y===last?1:.75}"></div></div>`}).join('')}</div>
      <div style="display:flex;gap:6px;padding:4px 2px 10px">${ys.map(y=>`<div style="flex:1;text-align:center;font-size:12px;color:var(--ink-3)">${y}</div>`).join('')}</div>`;
    const yoy=y=>{const i=ys.indexOf(y);if(i<1)return '–';const a=Y(y).dps,b=Y(ys[i-1]).dps;
      if(a==null||b==null)return '–';if(!b)return a>0?'재개':'–';const r=(a/b-1)*100;
      return `<span class="${r>0?'up':r<0?'down':''}">${r>0?'+':''}${r.toFixed(1)}%</span>`};
    // 연도를 세로로(열 5개) — 좁은 칸에도 10년이 한눈에 들어오게
    const table=`<div class="tbl"><table><thead><tr><th>연도</th><th>주당배당금(원)</th><th>전년 대비</th><th>수익률(공시)</th><th>배당성향</th><th>총액(억)</th></tr></thead><tbody>${
      ys.slice().reverse().map(y=>{const v=Y(y).dps,t=Y(y).total;const A=Y(y).adj;return `<tr><td>${y}</td><td class="num"${A?` title="공시 원래 금액 ${f0(Y(y).dps_raw)}원 ÷ ${A}(주식수 변경 보정)"`:''}>${v==null?'–':v>0?(Math.abs(v-Math.round(v))>0.001?(+v).toFixed(1):f0(v)):'0'}${A?'<sup style="color:var(--accent)">*</sup>':''}</td><td class="num">${split.includes(y)?'<span class="sub" title="주당배당금이 1/5 아래로 줄어 액면분할·무상증자로 봤어요">분할 추정</span>':yoy(y)}</td><td class="num">${f1(Y(y).yield)}</td><td class="num">${f1(Y(y).payout,1)}</td><td class="num">${t==null?'–':f0(t/100)}</td></tr>`}).join('')}</tbody></table></div>`;
    // 12/25 채진 요청(12/6): 산만하지 않게, 배당 현황을 한눈에 — 한 줄 판정 + [핵심 숫자 | 주당배당금 막대 | 표]를 한 줄에
    const cuts=ys.filter((y,i)=>i&&!split.includes(y)&&Y(y).dps!=null&&Y(ys[i-1]).dps>0&&Y(y).dps<Y(ys[i-1]).dps);
    const pay=L.payout;
    let verdict,tone;
    if(!paid.length){verdict=`최근 ${ys.length}년 동안 현금배당이 없었어요.`;tone='neu'}
    else if(paid.length===ys.length&&!cuts.length){verdict=`${ys.length}년 모두 배당했고 줄인 해가 없어요${split.length?`(${split.join('·')} 액면분할 추정 제외)`:''}${cagr!=null?` · 주당배당금 연평균 ${cagr>=0?'+':''}${cagr.toFixed(1)}%`:''}.`;tone='pos'}
    else if(paid.length===ys.length){verdict=`${ys.length}년 모두 배당했지만 줄인 해가 있어요(${cuts.join('·')}${split.length?` · ${split.join('·')}는 액면분할 추정이라 제외`:''}). 이익에 따라 배당이 오르내리는 회사예요.`;tone='mid'}
    else {verdict=`${ys.length}년 중 ${paid.length}년만 배당했어요${cuts.length?` · 줄인 해 ${cuts.join('·')}`:''}. 배당을 꾸준히 기대하긴 어려워요.`;tone='neg'}
    const extra=!paid.length?'':[cur!=null&&!d.warn?`지금 사면 배당수익률 약 <b>${f1(cur)}</b>`:null,pay!=null?`최근 배당성향 <b>${f1(pay,1)}</b>${pay>=60?'(이익 대부분을 배당, 늘릴 여력 적음)':pay<=20&&pay>0?'(늘릴 여력 있음)':''}`:null].filter(Boolean).join(' · ');
    const col={pos:'var(--up)',mid:'var(--s4,#c98500)',neg:'var(--down)',neu:'var(--ink-3)'}[tone];
    if(!document.getElementById('dv-css')){const st=document.createElement('style');st.id='dv-css';
      st.textContent='.dv-v{border-left:4px solid var(--ink-3);padding:6px 12px;margin:8px 0 12px;font-size:14px;line-height:1.6;background:var(--panel)}.dv-g{display:grid;grid-template-columns:minmax(190px,240px) minmax(0,1fr) minmax(0,1.25fr);gap:14px 22px;align-items:start}.dv-k{display:grid;gap:8px}.dv-k .kpi{padding:8px 10px}.dv-k .kpi .v{font-size:20px}.dv-g .tbl table{font-size:12px}.dv-g .tbl th,.dv-g .tbl td{padding:5px 6px}@media(max-width:1000px){.dv-g{grid-template-columns:minmax(0,1fr)}.dv-k{grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}}';
      document.head.appendChild(st);}
    const notes=(d.adj_note?`<div class="sub" style="margin:0 0 8px">* ${esc(d.adj_note)}. 배당금 총액·배당성향·공시 배당수익률은 주식수와 무관해 그대로예요. 표의 금액에 마우스를 올리면 공시 원래 금액이 보여요.</div>`:'')
      +(d.warn&&cur!=null?`<div style="border-left:4px solid var(--down);padding:6px 12px;margin:0 0 10px;font-size:13px;background:var(--panel)">⚠ 배당수익률 점검: ${esc(d.warn)}. 다른 화면(투자 판단 한눈에 등)은 이 경우 공시 배당수익률을 대신 써요.</div>`:'');
    return `<div class="dv-v" style="border-left-color:${col}">${verdict}${extra?`<br><span style="font-size:13px;color:var(--ink-2)">${extra}</span>`:''}</div>${notes}<div class="dv-g">${kpis}<div>${bars}</div>${table}</div>`;
  }

  async function render(tbl,code,o){
    o=o||{};
    const el=card(tbl);if(!el)return;
    el.dataset.code=code;
    if(!DATA){el.innerHTML='<h2>배당</h2><p class="sub">불러오는 중…</p>';await load();if(el.dataset.code!==code)return}
    const d=DATA&&DATA.companies&&DATA.companies[code];
    const sub=`보통주 기준 · 사업연도별 현금배당 합계(중간·분기배당 포함) · 분할·병합·무상증자가 있었던 회사는 과거 금액을 지금 주식 1주 기준으로 보정(*) · 배당성향은 회사가 공시한 현금배당성향 · 출처: ${DATA?esc(DATA.source):'OpenDART'}${d&&d.fetched?` · 조회 ${d.fetched}`:''}`;
    el.innerHTML=`<h2>배당 · 최근 10년 주당배당금</h2><p class="sub">${sub}</p>${
      d?body(d,o):'<p class="sub">아직 이 회사의 배당 자료를 받지 못했어요. 매일 자동 수집에서 채워져요.</p>'}`;
  }
  window.Dividend={render,load};
})();
