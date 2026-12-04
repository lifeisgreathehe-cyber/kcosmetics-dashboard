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
    const first=ys.find(y=>Y(y).dps>0);
    const n=first?(+last-+first):0;
    const cagr=n>0&&L.dps>0?(Math.pow(L.dps/Y(first).dps,1/n)-1)*100:null;
    const kp=(l,v,s)=>`<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
    const kpis=`<div class="kpis" style="margin:8px 0 14px">${
      kp(`${last}년 배당수익률 (공시)`,f1(L.yield),L.dps>0?`주당 ${f0(L.dps)}원 · 회사가 사업보고서에 적은 값`:L.dps==null?(L.total>0?`배당금 총액 ${f0(L.total)}백만원 · 주당 금액은 아직 못 받았어요`:'공시 값을 못 받았어요'):'이 해에는 현금배당이 없었어요')}${
      kp('현재가 기준 배당수익률',cur==null?'–':f1(cur),price?`${last}년 주당배당금 ÷ 현재가 ${f0(price)}원`:'현재가를 불러오지 못했어요')}${
      kp(`${ys.length}년간 배당`,`${paid.length}/${ys.length}년`,cagr!=null?`${first}→${last} 주당배당금 연평균 ${cagr>=0?'+':''}${cagr.toFixed(1)}%`:(paid.length?'증감률을 계산할 수 없어요':ys.every(y=>Y(y).dps==null)?'주당배당금 공시 값을 못 받았어요':`최근 ${ys.length}년 현금배당 없음`))}</div>`;
    // 막대: 주당배당금
    const mx=Math.max(...ys.map(y=>Y(y).dps||0),1);
    const bars=`<div style="display:flex;gap:6px;align-items:flex-end;height:200px;padding:6px 2px 0;border-bottom:1px solid var(--line)">${ys.map(y=>{
      const v=Y(y).dps, h=v>0?Math.max(4,v/mx*160):0;
      return `<div style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%">
        <div style="font:11px var(--font-mono);color:var(--ink-2);margin-bottom:4px;white-space:nowrap;writing-mode:horizontal-tb">${v==null?'–':v>0?f0(v)+'원':'무배당'}</div>
        <div title="${y}년 주당배당금 ${f0(v)}원" style="width:72%;max-width:56px;height:${h}px;background:${y===last?'var(--accent)':'var(--s1)'};border-radius:4px 4px 0 0;opacity:${y===last?1:.75}"></div></div>`}).join('')}</div>
      <div style="display:flex;gap:6px;padding:4px 2px 10px">${ys.map(y=>`<div style="flex:1;text-align:center;font-size:12px;color:var(--ink-3)">${y}</div>`).join('')}</div>`;
    const yoy=y=>{const i=ys.indexOf(y);if(i<1)return '–';const a=Y(y).dps,b=Y(ys[i-1]).dps;
      if(a==null||b==null)return '–';if(!b)return a>0?'재개':'–';const r=(a/b-1)*100;
      return `<span class="${r>0?'up':r<0?'down':''}">${r>0?'+':''}${r.toFixed(1)}%</span>`};
    const row=(l,fn)=>`<tr><td>${l}</td>${ys.map(y=>`<td class="num">${fn(y)}</td>`).join('')}</tr>`;
    const table=`<div class="tbl"><table><thead><tr><th>항목</th>${ys.map(y=>`<th>${y}</th>`).join('')}</tr></thead><tbody>${
      row('주당배당금(원)',y=>{const v=Y(y).dps;return v==null?'–':v>0?f0(v):'0'})}${
      row('전년 대비',yoy)}${
      row('배당수익률(공시)',y=>f1(Y(y).yield))}${
      row('배당성향',y=>f1(Y(y).payout,1))}${
      row('배당금 총액(백만원)',y=>{const v=Y(y).total;return v==null?'–':f0(v)})}</tbody></table></div>`;
    return kpis+bars+table;
  }

  async function render(tbl,code,o){
    o=o||{};
    const el=card(tbl);if(!el)return;
    el.dataset.code=code;
    if(!DATA){el.innerHTML='<h2>배당</h2><p class="sub">불러오는 중…</p>';await load();if(el.dataset.code!==code)return}
    const d=DATA&&DATA.companies&&DATA.companies[code];
    const sub=`보통주 기준 · 사업연도별 현금배당 합계(중간·분기배당 포함) · 액면분할·무상증자 전 금액은 조정하지 않은 공시 원값 · 배당성향은 회사가 공시한 현금배당성향 · 출처: ${DATA?esc(DATA.source):'OpenDART'}${d&&d.fetched?` · 조회 ${d.fetched}`:''}`;
    el.innerHTML=`<h2>배당 · 최근 10년 주당배당금</h2><p class="sub">${sub}</p>${
      d?body(d,o):'<p class="sub">아직 이 회사의 배당 자료를 받지 못했어요. 매일 자동 수집에서 채워져요.</p>'}`;
  }
  window.Dividend={render,load};
})();
