// 모든 대시보드 공용: 같은 업종 안에서 이익률이 크게 다른 회사 비교
// 데이터: shared/peergap/<업종>.json (scripts/peergap.py, 정밀 비교 원고는 config/peergap/cases.json)
// 1) '상장사 실적' 탭 회사 표 아래에 업종 전체 목록 카드
// 2) 회사 상세에서 그 회사가 들어간 비교를 리뷰 바로 아래에 표시
// 사용: <script src="../shared/peergap.js"></script> (화장품 루트는 shared/peergap.js)
(function(){
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const root=src.replace(/shared\/peergap\.js.*$/,'');
  const m=location.pathname.match(/\/([a-z]+)\/(?:index\.html)?$/);
  const IND=(m&&root==='../')?m[1]:'cosmetics';
  const $=q=>document.querySelector(q);
  let DATA=null, loading=null;
  const load=()=>loading||(loading=fetch(root+'shared/peergap/'+IND+'.json?v='+Math.floor(Date.now()/6e5)).then(r=>r.ok?r.json():null).catch(()=>null).then(d=>DATA=d));
  const esc=t=>String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const pc=x=>x==null?'–':x.toFixed(1)+'%';
  const sg=x=>x==null?'–':(x>=0?'+':'')+x.toFixed(1);
  const eok=x=>x==null?'–':Math.round(x/100).toLocaleString('ko-KR')+'억';
  const KIND={structural:['구조적 격차','#1f4e8c'],'structural+':['구조적 + 이번 분기 확대','#7c3aed'],temporary:['이번 분기에 벌어짐','#c2410c'],mixed:['순위가 바뀌기도 함','#6b7280']};
  const badge=k=>{const v=KIND[k];return v?`<span style="display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:999px;border:1px solid ${v[1]};color:${v[1]};white-space:nowrap">${v[0]}</span>`:''};
  const tag=t=>`<span style="display:inline-block;font-size:11px;padding:0 6px;margin-left:4px;border-radius:4px;background:var(--accent-soft);color:var(--ink-2)">${esc(t)}</span>`;
  const charts={};

  function caseHtml(c,p){
    const cols=c.cols||[p.an,p.bn];
    const met=(c.metrics||[]).map(r=>`<tr><td class="l" style="white-space:normal;min-width:120px">${esc(r.label)}</td>${r.v.map(v=>`<td class="l" style="white-space:normal;min-width:150px">${esc(v)}</td>`).join('')}<td class="l" style="white-space:normal;min-width:140px"><small>${esc(r.src||'')}</small></td></tr>`).join('');
    const kc=k=>({'구조':'#1f4e8c','사이클':'#c2410c','일회성':'#6b7280','구조+사이클':'#7c3aed'}[k]||'#6b7280');
    const br=(c.bridge||[]).map(b=>`<div style="margin:12px 0 4px"><b>${esc(b.part)} ${esc(b.pp)}</b> <small style="color:${kc(b.kind)}">${esc(b.kind)}</small></div>
      <ul style="margin:0 0 0 18px;padding:0">${(b.items||[]).map(i=>`<li style="margin:4px 0"><b>${esc(i.h)}</b> <small style="color:${kc(i.kind)}">[${esc(i.kind)}] ${esc(i.pp)}</small><br><span class="sub" style="color:var(--ink-2)">${esc(i.why)}</span></li>`).join('')}</ul>`).join('');
    return `<div style="border-left:3px solid var(--accent);padding:2px 0 2px 12px;margin:8px 0">
      <p style="margin:4px 0 6px;font-weight:600">${esc(c.title)}</p>
      <p class="sub" style="margin:0 0 6px">${esc(c.period||'')} · 작성 ${esc(c.asof||'')} · ${esc(c.basis||'')}</p>
      <p style="margin:6px 0">${esc(c.summary)}</p></div>
      <div class="tbl"><table><thead><tr><th class="l">항목</th>${cols.map(x=>`<th class="l">${esc(x)}</th>`).join('')}<th class="l">출처</th></tr></thead><tbody>${met}</tbody></table></div>
      <h3 style="margin:16px 0 0;font-size:15px">${esc(c.bridge_title||'원인 분해')}</h3>${br}
      ${c.history?`<h3 style="margin:16px 0 4px;font-size:15px">격차는 언제부터 벌어졌나</h3><p style="margin:0">${esc(c.history)}</p>`:''}
      ${c.verdict?`<h3 style="margin:16px 0 4px;font-size:15px">판단</h3><p style="margin:0">${esc(c.verdict)}</p>`:''}
      ${(c.watch||[]).length?`<h3 style="margin:16px 0 4px;font-size:15px">앞으로 확인할 것</h3><ul style="margin:0 0 0 18px;padding:0">${c.watch.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>`:''}
      ${(c.sources||[]).length?`<p class="src" style="margin-top:12px">출처: ${c.sources.map(x=>`<a href="${esc(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>`).join(' · ')}</p>`:''}
      ${c.limits?`<p class="src">한계: ${esc(c.limits)}</p>`:''}`;
  }

  function autoHtml(p,id){
    const A=p.m.a,B=p.m.b,da=(p.dart||{}).a||{},db=(p.dart||{}).b||{};
    const row=(lab,fa,fb)=>`<tr><td class="l">${lab}</td><td>${fa}</td><td>${fb}</td></tr>`;
    const split=p.split?`<div style="margin:8px 0 4px">${['gpm','sga'].map(k=>{const v=p.split[k],w=Math.min(100,Math.abs(v)/Math.max(Math.abs(p.split.gpm),Math.abs(p.split.sga),1)*100);
      return `<div style="display:flex;align-items:center;gap:8px;font-size:13px;margin:3px 0"><span style="width:150px">${k==='gpm'?'매출총이익률 차이':'판관비율 차이'}</span><span style="flex:1;background:var(--line);height:10px;border-radius:5px;position:relative"><span style="position:absolute;left:0;top:0;bottom:0;width:${w}%;background:${v>=0?'var(--accent)':'var(--down)'};border-radius:5px"></span></span><b style="width:64px;text-align:right">${sg(v)}%p</b></div>`}).join('')}
      <p class="sub" style="margin:2px 0 0">두 막대의 합이 영업이익률 차이 ${p.gap.toFixed(1)}%p예요. 판관비율 차이는 ${esc(p.bn)}가 매출 대비 판관비를 더 많이 쓴 만큼이에요.</p></div>`:'';
    const facts=[];
    [[p.an,da],[p.bn,db]].forEach(([n,f])=>{if(!f) return;
      if(f.price_cause) facts.push(`<li><b>${esc(n)}</b> 판매가격 변동 원인(회사 설명): ${esc(f.price_cause)}</li>`);
      if(f.cost_cause) facts.push(`<li><b>${esc(n)}</b> 원재료 가격 변동 원인(회사 설명): ${esc(f.cost_cause)}</li>`)});
    const links=[[p.an,da],[p.bn,db]].filter(x=>x[1]&&x[1].url).map(([n,f])=>`<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(n)} ${esc(f.report||'분기보고서')}</a>`);
    const news=(p.news||[]).map(n=>`<li><a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.title)}</a> <small>${esc(n.src)} ${esc(n.date)}</small>${n.read?`<br><span class="sub">${esc(n.read)}</span>`:''}</li>`).join('');
    return `${(p.notes||[]).map(n=>`<p class="note" style="margin:6px 0">${esc(n)}</p>`).join('')}
      <ul style="margin:6px 0 0 18px;padding:0">${p.text.map(t=>`<li style="margin:4px 0">${esc(t)}</li>`).join('')}</ul>
      ${split}
      <div class="tbl"><table><thead><tr><th class="l">${esc(p.q)} (연결)</th><th>${esc(p.an)}</th><th>${esc(p.bn)}</th></tr></thead><tbody>
      ${row('매출액',eok(A.rev),eok(B.rev))}${row('매출 증감(전년 같은 분기)',A.rev_yoy==null?'–':sg(A.rev_yoy)+'%',B.rev_yoy==null?'–':sg(B.rev_yoy)+'%')}
      ${row('매출총이익률',pc(A.gpm),pc(B.gpm))}${row('판관비율',pc(A.sga),pc(B.sga))}${row('<b>영업이익률</b>','<b>'+pc(A.opm)+'</b>','<b>'+pc(B.opm)+'</b>')}
      ${row('1년 전 영업이익률',pc(A.opm_y),pc(B.opm_y))}${row('순이익률',pc(A.npm),pc(B.npm))}
      ${(da.util||db.util)?row('공장 가동률(분기보고서 합계, 없으면 품목 평균)',da.util?da.util.toFixed(1)+'%':'–',db.util?db.util.toFixed(1)+'%':'–'):''}
      ${(da.rnd||db.rnd)?row('연구개발비 ÷ 매출',da.rnd?da.rnd+'%':'–',db.rnd?db.rnd+'%':'–'):''}
      </tbody></table></div>
      ${facts.length?`<p class="sub" style="margin:10px 0 2px">분기보고서에 회사가 직접 쓴 변동 원인</p><ul style="margin:0 0 0 18px;padding:0">${facts.join('')}</ul>`:''}
      ${news?`<p class="sub" style="margin:10px 0 2px">두 회사를 함께 다룬 기사</p><ul style="margin:0 0 0 18px;padding:0">${news}</ul>`:''}
      <div class="chart" style="height:420px;margin-top:10px"><canvas id="${id}"></canvas></div>
      <p class="src">자동 분석: 회사 연결 실적(DART·네이버 재무)으로 매일 다시 계산해요${links.length?' · 원문: '+links.join(' · '):''}</p>`;
  }

  function drawHist(id,p){
    const el=document.getElementById(id); if(!el||typeof Chart==='undefined') return;
    if(charts[id]) charts[id].destroy();
    const H=p.hist||[];
    charts[id]=new Chart(el,{type:'line',data:{labels:H.map(h=>h.q),datasets:[
      {label:p.an+' 영업이익률(%)',data:H.map(h=>h.a),borderColor:'#1f4e8c',backgroundColor:'#1f4e8c',borderWidth:2.5,pointRadius:3,tension:.2},
      {label:p.bn+' 영업이익률(%)',data:H.map(h=>h.b),borderColor:'#c2410c',backgroundColor:'#c2410c',borderWidth:2.5,pointRadius:3,tension:.2},
      {type:'bar',label:'격차(%p)',data:H.map(h=>+(h.a-h.b).toFixed(1)),backgroundColor:'rgba(120,120,140,.25)',borderWidth:0,yAxisID:'y'}]},
      options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom',labels:{boxWidth:12}}},scales:{x:{grid:{display:false}},y:{title:{display:true,text:'%'}}}}});
  }

  function pairHtml(p,i,open){
    const id='pg-c-'+i+'-'+p.a+'-'+p.b;
    const head=`<b>${esc(p.an)}</b> ${pc(p.m.a.opm)} <span style="color:var(--ink-3)">vs</span> <b>${esc(p.bn)}</b> ${pc(p.m.b.opm)} · 격차 <b>${p.gap.toFixed(1)}%p</b> ${badge(p.kind)}${p.case?tag('정밀 분석'):''}${(p.tags||[]).map(tag).join('')}`;
    const body=p.case?`${caseHtml(p.case,p)}<details style="margin-top:10px"><summary class="sub" style="cursor:pointer">자동 분석(연결 실적 기준) 보기</summary>${autoHtml(p,id)}</details>`:autoHtml(p,id);
    return `<details class="pg-pair" data-cid="${id}" data-i="${i}" ${open?'open':''} style="border-top:1px solid var(--line);padding:10px 0">
      <summary style="cursor:pointer;list-style:revert"><small style="color:var(--ink-3)">${esc(p.group)}</small> ${head}</summary><div style="margin-top:8px">${body}</div></details>`;
  }
  function wire(box,pairs){
    box.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',()=>{
      const pd=d.classList.contains('pg-pair')?d:d.closest('.pg-pair'); if(!pd) return;
      if(d.open){const p=pairs[+pd.dataset.i];setTimeout(()=>drawHist(pd.dataset.cid,p),20)}}));
    box.querySelectorAll('details.pg-pair[open]').forEach(pd=>{const p=pairs[+pd.dataset.i];if(!p.case) setTimeout(()=>drawHist(pd.dataset.cid,p),20)});
  }

  // ---------- 1) 업종 목록
  async function industry(){
    const sec=$('#v-companies'); if(!sec||$('#pg-list')) return;
    const d=await load(); if(!d||!d.pairs||!d.pairs.length) return;
    const card=document.createElement('div');card.className='card';card.id='pg-list';card.style.marginTop='16px';
    const tbl=sec.querySelector('#co-table'); const anchor=tbl?tbl.closest('.card'):sec.querySelector('.card');
    (anchor||sec.firstElementChild).after(card);
    card.innerHTML=`<h2>같은 업종인데 이익률이 크게 다른 회사</h2>
      <p class="sub">${esc(d.q)} 영업이익률이 같은 그룹 안에서 ${d.threshold}%p 이상 벌어진 회사 쌍이에요(그룹마다 최고-최저, 비슷한 매출 규모끼리 최대 2쌍). 누르면 차이를 원가(매출총이익률)·판관비로 나누고, 1년 전 대비 누가 움직였는지, 평소에도 벌어져 있던 구조적 격차인지, 분기보고서와 기사 근거를 보여줘요. '정밀 분석' 표시는 분기보고서·IR·기사를 사람이 읽고 원인을 정리한 비교예요.</p>
      <div id="pg-items">${d.pairs.map((p,i)=>pairHtml(p,i,false)).join('')}</div>
      <p class="src">갱신 ${esc(d.updated)} · 지주회사·매출이 작은 회사(최근 4개 분기 500억원 미만)는 빼요</p>`;
    wire(card,d.pairs);
  }

  // ---------- 2) 회사 상세
  let cur=null;
  async function company(){
    const sel=$('#co-select'); const code=sel&&sel.value; if(!code||code===cur) return; cur=code;
    const d=await load(); const anchor=$('#co-review'); if(!anchor) return;
    let box=$('#co-peergap');
    const mine=d&&d.pairs?d.pairs.map((p,i)=>[p,i]).filter(([p])=>p.a===code||p.b===code):[];
    if(!mine.length){if(box) box.hidden=true;return}
    if(!box){box=document.createElement('div');box.className='card full';box.id='co-peergap'}
    if(anchor.nextElementSibling!==box) anchor.after(box);
    box.hidden=false;
    box.innerHTML=`<h2>같은 업종 회사와 이익률 비교</h2><p class="sub">이 회사와 같은 그룹 안에서 ${esc(d.q)} 영업이익률이 ${d.threshold}%p 이상 벌어진 회사예요. 왜 차이가 나는지 나눠 봤어요.</p>
      ${mine.map(([p,i],k)=>pairHtml(p,'d'+i,k===0)).join('')}`;
    const pairs={};mine.forEach(([p,i])=>pairs['d'+i]=p);
    box.querySelectorAll('details').forEach(dd=>dd.addEventListener('toggle',()=>{const pd=dd.classList.contains('pg-pair')?dd:dd.closest('.pg-pair');if(pd&&dd.open) setTimeout(()=>drawHist(pd.dataset.cid,pairs[pd.dataset.i]),20)}));
    box.querySelectorAll('details.pg-pair[open]').forEach(pd=>{const p=pairs[pd.dataset.i];if(!p.case) setTimeout(()=>drawHist(pd.dataset.cid,p),20)});
  }

  function tick(){industry();company()}
  function start(){
    tick();
    const det=$('#co-detail'); if(det) new MutationObserver(()=>setTimeout(company,40)).observe(det,{childList:true});
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(company,40));
    const hd=$('#co-name'); if(hd) new MutationObserver(()=>setTimeout(company,40)).observe(hd,{childList:true,characterData:true,subtree:true});
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
