/* 사업 구조 한눈에 보기 — 핵심 공정·주요 제품 표, 부문/지역 매출 비중, 해자, 실적 체크포인트 (2026-12-11 채진 요청)
   데이터: <대시보드>/data/biz.json (scripts/biz/build.py ← config/biz/<업종>/<코드>.json)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 아무것도 추가할 필요 없음.
   위치: '심층 분석'의 '주요 제품 이해하기' 설명 바로 아래(없으면 '심층 분석' 제목 아래). */
(function(){
  if(window.__bizLoaded) return; window.__bizLoaded=true;
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  let DATA=null;
  fetch('data/biz.json?v='+Math.floor(Date.now()/6e5)).then(r=>r.ok?r.json():null).then(j=>{DATA=(j&&j.companies)||{};tick();}).catch(()=>{DATA={};});
  const css=document.createElement('style');
  css.textContent=`.biz-card{border:1px solid var(--line,#ddd);border-radius:10px;padding:12px 14px;margin:12px 0;background:var(--card,transparent)}
.biz-card h4{margin:14px 0 6px}.biz-card h4:first-child{margin-top:0}.biz-card table{width:100%;border-collapse:collapse;font-size:12.5px;table-layout:fixed}.biz-card table col.c1{width:15%}.biz-card table col.c2{width:11%}.biz-card table col.c3{width:40%}
.biz-card th,.biz-card td{border-bottom:1px solid var(--line,#e5e5e5);padding:6px 6px;text-align:left;vertical-align:top;white-space:normal;word-break:keep-all;overflow-wrap:anywhere}
.biz-card th{font-weight:600;color:var(--muted,#666);font-size:11.5px}.biz-card td.nm{font-weight:700}
.biz-card .sh{font-weight:700;white-space:nowrap}.biz-card .est{font-size:10px;color:var(--muted,#888);font-weight:400}
.biz-src{display:inline-block;font-size:10.5px;padding:1px 7px;margin:0 2px;border-radius:9px;background:rgba(127,127,127,.13);color:var(--muted,#666);text-decoration:none;white-space:nowrap}
.biz-bar{display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12.5px}.biz-bar .k{width:38%;min-width:110px}
.biz-bar .b{flex:1;background:rgba(127,127,127,.12);border-radius:4px;height:16px;position:relative}
.biz-bar .b i{position:absolute;left:0;top:0;bottom:0;border-radius:4px;background:var(--accent,#3b6fd8);opacity:.75}
.biz-bar .v{width:52px;text-align:right;font-weight:700}.biz-bar .n{font-size:11px;color:var(--muted,#777);width:100%;margin:-1px 0 4px}
.biz-card ol{padding-left:20px;margin:4px 0}.biz-card ol>li{margin:8px 0}.biz-card ul{margin:4px 0;padding-left:18px}
.biz-cp{margin:8px 0;padding-left:10px;border-left:3px solid var(--accent,#3b6fd8)}.biz-cp p{margin:3px 0}
@media(max-width:640px){.biz-card table thead{display:none}.biz-card table tr{display:block;border-bottom:1px solid var(--line,#e5e5e5);padding:4px 0}.biz-card table td{display:block;border:0;padding:2px 4px}}`;
  document.head.appendChild(css);

  function chips(e,keys){
    return (keys||[]).map(k=>{const s=(e.src||{})[k];if(!s)return '';
      const t=esc(s.t);return s.u?`<a class="biz-src" href="${esc(s.u)}" target="_blank" rel="noopener" title="${t}">${t.length>22?t.slice(0,21)+'…':t}</a>`:`<span class="biz-src" title="${t}">${t.length>22?t.slice(0,21)+'…':t}</span>`}).join('');
  }
  function render(code,e){
    const P=e.products||[], S=e.split||[], M=e.moat||[], C=e.checkpoints||[];
    let h=`<div class="biz-card" data-biz="${esc(code)}"><h4>사업 구조 한눈에 보기 <span class="sub" style="font-weight:400">· ${esc(e.basis||'')} · 작성 ${esc(e.asof||'')}</span></h4>`;
    if(e.summary) h+=`<p>${esc(e.summary)}</p>`;
    if(P.length){
      h+=`<h4>1. 핵심 생산 공정 및 주요 제품</h4>${e.chain?`<p>${esc(e.chain)}</p>`:''}
      <table><colgroup><col class="c1"><col class="c2"><col class="c3"><col></colgroup><thead><tr><th>제품군</th><th>매출 비중</th><th>제조 방식 및 특징</th><th>주요 수요처(전방 산업)</th></tr></thead><tbody>${
        P.map(p=>`<tr><td class="nm">${esc(p.name)}</td><td class="sh">${esc(p.share||'-')}${p.est?' <span class="est">(추정)</span>':''}</td><td>${esc(p.how)}</td><td>${esc(p.customers)} ${chips(e,p.src)}</td></tr>`).join('')}</tbody></table>`;
    }
    S.forEach(s=>{
      const mx=Math.max(100,...(s.items||[]).map(i=>+i.v||0));
      h+=`<p style="margin:12px 0 4px"><b>${esc(s.title)}</b> ${chips(e,s.src)}</p>${(s.items||[]).map(i=>`<div class="biz-bar"><span class="k">${esc(i.k)}</span><span class="b"><i style="width:${Math.max(0,Math.min(100,(+i.v||0)/mx*100))}%"></i></span><span class="v">${i.v!=null?esc(i.v)+'%':'-'}</span></div>${i.note?`<div class="biz-bar"><span class="n">${esc(i.note)}</span></div>`:''}`).join('')}${s.note?`<p class="sub">${esc(s.note)}</p>`:''}`;
    });
    if(M.length) h+=`<h4>2. 핵심 경쟁력 및 경제적 해자</h4><ol>${M.map(m=>`<li><b>${esc(m.title)}</b><ul>${(m.points||[]).map(t=>`<li>${esc(t)}</li>`).join('')}</ul>${chips(e,m.src)}</li>`).join('')}</ol>`;
    if(C.length) h+=`<h4>3. 실적의 핵심 체크포인트(수익 결정 변수)</h4>${C.map(c=>`<div class="biz-cp"><p><b>${esc(c.name)}</b> ${esc(c.what||'')}</p>${c.how?`<p>· 작동 방식: ${esc(c.how)}</p>`:''}${c.now?`<p>· 지금: ${esc(c.now)}</p>`:''}<p>${chips(e,c.src)}</p></div>`).join('')}`;
    return h+'</div>';
  }
  function anchor(){
    const hs=[...document.querySelectorAll('h4,h2')];
    const ex=hs.find(x=>x.tagName==='H4'&&/주요 제품 이해하기/.test(x.textContent)&&x.offsetParent!==null);
    if(ex){let n=ex.nextElementSibling;while(n&&!/^H[1-4]$/.test(n.tagName)&&!n.classList.contains('ol'))n=n.nextElementSibling;return {parent:ex.parentNode,before:n};}
    const dh=hs.find(x=>x.tagName==='H2'&&/심층 분석/.test(x.textContent)&&x.offsetParent!==null);
    if(dh){let n=dh.nextElementSibling;if(n&&n.classList.contains('sub'))n=n.nextElementSibling;return {parent:dh.parentNode,before:n};}
    return null;
  }
  function tick(){
    if(!DATA) return;
    const sel=document.getElementById('co-select'); if(!sel) return;
    const code=sel.value, e=DATA[code];
    document.querySelectorAll('.biz-card').forEach(x=>{if(x.dataset.biz!==code)x.remove();});
    if(!e||document.querySelector(`.biz-card[data-biz="${code}"]`)) return;
    const a=anchor(); if(!a) return;
    const w=document.createElement('div'); w.innerHTML=render(code,e);
    a.parent.insertBefore(w.firstChild,a.before||null);
  }
  let t=null; new MutationObserver(()=>{clearTimeout(t);t=setTimeout(tick,120);}).observe(document.documentElement,{childList:true,subtree:true});
  window.Biz={render,refresh:tick};
})();
