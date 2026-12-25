// 해외 주식 대시보드 (docs/global). 데이터: data/*.json (scripts/global/fetch.py → build.py)
(function(){
'use strict';
const $=s=>document.querySelector(s);
const REG={US:'미국',JP:'일본',CN:'중국',EU:'유럽'};
const CCY={USD:'달러',JPY:'엔',CNY:'위안',HKD:'홍콩달러',EUR:'유로',GBP:'파운드',CHF:'스위스프랑',DKK:'덴마크크로네',SEK:'스웨덴크로나',NOK:'노르웨이크로네',TWD:'대만달러',KRW:'원'};
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const COLORS=()=>['--s1','--s2','--s3','--s4','--s5','--s7','--s8','--s6'].map(css);
let D={}, charts={}, state={reg:'US',per:'1980',coReg:'ALL',sector:'',q:'',sort:'mcap_krw',dir:-1,co:null,gper:'10'};

// ---------- 숫자 ----------
function big(v){ if(v==null||!isFinite(v)) return '–'; const a=Math.abs(v), s=v<0?'-':'';
  if(a>=1e12) return s+(a/1e12).toLocaleString('ko-KR',{maximumFractionDigits:a>=1e14?0:1})+'조';
  if(a>=1e8) return s+Math.round(a/1e8).toLocaleString('ko-KR')+'억';
  if(a>=1e4) return s+Math.round(a/1e4).toLocaleString('ko-KR')+'만';
  return s+a.toLocaleString('ko-KR',{maximumFractionDigits:2}); }
const logt=f=>v=>{const m=v/Math.pow(10,Math.floor(Math.log10(Math.abs(v))+1e-9));return [1,2,3,5,7].some(k=>Math.abs(m-k)<1e-6)?f(v):'';};
const cname=c=>CCY[c]||c||'';
const money=(v,c)=>v==null?'–':big(v)+' '+cname(c);
const krw=v=>v==null||!isFinite(v)?'':'≈ '+big(v)+'원';
function px(v,c){ if(v==null) return '–'; const d=(c==='JPY'||c==='KRW')?0:(v>=1000?1:2); return v.toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d}); }
const pct=(v,d=1)=>v==null||!isFinite(v)?'–':(v*100).toFixed(d)+'%';
const spct=(v,d=1)=>v==null||!isFinite(v)?'–':(v>0?'+':'')+(v*100).toFixed(d)+'%';
const x2=v=>v==null||!isFinite(v)?'–':v.toFixed(1);
const cls=v=>v==null?'':(v>0?'up':v<0?'down':'');
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

async function J(p){ try{ const r=await fetch(p,{cache:'no-cache'}); return r.ok? r.json():null; }catch(e){ return null; } }

// ---------- 값 표시 플러그인(막대·점마다 숫자) ----------
const labelPlugin={id:'vlabels',afterDatasetsDraw(ch){ const o=ch.options.plugins.vlabels; if(!o||!o.on) return;
  const ctx=ch.ctx; ctx.save(); ctx.font='10.5px '+css('--font-mono'); ctx.fillStyle=css('--ink-2'); ctx.textAlign='center';
  ch.data.datasets.forEach((ds,i)=>{ const m=ch.getDatasetMeta(i); if(m.hidden) return; const n=m.data.length, step=Math.max(1,Math.ceil(n/(o.max||24)));
    m.data.forEach((el,j)=>{ const v=ds.data[j]; if(v==null||(n-1-j)%step) return; const y=v>=0?el.y-5:el.y+12; ctx.fillText(ds.vfmt?ds.vfmt(v):v,el.x,y); }); });
  ctx.restore(); }};
Chart.register(labelPlugin);
Chart.defaults.font.family=css('--font-body'); Chart.defaults.color=css('--ink-2'); Chart.defaults.borderColor=css('--line');
function mk(id,cfg){ if(charts[id]) charts[id].destroy(); const el=document.getElementById(id); if(!el) return; charts[id]=new Chart(el,cfg); return charts[id]; }

// ---------- 탭 ----------
function show(v){ document.querySelectorAll('[data-viewpanel]').forEach(s=>s.hidden=s.dataset.viewpanel!==v);
  document.querySelectorAll('nav.tabs a').forEach(a=>a.setAttribute('aria-current',a.dataset.view===v?'page':'false'));
  if(v==='company'&&!state.co&&D.rows) selectCo(D.rows[0].id); }
