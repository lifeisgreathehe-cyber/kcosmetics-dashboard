/* 서준식식 채권형 주식 기대수익률(5단계) + '1~5년 이익 성장률' 비관·기준·낙관 근거 (2026-12-07·12-13 채진 요청)
   데이터: <대시보드>/data/seojunsik.json (scripts/seojunsik.py, build_valuation.py가 적정가 계산 끝에 함께 만듦)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 아무것도 추가할 필요 없음.
   위치: 내재가치 리포트(#co-value)의 시나리오 표 바로 아래 = 성장률 근거, 그 아래 = 서준식식 기대수익률. */
(function(){
  if(window.__sjsLoaded) return; window.__sjsLoaded=true;
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const fmt=n=>n==null||isNaN(n)?'–':Math.round(n).toLocaleString('ko-KR');
  const pc=(n,s)=>n==null?'–':(s&&n>0?'+':'')+(+n).toFixed(1)+'%';
  let DATA=null;
  fetch('data/seojunsik.json?v='+Math.floor(Date.now()/6e5)).then(r=>r.ok?r.json():null).then(j=>{DATA=(j&&j.companies)||{};tick();tableTick();}).catch(()=>{DATA={};});
  const css=document.createElement('style');
  css.textContent=`.sjs-card{border:1px solid var(--line,#ddd);border-radius:10px;padding:12px 14px;margin:12px 0;background:var(--card,transparent)}
.sjs-card h4{margin:12px 0 6px}.sjs-card h4:first-child{margin-top:0}.sjs-card p{margin:5px 0}
.sjs-card table{width:100%;border-collapse:collapse;font-size:12.5px}.sjs-card th,.sjs-card td{white-space:normal;border-bottom:1px solid var(--line,#e5e5e5);padding:6px;text-align:left;vertical-align:top;word-break:keep-all;overflow-wrap:anywhere}
.sjs-card th{font-weight:600;color:var(--muted,#666);font-size:11.5px}.sjs-card td.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.sjs-card td.k{font-weight:700;white-space:nowrap}.sjs-steps{padding-left:20px;margin:6px 0}.sjs-steps li{margin:5px 0}
.sjs-big{font-size:20px;font-weight:800}.sjs-tag{display:inline-block;font-size:12px;padding:2px 9px;border-radius:10px;margin-left:6px;font-weight:700}
.sjs-buy{background:rgba(30,160,90,.15);color:#1a8a4f}.sjs-hold{background:rgba(127,127,127,.15);color:var(--muted,#666)}.sjs-sell{background:rgba(220,60,60,.13);color:#c43c3c}
.sjs-ok{color:#1a8a4f;font-weight:700}.sjs-no{color:#c43c3c;font-weight:700}.sjs-src{font-size:11px;color:var(--muted,#777)}
.sjs-facts{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.sjs-facts span{font-size:11.5px;padding:2px 8px;border-radius:9px;background:rgba(127,127,127,.12)}`;
  document.head.appendChild(css);

  function growthCard(g){
    const L={bear:'비관',base:'기준',bull:'낙관'}, f=g.facts||{};
    const chip=(l,v,s)=>v==null?'':`<span>${l} <b>${typeof v==='number'?pc(v,s):esc(v)}</b></span>`;
    return `<div class="sjs-card" data-sjs-g><h4>1~5년 이익 성장률은 왜 이렇게 잡았나</h4>
     <p>${esc(g.meaning)} ${esc(g.src_text)}.</p>
     ${g.note?`<p><b>분석 메모:</b> ${esc(g.note)}</p>`:''}
     <table style="table-layout:fixed"><thead><tr><th style="width:12%">시나리오</th><th style="width:10%">성장률</th><th>판단 근거</th></tr></thead><tbody>
     ${['bear','base','bull'].filter(k=>g.g[k]!=null).map(k=>`<tr><td class="k">${L[k]}</td><td class="n">${pc(g.g[k])}</td><td>${esc((g.why||{})[k]||'')}</td></tr>`).join('')}
     </tbody></table>
     <div class="sjs-facts">${chip('매출 연평균(5년)',f.rev5,1)}${chip('매출 연평균(10년)',f.rev10,1)}${chip('순이익 3년 평균 증가율(5년)',f.ni5,1)}${chip('정상 ROE×재투자로 가능한 성장',f.sgr)}${chip('주가에 반영된 성장(역DCF)',f.implied,1)}</div>
     <p class="sjs-src">과거 수치는 DART 연간 실적, 정상 ROE·현금전환율은 아래 '가정'과 같은 값이에요. 낙관이 과거 최고 구간보다 높거나 기준이 재투자로 가능한 성장보다 높으면 그만큼 새 성장 동력이 실제로 확인돼야 해요.</p></div>`;
  }
  function sjsCard(s){
    if(s.skip) return `<div class="sjs-card" data-sjs-s><h4>서준식식 채권형 주식 기대수익률</h4><p>${esc(s.skip)}.</p></div>`;
    const m=s[s.main]||s.book, e=s.er;
    const cls=e==null?'sjs-hold':e>=s.target?'sjs-buy':e>=s.sell?'sjs-hold':'sjs-sell';
    const years=Object.keys(s.roe_hist||{});
    const roeTxt=years.slice(-6).map(y=>`${y} ${s.roe_hist[y].toFixed(1)}%`).join(' · ');
    const row=(l,x,note)=>x?`<tr><td>${l}</td><td class="n">${x.roe.toFixed(1)}%</td><td class="n">${fmt(x.bps10)}</td><td class="n"><b>${pc(x.er)}</b></td><td class="n">${fmt(x.buy15)}</td><td>${note}</td></tr>`:'';
    const ck=(s.checks||[]).map(c=>`<tr><td>${c.ok?'<span class="sjs-ok">✓</span>':'<span class="sjs-no">✗</span>'} ${esc(c.k)}</td><td>${esc(c.why)}</td></tr>`).join('');
    return `<div class="sjs-card" data-sjs-s><h4>서준식식 채권형 주식 기대수익률 <span class="sjs-src">『다시 쓰는 주식 투자 교과서』 5단계 · 주식을 10년 만기 채권으로 봐요</span></h4>
     <p><span class="sjs-big">${e==null?'–':'연 '+pc(e)}</span><span class="sjs-tag ${cls}">${esc(s.verdict||'')}</span></p>
     <p>지금 주가 ${fmt(s.price)}원에 사서 10년 들고 있을 때, 회사가 ${m.roe.toFixed(1)}%의 ROE로 장부가치를 불린다면 받을 수 있는 연 수익률이에요. 책의 기준은 <b>${s.target}% 이상이면 매수</b>, 시장 기대수익률인 <b>${s.sell}% 근처로 내려오면 매도</b>예요.
     ${s.main==='norm'?` 과거 ROE가 들쭉날쭉해 최근 3년 가중평균 대신 정상 이익 기준 ROE를 썼어요.`:''}</p>
     <ol class="sjs-steps">
      <li><b>현재 주가와 주당순자산(BPS)</b>: 주가 ${fmt(s.price)}원, BPS ${fmt(s.bps)}원 → PBR ${s.pbr.toFixed(2)}배</li>
      <li><b>미래 10년 평균 ROE 추정</b>: 과거 ROE ${roeTxt}${s.eq_est?' <span class="sjs-src">(연말 자기자본은 순이익·배당으로 거꾸로 추정)</span>':''} → 최근 3년 가중평균(3:2:1) ${s.roe_w.toFixed(1)}%${s.roe_norm!=null?`, 정상 이익 기준 ${(+s.roe_norm).toFixed(1)}%`:''} → <b>${m.roe.toFixed(1)}% 사용</b></li>
      <li><b>10년 뒤 BPS</b> = ${fmt(s.bps)} × (1+${m.roe.toFixed(1)}%)<sup>10</sup>(복리승수 ${m.mult}) = <b>${fmt(m.bps10)}원</b></li>
      <li><b>기대수익률</b> = (${fmt(m.bps10)} ÷ ${fmt(s.price)})<sup>1/10</sup> − 1 = <b>연 ${pc(e)}</b> (10년 뒤 주가가 순자산과 같아진다고 가정)</li>
      <li><b>판단</b>: 목표 ${s.target}%로 되돌린 매수 가능 주가 = ${fmt(m.bps10)} ÷ 1.15<sup>10</sup> = <b>${fmt(m.buy15)}원</b>(현재가 대비 ${pc((m.buy15/s.price-1)*100,1)}), 목표 12%면 ${fmt(m.buy12)}원</li>
     </ol>
     <p>거꾸로 보면, 지금 주가는 앞으로 10년간 ROE를 <b>${s.need15.toFixed(1)}%</b> 내야 연 15%, <b>${s.need10.toFixed(1)}%</b> 내야 연 10%를 줘요. 이 회사가 그 ROE를 꾸준히 낼 수 있는지가 핵심 질문이에요.</p>
     <table><thead><tr><th>계산 방식</th><th>ROE</th><th>10년 뒤 BPS(원)</th><th>연 기대수익률</th><th>15% 매수가(원)</th><th>설명</th></tr></thead><tbody>
      ${row('책 기본(최근 3년 가중 ROE)',s.book,'10년 뒤 PBR 1배')}
      ${row('사이클 보정(정상 이익 ROE)',s.norm,'적정가 모델의 정상 이익 ÷ 현재 자기자본')}
      ${row(`PBR 보정(${s.main==='norm'?'정상 이익 ROE':'3년 가중 ROE'})`,s.adj,`10년 뒤에도 과거 연말 평균 PBR ${s.pbr_hist!=null?s.pbr_hist.toFixed(2)+'배':''}(최대 3배)를 받는다고 가정`)}
     </tbody></table>
     <h4>책의 '채권형 주식' 체크리스트 (${s.fit}/4)</h4>
     <table><tbody>${ck}</tbody></table>
     <p class="sjs-src">${s.fit>=3?'조건을 대체로 갖춰 이 방법의 신뢰도가 높은 편이에요.':'조건에서 벗어나는 부분이 있어 이 숫자는 참고용이에요. 경기순환·적자·ROE 변동이 큰 회사는 위의 적정가(시나리오·사이클 반영)를 우선 보세요.'} 이익을 모두 같은 ROE로 재투자한다고 보는 책의 단순화라 배당·자사주·증자는 따로 반영하지 않아요. 투자 권유가 아니에요.</p></div>`;
  }
  function tick(){
    if(!DATA) return;
    const sel=document.getElementById('co-select'), box=document.getElementById('co-value');
    if(!sel||!box) return;
    const code=sel.value, e=DATA[code];
    if(!e||box.querySelector(`[data-sjs="${code}"]`)) return;
    box.querySelectorAll('[data-sjs]').forEach(x=>x.remove());
    const wrap=document.createElement('div'); wrap.setAttribute('data-sjs',code);
    wrap.innerHTML=(e.g_why?growthCard(e.g_why):'')+(e.sjs?sjsCard(e.sjs):'');
    let anchor=null;
    box.querySelectorAll('table').forEach(t=>{if(!anchor&&/1~5년 이익 성장률/.test(t.tHead?t.tHead.textContent:''))anchor=t.closest('.tbl')||t;});
    if(anchor) anchor.after(wrap); else box.appendChild(wrap);
  }
  /* 회사 비교표(#co-table)에 '10년 연 기대수익률(서준식)' 열 추가 (12/25 채진 요청, 정렬 가능).
     5년 기대수익률(리포트·점검·평균)과 기간·방법이 달라 평균에는 섞지 않고 따로 둬요. 표를 그리는 코드는 업종마다 달라서
     표가 다시 그려질 때마다 열을 덧붙이고, 이 열의 정렬은 여기서 직접 행 순서를 바꿔요. 다른 열 제목을 누르면 이 정렬은 풀려요. */
  let colSort=0; // 0=없음, -1=높은 순, 1=낮은 순
  const cssT=document.createElement('style');
  cssT.textContent=`#co-table th.sjs-th{cursor:pointer;white-space:nowrap}#co-table td.sjs-td{white-space:nowrap}#co-table td.sjs-td small{display:block;font-size:10px;color:var(--muted,#888);font-weight:400}`;
  document.head.appendChild(cssT);
  const erOf=code=>{const e=DATA&&DATA[code];return e&&e.sjs&&e.sjs.er!=null?e.sjs.er:null};
  function tableTick(){
    const tbl=document.getElementById('co-table'); if(!tbl||!DATA||!tbl.tHead) return;
    const hr=tbl.tHead.rows; if(!hr.length) return;
    const last=hr[hr.length-1];
    if(!last.querySelector('th.sjs-th')){
      if(hr.length>1){const g=document.createElement('th');g.className='grp sjs-grp';g.textContent='10년 연 기대수익률';
        g.title='서준식식 채권형 주식 계산: (10년 뒤 BPS ÷ 주가)^(1/10) − 1. 10년 뒤 BPS = BPS × (1+추정 ROE)^10. 15% 이상 매수, 10% 미만 매도 검토. 5년 기대수익률과 기간·방법이 달라 평균에 넣지 않았어요.';hr[0].appendChild(g);}
      const th=document.createElement('th');th.className='sjs-th';th.setAttribute('data-num','1');th.title='눌러서 정렬 · 서준식식 10년 연 기대수익률';
      th.innerHTML=`서준식<span class="sarr">${colSort?(colSort>0?'▲':'▼'):'↕'}</span>`;
      th.onclick=()=>{colSort=colSort===-1?1:-1;sortRows(tbl);tbl.querySelectorAll('th.sjs-th .sarr').forEach(x=>x.textContent=colSort>0?'▲':'▼');
        tbl.querySelectorAll('thead th.sort .sarr').forEach(x=>x.textContent='↕');};
      last.appendChild(th);
      // 다른 열을 누르면 그 표의 정렬로 돌아가요
      tbl.tHead.querySelectorAll('th.sort').forEach(x=>x.addEventListener('click',()=>{colSort=0},true));
    }
    let added=false;
    tbl.tBodies[0]&&[...tbl.tBodies[0].rows].forEach(tr=>{
      if(tr.querySelector('td.sjs-td')) return;
      const code=tr.dataset.code; const td=document.createElement('td');td.className='num sjs-td';
      const e=DATA[code]&&DATA[code].sjs, v=erOf(code);
      if(v==null){td.textContent='–';}
      else{td.className+=' '+(v>=15?'up':v<10?'down':'');td.style.fontWeight='600';
        td.innerHTML=`${v>=0?'+':''}${v.toFixed(1)}%<small>${v>=15?'매수':v>=10?'보유':'매도 검토'}${e.fit<=1?' · 참고':''}</small>`;
        td.title=`ROE ${(e[e.main]||e.book).roe}% 가정 · 책 조건 ${e.fit}/4${e.fit<=1?' (조건 미충족이라 참고용)':''}`;}
      tr.appendChild(td);added=true;
    });
    if(added&&colSort) sortRows(tbl);
  }
  function sortRows(tbl){
    const tb=tbl.tBodies[0]; if(!tb) return;
    const rows=[...tb.rows];
    rows.sort((a,b)=>{const x=erOf(a.dataset.code),y=erOf(b.dataset.code);
      if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;return colSort>0?x-y:y-x;});
    rows.forEach(r=>tb.appendChild(r));
  }
  const tickAll=()=>{tick();tableTick();};
  let t=null; new MutationObserver(()=>{clearTimeout(t);t=setTimeout(tickAll,150);}).observe(document.documentElement,{childList:true,subtree:true});
  window.SJS={refresh:tickAll};
})();
