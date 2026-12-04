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

  /* 연간 실적표: 마지막 연도 옆에 '최근 4분기 합'(TTM) 열, 순이익 아래 '현재 시총 기준 PER' 행.
     PER(현 시총) = 현재 시가총액(자사주 제외 mcap_eff) ÷ 그해(또는 최근 4분기) 순이익 — 지금 가격이 각 해 이익의 몇 배인지. */
  function annual(tbl,quarterly,o){
    const t=tbl&&tbl.querySelector('table');if(!t)return;
    const v=o.v||{}, eok=o.eok, mc=v.mcap_eff||v.mcap;
    const Qk=Object.keys(quarterly||{}).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort();
    const sum=(ks,m)=>{if(ks.length<4)return null;const xs=ks.map(k=>(quarterly[k]||{})[m]);return xs.every(x=>x!=null&&isFinite(x))?xs.reduce((a,b)=>a+b,0):null};
    const last4=Qk.slice(-4), prev4=Qk.slice(-8,-4);
    const consec=ks=>ks.length===4&&ks.every((k,i)=>{if(!i)return true;const a=ks[i-1],y=+a.slice(0,4),q=+a[5];return k===(q===4?(y+1)+'Q1':y+'Q'+(q+1))});
    const hasT=consec(last4);
    const T={},P={};
    ['rev','gp','op','ni'].forEach(m=>{T[m]=hasT?sum(last4,m):null;P[m]=consec(prev4)&&prev4[3]&&hasT?sum(prev4,m):null});
    const rows=[...t.tBodies[0].rows], hr=t.tHead&&t.tHead.rows[0];
    const yoy=(a,b)=>a==null||b==null||b===0?null:(a-b)/Math.abs(b)*100;
    if(hasT&&hr){
      hr.insertAdjacentHTML('beforeend',`<th title="${last4[0]}~${last4[3]} 4개 분기 합계" style="background:var(--bg-2,rgba(0,0,0,.03))">최근 4분기 합<br><span style="font-size:10.5px;font-weight:400">${last4[0]}~${last4[3]}</span></th>`);
      const map={'매출액':'rev','매출총이익':'gp','영업이익':'op'};
      rows.forEach(r=>{
        const lab=r.cells[0].textContent.trim();
        let m=map[lab]; if(!m&&/순이익$/.test(lab))m='ni';
        const st='style="background:var(--bg-2,rgba(0,0,0,.03))"';
        if(lab==='영업이익률'){const x=T.rev?T.op/T.rev*100:null;r.insertAdjacentHTML('beforeend',`<td class="num" ${st}>${x==null?'–':x.toFixed(1)+'%'}</td>`);return}
        if(!m){r.insertAdjacentHTML('beforeend',`<td class="num" ${st}>–</td>`);return}
        const x=T[m],y=(o.yoy||yoy)(x,P[m]);
        const cl=o.cls?o.cls(y):(y==null?'':y>=0?'up':'down'), tx=o.pct?o.pct(y):(y==null?'–':(y>=0?'+':'')+y.toFixed(1)+'%');
        r.insertAdjacentHTML('beforeend',`<td class="num" ${st} title="직전 4분기(${prev4[0]||''}~${prev4[3]||''}) 합계 대비">${x==null?'–':f0(eok(x))}<br><span class="${cl}" style="font-size:11px">${tx}</span></td>`);
      });
    }
    // 순이익 아래 PER(현재 시총 기준)
    const niRow=rows.find(r=>/순이익$/.test(r.cells[0].textContent.trim()));
    if(niRow&&mc&&hr){
      const ths=[...hr.cells].slice(1);
      const years=ths.map(th=>(th.firstChild&&th.firstChild.textContent||'').trim());
      const tds=years.map((y,i)=>{
        const isT=hasT&&i===years.length-1;
        const ni=isT?T.ni:(o.annual&&o.annual[y]||{}).ni;
        const st=isT?' style="background:var(--bg-2,rgba(0,0,0,.03))"':'';
        if(ni==null)return `<td class="num"${st}>–</td>`;
        if(ni<=0)return `<td class="num down"${st} style="font-size:12px">적자</td>`;
        const r=mc/ni;return `<td class="num"${st} title="현재 시총 ${f0(eok(mc))}억 ÷ ${isT?'최근 4분기':y+'년'} ${f0(eok(ni))}억">${r>=1000?'999+':r.toFixed(1)}배</td>`;
      }).join('');
      niRow.insertAdjacentHTML('afterend',`<tr class="qx"><td style="color:var(--ink-2);font-size:12px;padding-left:14px">PER (현재 시총 기준)<br><span style="font-size:10.5px">시총 ${f0(eok(mc))}억 ÷ 그해 이익</span></td>${tds}</tr>`);
    }
  }
  window.QMult={render,annual};
})();