window.addEventListener('hashchange',()=>route());
function route(){ const h=location.hash.slice(1); const [v,arg]=h.split('='); if(v==='co'&&arg){ show('company'); selectCo(decodeURIComponent(arg)); return; }
  show(['market','companies','company','sources'].includes(v)?v:'market'); }

function segs(el,items,cur,on){ el.innerHTML=items.map(([k,n])=>`<button class="seg" aria-pressed="${k===cur}" data-k="${k}">${n}</button>`).join('');
  el.onclick=e=>{ const b=e.target.closest('button'); if(!b) return; el.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b)); on(b.dataset.k); }; }

// ---------- 기간 자르기 ----------
function cutFrom(per){ const y=new Date().getFullYear(); return per==='all'?'0000':per==='1980'?'1980-01':String(y-Number(per))+(new Date().toISOString().slice(4,7)); }
function seriesFor(o,per){ // 5년 이하는 주봉, 그 외 월봉
  const from=cutFrom(per); const useW=(per==='5')&&o.w&&o.w.length; const arr=useW?o.w:o.m; return arr.filter(p=>p[0]>=from); }

// ---------- 시장 탭 ----------
function renderKpis(){ const ix=D.indices||{}, cfg=[['^GSPC','S&P 500'],['^IXIC','나스닥'],['^N225','닛케이 225'],['000001.SS','상하이 종합'],['^HSI','항셍'],['^GDAXI','DAX'],['^STOXX50E','유로스톡스 50']];
  const k=cfg.filter(([s])=>ix[s]).map(([s,n])=>{ const o=ix[s], m=o.m, last=o.last||m[m.length-1][1]; const y1=m.find(p=>p[0]>=cutFrom('1')); const r=y1?last/y1[1]-1:null;
    return `<div class="kpi"><div class="l">${n}</div><div class="v">${px(last)}</div><div class="s ${cls(r)}">1년 ${spct(r)}</div></div>`; });
  const usd=(D.fx||{}).USD; if(usd) k.push(`<div class="kpi"><div class="l">원/달러 환율</div><div class="v">${px(usd,'KRW')}<small>원</small></div><div class="s">원화 환산 기준 · ${esc((D.fxj||{}).asof||'')}</div></div>`);
  $('#kpis').innerHTML=k.join(''); }

function lineCfg(datasets,opt={}){ const xs=datasets.flatMap(d=>d.data.length?[d.data[0].x,d.data[d.data.length-1].x]:[]); const xmin=Math.min(...xs), xmax=Math.max(...xs); return {type:'line',data:{datasets},options:{responsive:true,maintainAspectRatio:false,animation:false,parsing:false,normalized:true,
  interaction:{mode:'index',intersect:false},plugins:{legend:{position:'top',labels:{boxWidth:12}},vlabels:opt.labels||{on:false},
    tooltip:{callbacks:{title:it=>it[0]?.raw?.lab||'',label:c=>`${c.dataset.label}: ${opt.tfmt?opt.tfmt(c.raw.y,c.dataset):px(c.raw.y)}`}}},
  scales:Object.assign({x:{type:'linear',min:isFinite(xmin)?xmin:undefined,max:isFinite(xmax)?xmax:undefined,ticks:{callback:v=>{const y=Math.floor(v);return y;},maxTicksLimit:12}}},opt.scales||{})}}; }
const ymNum=s=>Number(s.slice(0,4))+(Number(s.slice(5,7))-1)/12+(s.length>7?(Number(s.slice(8,10))-1)/365:0);
const toXY=arr=>arr.map(p=>({x:ymNum(p[0]),y:p[1],lab:p[0]}));

