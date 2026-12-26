/* 괴리율 +50% 모아보기 — 모든 업종 대시보드의 valuation.json을 읽어 기준 시나리오 괴리율이 기준 이상인 종목을 모은다.
   업종 목록은 ① config/industries.json(업종 등록부, GitHub 원본) ② 공용 메뉴(shared/nav.js)의 목록을 합쳐 자동으로 찾는다.
   그래서 새 업종 대시보드가 생기면 따로 고치지 않아도 포함된다(docs/<업종>/data/valuation.json이 있으면 됨).
   값은 live-data 브랜치(장중 10분 간격 시세 반영)를 먼저 읽고, 없거나 더 오래됐으면 배포본을 쓴다. 5분마다 다시 읽는다. */
(function(){
  const RAW='https://raw.githubusercontent.com/lifeisgreathehe-cyber/kcosmetics-dashboard/';
  const $=s=>document.querySelector(s);
  const fin=x=>x!=null&&isFinite(x);
  const fmt=(v,d=0)=>fin(v)?Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d}):'–';
  const pct=v=>fin(v)?(v>=0?'+':'')+v.toFixed(1)+'%':'–';
  const cls=v=>fin(v)?(v>=0?'up':'down'):'';
  const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const NOT_IND=new Set(['backtest','report','ir','picks','upside50','valueup']);

  async function J(u){try{const r=await fetch(u,{cache:'no-store'});if(!r.ok)return null;return await r.json()}catch(e){return null}}
  async function T(u){try{const r=await fetch(u,{cache:'no-store'});if(!r.ok)return null;return await r.text()}catch(e){return null}}

  // 업종 찾기: key → 이름. 화장품은 루트(docs/)라 key ''.
  async function industries(){
    const m=new Map();
    const nav=await T('../shared/nav.js');
    if(nav){const re=/\['([a-z0-9_]*)\/?','([^']+)'\]/g;let x;while((x=re.exec(nav))){const k=x[1];if(!NOT_IND.has(k)&&!m.has(k))m.set(k,x[2]);}}
    const reg=await J(RAW+'main/config/industries.json?t='+Date.now());
    if(reg&&Array.isArray(reg.industries))reg.industries.forEach(e=>{if(!e||!e.key||e.key[0]==='_')return;
      const k=e.key==='cosmetics'?'':e.key; if(!NOT_IND.has(k)&&!m.has(k))m.set(k,e.name||k);});
    if(!m.size)m.set('','화장품');
    return [...m.entries()].map(([key,name])=>({key,name}));
  }

  async function loadInd(ind){
    const p=ind.key?ind.key+'/':'';
    const [live,dep]=await Promise.all([J(RAW+'live-data/'+p+'valuation.json?t='+Date.now()),J('../'+p+'data/valuation.json?t='+Date.now())]);
    let v=dep, src='배포본';
    if(live&&live.companies&&(!dep||String(live.updated||'')>=String(dep.updated||''))){v=live;src='실시간';}
    if(!v||!v.companies)return null;
    return {ind,v,src};
  }

  // 회사 한 곳의 적정가·괴리율과 방식·주의 표시
  function row(ind,code,c){
    let sc=null,meth='dcf';
    if(c.dcf&&c.dcf.scenarios&&c.dcf.scenarios.base){sc=c.dcf.scenarios;
      if(c.dcf.pipeline_added)meth='pipe'; else if(c.fin)meth='fin';}
    else if(c.rnpv&&c.rnpv.scenarios&&c.rnpv.scenarios.base&&c.rnpv.scenarios.base.per_share!=null){sc=c.rnpv.scenarios;meth='rnpv';}
    else if(c.alt&&c.alt.scenarios&&c.alt.scenarios.base){sc=c.alt.scenarios;meth='alt';}
    if(!sc||!fin(sc.base.upside))return null;
    // ercols.js가 쓰는 모양(dcf.scenarios, dcf.r)을 맞춰 준다(원본은 건드리지 않음)
    const vv=Object.assign({},c);
    if(!c.dcf)vv.dcf={scenarios:sc,r:(meth==='rnpv'?c.rnpv.r:c.alt&&c.alt.r)||null};
    const flags=[];
    if(c.price_stale)flags.push(['red','시세 오래됨('+c.price_stale+')','마지막 시세 '+c.price_stale+' — 45일 넘게 갱신되지 않아 괴리율을 믿기 어려워요']);
    if(meth==='alt')flags.push(['red','대체 적정가','적자·정상 이익 미정 → 회복 확률 가중 자산가치']);
    if(meth==='rnpv')flags.push(['red','rNPV','임상 성공 확률 가중 파이프라인 가치']);
    if(meth==='pipe')flags.push(['blue','파이프라인 포함','이익 기반 가치 + 임상 파이프라인 가치']);
    if(meth==='fin')flags.push(['','P/B-ROE','금융사: 정상 ROE 기반 적정 PBR']);
    const nc=c.dcf&&c.dcf.net_cash_added!=null?c.dcf.net_cash_added:c.net_cash, mc=c.mcap_eff||c.mcap;
    if(fin(nc)&&fin(mc)&&mc>0&&nc/mc>=0.5)flags.push(['red','순현금 큼','순현금이 시총의 '+Math.round(nc/mc*100)+'% — 괴리율의 큰 몫이 현금']);
    if(sc.bear&&fin(sc.bear.upside)&&sc.bear.upside<0)flags.push(['red','비관에선 하락','비관 시나리오 '+pct(sc.bear.upside)]);
    if(sc.base.upside>=200)flags.push(['','괴리율 200%↑','가정이 과하지 않은지 회사 화면에서 확인']);
    if(c.skip)flags.push(['red','계산 보류',String(c.skip)]);
    return {ind:ind.key,indName:ind.name,code,name:c.name||code,group:c.group||'',price:c.price,pdate:c.price_date,mcap:c.mcap,
      fv:sc.base.per_share,up:sc.base.upside,bear:sc.bear&&sc.bear.upside,bull:sc.bull&&sc.bull.upside,meth,flags,
      erd:ERC.dcf(vv),erl:ERC.lens(vv),era:ERC.avg(vv),
      href:'../'+(ind.key?ind.key+'/':'')+'?co='+encodeURIComponent(code)+'#companies'};
  }

  let ALL=[],SRC=[],sortK='up',sortD=-1,lastSig='';
  const COLS=[['indName','업종',0],['name','회사',0],['price','현재가',1],['mcap','시가총액(억)',1],['fv','적정주가',1],['up','괴리율',1],['bear','비관',1],['bull','낙관',1],['erd','리포트',1],['erl','점검',1],['era','평균',1],['flags','방식·주의',0]];

  async function load(){
    const inds=await industries();
    const res=(await Promise.all(inds.map(loadInd))).filter(Boolean);
    const rows=[];
    res.forEach(({ind,v})=>Object.entries(v.companies).forEach(([code,c])=>{const r=row(ind,code,c);if(r)rows.push(r)}));
    const sig=rows.map(r=>r.code+r.price+r.up).join('|');
    if(sig===lastSig)return; lastSig=sig;
    ALL=rows;SRC=res;
    const sel=$('#f-ind'),cur=sel.value;
    sel.innerHTML='<option value="">전체</option>'+res.map(({ind})=>`<option value="${esc(ind.key||'cosmetics')}">${esc(ind.name)}</option>`).join('');
    sel.value=cur;
    const upd=res.map(r=>r.v.updated).filter(Boolean).sort();
    $('#meta').innerHTML=`${res.length}개 업종 · ${rows.length.toLocaleString()}개사 계산<br>값 기준 ${upd.length?upd[upd.length-1]:'–'} · 5분마다 다시 읽음`;
    render();
  }

  function render(){
    const min=parseFloat($('#f-min').value), ind=$('#f-ind').value, meth=$('#f-meth').value, clean=$('#f-clean').checked, q=$('#f-q').value.trim().toLowerCase();
    const th=fin(min)?min:50;
    let L=ALL.filter(r=>r.up>=th&&(ind===''||(r.ind||'cosmetics')===ind)&&(!meth||r.meth===meth)
      &&(!clean||!r.flags.some(f=>f[0]==='red'))&&(!q||r.name.toLowerCase().includes(q)||r.code.includes(q)));
    const key=r=>sortK==='flags'?r.flags.length:r[sortK];
    L.sort((a,b)=>{const x=key(a),y=key(b);
      if(typeof x==='string'||typeof y==='string')return sortD*String(x||'').localeCompare(String(y||''),'ko');
      const fx=fin(x),fy=fin(y); if(!fx&&!fy)return 0; if(!fx)return 1; if(!fy)return -1; return sortD*(x-y)});
    // 요약 타일
    const base=ALL.filter(r=>r.up>=th), byInd={};
    base.forEach(r=>byInd[r.indName]=(byInd[r.indName]||0)+1);
    const top=Object.entries(byInd).sort((a,b)=>b[1]-a[1]).slice(0,3).map(([n,k])=>`${n} ${k}`).join(' · ');
    const cl=base.filter(r=>!r.flags.some(f=>f[0]==='red')).length;
    const med=a=>{a=a.filter(fin).sort((x,y)=>x-y);return a.length?a[Math.floor(a.length/2)]:null};
    $('#kpis').innerHTML=[
      ['괴리율 '+th+'% 이상',base.length.toLocaleString()+'개사','전체 '+ALL.length.toLocaleString()+'개사 중'],
      ['주의 표시 없는 종목',cl.toLocaleString()+'개사','시세 오래됨·대체 적정가·rNPV·순현금·비관 하락 제외'],
      ['많은 업종',top||'–','업종별 종목 수'],
      ['5년 연 기대수익률 중앙값(평균 열)',pct(med(base.map(r=>r.era))),'리포트·점검 평균']
    ].map(([l,v,s])=>`<div class="kpi"><div class="l">${l}</div><div class="v${String(v).length>12?' sm':''}">${v}</div><div class="s">${s}</div></div>`).join('');
    const H=COLS.map(([k,n,num])=>`<th class="${num?'':'l'}" data-k="${k}" ${k===sortK?`aria-sort="${sortD>0?'ascending':'descending'}"`:''} ${['erd','erl','era'].includes(k)?`title="${esc(ERC.title)}"`:''}>${n}${k===sortK?(sortD>0?' ▲':' ▼'):''}</th>`).join('');
    const B=L.map(r=>`<tr>
      <td class="l">${esc(r.indName)}</td>
      <td class="l co"><a href="${esc(r.href)}">${esc(r.name)}</a><span class="sub">${esc(r.code)}${r.group?' · '+esc(r.group):''}</span></td>
      <td class="num">${fmt(r.price)}${r.pdate?`<span class="pd">${esc(String(r.pdate).slice(5,10))}</span>`:''}</td>
      <td class="num">${fmt(fin(r.mcap)?r.mcap/100:null)}</td>
      <td class="num">${fmt(r.fv)}</td>
      <td class="num ${cls(r.up)}" style="font-weight:600">${pct(r.up)}</td>
      <td class="num ${cls(r.bear)}">${pct(r.bear)}</td>
      <td class="num ${cls(r.bull)}">${pct(r.bull)}</td>
      <td class="num ${cls(r.erd)}">${pct(r.erd)}</td><td class="num ${cls(r.erl)}">${pct(r.erl)}</td><td class="num ${cls(r.era)}" style="font-weight:600">${pct(r.era)}</td>
      <td class="flags">${r.flags.map(f=>`<span class="tag ${f[0]}" title="${esc(f[2])}">${esc(f[1])}</span>`).join('')||'<span class="muted">이익 기반</span>'}</td></tr>`).join('');
    $('#tbl').innerHTML=`<thead><tr>${H}</tr></thead><tbody>${B||`<tr><td class="l" colspan="${COLS.length}">조건에 맞는 종목이 없어요.</td></tr>`}</tbody>`;
    $('#tbl').querySelectorAll('th[data-k]').forEach(t=>t.onclick=()=>{const k=t.dataset.k;if(k===sortK)sortD=-sortD;else{sortK=k;sortD=(k==='name'||k==='indName')?1:-1}render()});
    const live=SRC.filter(s=>s.src==='실시간').length;
    $('#foot').textContent=`${L.length}개 표시 · 시가총액 단위 억원 · 비관·낙관은 각 시나리오 적정가의 현재가 대비 · 업종 ${SRC.length}곳 중 ${live}곳은 장중 실시간 계산값, 나머지는 배포본 값`;
  }

  ['#f-min','#f-ind','#f-meth','#f-clean','#f-q'].forEach(s=>$(s).addEventListener('input',render));
  // 주소로 조건 넘기기: ?min=100&ind=bio
  const P=new URLSearchParams(location.search);
  if(P.get('min'))$('#f-min').value=P.get('min');
  load().then(()=>{if(P.get('ind')){$('#f-ind').value=P.get('ind');render();}});
  setInterval(load,5*60*1000);
})();
