/* 수주공시(DART 단일판매ㆍ공급계약 체결·해지) 월별 금액 — 최근 3년.
   데이터: data/orders.json (scripts/orders/collect.py, update-orders.yml 매일 19:20 KST).
   사용: selectCo 안에서 Orders.render(c.code). 분기 실적표 카드 바로 아래에 카드를 끼워 넣고,
   그 회사가 3년간 수주공시가 없으면 카드를 숨긴다. */
(function(){
  let P=null, chart=null;
  const load=()=>P||(P=fetch('data/orders.json?v='+Math.floor(Date.now()/36e5)).then(r=>r.ok?r.json():null).catch(()=>null));
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const f0=v=>v==null?'–':Math.round(v).toLocaleString('ko-KR');
  const f1=v=>v==null?'–':(Math.abs(v)>=100?Math.round(v).toLocaleString('ko-KR'):v.toFixed(1));
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const sum=a=>a.reduce((s,v)=>s+(v||0),0);

  function card(){
    let el=document.getElementById('co-orders');
    if(el)return el;
    const q=document.getElementById('t-quarter');
    const after=q&&q.closest('.card');
    if(!after)return null;
    el=document.createElement('div');
    el.className='card full';el.id='co-orders';
    after.insertAdjacentElement('afterend',el);
    return el;
  }

  function render(code){
    const el=card();if(!el)return;
    el.style.display='none';
    load().then(D=>{
      const o=D&&D.cos&&D.cos[code];
      if(!o||!o.items.some(i=>i.d.slice(0,7)>=D.months[0])){el.style.display='none';return}
      draw(el,D,D.cos[code]);
    });
  }

  function row(i){
    const tags=[];
    if(i.k==='x')tags.push('<b>해지</b>');
    if(i.subco)tags.push('<span class="sub">[자회사'+(i.sub?' '+esc(i.sub):'')+']</span>');
    let t=tags.join(' ')+(tags.length?' ':'')+esc(i.w||i.ty||i.t);
    if(i.nc)t+=' <span class="sub">(정정 '+i.nc+'회'+(i.a0!=null?', 최초 '+f1(i.a0)+'억':'')+')</span>';
    if(i.unlinked)t+=' <span class="sub">(원공시를 찾지 못한 정정 · 합계 제외)</span>';
    const sub=[i.fx,i.hold?'일부 내용 공시유보(~'+i.hold+')':''].filter(Boolean).map(esc).join(' · ');
    if(sub)t+='<br><span class="sub">'+sub+'</span>';
    const amt=i.a!=null?f1(i.a):i.pending?'<span class="sub">읽는 중</span>':'<span class="sub">비공개</span>';
    return '<tr'+(i.k==='x'?' style="color:var(--down)"':'')+'><td style="white-space:nowrap"><a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+esc(i.rn)+'" target="_blank" rel="noopener">'+esc(i.d)+'</a></td>'+
      '<td>'+t+'</td><td>'+esc(i.cp||'')+'</td><td class="num">'+amt+'</td><td class="num">'+(i.pct==null?'–':i.pct+'%')+'</td>'+
      '<td style="white-space:nowrap;font-size:12px">'+(i.s?esc(i.s)+' ~ '+esc(i.e||''):'')+'</td></tr>';
  }

  function draw(el,D,o){
    const M=D.months, all=o.items, W=all.filter(i=>i.d.slice(0,7)>=M[0]), old=all.filter(i=>i.d.slice(0,7)<M[0]);
    const m=o.m.map(v=>v||0), x=o.x.map(v=>v||0), n=o.n||[];
    const net=m.map((v,i)=>v-x[i]);
    const roll=net.map((_,i)=>i<11?null:sum(net.slice(i-11,i+1)));
    const L=M.length, last12=sum(net.slice(L-12)), prev12=sum(net.slice(L-24,L-12));
    const yoy=prev12>0?(last12/prev12-1)*100:null;
    const cnt12=sum(n.slice(L-12));
    const sl=(W.find(i=>i.sl)||{}).sl;           // 가장 최근 공시에 적힌 최근 매출액(억원)
    const years=[...new Set(M.map(s=>s.slice(0,4)))];
    const ysum=years.map(y=>{const idx=M.map((s,i)=>s.startsWith(y)?i:-1).filter(i=>i>=0);
      return {y,v:sum(idx.map(i=>net[i])),c:sum(idx.map(i=>n[i]||0)),part:idx.length<12}});
    const big=W.filter(i=>i.k==='c'&&i.a!=null).sort((a,b)=>b.a-a.a)[0];
    const pend=W.filter(i=>i.pending).length, hid=W.filter(i=>!i.pending&&i.a==null&&!i.unlinked).length;
    const kpi=(t,v,s)=>`<div style="flex:1 1 150px;min-width:140px"><div class="sub" style="margin:0">${t}</div><div style="font-size:20px;font-weight:600;font-family:var(--font-mono)">${v}</div>${s?`<div class="sub" style="margin:0;font-size:11.5px">${s}</div>`:''}</div>`;
    el.innerHTML=`<h2>수주공시 월별 금액 · 최근 3년</h2>
      <p class="sub">단위: 억원 · 막대는 공시일이 속한 달의 <b>단일판매ㆍ공급계약 체결</b> 금액 합계(자율공시·자회사 공시 포함), 빨간 막대는 계약 해지 금액, 선은 최근 12개월 누적(해지 차감)이에요. 정정공시가 나오면 최종 금액으로 바꿔 원래 공시 달에 넣어요.</p>
      <div style="display:flex;flex-wrap:wrap;gap:14px 20px;margin:10px 0 6px">
        ${kpi('최근 12개월 수주',f0(last12)+'억',yoy==null?`${cnt12}건`:`${cnt12}건 · 직전 12개월 대비 <span class="${yoy>=0?'up':'down'}">${yoy>=0?'+':''}${yoy.toFixed(0)}%</span>`)}
        ${kpi('최근 매출액 대비',sl?(last12/sl*100).toFixed(0)+'%':'–',sl?`공시에 적힌 최근 매출액 ${f0(sl)}억 기준`:'')}
        ${ysum.map(s=>kpi(s.y+(s.part?' (일부)':''),f0(s.v)+'억',s.c+'건')).join('')}
        ${big?kpi('3년 중 최대 계약',f0(big.a)+'억',esc(big.d)):''}
      </div>
      <div class="chart" style="height:460px"><canvas></canvas></div>
      <p class="sub" style="margin-top:8px">읽는 법: 수주는 보통 몇 분기~몇 년에 걸쳐 매출로 잡혀요. 최근 12개월 누적이 매출액보다 크게 늘면 앞으로 매출이 늘어날 여지가, 줄면 둔화 신호일 수 있어요. 다만 최근 매출액의 일정 비율(회사 규모·시장마다 다름) 이상인 계약만 공시 의무가 있어 작은 계약은 빠지고, 여러 해짜리 계약은 체결한 달에 한꺼번에 잡히므로 실제 수주 전체가 아니라 <b>큰 계약의 흐름</b>으로 보세요.${hid?` 금액을 공시유보(비공개)한 계약 ${hid}건은 합계에서 빠져 있어요.`:''}${pend?` 원문을 아직 못 읽은 공시 ${pend}건도 빠져 있어요(다음 갱신 때 채워져요).`:''}</p>
      <details style="margin-top:6px"><summary style="cursor:pointer;color:var(--ink-2)">최근 3년 공시 목록 ${W.length}건 보기</summary>
      <div class="tbl" style="max-height:520px;overflow:auto"><table><thead><tr><th>공시일</th><th>계약 내용</th><th>계약상대</th><th class="num">금액(억)</th><th class="num">매출 대비</th><th>계약기간</th></tr></thead><tbody>
      ${W.map(row).join('')}
      </tbody></table></div></details>
      ${old.length?`<details style="margin-top:6px"><summary style="cursor:pointer;color:var(--ink-2)">그 이전 공시 ${old.length}건 보기 (${esc(D.items_from||'')}부터)</summary><div class="tbl" style="max-height:520px;overflow:auto"><table><thead><tr><th>공시일</th><th>계약 내용</th><th>계약상대</th><th class="num">금액(억)</th><th class="num">매출 대비</th><th>계약기간</th></tr></thead><tbody>${old.map(row).join('')}</tbody></table></div></details>`:''}
      <p class="src" style="margin-top:6px">출처: ${esc(D.src)} · ${esc(D.updated)} 갱신</p>`;
    el.style.display='';
    if(!window.Chart)return;
    if(chart){chart.destroy();chart=null}
    const s1=css('--s1')||'#2a78d6', dn=css('--down')||'#c0392b', s2=css('--s2')||'#eb6834', ink=css('--ink-3')||'#888', line=css('--line')||'#ddd';
    chart=new Chart(el.querySelector('canvas'),{
      data:{labels:M.map(s=>s.slice(2).replace('-','.')),datasets:[
        {type:'bar',label:'수주(체결)',data:m,backgroundColor:s1,stack:'s',yAxisID:'y',order:2},
        {type:'bar',label:'해지',data:x.map(v=>v?-v:0),backgroundColor:dn,stack:'s',yAxisID:'y',order:2},
        {type:'line',label:'최근 12개월 누적',data:roll,borderColor:s2,backgroundColor:s2,pointRadius:0,borderWidth:2.2,tension:0,yAxisID:'y1',order:1,spanGaps:true}]},
      options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
        plugins:{legend:{labels:{color:ink,boxWidth:12}},
          tooltip:{callbacks:{label:c=>c.raw==null||(c.dataset.label==='해지'&&!c.raw)?null:`${c.dataset.label}: ${f0(Math.abs(c.raw))}억`+(c.datasetIndex===0&&n[c.dataIndex]?` (${n[c.dataIndex]}건)`:'')}}},
        scales:{x:{stacked:true,ticks:{color:ink,maxRotation:0,autoSkip:true,maxTicksLimit:12},grid:{display:false}},
          y:{stacked:true,position:'left',title:{display:true,text:'월별(억원)',color:ink},ticks:{color:ink,callback:v=>f0(v)},grid:{color:line}},
          y1:{position:'right',beginAtZero:true,title:{display:true,text:'12개월 누적(억원)',color:ink},ticks:{color:ink,callback:v=>f0(v)},grid:{display:false}}}}
    });
  }
  window.Orders={render,load};
})();