function renderMarket(){ const reg=state.reg, rc=D.macroCfg.regions[reg], per=state.per, ix=D.indices||{}, col=COLORS();
  // 지수: 같은 나라 지수는 시작점=100 으로 맞추지 않고 각자 값(로그 축 여러 개 대신 첫 지수 기준 축 + 나머지 오른쪽)
  const dss=rc.indices.filter(([s])=>ix[s]).map(([s,n],i)=>({label:n,data:toXY(seriesFor(ix[s],per)),borderColor:col[i],backgroundColor:col[i],borderWidth:i?1.4:2,pointRadius:0,yAxisID:i?'y'+i:'y'}));
  const scales={y:{type:'logarithmic',position:'left',title:{display:true,text:rc.indices[0][1]},ticks:{callback:logt(big)}}};
  dss.slice(1).forEach((d,i)=>{ scales['y'+(i+1)]={type:'logarithmic',position:'right',display:i===0,grid:{drawOnChartArea:false},title:{display:i===0,text:d.label},ticks:{callback:logt(big)}}; });
  mk('c-ix',lineCfg(dss,{scales}));
  $('#ix-title').textContent=`${REG[reg]} 대표 지수 (로그 눈금)`;
  const main=ix[rc.main]; $('#ix-sub').textContent=`${dss.map(d=>d.label).join(' · ')} · 첫 지수는 왼쪽 축, 나머지는 오른쪽 축 · 기간이 5년이면 주말 종가, 그 외는 월말 종가`;
  $('#ix-src').textContent='출처: '+rc.indices.filter(([s])=>ix[s]).map(([s,n])=>`${n} ${ix[s].m[0][0].slice(0,4)}~ (${ix[s].src})`).join(' · ');
  // 선후행 표
  const ll=(D.leadlag?.regions||{})[reg]; $('#ll-sub').textContent=`${main?main.name:''} 기준 · 2000년 이후 월별 자료로 지표를 앞뒤로 밀어 가며 상관이 가장 큰 시차를 찾았어요. "선행"이면 그 지표가 지수보다 먼저 움직였다는 뜻이에요.`;
  if(ll){ $('#ll-table').innerHTML='<thead><tr><th>지표</th><th>판정</th><th>최고 상관 시차</th><th>상관계수</th><th>같은 달 상관</th><th>해석</th><th>최근 자료</th></tr></thead><tbody>'+
    ll.items.map(it=>{ const v=it.verdict||'–'; const kc=v.startsWith('선행')?'lead':v.startsWith('후행')?'lag':v.startsWith('관계')?'weak':'';
      const dir=it.r==null?'':(it.r>0?'지표가 오를 때 지수도 오름':'지표가 오를 때 지수는 내림');
      return `<tr><td>${esc(it.name)}</td><td><span class="pillv ${kc}">${esc(v)}</span></td><td class="num">${it.lag==null?'–':(it.lag>0?'+':'')+it.lag+'개월'}</td><td class="num">${it.r??'–'}</td><td class="num">${it.r0??'–'}</td><td class="l" style="white-space:normal;min-width:180px">${dir}</td><td class="num">${esc(it.last||'')}${it.stale?' <span class="pillv weak">갱신 중단</span>':''}</td></tr>`; }).join('')+'</tbody>'; }
  // 지표별 차트: 지수(왼쪽, 로그) + 지표(오른쪽)
  const g=$('#macro-grid'); Object.keys(charts).filter(k=>k.startsWith('m-')).forEach(k=>{charts[k].destroy(); delete charts[k];});
  g.innerHTML=rc.macro.filter(r=>D.macro[r[0]]).map((r,i)=>{ const it=(ll?.items||[]).find(x=>x.id===r[0])||{}; const v=it.verdict||''; const kc=v.startsWith('선행')?'lead':v.startsWith('후행')?'lag':v.startsWith('관계')?'weak':'';
    return `<div class="card"><h2>${esc(r[1])}${v?`<span class="pillv ${kc}">${esc(v)}</span>`:''}</h2><p class="sub">${esc(main?main.name:'')}(왼쪽, 로그) · ${esc(r[1])}(오른쪽${r[2]==='level'?', 로그':''})${it.stale?` · 이 지표는 ${esc(it.last)} 이후 갱신이 멈췄어요`:''}</p><div class="chart" style="height:400px"><canvas id="m-${i}"></canvas></div><div class="src">출처: ${esc(D.macro[r[0]].src)} (${esc(D.macro[r[0]].m[0][0].slice(0,4))}~)</div></div>`; }).join('');
  rc.macro.filter(r=>D.macro[r[0]]).forEach((r,i)=>{ const s=D.macro[r[0]]; const from=cutFrom(per);
    const a=main?toXY(main.m.filter(p=>p[0]>=from)):[], b=toXY(s.m.filter(p=>p[0]>=from&&(r[2]!=='level'||p[1]>0)));
    const minx=b.length?b[0].x:0; const a2=a.filter(p=>p.x>=minx-1);
    mk('m-'+i,lineCfg([{label:main?main.name:'',data:a2,borderColor:col[0],borderWidth:1.6,pointRadius:0,yAxisID:'y'},{label:r[1],data:b,borderColor:col[1],borderWidth:1.4,pointRadius:0,yAxisID:'y1'}],
      {scales:{y:{type:'logarithmic',ticks:{callback:logt(big)}},y1:{type:r[2]==='level'?'logarithmic':'linear',position:'right',grid:{drawOnChartArea:false},ticks:{callback:r[2]==='level'?logt(big):(v=>v)}}},tfmt:(v)=>px(v)}));
  });
  // 원/달러
  const k=D.macro.EXKOUS; if(k){ const from=cutFrom(per); mk('c-krw',lineCfg([{label:'원/달러',data:toXY(k.m.filter(p=>p[0]>=from)),borderColor:col[2],pointRadius:0,borderWidth:1.6}],{scales:{y:{type:'logarithmic',ticks:{callback:logt(big)}}}})); }
}

