/* 지주회사 NAV 블록 (docs/holdco 전용, 다른 대시보드에서도 holdings.json에 nav가 있으면 쓸 수 있음)
   데이터: data/holdings.json 의 companies[code].nav (scripts/holdco/nav.py), data/valuation.json 의 navval (scripts/navval.py)
   사용: NavBlock.html(code, v, H) → HTML 문자열, 붙인 뒤 NavBlock.chart(code, H) 로 할인율 이력 차트를 그린다. */
(function(){
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const f=(v,d=0)=>v==null||isNaN(v)?'–':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d});
  const p=v=>v==null||!isFinite(v)?'–':(v>0?'+':'')+v.toFixed(1)+'%';
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  let chart=null;
  function html(code,v,H){
    const h=((H&&H.companies)||{})[code]||{}, n=h.nav, nv=v&&v.navval;
    if(!n) return `<h2>지주회사 NAV 적정가</h2><p class="sub">타법인 출자현황(DART)·별도 재무 수집 전이에요. 매일 07:20 자동 수집이 돌면 상장·비상장 지분 가치, 별도 순차입금, 할인율 이력이 채워져요.</p>`;
    const sc=nv&&nv.scenarios, b=sc&&sc.base;
    const kp=(l,val,sub='')=>`<div class="kpi"><div class="l">${l}</div><div class="v">${val}</div><div class="s">${sub}</div></div>`;
    const hist=n.hist||{};
    const deep=nv&&nv.disc_now!=null&&nv.disc_norm!=null?nv.disc_now-nv.disc_norm:null;
    const read=deep==null?'':deep>5?`지금 할인율 ${nv.disc_now.toFixed(1)}%가 정상(${nv.disc_norm.toFixed(1)}%)보다 ${deep.toFixed(1)}%p 깊어요. 자회사 가치에 비해 지주 주가가 덜 오른 상태라, 할인이 평소 수준으로만 돌아와도 주가가 오를 여지가 있어요. 다만 할인이 깊어진 이유(자회사 상장 계획·계열사 지원·승계)가 있으면 '싼 게 아니라 위험을 반영한 값'일 수 있어요.`
      :deep<-5?`지금 할인율 ${nv.disc_now.toFixed(1)}%가 정상(${nv.disc_norm.toFixed(1)}%)보다 ${(-deep).toFixed(1)}%p 얕아요. 자사주 소각·배당 확대 같은 구조 변화를 시장이 이미 반영했거나, 자회사 주가가 아직 덜 오른 상태예요. 할인이 평소로 되돌아가면 주가가 빠질 수 있어요.`
      :`지금 할인율 ${nv.disc_now.toFixed(1)}%가 정상 범위(${nv.disc_norm.toFixed(1)}% ±5%p) 안이에요. 주가는 자회사 주가를 따라 움직일 가능성이 커요.`;
    const parts=(n.parts||[]).map(x=>`<tr><td class="l">${esc(x.h)}${x.n?` <span class="sub">(${x.n}곳)</span>`:''}${x.how?`<br><span class="sub">${esc(x.how)}</span>`:''}</td><td class="num ${x.v<0?'down':''}">${f(x.v)}</td><td class="num">${n.nav>0?(x.v/n.nav*100).toFixed(0)+'%':'–'}</td></tr>`).join('');
    return `<h2>지주회사 NAV 적정가</h2><p class="sub">상장 지분 시가·비상장 추정가치·자체 사업·별도 순차입금 · 지분 ${esc(h.report||'')} · 수집 ${esc(h.fetched||'')}</p>
      ${b?`<h3><span class="tone ${b.upside>=15?'pos':b.upside<=-15?'neg':'neu'}">${b.upside>=15?'할인 과도':b.upside<=-15?'할인 부족':'정상 할인'}</span>NAV 적정가 ${f(b.per_share)}원, 현재가 대비 ${p(b.upside)}</h3>`:''}
      <div class="vgrid">
        ${kp('NAV',f(n.nav)+'억',nv?`주당 ${f(nv.nav_ps)}원`:'')}
        ${kp('현재 할인율',nv?nv.disc_now.toFixed(1)+'%':(n.discount!=null?n.discount.toFixed(1)+'%':'–'),'1 − 시총(자사주 제외) ÷ NAV')}
        ${kp('정상 할인율',nv?nv.disc_norm.toFixed(1)+'%':'–',nv?esc(nv.disc_src):'')}
        ${kp('5년 할인율 범위',hist.min5!=null?`${hist.min5.toFixed(0)}~${hist.max5.toFixed(0)}%`:'–',hist.p25!=null?`하위 25% ${hist.p25.toFixed(0)}% · 상위 25% ${hist.p75.toFixed(0)}%`:'이력 수집 전')}
        ${kp('상장 지분 비중',n.listed_share!=null?n.listed_share.toFixed(0)+'%':'–','높을수록 NAV가 자회사 주가에 연동')}
      </div>
      ${read?`<p>${read}</p>`:''}
      <div class="tbl"><table><thead><tr><th class="l">NAV 구성 (억원)</th><th>금액</th><th>비중</th></tr></thead><tbody>${parts}
        <tr><td class="l"><b>NAV 합계</b></td><td class="num"><b>${f(n.nav)}</b></td><td class="num">100%</td></tr></tbody></table></div>
      ${sc?`<div class="tbl"><table><thead><tr><th class="l">시나리오</th><th>적용 할인율</th><th>주주가치(억원)</th><th>주당 적정가(원)</th><th>현재가 대비</th></tr></thead><tbody>
        ${[['bear','비관(할인 깊어짐)'],['base','기준(정상 할인)'],['bull','낙관(할인 축소)']].map(([k,l])=>`<tr><td class="l">${l}</td><td class="num">${sc[k].disc.toFixed(1)}%</td><td class="num">${f(sc[k].value/100)}</td><td class="num">${f(sc[k].per_share)}</td><td class="num ${sc[k].upside>=0?'up':'down'}">${p(sc[k].upside)}</td></tr>`).join('')}
      </tbody></table></div>`:''}
      ${hist.series?`<h4>월말 지주 할인율 이력</h4><p class="sub">${esc(hist.note||'')}</p><div class="chart" style="height:420px"><canvas id="c-navdisc"></canvas></div>`:hist.skip?`<p class="sub">${esc(hist.skip)}</p>`:'<p class="sub">할인율 이력은 보유 상장 지분의 월봉이 모이면(월봉 자동 수집 후) 그려져요.</p>'}
      ${(n.notes||[]).length?`<ul>${n.notes.map(t=>`<li class="sub">${esc(t)}</li>`).join('')}</ul>`:''}
      ${nv&&nv.note?`<p>${esc(nv.note)}</p>`:''}
      <p class="src">비상장 지분은 흑자면 지분율 × 최근 순이익 × 8배, 적자면 장부가예요. 자체 사업·상표권 수익은 별도 영업이익에서 배당금수익을 뺀 세후 이익 × 8배예요. 참고용 추정이며 투자 권유가 아니에요.</p>`;
  }
  function draw(code,H){
    const n=(((H&&H.companies)||{})[code]||{}).nav, el=document.getElementById('c-navdisc');
    if(!n||!n.hist||!n.hist.series||!el||!window.Chart)return;
    const s=n.hist.series, med=n.hist.median5;
    if(chart)chart.destroy();
    chart=new Chart(el,{type:'line',data:{labels:s.map(x=>x[0]),datasets:[
      {label:'할인율(%)',data:s.map(x=>x[1]),borderColor:css('--s1')||'#3b6ea5',backgroundColor:css('--s1')||'#3b6ea5',borderWidth:2,pointRadius:2,tension:.2},
      {label:`5년 중앙값 ${med}%`,data:s.map(()=>med),borderColor:css('--ink-3')||'#888',borderDash:[5,4],borderWidth:1.5,pointRadius:0}]},
      options:{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},
        plugins:{legend:{position:'bottom'},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${c.parsed.y}%`}}},
        scales:{y:{ticks:{callback:v=>v+'%'}},x:{ticks:{maxRotation:0,autoSkipPadding:14}}}},
      plugins:[{id:'lastlbl',afterDatasetsDraw(c){const m=c.getDatasetMeta(0),ctx=c.ctx;ctx.save();ctx.font='11px sans-serif';ctx.fillStyle=css('--ink-2')||'#444';
        m.data.forEach((pt,i)=>{if(i%6===s.length%6||i===s.length-1)ctx.fillText(s[i][1].toFixed(0)+'%',pt.x-8,pt.y-6)});ctx.restore();}}]});
  }
  window.NavBlock={html,chart:draw};
})();
