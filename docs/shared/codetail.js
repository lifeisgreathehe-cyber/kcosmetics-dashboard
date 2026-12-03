// 모든 대시보드 공용: 회사 상세 화면 보강
// 1) 분기·연간 실적(표·차트)을 회사 상세 맨 위(회사 이름 바로 아래)로 옮긴다.
// 2) 원재료·판가·운임 후보 지표(shared/cost_drivers.json)를 실제 분기 이익률과 맞춘 검증 결과(shared/cost_check.json, scripts/costcheck/build.py)로
//    선행 변수·사업 설명 검증·전체 검증표와, 잘 맞는 1~3개 지표를 시차만큼 밀어 그린 세로로 긴 차트를 회사 상세 맨 아래에 보여준다.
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
    const [cfg,chk]=await Promise.all([J('shared/cost_drivers.json'),J('shared/cost_check.json')]); if(!cfg){box.hidden=true;return}
    const ind=(cfg.industries||{})[IND];
    const cos=await J((IND==='cosmetics'?'':IND+'/')+'data/companies.json');
    const list=(cos&&(cos.companies||cos))||[];
    const co=list.find(c=>c.code===code)||{};
    const CK=chk&&chk.industries&&chk.industries[IND]&&chk.industries[IND][code];
    if(!CK||!CK.rows||!CK.rows.length){box.hidden=true;return}
    const rows=CK.rows.filter(r=>r.margin===CK.margin&&r.r_yoy!=null).sort((a,b)=>Math.abs(b.r_yoy)-Math.abs(a.r_yoy));
    // 지표 분기값 불러오기(비율·스프레드 포함)
    async function qOfKey(k){
      if(k.startsWith('sp:')) return null;               // 화학 스프레드는 밸류체인 탭 차트에서
      const d=cfg.drivers[k]; if(!d) return null;
      if(d.ratio){const [a,b]=await Promise.all(d.ratio.map(qOfKey)); if(!a||!b) return null; const o={}; Object.keys(a).forEach(q=>{if(b[q]&&b[q].v) o[q]={v:a[q].v/b[q].v*100,n:Math.min(a[q].n,b[q].n)}}); return o}
      const f=await J(d.path); if(!f||!f.series||!f.series[d.series]) return null; return quarterly(f,d.series);
    }
    const srcOf=async k=>{const d=cfg.drivers[k];if(!d) return '';if(d.ratio) return (await Promise.all(d.ratio.map(srcOf))).join(' / ');const f=await J(d.path);return f?(f.title||'')+(f.source?' · '+f.source:''):''};
    if(code!==cur) return;
    const cq=co.quarterly||{};
    const useGp=CK.margin==='gp', mName=useGp?'매출총이익률':'영업이익률';
    const mOf=q=>{const r=cq[q];if(!r||!r.rev) return null;const v=useGp?r.gp:r.op;return v==null?null:v/r.rev*100};
    const allQ=Object.keys(cq).sort();
    const shiftF=(q,k)=>{let y=+q.slice(0,4),n=+q.slice(5)+k;while(n>4){n-=4;y++}return y+'Q'+n};
    // 차트: 반대가 아닌 지표 중 상관 0.4 이상 최대 3개(없으면 가장 가까운 1개), 지표는 시차만큼 뒤로 밀어 그림
    let live=rows.filter(r=>r.verdict!=='반대'&&!r.key.startsWith('sp:')&&Math.abs(r.r_yoy)>=0.4).slice(0,3);
    const weak=!live.length; if(weak) live=rows.filter(r=>r.verdict!=='반대'&&!r.key.startsWith('sp:')).slice(0,1);
    const Qd=await Promise.all(live.map(r=>qOfKey(r.key)));
    live=live.map((r,i)=>Object.assign({},r,{q:Qd[i]})).filter(r=>r.q);
    const srcs=await Promise.all(live.map(r=>srcOf(r.key)));
    if(code!==cur) return;
    const lastE=allQ[allQ.length-1];
    const qs=new Set(allQ.slice(-24)); live.forEach(x=>{for(let L=1;L<=x.lag;L++) qs.add(shiftF(lastE,L))});
    const Q=[...qs].sort().slice(-26);
    const mg=Q.map(mOf), nm=co.name||code;
    const verdictTag=v=>({'강하게 확인':'<b style="color:var(--up,#15803d)">강하게 확인</b>','확인':'<b style="color:var(--up,#15803d)">확인</b>','반대':'<b style="color:var(--down,#b91c1c)">반대</b>','방향만':'관계 있음','약함':'<span style="color:var(--ink-3,#888)">약함</span>'}[v]||v);
    const lagTxt=L=>L?`${L}분기 먼저`:'같은 분기';
    const per=r=>r.slope==null?'':(r.key.startsWith('sp:')?` 스프레드 100달러당 이익률 ${(r.slope*100>0?'+':'')+(r.slope*100).toFixed(1)}%p.`:` 지표가 전년보다 10% 오르면 이익률이 ${(r.slope*10>0?'+':'')+(r.slope*10).toFixed(1)}%p 움직였어요.`);
    const leads=rows.filter(r=>r.lead);
    const leadHtml=leads.length?`<div style="border-left:3px solid #c2410c;padding:6px 10px;margin:8px 0;background:rgba(194,65,12,.06)"><b>이익보다 먼저 움직이는 변수</b><ul style="margin:4px 0 0 18px">${leads.map(r=>`<li><b>${r.label}</b>: 이익률보다 <b>${r.lag}분기 먼저</b> ${r.r_yoy>0?'같은 방향':'반대 방향'}으로 움직였어요(전년비 상관 ${r.r_yoy.toFixed(2)}, 방향 적중률 ${Math.round(r.hit*100)}%, 앞·뒤 절반 기간 모두 성립 ${r.halves.map(x=>x.toFixed(2)).join('·')}).${per(r)} ${r.why||''}</li>`).join('')}</ul></div>`
      :`<p class="sub" style="margin:8px 0">후보 지표 중 앞·뒤 절반 기간 모두에서 안정적으로 이익률을 1분기 이상 앞선 변수는 없었어요. 아래 표의 '같은 분기' 지표는 실적이 나오기 전 분기 중에 이익률 방향을 가늠하는 데 써요.</p>`;
    const cl=(CK.claimed||[]).map(k=>rows.find(r=>r.key===k)).filter(Boolean);
    const claimHtml=cl.length?`<p style="margin:6px 0"><b>사업 설명 속 원가 요인 검증</b> · ${cl.map(r=>`${r.label}: ${verdictTag(r.verdict)}${r.verdict==='반대'?' (오를 때 이익률이 오히려 좋아졌어요)':r.verdict==='약함'?' (실제 이익과 뚜렷한 관계 없음)':` (${lagTxt(r.lag)}, r ${r.r_yoy.toFixed(2)})`}`).join(' · ')}</p>`:'';
    const tbl=`<div class="tbl"><table><thead><tr><th class="l">지표</th><th>판정</th><th>가장 잘 맞는 시차</th><th>전년비 상관</th><th>수준 상관</th><th>방향 적중률</th><th>앞·뒤 절반</th></tr></thead><tbody>${rows.map(r=>`<tr><td class="l">${r.label}${r.lead?' <small style="color:#c2410c">선행</small>':''}</td><td>${verdictTag(r.verdict)}</td><td>${lagTxt(r.lag)}</td><td>${r.r_yoy.toFixed(2)}</td><td>${r.r_lvl==null?'–':r.r_lvl.toFixed(2)}</td><td>${r.hit==null?'–':Math.round(r.hit*100)+'%'}</td><td>${(r.halves||[]).map(x=>x==null?'–':x.toFixed(2)).join(' / ')}</td></tr>`).join('')}</tbody></table></div>`;
    const rowsQ=Q.slice().reverse().map(q=>{const cells=live.map(x=>{const c=x.q[q];if(!c) return '<td>–</td>';const p=x.q[prevY(q)];return `<td>${f1(c.v)}${c.n<3?'<sup title="분기 중 일부 월만 반영">*</sup>':''} <small>${p?pct((c.v/p.v-1)*100):''}</small></td>`}).join('');const m=mOf(q);return `<tr><td class="l">${q}</td>${cells}<td>${m==null?'–':m.toFixed(1)+'%'}</td></tr>`}).join('');
    box.hidden=false;
    box.innerHTML=`<h2>${nm} 이익률을 움직이는 지표 — 실제 이익과 맞춰 검증</h2>
      <p class="sub">원재료·판가·스프레드 후보를 최근 최대 10년(${CK.rows[0]&&rows[0]?rows[0].n:''}개 분기 비교) ${mName}과 맞춰 봤어요. 추세·계절성을 빼려고 <b>전년 같은 분기 대비 변화</b>끼리 비교했고, 지표를 0~3분기 앞당겨 가장 잘 맞는 시차를 골랐어요. 원가 지표는 오를 때 이익률이 내려가야 '확인', 거꾸로면 '반대'예요.</p>
      ${leadHtml}${claimHtml}
      <div class="chart" style="height:560px"><canvas id="c-cost"></canvas></div>
      <p class="sub" style="margin-top:4px">지표선은 시차만큼 오른쪽으로 밀어 그렸어요(예: 2분기 선행이면 3월 분기 값이 9월 분기 위치에). 그래서 마지막 실적 뒤 칸에 보이는 지표선이 <b>다음 분기 이익률 방향의 신호</b>예요.</p>
      <details style="margin-top:10px" open><summary class="sub" style="cursor:pointer">후보 지표 전체 검증표</summary>${tbl}</details>
      <details style="margin-top:6px"><summary class="sub" style="cursor:pointer">분기별 숫자 보기 (작은 숫자는 전년 같은 분기 대비)</summary>
      <div class="tbl"><table><thead><tr><th class="l">분기</th>${live.map(x=>`<th>${x.label}</th>`).join('')}<th>${mName}</th></tr></thead><tbody>${rowsQ}</tbody></table></div></details>
      <p class="src">출처: ${[...new Set(srcs.filter(Boolean))].join(' / ')} · 회사 실적 DART · 검증 계산 scripts/costcheck/build.py (${chk.updated} 갱신, 매일 자동). 방향 적중률은 지표와 이익률의 전년비 변화 방향이 기대대로 맞은 분기 비율이에요. 이익률 이상치(일회성 손익)는 중앙값±4MAD로 잘랐어요. 상관은 인과를 보장하지 않으니 사업 구조 설명과 함께 보세요.</p>`;
    if(typeof Chart==='undefined') return;
    if(chart){chart.destroy();chart=null}
    const pal=['#c2410c','#1f4e8c','#15803d'];
    const back=(q,k)=>{let y=+q.slice(0,4),n=+q.slice(5)-k;while(n<1){n+=4;y--}return y+'Q'+n};
    const ds=live.map((x,i)=>({type:'line',label:x.label+(x.lag?` (${x.lag}분기 뒤로 밀어 그림)`:'')+(x.r_yoy<0?' · 눈금 뒤집음(위=하락)':''),data:Q.map(q=>{const c=x.q[back(q,x.lag)];return c?c.v:null}),borderColor:pal[i],backgroundColor:pal[i],borderWidth:2.5,pointRadius:2.5,tension:.25,yAxisID:'y'+i,spanGaps:true,
      segment:{borderDash:ctx=>Q[ctx.p1DataIndex]>lastE?[5,4]:undefined}}));
    ds.push({type:'line',label:nm+' '+mName+'(%)',data:mg,borderColor:'#111',backgroundColor:'#111',borderWidth:2.5,borderDash:[6,4],pointRadius:3,tension:.2,yAxisID:'ym',spanGaps:true});
    const scales={x:{grid:{display:false}},ym:{position:'right',title:{display:true,text:mName+' %'},grid:{display:false}}};
    live.forEach((x,i)=>{scales['y'+i]={position:'left',display:i===0,reverse:x.r_yoy<0,grid:{display:i===0},title:{display:i===0,text:(live.length>1?'지표(각자 눈금)':x.label)+(x.r_yoy<0?' · 뒤집은 눈금':'')}}});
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