// ---------- 기업 비교 ----------
const COLS=[['name_ko','회사','l'],['region','나라','l'],['sector','업종','l'],['price','주가'],['chg','등락'],['mcap_krw','시가총액'],['pe','PER'],['pb','PBR'],['roe','ROE'],['opm','영업이익률'],['rev_yoy','매출 증가(4분기)'],['gap','적정가 괴리율'],['er5','5년 연 기대수익률'],['tgap','목표가 괴리율'],['r1','1년'],['r5','5년']];
function rowsF(){ return D.rows.filter(r=>(state.coReg==='ALL'||r.region===state.coReg)&&(!state.sector||r.sector===state.sector)&&(!state.q||(r.name_ko+' '+r.name+' '+r.id).toLowerCase().includes(state.q.toLowerCase()))); }
function cell(r,k){ switch(k){
  case 'name_ko': return `<td class="l"><b>${esc(r.name_ko)}</b><span class="sm">${esc(r.name)} · ${esc(r.id)}</span></td>`;
  case 'region': return `<td class="l">${REG[r.region]}</td>`;
  case 'sector': return `<td class="l">${esc(r.sector)}</td>`;
  case 'price': return `<td class="num">${px(r.price,r.ccy)} <small>${esc(r.ccy||'')}</small><span class="sm">${r.price_krw?Math.round(r.price_krw).toLocaleString('ko-KR')+'원':''}</span></td>`;
  case 'mcap_krw': return `<td class="num">${money(r.mcap,r.ccy)}<span class="sm">${krw(r.mcap_krw)}</span></td>`;
  case 'chg': case 'r1': case 'r5': case 'rev_yoy': case 'gap': case 'tgap': case 'er5': return `<td class="num ${cls(r[k])}">${spct(r[k])}</td>`;
  case 'roe': case 'opm': return `<td class="num">${pct(r[k])}</td>`;
  default: return `<td class="num">${x2(r[k])}</td>`; } }
function renderTable(){ const rs=rowsF().slice().sort((a,b)=>{ const k=state.sort, av=a[k], bv=b[k]; if(av==null&&bv==null) return 0; if(av==null) return 1; if(bv==null) return -1; return (typeof av==='string'?av.localeCompare(bv,'ko'):av-bv)*state.dir; });
  $('#gco-table').innerHTML='<thead><tr>'+COLS.map(([k,n,c])=>`<th class="sort ${c||''}" data-k="${k}" aria-sort="${state.sort===k?(state.dir>0?'ascending':'descending'):'none'}">${n}<span class="sarr">${state.sort===k?(state.dir>0?'▲':'▼'):'↕'}</span></th>`).join('')+'</tr></thead><tbody>'+
    rs.map(r=>`<tr data-id="${esc(r.id)}" tabindex="0">${COLS.map(([k])=>cell(r,k)).join('')}</tr>`).join('')+'</tbody>';
  $('#co-sub').textContent=`${rs.length}개사 · 주가 ${D.quotes_asof||''} 기준 · 재무는 최근 4분기 합계(stockanalysis) · 원화 환산은 오늘 환율`; }
