// 모든 대시보드 공용 메뉴. 새 업종은 config/industries.json(업종 등록부)에 한 줄만 추가하면 된다(아래 L은 기존 업종).
// 사용: <div id="dash-nav"></div><script src="../shared/nav.js"></script> (화장품 루트는 shared/nav.js)
(function(){
  const L=[['','화장품'],['semi/','반도체'],['chem/','화학·정유'],['battery/','2차전지'],['food/','음식료'],['apparel/','의류'],['logistics/','물류·운송'],['auto/','자동차'],['steel/','철강'],['travel/','여행'],['bio/','바이오·제약'],['construction/','건설·건자재'],['ship/','조선'],['energy/','에너지·전력'],['internet/','인터넷·게임·엔터'],['finance/','금융'],['backtest/','적정주가 백테스트'],['report/','기업분석 리포트'],['ir/','IR 일정'],['picks/','오늘의 종목 추천'],['upside50/','괴리율 +50%'],['fed/','연준 발언 읽기'],['global/','해외 주식'],['valueup/','주가누르기 방지법 수혜주'],['etf/','ETF']];
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const root=src.replace(/shared\/nav\.js.*$/,'');
  const here=location.pathname.replace(/index\.html$/,'');
  // 비밀번호 잠금(1/1 채진, 모든 대시보드): 보통은 각 index.html <head>에서 먼저 읽는다. 빠뜨린 새 대시보드를 위한 안전망.
  if(!window.DRLock){const lk=document.createElement('script');lk.src=root+'shared/lock/lock.js?v=20270101a';document.head.appendChild(lk);}
  // 방문자 집계(모든 대시보드 공통)
  // 표 머리줄 고정·잘린 열 전체 보이기(12/31, 모든 대시보드 공통)
  if(!window.__tableFit){const tf=document.createElement('script');tf.src=root+'shared/tablefit.js?v=20261231';document.head.appendChild(tf);}
  if(!window.__gcLoaded){const st=document.createElement('script');st.src=root+'shared/stats.js';st.async=true;document.head.appendChild(st);}
  // 사업 구조 한눈에 보기(기업 설명 보강, 12/11): 회사 선택 상자가 있는 대시보드면 자동 로드
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__bizLoaded){const b=document.createElement('script');b.src=root+'shared/biz.js';document.head.appendChild(b);}});
  // 회사 화면 배치·투자 판단 한눈에·현금흐름 행(12/25): 같은 방식으로 자동 로드
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__coLayout){const b=document.createElement('script');b.src=root+'shared/colayout.js';document.head.appendChild(b);}});
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__coProfile){const b=document.createElement('script');b.src=root+'shared/profile.js?v=20261226d';document.head.appendChild(b);}});
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__coAnat){const b=document.createElement('script');b.src=root+'shared/anatomy.js?v=20261231';document.head.appendChild(b);}});   // 넥센타이어 리포트식 회사 해부 카드(12/26)
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__coD7){const b=document.createElement('script');b.src=root+'shared/deep7.js?v=20261226d';document.head.appendChild(b);}});   // 7단계 심층 분석 탭(12/26, docs/qual 정성 원고 분리)
  // 서준식식 채권형 주식 기대수익률 + 1~5년 성장률 근거(12/25): 같은 방식으로 자동 로드
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__sjsLoaded){const b=document.createElement('script');b.src=root+'shared/seojunsik.js';document.head.appendChild(b);}});
  // 증권사 리포트 목록·원문 열기(12/25, 12/7 요청 재실행): 같은 방식으로 자동 로드
  document.addEventListener('DOMContentLoaded',()=>{if(document.getElementById('co-select')&&!window.__rsLoaded){const b=document.createElement('script');b.src=root+'shared/research.js';document.head.appendChild(b);}});
  const el=document.getElementById('dash-nav'); if(!el) return;
  // 새 업종은 config/industries.json(업종 등록부)에 한 줄만 추가하면 메뉴에 붙는다(Pages는 docs만 배포하므로 GitHub 원본에서 읽음)
  const TOOLS=['backtest/','report/','ir/','picks/','upside50/','fed/','global/','valueup/','etf/'];
  function draw(list){
    const keys=list.map(x=>x[0].replace(/\/$/,'')).filter(Boolean).join('|');
    el.innerHTML=list.map(([p,n])=>{const cur=here.endsWith('/'+p)&&(p||!new RegExp('\\/('+keys+')\\/$').test(here));
      return cur?`<b>${n}</b>`:`<a href="${root}${p}" data-p="${p}" style="color:var(--accent)">${n}</a>`}).join(' · ');
    // 아직 배포되지 않은 업종(다른 PR에서 추가 중)은 메뉴에서 숨김
    el.querySelectorAll('a[data-p]').forEach(a=>{const p=a.dataset.p; if(!p) return;
      fetch(root+p+'index.html',{method:'HEAD'}).then(r=>{if(!r.ok) hide(a)}).catch(()=>{})});
  }
  draw(L);
  fetch('https://raw.githubusercontent.com/lifeisgreathehe-cyber/kcosmetics-dashboard/main/config/industries.json').then(r=>r.ok?r.json():null).then(j=>{
    if(!j) return; const have=new Set(L.map(x=>x[0]));
    const add=(j.industries||[]).filter(e=>e.key&&e.key[0]!=='_'&&e.key!=='cosmetics'&&!have.has(e.key+'/')).map(e=>[e.key+'/',e.name]);
    if(!add.length) return;
    const i=L.findIndex(x=>TOOLS.includes(x[0])); const L2=L.slice(0,i).concat(add,L.slice(i)); draw(L2);
  }).catch(()=>{});
  // ?co=종목코드 로 들어오면(IR 일정 대시보드 등에서 연결) 기업 분석 탭에서 그 회사를 바로 연다
  const co=new URLSearchParams(location.search).get('co');
  // 대시보드 본문이 즉시실행 함수 안에 있어 selectCo·CO가 전역이 아닐 수 있으므로(의류 등), 회사 선택 상자를 직접 바꾼다 (12/3 수정)
  if(co){let n=0;if(location.hash!=='#companies')location.hash='#companies';
    const t=setInterval(()=>{n++;try{
      const sel=document.getElementById('co-select');
      if(sel&&sel.querySelector(`option[value="${co}"]`)){
        clearInterval(t);
        if(sel.value!==co){sel.value=co;sel.dispatchEvent(new Event('change'));}
        setTimeout(()=>{const r=document.getElementById('co-review')||document.getElementById('co-name');if(r)r.scrollIntoView({block:'start'})},80);}
    }catch(e){} if(n>80)clearInterval(t);},250);}
  function hide(a){const prev=a.previousSibling; if(prev&&prev.nodeType===3) prev.remove(); else if(a.nextSibling&&a.nextSibling.nodeType===3) a.nextSibling.remove(); a.remove();}
})();
