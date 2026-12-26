/* 주가누르기 방지법 수혜 종목 찾기 — data/valueup.json(전 종목 표) + data/detail.json(행 상세, 처음 누를 때 읽음).
   만드는 곳: scripts/valueup/collect.py(네이버·DART 수집) → scripts/valueup/build.py. */
(function(){
  const $=s=>document.querySelector(s);
  const fin=x=>x!=null&&isFinite(x);
  const fmt=(v,d=0)=>fin(v)?Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d}):'–';
  const pc=(v,d=0)=>fin(v)?fmt(v,d)+'%':'–';
  const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const ymd=s=>s?String(s).replace(/^(\d{4})(\d{2})(\d{2}).*/,'$1.$2.$3'):'';
  let D=null, DET=null, preset='target', sortK='sc', sortD=-1, csortK=null, csortD=-1, sel=null;

  $('#law').innerHTML=window.VU_LAW||''; $('#method').innerHTML=window.VU_METHOD||'';
  document.querySelectorAll('#tabs a').forEach(a=>a.onclick=()=>{
    document.querySelectorAll('#tabs a').forEach(x=>x.removeAttribute('aria-current'));a.setAttribute('aria-current','page');
    document.querySelectorAll('.sec').forEach(s=>s.classList.toggle('on',s.id==='s-'+a.dataset.t));
    history.replaceState(null,'','#'+a.dataset.t);
  });
  const h=location.hash.slice(1); if(h){const a=document.querySelector(`#tabs a[data-t="${h}"]`); if(a)a.click();}

  const link=r=>{const b=r.b; if(b==null)return `https://finance.naver.com/item/main.naver?code=${r.c}`; return `../${b?b+'/':''}?co=${r.c}`;};
  const age=(a)=>fin(a)?`<b class="${a>=70?'down':''}">${a}세</b>`:'';
  const ex=r=>{const t=[];
    if(r.exi)t.push(['','업종 상위50%'+(r.exih?' '+r.exih:''),'업종 PBR 중앙값 '+fmt(r.imed,2)+'배 이상(반기말 기준 상위 50% 횟수/가용 반기)']);
    if(r.exv)t.push(['blue','밸류업 공시'+(r.vud?' '+ymd(r.vud).slice(2):''),'기업가치 제고 계획 공시 → 예외 가능']);
    if(r.exd)t.push(['red','경영난','자본잠식·관리종목·거래정지']);
    return t;};
  const tags=r=>{const t=[...ex(r)];
    (r.fl||[]).forEach(f=>{if(!/잠식|관리종목|거래정지/.test(f))t.push([/가업|금융|리츠/.test(f)?'':'red',f,''])});
    if(r.kang)t.push(['blue','강성욱 3번',(r.kact||[]).join(', ')]);
    if(r.burn)t.push(['blue','소각 '+r.burn+'건','2025년 이후 자사주 소각 공시']);
    if(r.buy)t.push(['blue','자사주 취득 '+r.buy+'건','2025년 이후 자기주식 취득(신탁 포함) 공시']);
    if(r.dup)t.push(['blue','배당 증가','최근 회계연도 주당배당금 증가']);
    return t.map(([c,l,tt])=>`<span class="tag ${c}" title="${esc(tt)}">${esc(l)}</span>`).join('');};

  const COLS=[
    ['#','',null,r=>''],
    ['회사','co','n',r=>`<a href="${link(r)}" target="_blank" rel="noopener">${esc(r.n)}</a><span class="sub">${r.c} · ${r.m==='P'?'코스피':'코스닥'} · ${esc(r.ind)}</span>`],
    ['점수','num','sc',r=>`${fmt(r.sc,1)}<span class="bar" style="width:${Math.round((r.sc||0)/2)}px"></span>`],
    ['PBR<span class="pd">연결 · 별도</span>','num','pbr',r=>`<span class="${r.lawp?'down':''}">${fmt(r.pbr,2)}</span><span class="pd">${fmt(r.pbro,2)}</span>`],
    ['시가총액<span class="pd">억원</span>','num','mc',r=>fmt(r.mc)],
    ['순현금<span class="pd">억원</span>','num','nc',r=>fmt(r.nc)],
    ['현금/시총','num','cmc',r=>pc(r.cmc)],
    ['부동산<span class="pd">장부 · 예상 실질</span>','num','rer',r=>fin(r.reb)||fin(r.rer)?`${fmt(r.reb)}<span class="pd">${fmt(r.rer)}</span>`:'–'],
    ['(현금+부동산)<span class="pd">/시총</span>','num','crmc',r=>pc(r.crmc)],
    ['실질가치/시총<span class="pd">순현금+부동산+상장지분</span>','num','rv',r=>pc(r.rv)],
    ['주요 오너<span class="pd">이름 · 나이 · 지분</span>','ow','oage',r=>r.key||r.own?`${esc(r.old||r.key||r.own)} ${age(r.oage||r.kage)}<span class="pd">${[r.old&&r.key&&r.old!==r.key?'최대 개인 '+esc(r.key)+(fin(r.kage)?' '+r.kage+'세':''):'',r.own&&!r.ownp?'최대주주 '+esc(r.own):''].filter(Boolean).join(' · ')}</span>`:'<span class="muted">수집 전</span>'],
    ['최대주주측<span class="pd">지분</span>','num','gp',r=>pc(r.gp,1)],
    ['세 부담<span class="pd">배수</span>','num','tm',r=>fin(r.tm)?fmt(r.tm,2)+'배':'–'],
    ['배당<span class="pd">수익률 · DPS</span>','num','dy',r=>`${pc(r.dy,2)}<span class="pd">${fin(r.dps)?fmt(r.dps)+'원':''}${fin(r.po)?' · 성향 '+fmt(r.po)+'%':''}</span>`],
    ['자사주','num','tre',r=>pc(r.tre,1)],
    ['예외·신호','flags',null,r=>tags(r)],
  ];
  function table(el,rows,cols,sk,sd,onSort){
    el.innerHTML='<thead><tr>'+cols.map(([l,c,k])=>`<th class="${k?'':'nos'} ${c==='co'||c==='ow'||c==='flags'?'l':''}" data-k="${k||''}" ${k===sk?`aria-sort="${sd<0?'descending':'ascending'}"`:''}>${l}${k===sk?(sd<0?' ▼':' ▲'):''}</th>`).join('')+'</tr></thead><tbody>'+
      rows.map((r,i)=>`<tr class="row${sel===r.c?' sel':''}" data-c="${r.c}" tabindex="0">`+cols.map(([l,c,k,fn])=>`<td class="${c}">${c===''?i+1:fn(r)}</td>`).join('')+'</tr>').join('')+'</tbody>';
    el.querySelectorAll('th[data-k]').forEach(th=>{if(th.dataset.k)th.onclick=()=>onSort(th.dataset.k)});
    el.querySelectorAll('tr.row').forEach(tr=>{tr.onclick=e=>{if(e.target.closest('a'))return;openDet(tr.dataset.c)};tr.onkeydown=e=>{if(e.key==='Enter')openDet(tr.dataset.c)}});
  }
  const cmp=(k,d)=>(a,b)=>{const x=a[k],y=b[k];if(typeof x==='string'||typeof y==='string')return d*String(x||'').localeCompare(String(y||''),'ko');
    const fx=fin(x),fy=fin(y);if(!fx&&!fy)return 0;if(!fx)return 1;if(!fy)return -1;return d*(x-y);};
  const num=id=>{const v=parseFloat($(id).value);return isFinite(v)?v:null};
  const isFin=r=>(r.fl||[]).some(f=>f==='금융사'||f==='리츠·인프라');

  function filtered(){
    let R=D.rows.slice();
    if(preset==='target')R=R.filter(r=>r.tgt);
    if(preset==='chae')R=R.filter(r=>r.lawp&&(r.pbro??r.pbr)<=0.8&&(r.oage||r.kage||0)>=60&&((r.crmc||0)>=50||(r.rv||0)>=60));
    if(preset==='noplan')R=R.filter(r=>r.tgt&&!r.exv);
    if(preset==='kang')R=R.filter(r=>r.kang);
    const p=num('#f-pbr'),a=num('#f-age'),cr=num('#f-cr'),mc=num('#f-mc'),mk=$('#f-mk').value,ind=$('#f-ind').value,q=$('#f-q').value.trim();
    if(p!=null)R=R.filter(r=>fin(r.pbro??r.pbr)&&(r.pbro??r.pbr)<=p);
    if(a!=null)R=R.filter(r=>(r.oage||r.kage||0)>=a);
    if(cr!=null)R=R.filter(r=>(r.crmc||0)>=cr);
    if(mc!=null)R=R.filter(r=>(r.mc||0)>=mc);
    if(mk)R=R.filter(r=>r.m===mk);
    if(ind)R=R.filter(r=>r.ind===ind);
    if($('#f-nofin').checked)R=R.filter(r=>!isFin(r));
    if(q)R=R.filter(r=>(r.n+r.c+(r.own||'')+(r.key||'')+(r.old||'')).includes(q));
    return R.sort(cmp(sortK,sortD));
  }
  function render(){
    const R=filtered();
    table($('#tbl'),R.slice(0,600),COLS,sortK,sortD,k=>{sortD=k===sortK?-sortD:(k==='n'||k==='pbr'?1:-1);sortK=k;render()});
    $('#foot').textContent=`${R.length.toLocaleString()}곳${R.length>600?' 중 위 600곳 표시(정렬·필터로 좁혀 보세요)':''}. 붉은 PBR = 법 기준 0.8배 미만. 나이가 빈 칸이면 오너가 임원이 아니거나 DART 수집 전이에요.`;
  }
  function renderCash(){
    const k=$('#c-key').value, mn=num('#c-min'), p=num('#c-pbr');
    let R=D.rows.filter(r=>fin(r[k])&&(mn==null||r[k]>=mn));
    if(p!=null)R=R.filter(r=>fin(r.pbro??r.pbr)&&(r.pbro??r.pbr)<=p);
    if($('#c-nofin').checked)R=R.filter(r=>!isFin(r));
    const sk=csortK||k; R.sort(cmp(sk,csortD));
    const C=[COLS[0],COLS[1],
      ['현금성자산<span class="pd">억원</span>','num','cash',r=>fmt(r.cash)],
      ['넓은 현금<span class="pd">억원</span>','num','cashw',r=>fmt(r.cashw)],
      ['차입금<span class="pd">억원</span>','num','debt',r=>fmt(r.debt)],
      ['순현금<span class="pd">억원</span>','num','nc',r=>fmt(r.nc)],
      ['시가총액<span class="pd">억원</span>','num','mc',r=>fmt(r.mc)],
      ['현금/시총','num','cmc',r=>pc(r.cmc)],['순현금/시총','num','ncmc',r=>pc(r.ncmc)],['넓은 현금/시총','num','cwmc',r=>pc(r.cwmc)],
      ['부동산 실질<span class="pd">억원</span>','num','rer',r=>fmt(r.rer)],['(현금+부동산)/시총','num','crmc',r=>pc(r.crmc)],
      COLS[3],COLS[10],COLS[13],COLS[2]];
    table($('#ctbl'),R,C,sk,csortD,kk=>{csortD=kk===sk?-csortD:-1;csortK=kk;renderCash()});
    $('#cfoot').textContent=`${R.length.toLocaleString()}곳 · 재무상태표를 받은 회사 ${D.meta.n_cash.toLocaleString()}곳 중. 은행·증권·보험은 고객 예치금이 현금으로 잡혀 비율이 과장돼 기본으로 빼요.`;
  }

  async function openDet(c){
    sel=c; const r=D.rows.find(x=>x.c===c); if(!r)return;
    document.querySelectorAll('tr.row').forEach(tr=>tr.classList.toggle('sel',tr.dataset.c===c));
    if(!DET){$('#det').classList.add('on');$('#det').innerHTML='<p class="muted">상세 불러오는 중…</p>';
      DET=await fetch('data/detail.json?t='+Date.now()).then(x=>x.json()).catch(()=>({}));}
    const d=DET[c]||{}; const kv=(k,v)=>`<div class="kv"><span>${k}</span><span>${v}</span></div>`;
    const sp=r.scp||{};
    const own=(d.owners||[]).map(o=>`<tr><td class="l">${esc(o.nm)}${o.pos?`<span class="pd">${esc(o.pos)}</span>`:''}</td><td class="l">${esc(o.rel)}</td><td class="num">${pc(o.pct,2)}</td><td class="num">${fin(o.age)?o.age+'세':'–'}</td></tr>`).join('');
    const re=d.re||{};
    const disc=(d.disc||[]).map(x=>`<li>${ymd(x[0])} <a href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${x[2]}" target="_blank" rel="noopener">${esc(x[1])}</a></li>`).join('');
    const kg=d.kang;
    $('#det').classList.add('on');
    $('#det').innerHTML=`<h2>${esc(r.n)} <span class="muted">${r.c} · ${esc(r.ind)}</span> <a class="pill" href="${link(r)}" target="_blank" rel="noopener">${r.b!=null?'업종 대시보드 분석':'네이버 금융'}</a> <a class="pill" href="https://dart.fss.or.kr/dsab007/main.do?textCrpNm=${encodeURIComponent(r.n)}" target="_blank" rel="noopener">DART 공시</a></h2>
     <p class="sub">${r.tgt?'<b class="down">법 적용 후보</b>':'법 적용 후보 아님'} · 점수 ${fmt(r.sc,1)} = 나이 ${sp.age} + 세부담 ${sp.tax} + 실질가치 ${sp.real} + 지분 ${sp.stake} + 환원여력 ${sp.return} + 정책 ${sp.policy}${r.exv?' − 밸류업 공시 5':''}${(r.fl||[]).includes('가업상속공제 가능')?' − 가업상속공제 5':''}${r.tgt?'':' (후보 아님 ×0.5)'}</p>
     <div class="dg">
      <div class="box"><h4>법 적용·예외</h4>${kv('PBR 연결 / 별도',fmt(r.pbr,2)+' / '+fmt(r.pbro,2))}${kv('업종 PBR 중앙값',fmt(r.imed,2))}${kv('① 업종 상위 50% (반기)',r.exih?r.exih+'회 → '+(r.exi?'<span class="ex-y">예외</span>':'<span class="ex-n">아님</span>'):(r.exi?'<span class="ex-y">현재 상위</span>':'아님'))}${kv('② 경영난',r.exd?'<span class="ex-y">해당</span>':'아님')}${kv('③ 밸류업 공시',r.exv?'<span class="ex-y">있음 '+ymd(r.vud)+'</span>':'없음')}${kv('PBR 0.8배까지 필요한 상승',fin(r.pbro??r.pbr)&&(r.pbro??r.pbr)>0&&(r.pbro??r.pbr)<0.8?'+'+fmt((0.8/(r.pbro??r.pbr)-1)*100)+'%':'–')}</div>
      <div class="box"><h4>세 부담(상증법 보충적 평가)</h4>${kv('1주 순자산가치',fmt(d.navps)+'원')}${kv('1주 순손익가치(3년 가중÷10%)',fmt(d.earnps)+'원')}${kv('새 방식 평가액',fmt(d.suppl)+'원')}${kv('현재가',fmt(r.px)+'원')}${kv('세 부담 배수',fin(r.tm)?fmt(r.tm,2)+'배':'–')}${kv('별도 순이익 '+(d.fy||'')+'·전년·전전년',(d.ni||[]).map(x=>fmt(x)).join(' · ')+' 억')}</div>
      <div class="box"><h4>현금·부채 (${esc(d.a_period||'')} ${d.a_div==='OFS*'?'별도 — 연결엔 금융 자회사 고객 자금이 섞여 별도로 계산':d.a_div==='OFS'?'별도':'연결'})</h4>${kv('현금성자산',fmt(r.cash)+' 억')}${kv('넓은 현금(장기금융 포함)',fmt(r.cashw)+' 억')}${kv('차입금·사채',fmt(r.debt)+' 억')}${kv('순현금',fmt(r.nc)+' 억 ('+pc(r.ncmc)+')')}${kv('지배주주 자본 / 별도 자본',fmt(d.eq_parent)+' / '+fmt(d.eq_ofs)+' 억')}${(d.fin_rows||[]).slice(0,6).map(x=>kv('· '+esc(x[0]),fmt(x[1])+' 억')).join('')}</div>
      <div class="box"><h4>부동산·보유 지분</h4>${kv('토지 장부가',fmt(re.land)+' 억')}${kv('건물 장부가',fmt(re.bldg)+' 억')}${kv('투자부동산 장부 / 공정가치',fmt(re.inv_book)+' / '+fmt(re.inv_fv)+' 억')}${kv('부동산 명목(장부) 합계',fmt(r.reb)+' 억')}${kv('부동산 예상 실질',fmt(r.rer)+' 억')}<p class="muted" style="margin:4px 0">${esc(d.re_how||'부동산 주석 수집 전')}</p>${kv('상장 지분 시가',fmt(r.lv)+' 억')}${kv('실질가치 / 시총',pc(r.rv))}</div>
      <div class="box"><h4>배당·주주환원</h4>${kv('배당수익률(현재가)',pc(r.dy,2))}${kv('주당배당금',fin(r.dps)?fmt(r.dps)+'원':'–')}${kv('배당성향',pc(r.po))}${kv('주당배당금 추이',(r.dh||[]).map(x=>x[0]+' '+fmt(x[1])).join(' → ')||'–')}${kv('자사주 비율',pc(r.tre,2))}${kv('2025~ 소각 / 취득 공시',r.burn+' / '+r.buy+'건')}</div>
     </div>
     <h4 style="margin:14px 0 4px">최대주주 및 특수관계인 (${esc(d.oper||'수집 전')}, 보통주)</h4>
     ${own?`<div class="tbl"><table><thead><tr><th class="l nos">이름</th><th class="l nos">관계</th><th class="nos">지분</th><th class="nos">나이</th></tr></thead><tbody>${own}</tbody></table></div><p class="muted">나이는 정기보고서 임원 현황 출생연월로 계산(임원이 아니면 빈칸). 최대주주측 합계 ${pc(r.gp,2)}.</p>`:'<p class="muted">DART 최대주주 현황 수집 전이에요(하루 호출 한도 때문에 PBR 낮은 회사부터 채워요).</p>'}
     ${kg?`<h4 style="margin:14px 0 4px">강성욱 분류 3번(의지 있음) — 사용자 제공 자료 12/7</h4><p style="font-size:13px">행동: ${esc((kg.acts||[]).join(', ')||'–')} · 판정: ${esc(kg.judge||'')} · 별도 PBR ${fmt(kg.ofs_pbr,2)} · 세 부담 배수 ${fmt(kg.tax_mult,2)}${kg.buyback_pct?' · 자사주 취득/시총 '+fmt(kg.buyback_pct,1)+'%':''}${kg.tsr_yoy!=null?' · 총주주환원 전년비 '+fmt(kg.tsr_yoy)+'%':''}${kg.vu_target?' · 밸류업 목표 '+esc(kg.vu_target):''}</p>`:''}
     <h4 style="margin:14px 0 4px">2024.5 이후 주주환원·지배구조 공시</h4>${disc?`<ul style="font-size:13px;columns:2;column-gap:24px">${disc}</ul>`:'<p class="muted">해당 공시 없음 또는 수집 전</p>'}`;
    $('#det').scrollIntoView({behavior:'smooth',block:'start'});
  }

  function kpis(){
    const R=D.rows, T=R.filter(r=>r.tgt&&!isFin(r));
    const k=(l,v,s)=>`<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
    $('#kpis').innerHTML=k('전 종목',R.length.toLocaleString(),'코스피·코스닥 보통주(스팩 제외)')+
      k('PBR 0.8배 미만',R.filter(r=>r.lawp).length.toLocaleString(),'별도 자본 기준(없으면 연결)')+
      k('법 적용 후보',T.length.toLocaleString(),'예외 아님 · 금융·리츠 제외')+
      k('후보 중 오너 70세↑',T.filter(r=>(r.oage||r.kage||0)>=70).length.toLocaleString(),'나이 확인된 곳 기준')+
      k('후보 중 밸류업 미공시',T.filter(r=>!r.exv).length.toLocaleString(),'2024.5 이후 기업가치 제고 계획 없음')+
      k('DART 심층 수집',D.meta.n_dart.toLocaleString()+'곳','오너·공시·부동산(PBR 낮은 순으로 매일 추가)');
  }

  fetch('data/valueup.json?t='+Date.now()).then(r=>r.json()).then(j=>{
    D=j; $('#meta').innerHTML=`계산 ${esc(j.meta.asof)} · 시세 ${esc((j.meta.naver_asof||'').replace('T',' ').slice(0,16))}`;
    const inds=[...new Set(j.rows.map(r=>r.ind).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ko'));
    $('#f-ind').innerHTML+=inds.map(i=>`<option>${esc(i)}</option>`).join('');
    kpis(); render(); renderCash();
    document.querySelectorAll('#presets button').forEach(b=>b.onclick=()=>{preset=b.dataset.p;document.querySelectorAll('#presets button').forEach(x=>x.classList.toggle('on',x===b));render()});
    ['#f-pbr','#f-age','#f-cr','#f-mc','#f-q'].forEach(id=>$(id).oninput=render);
    ['#f-mk','#f-ind','#f-nofin'].forEach(id=>$(id).onchange=render);
    ['#c-key','#c-min','#c-pbr','#c-nofin'].forEach(id=>{$(id).oninput=()=>{csortK=null;renderCash()};$(id).onchange=$(id).oninput});
    const q=new URLSearchParams(location.search).get('co'); if(q)openDet(q);
  }).catch(e=>{$('#meta').textContent='데이터를 불러오지 못했어요: '+e});
})();