function initTable(){ segs($('#co-reg'),[['ALL','전체'],['US','미국'],['JP','일본'],['CN','중국'],['EU','유럽']],'ALL',k=>{state.coReg=k;renderTable();});
  const secs=[...new Set(D.rows.map(r=>r.sector))].sort((a,b)=>a.localeCompare(b,'ko')); $('#co-sector').innerHTML='<option value="">업종 전체</option>'+secs.map(s=>`<option>${esc(s)}</option>`).join('');
  $('#co-sector').onchange=e=>{state.sector=e.target.value;renderTable();}; $('#co-q').oninput=e=>{state.q=e.target.value;renderTable();};
  $('#gco-table').onclick=e=>{ const th=e.target.closest('th.sort'); if(th){ const k=th.dataset.k; state.dir=state.sort===k?-state.dir:(['name_ko','region','sector'].includes(k)?1:-1); state.sort=k; renderTable(); return; }
    const tr=e.target.closest('tr[data-id]'); if(tr) location.hash='co='+encodeURIComponent(tr.dataset.id); };
  $('#gco-table').onkeydown=e=>{ if(e.key==='Enter'){ const tr=e.target.closest('tr[data-id]'); if(tr) location.hash='co='+encodeURIComponent(tr.dataset.id); } };
  renderTable(); }

// ---------- 기업 분석 ----------
function finTable(F,fccy,fx,quarterly,ttm){ if(!F||!F.rev) return '<p class="sub">재무 자료가 아직 없어요.</p>';
  let n=F.date.length; let from=quarterly?Math.max(0,n-12):0;
  const heads=F.date.slice(from).map((d,i)=>quarterly?`${F.fy[from+i]} ${F.fq[from+i]}`:`${F.fy[from+i]}`);
  const rows=[['매출','rev'],['매출총이익','gp'],['영업이익','op'],['순이익(지배)','ni'],['영업이익률','opm'],['순이익률','npm'],['EPS(희석)','eps'],['영업현금흐름','cfo'],['설비투자','capex'],['잉여현금흐름(FCF)','fcf'],['주당배당금','dps']];
  const val=(k,i)=>{ if(k==='opm') return F.op&&F.rev&&F.rev[i]?F.op[i]/F.rev[i]:null; if(k==='npm') return F.ni&&F.rev&&F.rev[i]?F.ni[i]/F.rev[i]:null; return F[k]?F[k][i]:null; };
  const sum4=k=>{ if(!quarterly) return null; if(k==='opm'||k==='npm'){ const a=sum4(k==='opm'?'op':'ni'), b=sum4('rev'); return a!=null&&b?a/b:null; } if(k==='eps'||k==='dps') return F[k]&&F[k].slice(-4).every(x=>x!=null)?F[k].slice(-4).reduce((a,b)=>a+b,0):null; const v=F[k]; if(!v) return null; const l=v.slice(-4); return l.length===4&&l.every(x=>x!=null)?l.reduce((a,b)=>a+b,0):null; };
  let h='<table><thead><tr><th>항목</th>'+heads.map(x=>`<th>${x}</th>`).join('')+(quarterly?'<th>최근 4분기 합</th>':'')+'</tr></thead><tbody>';
  rows.forEach(([nm,k])=>{ const vals=F.date.slice(from).map((_,i)=>val(k,from+i)); if(vals.every(v=>v==null)) return;
    const isP=k==='opm'||k==='npm', isPS=k==='eps'||k==='dps';
    const fmt=v=>v==null?'–':isP?pct(v):isPS?px(v,fccy):big(v);
    const sub=v=>v==null||isP||!fx?'':isPS?Math.round(v*fx).toLocaleString('ko-KR')+'원':krw(v*fx);
    h+=`<tr><td class="l">${nm}</td>`+vals.map((v,i)=>{ const prev=quarterly?(from+i-4>=0?val(k,from+i-4):null):(from+i-1>=0?val(k,from+i-1):null);
      const yo=!isP&&v!=null&&prev&&prev>0?v/prev-1:null; return `<td class="num">${fmt(v)}${yo!=null?` <small class="${cls(yo)}">(${spct(yo,0)})</small>`:''}<span class="sm">${sub(v)}</span></td>`; }).join('')+
      (quarterly?`<td class="num"><b>${fmt(sum4(k))}</b><span class="sm">${sub(sum4(k))}</span></td>`:'')+'</tr>'; });
  return h+'</tbody></table>'; }

