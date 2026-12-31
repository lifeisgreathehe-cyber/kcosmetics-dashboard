// 모든 대시보드 공용 표 보조(12/31, 12/26 채진 요청): nav.js가 자동으로 불러온다.
// 1) 머리줄 고정: 긴 표를 아래로 내려도 맨 위 머리줄(항목 이름 줄)이 화면 위에 붙어 있어 어떤 항목인지 알 수 있다.
//    표가 가로 스크롤 상자 안에 있어도 되도록 CSS sticky 대신 머리줄 칸을 스크롤만큼 아래로 옮긴다(열 제목 정렬 클릭은 그대로).
// 2) 전체 항목 보이기: 표가 오른쪽으로 잘리면 먼저 페이지 폭(.wrap 등)을 화면 끝까지 넓히고, 그래도 넘치면 글씨·칸 여백을 줄인다.
//    휴대폰(폭 900px 미만)은 글씨를 줄이지 않고 가로로 밀어 보게 둔다.
(function(){
  if(window.__tableFit) return; window.__tableFit=true;
  const css=document.createElement('style');
  css.textContent=`table.tf-c1 th,table.tf-c1 td{font-size:12px!important;padding-left:5px!important;padding-right:5px!important}
table.tf-c2 th,table.tf-c2 td{font-size:11px!important;padding-left:3px!important;padding-right:3px!important}
table.tf-c2 th{white-space:normal!important}
th.tf-stuck,td.tf-stuck{will-change:transform;box-shadow:0 -4px 0 var(--tfbg,#fff),inset 0 -1px 0 var(--line,#ddd),0 4px 6px -4px rgba(0,0,0,.25)}`;
  document.head.appendChild(css);

  const tables=new Set(), live=new Set(), boxes=new Set();
  const io='IntersectionObserver' in window?new IntersectionObserver(es=>{es.forEach(e=>{if(e.isIntersecting) live.add(e.target); else {live.delete(e.target); unstick(e.target);}}); tick();}):null;
  const ro='ResizeObserver' in window?new ResizeObserver(()=>{schedFit();tick();}):null;
  const clear=c=>!c||c==='transparent'||/rgba\([^)]*,\s*0\)$/.test(c);

  function headRows(t){
    if(t.tHead&&t.tHead.rows.length) return [...t.tHead.rows];
    const out=[]; for(const r of t.rows){ if(r.cells.length&&[...r.cells].every(c=>c.tagName==='TH')) out.push(r); else break; }
    return out.length<t.rows.length?out:[];
  }
  function bodyRows(t){let n=0; for(const b of t.tBodies) n+=b.rows.length; return n||t.rows.length;}
  function bg(el){ for(let e=el;e&&e.nodeType===1;e=e.parentElement){const c=getComputedStyle(e).backgroundColor; if(!clear(c)) return c;} return '#fff'; }
  // 세로로 스크롤되는 작은 상자나 떠 있는 창 안의 표는 그 상자의 규칙을 따른다
  function inVScroll(t){ for(let e=t.parentElement;e&&e!==document.body;e=e.parentElement){const s=getComputedStyle(e); if(s.position==='fixed') return true; if(/(auto|scroll)/.test(s.overflowY)&&e.scrollHeight>e.clientHeight+2) return true;} return false; }
  function hscroller(t){ for(let e=t.parentElement;e&&e!==document.body;e=e.parentElement){ if(/(auto|scroll|hidden)/.test(getComputedStyle(e).overflowX)) return e; } return null; }

  function scan(){
    document.querySelectorAll('table').forEach(t=>{ if(tables.has(t)) return; tables.add(t); if(io) io.observe(t); if(ro) ro.observe(t); });
    schedFit(); tick();
  }

  // ---- 머리줄 고정 ----
  function topOffset(){ const f=document.getElementById('cs-float'); if(!f) return 0;
    const r=f.getBoundingClientRect(); return (r.height&&r.bottom>0&&getComputedStyle(f).display!=='none'&&getComputedStyle(f).visibility!=='hidden'&&r.top<=1)?r.bottom:0; }
  function unstick(t){ t.__tfDy=0; t.querySelectorAll('.tf-stuck').forEach(c=>{c.style.transform='';c.classList.remove('tf-stuck');}); }
  function stick(t,top){
    const hr=headRows(t); if(!hr.length||bodyRows(t)<8) return unstick(t);
    const c0=hr[0].cells[0]; if(!c0) return;
    if(!c0.classList.contains('tf-stuck')){ const cs=getComputedStyle(c0); if(cs.position==='sticky'&&cs.top!=='auto') return; } // 이미 CSS로 고정된 표
    if(t.__tfV===undefined||t.__tfVt<Date.now()-3000){ t.__tfV=inVScroll(t); t.__tfVt=Date.now(); }
    if(t.__tfV) return unstick(t);
    const r=t.getBoundingClientRect(); let hh=0; hr.forEach(x=>hh+=x.offsetHeight);
    const h0=hr[0].getBoundingClientRect().top; // 머리줄 줄(tr)은 옮기지 않으므로 원래 위치
    const dy=(h0<top&&r.bottom-hh-24>top)?Math.round(top-h0):0; t.__tfDy=dy;
    hr.forEach(row=>{for(const c of row.cells){
      if(dy){
        if(!c.classList.contains('tf-stuck')){ const p=getComputedStyle(c);
          if(p.position==='static') c.style.position='relative';
          if(!t.__tfBg){ t.__tfBg=bg(t); t.style.setProperty('--tfbg',t.__tfBg); }
          if(clear(p.backgroundColor)) c.style.backgroundColor=t.__tfBg;
          c.style.zIndex='3'; c.classList.add('tf-stuck'); }
        c.style.transform=`translateY(${dy}px)`;
      } else if(c.classList.contains('tf-stuck')){ c.style.transform=''; c.classList.remove('tf-stuck'); }
    }});
  }
  let raf=0; function tick(){ if(raf) return; raf=requestAnimationFrame(()=>{raf=0; const top=topOffset();
    live.forEach(t=>{ if(!t.isConnected){live.delete(t);tables.delete(t);return;} stick(t,top); }); }); }
  addEventListener('scroll',tick,{passive:true});

  // ---- 전체 항목 보이기 ----
  let ft=0; function schedFit(){ clearTimeout(ft); ft=setTimeout(fitAll,120); }
  function container(el){ for(let e=el;e&&e!==document.body;e=e.parentElement){ const m=getComputedStyle(e).maxWidth; if(m&&m.endsWith('px')&&parseFloat(m)>=900) return e; } return null; }
  function fitAll(){
    const vw=document.documentElement.clientWidth; if(vw<900) return;
    tables.forEach(t=>{
      if(!t.isConnected){tables.delete(t);return;} if(!t.offsetParent) return; // 숨은 탭의 표는 보일 때 다시 맞춘다
      const sc=hscroller(t); if(!sc) return;
      let over=sc.scrollWidth-sc.clientWidth; if(over<=1) return;
      const box=container(sc);
      if(box){ const cur=box.getBoundingClientRect().width, want=Math.min(vw,Math.ceil(cur+over+4));
        if(want>cur+1){ if(!boxes.has(box)){ box.__tfOrig=box.style.maxWidth; boxes.add(box);} box.style.maxWidth=want+'px'; over=sc.scrollWidth-sc.clientWidth; } }
      if(over>1&&!t.classList.contains('tf-c1')){ t.classList.add('tf-c1'); over=sc.scrollWidth-sc.clientWidth; }
      if(over>1&&!t.classList.contains('tf-c2')) t.classList.add('tf-c2');
    });
    tick();
  }
  // 창 크기가 바뀌면 넓힌 폭·줄인 글씨를 원래대로 돌린 뒤 다시 맞춘다
  let lastW=innerWidth;
  addEventListener('resize',()=>{ if(Math.abs(innerWidth-lastW)<4) return; lastW=innerWidth;
    document.querySelectorAll('table.tf-c1,table.tf-c2').forEach(t=>t.classList.remove('tf-c1','tf-c2'));
    boxes.forEach(b=>b.style.maxWidth=b.__tfOrig||''); boxes.clear(); schedFit(); });

  let mt=0; const mo=new MutationObserver(()=>{ clearTimeout(mt); mt=setTimeout(scan,60); });
  function start(){ scan(); if(ro) ro.observe(document.body); /* 위쪽 내용이 늦게 그려져 표 위치가 바뀌어도 다시 맞춘다 */ mo.observe(document.body,{childList:true,subtree:true}); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
  // 탭 전환 뒤 새로 보이는 표 다시 맞추기
  addEventListener('hashchange',()=>setTimeout(()=>{schedFit();tick();},80));
  document.addEventListener('click',()=>setTimeout(()=>{schedFit();tick();},150),true);
})();
