/* 보유 지분 가치(순현금 밖): 상장 자회사·투자회사 시가 + 시총 대비 의미 있는 비상장 지분 추정가치.
   데이터: data/holdings.json (scripts/holdings.py, DART 타법인 출자현황 + 네이버 현재가, 매일 갱신).
   희석: data/dilution.json (scripts/dilution.py, 최근 정기보고서의 미상환 CB·BW·조건부자본증권·전환우선주·미행사 스톡옵션)
         → 희석 반영 시가총액 = 시가총액 + 희석 가능 주식 수 × 현재가, 빨간 글씨.
   부동산: data/realestate.json (scripts/realestate.py, 최근 사업보고서 주석의 토지·건물·투자부동산 장부가 + 투자부동산 공정가치·공시지가)
   사용: 시가총액 타일 sub에 Holdings.sub(code), 타일 아래에 Holdings.block(code).
   데이터가 늦게 와도 자리표시(span·div)를 나중에 채운다. 적정가에는 더하지 않는다(연결 실적·지분법 이익과 중복). */
(function(){
  let H=null, DL=null, RE=null;
  const V=code=>{try{return typeof VAL==='function'?VAL(code):null}catch(e){return null}};
  function dil(code){
    const r=DL&&DL.companies&&DL.companies[code], v=V(code);
    if(!r||!r.total||!v||!fin(v.price)||!fin(v.mcap)||v.price<=0)return null;
    const add=r.total*v.price/1e6;              // 백만원
    const shares=v.mcap*1e6/v.price;            // 현재 주식 수(보통주 환산, 자사주 포함)
    const itm=(r.items||[]).filter(x=>fin(x.price)&&x.price>0&&x.price<=v.price).reduce((a,x)=>a+x.shares,0);
    return {r,v,add,mcap:v.mcap+add,pct:r.total/shares*100,itm,itmPct:itm/shares*100};
  }
  const KN={CB:'CB',BW:'BW',CoCo:'조건부자본증권',EB:'EB',RCPS:'전환우선주',스톡옵션:'스톡옵션',전환증권:'전환증권'};
  const RED='color:#d32f2f;font-weight:600';
  const fin=x=>x!=null&&isFinite(x);
  const f0=x=>fin(x)?Math.round(x).toLocaleString('ko-KR'):'–';
  const p1=x=>fin(x)?(Math.abs(x)<1?x.toFixed(2):(Math.round(x*10)/10).toLocaleString("ko-KR"))+"%":"–";
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
  const pct=(a,m)=>fin(a)&&fin(m)&&m>0?Math.round(a/m*100):null;

  function subHTML(code){
    const d=dil(code);
    const dl=d?`<br><span style="${RED}">희석 반영 시총 ${f0(d.mcap/100)}억 (+${d.pct.toFixed(1)}%, ${Object.entries(d.r.by_kind).map(([k,n])=>`${KN[k]||k} ${f0(n)}주`).join('·')})</span>`:'';
    const re=RE&&RE.companies&&RE.companies[code];
    const rl=re&&!re.none&&fin(re.book)&&re.book>0?`<br>부동산 장부 ${f0(re.book)}억${re.has_mkt?` → 추정 시가 ${f0(re.mkt)}억`:' (시가 공시 없음)'}`:'';
    return rl+holdSub(code)+dl;
  }
  function holdSub(code){
    const r=H&&H.companies&&H.companies[code];
    if(!r||r.none)return '';
    const parts=[];
    if(r.listed_count){const q=pct(r.listed_total,r.mcap);parts.push(`상장 지분 시가 ${f0(r.listed_total)}억${q!=null?`(시총의 ${q}%)`:''}`)}
    if((r.unlisted||[]).length)parts.push(`비상장 주요 지분 추정 ${f0(r.unlisted_total)}억`);
    return parts.length?'<br>'+parts.join(' · '):'';
  }

  function dilBlock(code){
    const d=dil(code);const r0=DL&&DL.companies&&DL.companies[code];
    if(!d)return r0&&r0.report?`<p class="src" style="margin:2px 0 10px">희석 가능 주식: DART ${esc(r0.report)}에 미상환 CB·BW·전환우선주·미행사 스톡옵션이 없어요(${esc(r0.checked)} 확인).</p>`:'';
    const {r,v}=d;
    const rows=(r.items||[]).slice().sort((a,b)=>b.shares-a.shares).map(x=>{const itm=fin(x.price)&&x.price>0?x.price<=v.price:null;
      return `<tr><td class="l">${esc(KN[x.kind]||x.kind)}</td><td class="l" style="font-size:11.5px">${esc(x.name)}</td><td class="num">${f0(x.shares)}</td><td class="num">${fin(x.price)?f0(x.price):'–'}</td><td class="num">${f0(x.shares*v.price/1e8)}</td><td>${itm==null?'–':itm?'<span style="color:#d32f2f">전환 유리</span>':'현재가 아래'}</td></tr>`}).join('');
    return `<h4 style="${RED}">희석 반영 시가총액 ${f0(d.mcap/100)}억원 (+${d.pct.toFixed(1)}%)</h4>
     <p>아직 주식으로 바뀌지 않은 전환사채·신주인수권·전환우선주·스톡옵션이 모두 주식이 되면 ${f0(r.total)}주가 늘어나 지금 주식 수의 ${d.pct.toFixed(1)}%만큼 희석돼요. 현재가(${f0(v.price)}원)로 계산한 시가총액은 ${f0(v.mcap/100)}억 → <b style="color:#d32f2f">${f0(d.mcap/100)}억원</b>이에요.
     ${d.itm>0?`이 중 전환·행사가격이 현재가보다 낮아 실제로 주식이 될 가능성이 큰 물량은 ${f0(d.itm)}주(${d.itmPct.toFixed(1)}%)예요.`:'전환·행사가격이 모두 현재가보다 높아서 지금 주가라면 당장 주식으로 바뀔 유인은 작아요(다만 리픽싱으로 가격이 내려갈 수 있어요).'} 주당 적정가는 현재 주식 수 기준이라, 희석이 크면 그만큼 낮춰서 보세요.</p>
     <div class="tbl"><table><thead><tr><th class="l">종류</th><th class="l">내용</th><th>주식 수</th><th>전환·행사가(원)</th><th>현재가 환산(억)</th><th>현재가 대비</th></tr></thead><tbody>${rows}</tbody></table></div>
     <p class="src">자료: DART ${esc(r.report)} 본문의 미상환 전환사채·신주인수권부사채·조건부자본증권 발행현황, 전환주식 현황, 주식매수선택권 부여 현황(미행사 수량), ${esc(r.checked)} 확인. 보고서 기준일 이후의 전환·상환·신규 발행은 다음 정기보고서에 반영돼요.</p>`;
  }

  function reBlock(code){
    const r=RE&&RE.companies&&RE.companies[code], v=V(code);
    if(!r)return '';
    if(r.none)return `<p class="src" style="margin:2px 0 10px">보유 부동산: DART ${esc(r.report)||'사업보고서'} 주석에서 토지·투자부동산 금액을 찾지 못했어요(${esc(r.checked)} 확인).</p>`;
    const mc=v&&fin(v.mcap)?v.mcap/100:null;
    const row=(l,b,m,how)=>`<tr><td class="l">${l}</td><td class="num">${f0(b)}</td><td class="num">${fin(m)?f0(m):'–'}</td><td class="num">${fin(m)&&fin(b)?(m-b>=0?'+':'')+f0(m-b):'–'}</td><td class="l" style="font-size:11.5px">${how}</td></tr>`;
    const rows=[
      fin(r.land)?row('토지',r.land,fin(r.land_mkt)?r.land_mkt:null,esc(r.land_how)):'',
      fin(r.bldg)&&r.bldg>0?row('건물·구축물',r.bldg,r.bldg,'감가상각 뒤 장부가를 시가 대용'):'',
      fin(r.inv_book)||fin(r.inv_fv)?row('투자부동산',r.inv_book,r.inv_fv,fin(r.inv_fv)?'주석의 공정가치 공시':'공정가치 공시 없음'):'',
    ].join('');
    return `<h4>보유 부동산 (장부가 vs 시가 추정)</h4>
     <p>토지·건물·투자부동산 장부가는 <b>${f0(r.book)}억원</b>${r.has_mkt?`, 시가로 다시 보면 약 <b>${f0(r.mkt)}억원</b>(${r.gain>=0?'+':''}${f0(r.gain)}억)이에요.${mc&&fin(r.gain)?` 장부가와의 차이는 시가총액의 ${pct(r.gain,mc)}%예요.`:''}`:`이에요. 공시지가·공정가치를 공시하지 않아 시가는 추정하지 못했어요(토지는 오래전에 산 값이라 실제 시가가 더 높은 경우가 많아요).`}</p>
     <div class="tbl"><table><thead><tr><th class="l">구분</th><th>장부가(억)</th><th>시가 추정(억)</th><th>차이(억)</th><th class="l">근거</th></tr></thead><tbody>${rows}</tbody></table></div>
     <p class="src">자료: DART ${esc(r.report)} 연결재무제표 주석(유형자산 변동표의 기말 토지·건물·구축물, 투자부동산 공정가치, 토지 공시지가), ${esc(r.checked)} 확인. 토지 시가 = 공시지가 ÷ ${((RE.real_ratio||0.655)*100).toFixed(1)}%(2026년 표준지 공시지가 현실화율). 공장·본사처럼 영업에 쓰는 부동산은 이익을 만드는 자산이라 적정가에 따로 더하지 않았어요. 투자부동산이나 팔 수 있는 유휴 토지의 차이(시가 − 장부가)가 시가총액에 비해 크면 숨은 자산가치의 단서예요.</p>`;
  }
  function blockHTML(code){return reBlock(code)+holdBlock(code)+dilBlock(code)}
  function holdBlock(code){
    const r=H&&H.companies&&H.companies[code];
    if(!r)return '';
    if(r.none)return `<p class="src" style="margin:6px 0 10px">보유 지분: 상장 자회사·투자회사가 없고, 시가총액의 ${H.threshold_pct}% 넘는 비상장 지분도 없어요(DART ${esc(r.report)} 타법인 출자현황, ${esc(r.fetched)} 확인).</p>`;
    const L=r.listed||[],U=r.unlisted||[];
    const gain=fin(r.listed_total)&&fin(r.listed_book)&&r.listed_book>0?r.listed_total-r.listed_book:null;
    const lrows=L.map(x=>`<tr><td class="l">${esc(x.name)} <span style="color:#888;font-size:11px">${esc(x.code)}</span></td><td>${esc(x.kind)}</td><td class="num">${p1(x.stake)}</td><td class="num">${f0(x.value)}</td><td class="num">${f0(x.book)}</td><td class="num">${p1(x.pct_mcap)}</td><td class="l" style="font-size:11.5px">${f0(x.qty)}주 × ${f0(x.price)}원${x.how!=='주식 수 × 현재가'?' (지분율 × 시총)':''}</td></tr>`).join('')
      +(r.listed_more?`<tr><td class="l" colspan="3">그 밖의 상장 지분 ${r.listed_more}곳</td><td class="num">${f0(r.listed_more_value)}</td><td colspan="3"></td></tr>`:'');
    const urows=U.map(x=>`<tr><td class="l">${esc(x.name)}</td><td>${esc(x.kind)}</td><td class="num">${p1(x.stake)}</td><td class="num">${f0(x.value)}</td><td class="num">${f0(x.book)}</td><td class="num">${p1(x.pct_mcap)}</td><td class="l" style="font-size:11.5px">${esc(x.how)}${fin(x.ni)?` · 피투자사 순이익 ${f0(x.ni)}억`:''}</td></tr>`).join('');
    const head=`<thead><tr><th class="l">회사</th><th>구분</th><th>지분율</th><th>가치(억)</th><th>장부가(억)</th><th>시총 대비</th><th class="l">계산</th></tr></thead>`;
    const parent=fin(r.listed_parent)&&r.listed_parent>0;
    return `<h4>보유 지분 가치 (순현금 밖)</h4>
     <p>${r.listed_count?`상장 자회사·투자회사 ${r.listed_count}곳의 지분 시가는 <b>${f0(r.listed_total)}억원</b>으로 시가총액(${f0(r.mcap)}억)의 ${pct(r.listed_total,r.mcap)}%예요.${fin(gain)?` 장부가(${f0(r.listed_book)}억) 대비 ${gain>=0?'+':''}${f0(gain)}억 차이가 나요.`:''}`:'상장 자회사·투자회사 지분은 없어요.'}
     ${U.length?` 시가총액의 ${H.threshold_pct}% 이상인 비상장 지분은 ${U.length}곳, 추정가치 합계 <b>${f0(r.unlisted_total)}억원</b>이에요.`:` 시가총액의 ${H.threshold_pct}% 넘는 비상장 지분은 없어요.`}</p>
     ${L.length?`<div class="tbl"><table>${head}<tbody>${lrows}</tbody></table></div>`:''}
     ${U.length?`<div class="tbl"><table>${head}<tbody>${urows}</tbody></table></div>`:''}
     <p class="src">자료: DART ${esc(r.report)} 타법인 출자현황(보유 주식 수·지분율·장부가, ${esc(r.fetched)} 조회) × 네이버 금융 현재가(${esc(H.updated)}). 비상장 지분은 피투자회사가 흑자면 지분율 × 최근 사업연도 순이익 × PER ${H.unlisted_per}배(상장사 평균 PER에서 비유동성 할인 약 30%), 적자거나 이익 자료가 없으면 장부가로 봤어요. 장부가나 추정가치가 시가총액의 ${H.threshold_pct}% 이상인 지분만 보여 줘요.
     이 금액은 적정가에 <b>더하지 않았어요</b>: ${parent?'지분율 50% 넘는 연결 자회사는 이익과 현금이 이미 연결 실적·순현금에 들어 있고, ':''}관계회사(20~50%)는 지분법 이익이 순이익에 들어 있어 더하면 두 번 세게 돼요. 시가가 장부가보다 크게 높거나, 지분 가치가 시가총액에 가까우면(지주사 할인) 숨은 가치의 단서로 보세요. 주식 수는 보고서 기준일 이후 바뀌었을 수 있어요.</p>`;
  }

  function fill(){
    document.querySelectorAll('[data-hold-sub]').forEach(e=>{e.innerHTML=subHTML(e.dataset.holdSub)});
    document.querySelectorAll('[data-hold-block]').forEach(e=>{e.innerHTML=blockHTML(e.dataset.holdBlock)});
  }
  window.Holdings={
    sub(code){return `<span data-hold-sub="${esc(code)}">${subHTML(code)}</span>`},
    block(code){return `<div data-hold-block="${esc(code)}">${blockHTML(code)}</div>`},
  };
  /* 내재가치 계산을 못 한 회사(적자·보류) 화면처럼 자리표시가 없으면 리포트 끝에 붙인다.
     화면 스크립트가 함수 안에 있어 renderValueReport를 감쌀 수 없으므로 #co-value 변화를 지켜본다. */
  window.addEventListener('DOMContentLoaded',()=>{
    const box=document.getElementById('co-value');if(!box||!window.MutationObserver)return;
    new MutationObserver(()=>{if(box.querySelector('[data-hold-block]')||!box.innerHTML)return;
      const sel=document.getElementById('co-select');const code=sel&&sel.value;if(code)box.insertAdjacentHTML('beforeend',window.Holdings.block(code))}).observe(box,{childList:true});
  });
  fetch('data/holdings.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(j=>{H=j;fill()}).catch(()=>{});
  fetch('data/realestate.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(j=>{RE=j;fill()}).catch(()=>{});
  fetch('data/dilution.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(j=>{DL=j;fill()}).catch(()=>{});
})();