function barCfg(labels,data,label,color,fmt){ return {type:'bar',data:{labels,datasets:[{label,data,vfmt:fmt,backgroundColor:data.map(v=>v!=null&&v<0?css('--down'):color),borderRadius:3}]},
  options:{responsive:true,maintainAspectRatio:false,animation:false,layout:{padding:{top:18}},plugins:{legend:{display:true,labels:{boxWidth:12}},vlabels:{on:true,max:20},tooltip:{callbacks:{label:c=>`${label}: ${fmt(c.raw)}`}}},scales:{y:{ticks:{callback:v=>fmt(v)}}}}}; }

async function selectCo(id){ const r=D.rows.find(x=>x.id===id); if(!r) return; state.co=id; $('#gco-select').value=id;
  const fx=r.ffx, fc=r.fccy;
  $('#g-name').textContent=`${r.name_ko} (${r.name})`;
  $('#g-meta').innerHTML=`${REG[r.region]}${r.country?' · '+esc(r.country):''} · ${esc(r.sector)} · 티커 ${esc(r.id)} · 거래 통화 ${esc(cname(r.ccy))}${r.fccy&&r.fccy!==r.ccy?` · 재무 보고 통화 ${esc(cname(r.fccy))}`:''} · 재무 갱신 ${esc(r.fetched||'–')}${r.sa?` · <a href="https://stockanalysis.com/${esc(r.sa)}/" target="_blank" rel="noopener">원자료</a>`:''}`;
  const K=(l,v,s,c='')=>`<div class="kpi"><div class="l">${l}</div><div class="v ${c}">${v}</div><div class="s">${s||''}</div></div>`;
  $('#g-kpis').innerHTML=[
    K('주가',`${px(r.price,r.ccy)}<small>${esc(cname(r.ccy))}</small>`,`${r.price_krw?Math.round(r.price_krw).toLocaleString('ko-KR')+'원':''} · 오늘 <span class="${cls(r.chg)}">${spct(r.chg,2)}</span>`),
    K('시가총액',money(r.mcap,r.ccy),krw(r.mcap_krw)),
    K('PER / PBR',`${x2(r.pe)} / ${x2(r.pb)}`,`예상 PER ${x2(r.pef)}`),
    K('ROE / 영업이익률',`${pct(r.roe)} / ${pct(r.opm)}`,`ROIC ${pct(r.roic)}`),
    K('간이 적정가',r.fair?px(r.fair,r.ccy)+`<small>${esc(cname(r.ccy))}</small>`:'보류',r.fair?`괴리율 <span class="${cls(r.gap)}">${spct(r.gap)}</span> · ${r.fair_krw?Math.round(r.fair_krw).toLocaleString('ko-KR')+'원':''}`:(r.vnote||[]).join(' ')),
    K('5년 연 기대수익률',spct(r.er5),'괴리율 해소 + 할인율',cls(r.er5)),
    K('애널리스트 목표가',r.target?px(r.target,r.ccy):'–',r.target?`${esc(r.consensus||'')} · ${r.analysts||0}명 · <span class="${cls(r.tgap)}">${spct(r.tgap)}</span>`:''),
    K('배당수익률',pct(r.dy),`배당성향 ${pct(r.payout)}`),
    K('주가 수익률',`<span class="${cls(r.r1)}">${spct(r.r1)}</span>`,`5년 ${spct(r.r5)} · 10년 ${spct(r.r10)} · 20년 ${spct(r.r20)}`),
    K('순현금',money(r.netcash,r.ccy),krw(r.netcash&&r.fx?r.netcash*r.fx:null))].join('');
  $('#g-phase').textContent=r.phase?('이익 국면 판단: '+r.phase):'이익 국면을 판단할 자료가 부족해요.';
  $('#g-a-sub').textContent=`단위: ${cname(fc)} (억·조), 아래 작은 글씨는 오늘 환율(1 ${cname(fc)} = ${fx?fx.toLocaleString('ko-KR',{maximumFractionDigits:3}):'–'}원) 원화 환산 · 괄호는 전년 대비`;
  $('#g-annual').innerHTML=finTable(r.annual,fc,fx,false);
  $('#g-q-sub').textContent=`최근 12개 분기 · 단위: ${cname(fc)}, 괄호는 전년 같은 분기 대비 · 마지막 열은 최근 4분기 합계`;
  $('#g-quarter').innerHTML=finTable(r.quarterly,fc,fx,true);
  // 분기 차트 2×2
  const Q=r.quarterly; if(Q&&Q.rev){ const n=Q.date.length, lab=Q.date.map((d,i)=>`${Q.fy[i].slice(2)}${Q.fq[i]}`); const c=COLORS();
    const bf=v=>v==null?'':big(v); $('#g-qc-sub').textContent=`최근 ${n}개 분기 · 단위 ${cname(fc)}`;
    mk('g-c1',barCfg(lab,Q.rev,'매출',c[0],bf)); mk('g-c2',barCfg(lab,Q.op||[],'영업이익',c[1],bf)); mk('g-c3',barCfg(lab,Q.ni||[],'순이익',c[2],bf));
    const opm=Q.rev.map((v,i)=>Q.op&&v?Math.round(Q.op[i]/v*1000)/10:null); mk('g-c4',barCfg(lab,opm,'영업이익률(%)',c[3],v=>v==null?'':v.toFixed(1)+'%')); }
  renderVal(r); renderNews(r); renderAbout(r); renderSeg(r);
  const P=await J('data/px/'+id.replace(/[^A-Za-z0-9]+/g,'_')+'.json'); state.pxd=P; renderPx(r); }

