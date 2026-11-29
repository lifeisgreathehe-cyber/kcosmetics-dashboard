/* 분기 실적표에 연환산(분기×4) 영업이익·순이익과 분기말 시가총액 기준 POR·PER 행을 끼워 넣는다.
   시가총액(분기말) = 분기 마지막 달 월말 수정주가 × 현재 유효 주식수(mcap_eff ÷ 현재가, 자사주 제외·우선주 환산).
   수정주가라 액면분할·무상증자는 자동 보정되지만 유상증자·자사주 소각 등 주식수 변화는 반영되지 않는 근사값. */
(function(){
  const f0=n=>Math.round(n).toLocaleString('ko-KR');
  function qEndPrice(sh,key){
    if(!sh||!sh.months||!sh.close)return null;
    const m=/^(\d{4})Q([1-4])$/.exec(key);if(!m)return null;
    const ym=m[1]+'-'+String(+m[2]*3).padStart(2,'0');
    let i=sh.months.indexOf(ym);
    if(i<0){ // 분기말 월이 아직 없으면(진행 중) 그 이전 가장 가까운 달
      for(let j=sh.months.length-1;j>=0;j--)if(sh.months[j]<=ym){i=j;break}
      if(i<0||sh.months[i]<ym.slice(0,5)+String(+m[2]*3-2).padStart(2,'0'))return null;
    }
    const p=sh.close[i];return p>0?p:null;
  }
  function render(tbl,keys,get,o){
    const t=tbl&&tbl.querySelector('table');if(!t)return;
    const v=o.v||{}, eok=o.eok, sh=o.price;
    const mc=v.mcap_eff||v.mcap, shares=mc&&v.price?mc/v.price:null; // 시총 단위 그대로(주가 원당)
    const mcapAt=k=>{const p=qEndPrice(sh,k);return p&&shares?p*shares:null};
    const rows=[...t.tBodies[0].rows];
    const find=re=>rows.find(r=>re.test(r.cells[0].textContent.trim()));
    const lab=(a,b)=>`<td style="color:var(--ink-2);font-size:12px;padding-left:14px">${a}<br><span style="font-size:10.5px">${b}</span></td>`;
    const add=(after,m,name,mult)=>{
      if(!after)return;
      const ann=`<tr class="qx">${lab('연환산 '+name,'분기 × 4')}${keys.map(k=>{const x=(get(k)||{})[m];
        return `<td class="num" style="color:var(--ink-2)">${x==null?'–':f0(eok(x*4))}</td>`}).join('')}</tr>`;
      const rat=`<tr class="qx">${lab('연환산 '+mult,'분기말 시총 ÷ 연환산')}${keys.map(k=>{const x=(get(k)||{})[m],c=mcapAt(k);
        if(x==null||!c)return '<td class="num">–</td>';
        if(x<=0)return `<td class="num down" style="font-size:12px">${m==='op'?'영업적자':'적자'}</td>`;
        const r=c/(x*4);return `<td class="num" title="분기말 시총 ${f0(eok(c))}억 ÷ 연환산 ${f0(eok(x*4))}억">${r>=1000?'999+':r.toFixed(1)}배</td>`}).join('')}</tr>`;
      after.insertAdjacentHTML('afterend',ann+rat);
    };
    add(find(/^영업이익$/),'op','영업이익','POR');
    add(find(/순이익$/),'ni',o.niLabel||'순이익','PER');
    // 최근 분기 연환산을 현재 시가총액과 비교한 한 줄
    const last=keys[keys.length-1], L=get(last)||{};
    const cur=(x,n)=>x==null||!mc?null:x<=0?`${n} 적자`:`${n} ${(mc/(x*4)).toFixed(1)}배`;
    const parts=[cur(L.op,'POR'),cur(L.ni,'PER')].filter(Boolean);
    let note=tbl.querySelector('.qx-note');
    if(!note){note=document.createElement('p');note.className='src qx-note';tbl.appendChild(note)}
    note.innerHTML=`연환산 POR·PER = 분기말 시가총액 ÷ (분기 이익 × 4). 분기말 시가총액은 분기 마지막 달 월말 수정주가 × 현재 유효 주식수(자사주 제외)로 추정했어요(유상증자·소각 등 주식수 변화는 미반영). 계절성이 큰 회사는 분기 하나를 4배 하면 과대·과소 평가될 수 있으니 TTM PER과 함께 보세요.`+
      (parts.length?` <b>현재 시총(${f0(eok(mc))}억) ÷ ${last} 연환산: ${parts.join(' · ')}</b>`:'');
  }
  window.QMult={render};
})();
