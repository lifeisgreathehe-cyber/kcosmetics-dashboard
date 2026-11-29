// 모든 대시보드 공용: 회사 상세 화면 보강
// 1) 회사 이름 바로 아래에 내재가치 리포트(적정가·투자 대가 체크리스트·리포트식 점검, 2026-11-29 채진 요청)를 두고,
//    그 아래로 분기·연간 실적(표·차트)을 옮긴다.
// 2) 원재료·운임 후보 지표(shared/cost_drivers.json) 중 회사 이익률과 시차 상관이 높은 1~3개만 골라 회사 상세 맨 아래에 세로로 긴 차트로 보여준다.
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
    const cv=document.getElementById('co-value');
    if(cv){head.after(cv);after=cv}
    order.forEach(c=>{after.after(c);after=c});
    const box=document.createElement('div');box.className='card full';box.id='co-cost';box.hidden=true;
    det.appendChild(box);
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
    const cand=ser.filter(x=>x.q);
    if(code!==cur) return;
    const cq=co.quarterly||{};
    // 회사 이익률: 매출총이익률(원가와 직접 연결)이 8개 분기 이상 있으면 그것, 없으면 영업이익률
    const gpQ=Object.keys(cq).filter(q=>cq[q]&&cq[q].rev&&cq[q].gp!=null);
    const useGp=gpQ.length>=8;
    const mName=useGp?'매출총이익률':'영업이익률';
    const mOf=q=>{const r=cq[q];if(!r||!r.rev) return null;const v=useGp?r.gp:r.op;return v==null?null:v/r.rev*100};
    // 지표별로 0~3분기 시차를 두고 이익률과의 상관계수를 재서 가장 강한 시차를 고른다
    const allQ=Object.keys(cq).sort();
    const shift=(q,k)=>{let y=+q.slice(0,4),n=+q.slice(5)-k;while(n<1){n+=4;y--}return y+'Q'+n};
    const corr=(a,b)=>{const n=a.length;if(n<8) return null;const ma=a.reduce((s,x)=>s+x,0)/n,mb=b.reduce((s,x)=>s+x,0)/n;
      let sab=0,sa=0,sb=0;for(let i=0;i<n;i++){sab+=(a[i]-ma)*(b[i]-mb);sa+=(a[i]-ma)**2;sb+=(b[i]-mb)**2}return sa&&sb?sab/Math.sqrt(sa*sb):null};
    cand.forEach(x=>{let best=null;
      for(let L=0;L<=3;L++){const a=[],b=[];
        allQ.slice(-24).forEach(q=>{const m=mOf(q),d=x.q[shift(q,L)];if(m!=null&&d&&d.n>=2){a.push(d.v);b.push(m)}});
        const r=corr(a,b);if(r==null||(x.sign===-1&&r>0)) continue;if(!best||Math.abs(r)>Math.abs(best.r)+0.03) best={r,L,n:a.length}}
      x.fit=best});
    const ranked=cand.filter(x=>x.fit&&!(x.sign===-1&&x.fit.r>0)).sort((a,b)=>Math.abs(b.fit.r)-Math.abs(a.fit.r));
    let live=ranked.filter(x=>Math.abs(x.fit.r)>=0.5).slice(0,3);
    const weak=!live.length;
    if(weak) live=ranked.slice(0,1);
    if(!live.length){box.hidden=true;return}
    const dropped=cand.filter(x=>!live.includes(x)).map(x=>x.label+(x.fit?` (${x.fit.r.toFixed(2)})`:''));
    const lagTxt=L=>L?`${L}분기 뒤`:'같은 분기';
    const dirTxt=r=>r<0?'지표가 오르면 이익률이 내려가요':'지표가 오르면 이익률도 올라가요';
    // 분기 축: 최근 20개
    const qs=new Set();live.forEach(x=>Object.keys(x.q).forEach(q=>qs.add(q)));allQ.forEach(q=>qs.add(q));
    const Q=[...qs].sort().slice(-20);
    const mg=Q.map(mOf);
    const nm=co.name||code;
    const rows=Q.slice().reverse().map((q,ri)=>{const i=Q.length-1-ri;
      const cells=live.map(x=>{const c=x.q[q];if(!c) return '<td>–</td>';const p=x.q[prevY(q)];
        return `<td>${f1(c.v)}${c.n<3?'<sup title="분기 중 일부 월만 반영">*</sup>':''} <small>${p?pct((c.v/p.v-1)*100):''}</small></td>`}).join('');
      return `<tr><td class="l">${q}</td>${cells}<td>${mg[i]==null?'–':mg[i].toFixed(1)+'%'}</td></tr>`}).join('');
    box.hidden=false;
    box.innerHTML=`<h2>${nm} 이익률과 가장 밀접한 원가 지표</h2>
      <p class="sub">원재료·운임 후보 지표 중 최근 분기 ${mName}과 움직임이 가장 비슷한 것${weak?'(뚜렷하게 연결된 지표가 없어 가장 가까운 1개)':'만 골랐어요(상관계수 0.5 이상, 최대 3개)'}. 지표가 몇 분기 먼저 움직이는지(시차)도 함께 쟀어요. 상관계수는 -1~1이고 절댓값이 클수록 밀접해요.</p>
      <ul class="sub" style="margin:6px 0 10px 18px">${live.map(x=>`<li><b>${x.label}</b> · 상관 ${x.fit.r.toFixed(2)}, ${lagTxt(x.fit.L)} ${mName}에 반영 (${dirTxt(x.fit.r)}). ${x.why}${x.last?` <small>(최신 ${x.last.m}: ${f1(x.last.v)})</small>`:''}</li>`).join('')}</ul>
      <div class="chart" style="height:560px"><canvas id="c-cost"></canvas></div>
      <details style="margin-top:10px"><summary class="sub" style="cursor:pointer">분기별 숫자 보기 (작은 숫자는 전년 같은 분기 대비)</summary>
      <div class="tbl"><table><thead><tr><th class="l">분기</th>${live.map(x=>`<th>${x.label}</th>`).join('')}<th>${mName}</th></tr></thead><tbody>${rows}</tbody></table></div></details>
      <p class="src">출처: ${[...new Set(live.map(x=>x.title+(x.src?' · '+x.src:'')))].join(' / ')} · KOSIS(한국은행) · 매주 자동 갱신${dropped.length?` · 상관이 낮아 뺀 지표: ${dropped.join(', ')}`:''}</p>`;
    if(typeof Chart==='undefined') return;
    if(chart){chart.destroy();chart=null}
    const pal=['#c2410c','#1f4e8c','#15803d'];
    const ds=live.map((x,i)=>({type:'line',label:x.label+(x.unit?'':''),data:Q.map(q=>x.q[q]?x.q[q].v:null),borderColor:pal[i],backgroundColor:pal[i],borderWidth:2.5,pointRadius:2.5,tension:.25,yAxisID:'y'+i,spanGaps:true}));
    ds.push({type:'line',label:nm+' '+mName+'(%)',data:mg,borderColor:'#111',backgroundColor:'#111',borderWidth:2.5,borderDash:[6,4],pointRadius:3,tension:.2,yAxisID:'ym',spanGaps:true});
    const scales={x:{grid:{display:false}},ym:{position:'right',title:{display:true,text:mName+' %'},grid:{display:false}}};
    live.forEach((x,i)=>{scales['y'+i]={position:'left',display:i===0,grid:{display:i===0},title:{display:i===0,text:live.length>1?'지표(각자 눈금)':x.label}}});
    chart=new Chart(document.getElementById('c-cost'),{type:'line',data:{labels:Q,datasets:ds},options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
      plugins:{legend:{position:'bottom',labels:{boxWidth:12,font:{size:12}}},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${c.raw==null?'–':f1(c.raw)}`}}},scales}});
  }

  function current(){const sel=$('#co-select');return sel&&sel.value}
  function tick(){moveEarnings();const bx=$('#co-cost'),dt=$('#co-detail');if(bx&&dt&&dt.lastElementChild!==bx) dt.appendChild(bx);const c=current();if(c&&c!==cur){cur=c;render(c)}}
  function start(){
    const det=$('#co-detail'); if(!det) return;
    tick();
    new MutationObserver(()=>setTimeout(tick,30)).observe(det,{subtree:true,childList:true,characterData:true});
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(tick,30));
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