function renderPx(r){ const P=state.pxd; if(!P) return; const per=state.gper; const from=cutFrom(per); const arr=(per==='5'&&P.w?P.w:P.m).filter(p=>p[0]>=from);
  const c=COLORS(); const ds=[{label:`${r.name_ko} 주가 (${cname(P.ccy)})`,data:toXY(arr),borderColor:c[0],pointRadius:0,borderWidth:1.6}];
  if(r.fair) ds.push({label:'간이 적정가',data:arr.length?[{x:ymNum(arr[0][0]),y:r.fair,lab:'적정가'},{x:ymNum(arr[arr.length-1][0]),y:r.fair,lab:'적정가'}]:[],borderColor:c[2],borderDash:[6,4],pointRadius:0,borderWidth:1.4});
  const lastN=Math.max(1,Math.round(arr.length/12));
  mk('g-px',lineCfg(ds,{scales:{y:{type:'logarithmic',ticks:{callback:logt(v=>px(v,P.ccy))}}}}));
  $('#g-px-sub').textContent=`${(P.m[0]||[''])[0].slice(0,4)}년부터 · 배당 재투자 전 종가 · 5년은 주말, 그 외 월말 · 점선은 간이 적정가`; }

function renderVal(r){ const v=r.val; const el=$('#g-val'); if(!v){ el.innerHTML='<h2>간이 적정가 계산 근거</h2><p>재무 자료가 부족해 계산하지 못했어요.</p>'; return; }
  el.innerHTML=`<h2>간이 적정가 계산 근거</h2><p class="sub">최근 4분기 순이익만 쓰지 않고 사이클을 거른 정상화 이익으로 계산해요(계산 방법은 출처 탭).</p>
  <div class="vgrid">
   <div class="kpi"><div class="l">정상화 순이익률</div><div class="v">${pct(v.m_norm)}</div><div class="s">5년·최근 중앙값 ${pct(v.m_med)} · 최근 4분기 ${pct(v.m_ttm)}</div></div>
   <div class="kpi"><div class="l">정상화 EPS</div><div class="v">${px(v.eps_n,r.ccy)}</div><div class="s">${esc(cname(r.ccy))} · 실제 최근 EPS와 비교</div></div>
   <div class="kpi"><div class="l">1~5년 성장률 g</div><div class="v">${pct(v.g)}</div><div class="s">과거 매출 연평균 ${pct(v.g_hist)} · 애널리스트 3년 전망 ${pct(r.rev3y)}</div></div>
   <div class="kpi"><div class="l">정당 PER</div><div class="v">${x2(v.per)}</div><div class="s">할인율 ${pct(v.r)} · 영구성장 ${pct(v.gt)} · ROE ${pct(v.roe)}</div></div>
   <div class="kpi"><div class="l">현재 PER</div><div class="v">${x2(r.pe)}</div><div class="s">정당 PER보다 ${r.pe&&v.per?(r.pe>v.per?'높음':'낮음'):'–'}</div></div>
  </div>
  ${(r.vnote||[]).length?`<p>${r.vnote.map(esc).join(' · ')}</p>`:''}
  <h4>사이클 위치</h4><p>${esc(r.phase||'–')}</p>
  <h4>재무 건전성</h4><p>피오트로스키 F점수 ${r.fscore??'–'}/9 (7 이상 양호), 알트만 Z점수 ${r.zscore??'–'} (3 이상 안전, 1.8 미만 위험) · 다음 실적 발표 ${esc(r.earningsdate||'–')}</p>`; }

