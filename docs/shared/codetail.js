// 모든 대시보드 공용: 회사 상세 화면 보강
// 1) 분기·연간 실적(표·차트)을 회사 상세 맨 위(회사 이름 바로 아래)로 옮긴다.
// 2) 이익 사이클을 움직이는 원재료·운임 지표(shared/cost_drivers.json)를 최근 20개 분기 표·차트로 보여준다.
// 사용: <script src="../shared/codetail.js"></script> (화장품 루트는 shared/codetail.js)
(function(){
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const root=src.replace(/shared\/codetail\.js.*$/,'');           // docs/ 기준 상대경로
  const m=location.pathname.match(/\/([a-z]+)\/(?:index\.html)?$/);
  const IND=(m&&root==='../')?m[1]:'cosmetics';
  const $=q=>document.querySelector(q);
  const cache={};
  const J=p=>cache[p]||(cache[p]=fetch(root+p+(p.includes('?')?'':'?v='+Math.floor(Date.now()/6e5))).then(r=>r.ok?r.json():null).catch(()=>null));

  // ---------- 1) 실적 블록을 위로
  function moveEarnings(){
    const det=$('#co-detail'); if(!det||det.dataset.moved) return;
    const head=det.querySelector('.card'); if(!head) return;
    const card=id=>{const el=document.getElementById(id);return el?el.closest('.card'):null};
    const order=['t-quarter','c-q1','c-q2','t-annual','c-a1','c-a2'].map(card).filter(Boolean);
    if(!order.length) return;
    let after=head;
    order.forEach(c=>{after.after(c);after=c});
    const box=document.createElement('div');box.className='card full';box.id='co-cost';box.hidden=true;
    after.after(box);
    det.dataset.moved='1';
  }

  // ---------- 2) 원가·운임 지표
  const qOf=ym=>{const [y,mm]=ym.split('-').map(Number);return y+'Q'+Math.ceil(mm/3)};
  function quarterly(file,name){
    const ms=file.months, v=file.series[name]; if(!v) return {};
    const acc={};
    ms.forEach((ym,i)=>{const x=v[i]; if(x==null||isNaN(x)) return; const q=qOf(ym); (acc[q]=acc[q]||[]).push(x)});
    const out={};
    Object.entries(acc).forEach(([q,a])=>{out[q]={v:a.reduce((s,x)=>s+x,0)/a.length,n:a.length}});
    return out;
  }
  const f1=x=>x==null?'–':(Math.abs(x)>=1000?x.toLocaleString('ko-KR',{maximumFractionDigits:0}):x.toLocaleString('ko-KR',{maximumFractionDigits:1}));
  const pct=x=>x==null||!isFinite(x)?'':`<span style="color:${x>=0?'var(--up)':'var(--down)'}">${x>=0?'+':''}${x.toFixed(1)}%</span>`;
  const prevY=q=>(+q.slice(0,4)-1)+q.slice(4);
  let chart=null, cur=null;

  async function render(code){
    const box=$('#co-cost'); if(!box) return;
    const cfg=await J('shared/cost_drivers.json'); if(!cfg){box.hidden=true;return}
    const ind=(cfg.industries||{})[IND]; if(!ind){box.hidden=true;return}
    const cos=await J((IND==='cosmetics'?'':IND+'/')+'data/companies.json');
    const list=(cos&&(cos.companies||cos))||[];
    const co=list.find(c=>c.code===code)||{};
    let keys=(ind.codes&&ind.codes[code]!==undefined)?ind.codes[code]:(ind.groups||{})[co.group];
    if(!keys||!keys.length){box.hidden=true;return}
    const drv=keys.map(k=>Object.assign({key:k},cfg.drivers[k])).filter(d=>d.path);
    const files=await Promise.all(drv.map(d=>J(d.path)));
    const ser=[];
    drv.forEach((d,i)=>{const f=files[i]; if(!f||!f.series||!f.series[d.series]) {ser.push(Object.assign(d,{q:null}));return}
      const lastI=f.series[d.series].map((x,j)=>x==null?-1:j).filter(j=>j>=0).pop();
      ser.push(Object.assign(d,{q:quarterly(f,d.series),src:f.source||'',title:f.title||'',last:lastI!=null?{m:f.months[lastI],v:f.series[d.series][lastI]}:null}))});
    const live=ser.filter(x=>x.q);
    if(code!==cur) return;
    // 분기 축: 지표와 회사 실적의 합집합 중 최근 20개
    const qs=new Set();live.forEach(x=>Object.keys(x.q).forEach(q=>qs.add(q)));
    const cq=co.quarterly||{};Object.keys(cq).forEach(q=>qs.add(q));
    const Q=[...qs].sort().slice(-20);
    const opm=Q.map(q=>{const r=cq[q];return r&&r.rev&&r.op!=null?r.op/r.rev*100:null});
    const nm=co.name||code;
    const rows=Q.slice().reverse().map(q=>{
      const i=Q.indexOf(q);
      const cells=live.map(x=>{const c=x.q[q];if(!c) return '<td>–</td>';const p=x.q[prevY(q)];
        return `<td>${f1(c.v)}${c.n<3?'<sup title="분기 중 일부 월만 반영">*</sup>':''}<br><small>${p?pct((c.v/p.v-1)*100):''}</small></td>`}).join('');
      return `<tr><td class="l">${q}</td>${cells}<td>${opm[i]==null?'–':opm[i].toFixed(1)+'%'}</td></tr>`}).join('');
    const pend=ser.filter(x=>!x.q).map(x=>x.label);
    box.hidden=false;
    box.innerHTML=`<h2>이익을 흔드는 원재료·운임 지표 (최근 20개 분기)</h2>
      <p class="sub">${nm}의 원가·판가에 영향을 주는 지표를 분기 평균으로 보여줘요. 지표는 2020년=100 지수 또는 원래 단위이고, 아래 작은 숫자는 전년 같은 분기 대비 증감률이에요. 맨 오른쪽은 회사의 영업이익률이라 지표 변화가 몇 분기 뒤 이익률에 반영되는지 비교할 수 있어요.</p>
      <ul class="sub" style="margin:6px 0 10px 18px">${live.map(x=>`<li><b>${x.label}</b>: ${x.why}${x.last?` <small>(최신 ${x.last.m}: ${f1(x.last.v)})</small>`:''}</li>`).join('')}${pend.length?`<li><small>준비 중: ${pend.join(', ')} (다음 통계 갱신 때 자동으로 채워져요)</small></li>`:''}</ul>
      <div class="chart" style="height:320px"><canvas id="c-cost"></canvas></div>
      <div class="tbl" style="margin-top:10px"><table><thead><tr><th class="l">분기</th>${live.map(x=>`<th>${x.label}</th>`).join('')}<th>${nm} 영업이익률</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="src">출처: ${[...new Set(live.map(x=>x.title+(x.src?' · '+x.src:'')))].join(' / ')} · KOSIS(한국은행) · 매주 자동 갱신 · * 표시는 분기 중 일부 월만 집계된 값</p>`;
    if(typeof Chart==='undefined') return;
    if(chart){chart.destroy();chart=null}
    const pal=['#c2410c','#1f4e8c','#15803d','#7c3aed','#b45309','#0e7490','#be185d'];
    const ds=live.map((x,i)=>{const base=Q.map(q=>x.q[q]?x.q[q].v:null);const b0=base.find(v=>v!=null);
      return {type:'line',label:x.label+' (첫 분기=100)',data:base.map(v=>v==null||!b0?null:v/b0*100),borderColor:pal[i%pal.length],backgroundColor:pal[i%pal.length],pointRadius:2,tension:.25,yAxisID:'y',spanGaps:true}});
    ds.push({type:'bar',label:nm+' 영업이익률(%)',data:opm,backgroundColor:'rgba(120,120,120,.28)',yAxisID:'y2',order:9});
    chart=new Chart(document.getElementById('c-cost'),{type:'bar',data:{labels:Q,datasets:ds},options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
      plugins:{legend:{position:'bottom',labels:{boxWidth:10,font:{size:11}}},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${c.raw==null?'–':c.raw.toFixed(1)}`}}},
      scales:{y:{title:{display:true,text:'지표 (첫 분기=100)'}},y2:{position:'right',grid:{display:false},title:{display:true,text:'영업이익률 %'}}}}});
  }

  function current(){const sel=$('#co-select');return sel&&sel.value}
  function tick(){moveEarnings();const c=current();if(c&&c!==cur){cur=c;render(c)}}
  function start(){
    const det=$('#co-detail'); if(!det) return;
    tick();
    new MutationObserver(()=>setTimeout(tick,30)).observe(det,{subtree:true,childList:true,characterData:true});
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(tick,30));
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
