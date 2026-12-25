/* 증권사 리포트 — 회사별 애널리스트 리포트 목록과 원문 열기 (채진 12/7 요청, 12/25 재실행)
   데이터: report/data/research/<코드>.json (scripts/report/fetch_research.py ← 네이버페이 증권 리서치, 매일 3회)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 아무것도 추가할 필요 없음.
   저작권: 본문·PDF는 복사하지 않고 제목·증권사·의견·목표주가·요지 한 줄만 보여 주며, 원문은 증권사 PDF·네이버 페이지로 연다.
   위치: '리뷰·뉴스' 카드 바로 아래(colayout.js ORDER의 'rs'). */
(function(){
  if(window.__rsLoaded) return; window.__rsLoaded=true;
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const ROOT=src.replace(/shared\/research\.js.*$/,'');
  const $=q=>document.querySelector(q);
  const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fin=x=>x!=null&&isFinite(x);
  const won=v=>fin(v)?Math.round(v).toLocaleString('ko-KR')+'원':'–';
  const man=v=>fin(v)?(v>=1e4?(Math.round(v/1e3)/10).toLocaleString('ko-KR')+'만':Math.round(v).toLocaleString('ko-KR'))+'원':'–';
  const C={};
  const J=u=>C[u]||(C[u]=fetch(u).then(r=>r.ok?r.json():null).catch(()=>null));
  const css=document.createElement('style');
  css.textContent=`
#co-research .rs-k{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin:8px 0 10px}
#co-research .rs-k>div{border:1px solid var(--line,#ddd);border-radius:8px;padding:7px 10px;background:var(--panel,transparent);min-width:0}
#co-research .rs-k .l{font-size:11.5px;color:var(--ink-2,#666)}#co-research .rs-k .x{font-size:17px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#co-research .rs-k .s{font-size:11px;color:var(--ink-3,#888);line-height:1.4}
#co-research table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}
#co-research th,#co-research td{border-bottom:1px solid var(--line,#e5e5e5);padding:6px 6px;text-align:left;vertical-align:top;word-break:keep-all;overflow-wrap:anywhere}
#co-research th{font-size:11.5px;font-weight:600;color:var(--ink-2,#666)}
#co-research col.d{width:88px}#co-research col.b{width:96px}#co-research col.o{width:64px}#co-research col.p{width:180px}#co-research col.a{width:100px}
#co-research td.t b{font-weight:600}#co-research td.t .ld{display:block;font-size:12px;color:var(--ink-2,#666);margin-top:2px}
#co-research td.p{text-align:right}#co-research td.p .c{display:block;font-size:11px;white-space:normal}
#co-research .up{color:var(--up,#d23)}#co-research .down{color:var(--down,#25c)}
#co-research .op{display:inline-block;font-size:11px;padding:0 7px;border-radius:99px;border:1px solid currentColor;color:var(--ink-2,#666)}
#co-research .op.buy{color:var(--up,#d23)}#co-research .op.sell{color:var(--down,#25c)}
#co-research a.btn{display:block;text-align:center;font-size:11.5px;padding:2px 8px;margin:0 3px 3px 0;border:1px solid var(--line,#ccc);border-radius:6px;text-decoration:none;color:var(--accent,#3b6fd8);white-space:nowrap}
#co-research a.btn.pdf{border-color:var(--accent,#3b6fd8);font-weight:600}
#co-research .more{margin-top:8px;font-size:12.5px;cursor:pointer;background:none;border:1px solid var(--line,#ccc);border-radius:6px;padding:4px 12px;color:var(--ink,#222)}
#co-research .flt{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:4px 0 6px;font-size:12px}
#co-research .flt input{font-size:12.5px;padding:3px 8px;border:1px solid var(--line,#ccc);border-radius:6px;min-width:260px;background:transparent;color:inherit}
@media(max-width:760px){#co-research .rs-k{grid-template-columns:repeat(2,minmax(0,1fr))}
#co-research table,#co-research tbody,#co-research tr,#co-research td{display:block;width:auto}#co-research thead,#co-research colgroup{display:none}
#co-research tr{border-bottom:1px solid var(--line,#e5e5e5);padding:6px 0}#co-research td{border:0;padding:1px 2px;text-align:left!important}
#co-research td:nth-child(1),#co-research td:nth-child(2){display:inline-block;margin-right:8px;font-size:12px;color:var(--ink-2,#666)}#co-research a.btn{display:inline-block}}`;
  document.head.appendChild(css);

  const opCls=o=>/buy|매수|outperform|비중확대|overweight|add|strong/i.test(o||'')?'buy':/sell|매도|underperform|비중축소|reduce/i.test(o||'')?'sell':'';
  const opTxt=o=>!o||o==='없음'?'의견 없음':o;
  function row(x){
    let chg='';
    if(fin(x.tp)&&fin(x.ptp)&&x.ptp>0&&x.ptp!==x.tp){const r=(x.tp/x.ptp-1)*100;chg=`<span class="c ${r>0?'up':'down'}">${r>0?'▲ 상향':'▼ 하향'} ${Math.abs(r).toFixed(0)}% (${won(x.ptp)}→)</span>`;}
    else if(fin(x.tp)&&fin(x.ptp)&&x.ptp===x.tp) chg='<span class="c" style="color:var(--ink-3,#888)">유지</span>';
    const up=fin(x.tp)&&fin(x.px)&&x.px>0?`<span class="c" style="color:var(--ink-3,#888)">당시 주가 ${won(x.px)} 대비 ${((x.tp/x.px-1)*100>=0?'+':'')}${((x.tp/x.px-1)*100).toFixed(0)}%</span>`:'';
    const nv=`https://stock.naver.com/research/company/${encodeURIComponent(x.nid)}`;
    return `<tr><td>${esc(x.d)}</td><td>${esc(x.b)}</td><td class="t"><b>${esc(x.t)}</b>${x.lead?`<span class="ld">${esc(x.lead)}</span>`:''}</td>
      <td><span class="op ${opCls(x.op)}">${esc(opTxt(x.op))}</span></td><td class="p">${fin(x.tp)?won(x.tp):'–'}${chg}${up}</td>
      <td>${x.pdf?`<a class="btn pdf" href="${esc(x.pdf)}" target="_blank" rel="noopener">원문 PDF</a>`:''}<a class="btn" href="${nv}" target="_blank" rel="noopener">네이버 요약</a></td></tr>`;
  }
  function stats(items){
    const cut=new Date(Date.now()-182*864e5).toISOString().slice(0,10);
    const r=items.filter(x=>x.d>=cut);
    // 증권사별 최신 목표주가만(같은 증권사가 여러 번 낸 경우 중복 제외)
    const last={};r.forEach(x=>{if(fin(x.tp)&&(!last[x.b]||last[x.b].d<x.d))last[x.b]=x;});
    const tps=Object.values(last).map(x=>x.tp);
    const avg=tps.length?tps.reduce((a,b)=>a+b,0)/tps.length:null;
    let upN=0,dnN=0;r.forEach(x=>{if(fin(x.tp)&&fin(x.ptp)&&x.ptp>0){if(x.tp>x.ptp)upN++;else if(x.tp<x.ptp)dnN++;}});
    const bN=new Set(r.map(x=>x.b)).size;
    const buy=r.filter(x=>opCls(x.op)==='buy').length, sell=r.filter(x=>opCls(x.op)==='sell').length;
    return {r,avg,mx:tps.length?Math.max(...tps):null,mn:tps.length?Math.min(...tps):null,nTp:tps.length,upN,dnN,bN,buy,sell};
  }
  async function price(code){
    const V=await J('data/valuation.json?v='+Math.floor(Date.now()/6e5));
    const v=V&&V.companies&&V.companies[code];return v&&fin(v.price)?v.price:null;
  }
  let curCode=null, shown=10;
  async function render(code){
    const det=$('#co-detail'); if(!det) return;
    let box=$('#co-research');
    if(box&&box.dataset.code===code) return;
    curCode=code; shown=10;
    const d=await J(ROOT+'report/data/research/'+code+'.json');
    if(curCode!==code) return;
    if(!box){box=document.createElement('div');box.className='card full';box.id='co-research';det.appendChild(box);}
    box.dataset.code=code;
    const items=(d&&d.items)||[];
    if(!items.length){
      box.innerHTML=`<h2>증권사 리포트</h2><p class="sub">${d?'최근 3년 동안 네이버페이 증권 리서치에 올라온 이 회사 종목 리포트가 없어요(증권사 커버리지 밖일 수 있어요).':'리포트 목록을 아직 받지 않았어요. 매일 3회 자동 수집이 시가총액 순서로 채우고 있어요.'} <a href="https://stock.naver.com/domestic/stock/${esc(code)}/research" target="_blank" rel="noopener">네이버에서 직접 보기</a></p>`;
      return;
    }
    const S=stats(items), px=await price(code);
    if(curCode!==code) return;
    const gap=fin(S.avg)&&fin(px)&&px>0?(S.avg/px-1)*100:null;
    const k=(l,x,s)=>`<div><div class="l">${l}</div><div class="x">${x}</div><div class="s">${s||''}</div></div>`;
    box.innerHTML=`<h2>증권사 리포트</h2>
      <p class="sub">네이버페이 증권 리서치 · 최근 3년 ${items.length}건${fin(d.total)&&d.total>items.length?` (전체 ${d.total.toLocaleString('ko-KR')}건)`:''} · 갱신 ${esc(d.updated||'')} · 제목·의견·목표주가와 요지 한 줄만 보여 주고, 원문은 <b>원문 PDF</b>(증권사 파일)나 <b>네이버 요약</b>으로 열어요.</p>
      <div class="rs-k">
        ${k('최근 6개월 리포트',S.r.length+'건',`증권사 ${S.bN}곳`)}
        ${k('평균 목표주가',won(S.avg),S.nTp?`증권사별 최신 ${S.nTp}곳 평균`:'최근 6개월 목표가 없음')}
        ${k('현재가 대비',fin(gap)?`<span class="${gap>=0?'up':'down'}">${gap>=0?'+':''}${gap.toFixed(1)}%</span>`:'–',fin(px)?`현재가 ${won(px)}`:'')}
        ${k('목표가 범위',fin(S.mn)?`${man(S.mn).replace('원','')}~${man(S.mx)}`:'–','최저~최고')}
        ${k('목표가 상향·하향',`<span class="up">▲${S.upN}</span> · <span class="down">▼${S.dnN}</span>`,`매수 의견 ${S.buy}건${S.sell?` · 매도 ${S.sell}건`:''}`)}
      </div>
      <div class="flt"><input type="search" placeholder="제목·증권사 검색 (예: 3분기, 하나)" aria-label="리포트 검색"><span class="sub" data-n></span></div>
      <table><colgroup><col class="d"><col class="b"><col><col class="o"><col class="p"><col class="a"></colgroup>
      <thead><tr><th>날짜</th><th>증권사</th><th>제목 · 요지</th><th>의견</th><th style="text-align:right">목표주가</th><th>원문</th></tr></thead><tbody></tbody></table>
      <button class="more" type="button"></button>`;
    const tb=box.querySelector('tbody'), more=box.querySelector('.more'), inp=box.querySelector('input'), cnt=box.querySelector('[data-n]');
    const draw=()=>{
      const q=(inp.value||'').trim().toLowerCase();
      const L=q?items.filter(x=>(x.t+' '+x.b+' '+(x.lead||'')).toLowerCase().includes(q)):items;
      tb.innerHTML=L.slice(0,shown).map(row).join('')||'<tr><td colspan="6" class="sub">찾는 리포트가 없어요.</td></tr>';
      cnt.textContent=q?`${L.length}건 찾음`:'';
      more.hidden=L.length<=shown; more.textContent=`더 보기 (${Math.min(L.length-shown,20)}건 더 · 남은 ${L.length-shown}건)`;
    };
    more.onclick=()=>{shown+=20;draw();};
    inp.oninput=()=>{shown=10;draw();};
    draw();
  }
  function tick(){const sel=$('#co-select');if(sel&&sel.value)render(sel.value);}
  let tm=null;
  function start(){
    const det=$('#co-detail'); if(!det) return;
    tick();
    new MutationObserver(()=>{clearTimeout(tm);tm=setTimeout(tick,150)}).observe(det,{childList:true});
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>{clearTimeout(tm);tm=setTimeout(tick,150)});
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
  window.Research={refresh:tick};
})();