function renderSeg(r){ const S=(r.annual||{}).seg; const card=$('#g-seg-card'); if(!S||!Object.keys(S).length){ card.hidden=true; return; } card.hidden=false;
  const lab=r.annual.fy; const c=COLORS(); const ds=Object.entries(S).map(([k,v],i)=>({label:k.replace(/_revenue$/,'').replace(/_/g,' '),data:v.slice(-lab.length),backgroundColor:c[i%c.length],stack:'s'}));
  mk('g-seg',{type:'bar',data:{labels:lab,datasets:ds},options:{responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{position:'top',labels:{boxWidth:12}},vlabels:{on:false},tooltip:{callbacks:{label:x=>`${x.dataset.label}: ${big(x.raw)}`}}},scales:{x:{stacked:true},y:{stacked:true,ticks:{callback:v=>big(v)}}}}});
  $('#g-seg-sub').textContent=`단위 ${cname(r.fccy)} · 회사가 공시한 사업부문(영문 이름 그대로)`; }

function renderNews(r){ const N=(D.news||{})[r.id]||[]; $('#g-news').innerHTML=`<h2>최근 뉴스와 읽는 법</h2><p class="sub">최근 30일 한국어·영어 기사 · ${esc((D.news||{})._asof||'')} 갱신 · 분류와 읽는 법은 제목 단어로 자동으로 붙였어요</p>`+
  (N.length?'<ul class="newsread">'+N.map(n=>`<li><span class="tone neu">${esc(n.tag)}</span><a href="${esc(n.u)}" target="_blank" rel="noopener">${esc(n.t)}</a> <small class="sub">${esc(n.d)} · ${esc(n.s)}</small><p>${esc(n.how)}</p></li>`).join('')+'</ul>':'<p>최근 기사가 없어요.</p>'); }

function renderAbout(r){ $('#g-about').innerHTML=`<h2>회사 소개</h2><p class="sub">stockanalysis 회사 개요(영문 원문)</p><p class="about">${esc(r.about||'소개 자료가 아직 없어요.')}</p>`; }

// ---------- 시작 ----------
async function main(){
  const [co,ix,mac,ll,news,fxj,mcfg]=await Promise.all([J('data/companies.json'),J('data/indices.json'),J('data/macro.json'),J('data/leadlag.json'),J('data/news.json'),J('data/fx.json'),J('data/macro_cfg.json')]);
  if(!co){ $('#meta').textContent='데이터를 불러오지 못했어요.'; return; }
  D={rows:co.rows,fx:co.fx,quotes_asof:co.quotes_asof,indices:ix||{},macro:mac||{},leadlag:ll,news:news||{},fxj:fxj||{},macroCfg:mcfg};
  $('#meta').textContent=`주가 ${co.quotes_asof||''} · 재무·적정가 ${co.asof} · 원/달러 ${px((co.fx||{}).USD,'KRW')}원`;
  if(ll) $('#ll-method').textContent=ll.method;
  renderKpis();
  segs($('#reg-seg'),Object.entries(REG),state.reg,k=>{state.reg=k;renderMarket();});
  segs($('#per-seg'),[['5','5년'],['10','10년'],['20','20년'],['1980','1980~'],['all','전체']],state.per,k=>{state.per=k;renderMarket();});
  segs($('#g-per'),[['5','5년'],['10','10년'],['20','20년'],['all','전체']],state.gper,k=>{state.gper=k;const r=D.rows.find(x=>x.id===state.co);if(r)renderPx(r);});
  $('#gco-select').innerHTML=['US','JP','CN','EU'].map(g=>`<optgroup label="${REG[g]}">`+D.rows.filter(r=>r.region===g).map(r=>`<option value="${esc(r.id)}">${esc(r.name_ko)} (${esc(r.id)})</option>`).join('')+'</optgroup>').join('');
  $('#gco-select').onchange=e=>location.hash='co='+encodeURIComponent(e.target.value);
  renderMarket(); initTable(); route();
}
main();
})();
