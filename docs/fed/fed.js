// 연준 발언 매파·비둘기 대시보드. 점수 계산은 이 파일 한 곳(score)에서만 한다.
(async function(){
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const J=p=>fetch(p+'?v='+Date.now()).then(r=>r.ok?r.json():null).catch(()=>null);
const [LEX,OFF,REM,FW,AUTO]=await Promise.all(['data/lexicon.json','data/officials.json','data/remarks.json','data/framework.json','data/auto.json'].map(J));
const CUES=LEX.cues.map(c=>({...c,rx:c.re.map(r=>new RegExp(r,'i'))}));
const O={};OFF.officials.forEach(o=>O[o.id]=o);
const TODAY=new Date().toISOString().slice(0,10);
const WIN=360, W_AUTO=0.4, PRIOR=1;
const SPEAK=/\b(says?|said|warns?|sees|expects?|signals?|argues?|urges?|calls for|backs|favors|remarks|speech|interview)\b|말했|밝혔|발언|강조|시사|언급|전망했|주장|경고|["“”‘’']/i;

// ---------- 점수 ----------
function score(text,adj=0){
  const hits=[];
  for(const c of CUES){for(const rx of c.rx){const m=text.match(rx);if(m){hits.push({c,m:m[0],i:m.index});break;}}}
  const kill=new Set();hits.forEach(h=>(h.c.suppress||[]).forEach(id=>kill.add(id)));
  const hs=hits.filter(h=>!kill.has(h.c.id));
  const raw=hs.reduce((a,h)=>a+h.c.w,0)+(adj||0);
  return {s:Math.max(-6,Math.min(6,raw)),hits:hs,killed:hits.filter(h=>kill.has(h.c.id))};
}
const tone=s=>s>=3?['강한 매파','hawk']:s>=1?['매파 기울기','hawk']:s<=-3?['강한 비둘기','dove']:s<=-1?['비둘기 기울기','dove']:['중립','mid'];
const sgn=v=>v==null?'–':(v>0?'+':'')+(Math.round(v*10)/10);
const cls=v=>v==null?'mid':v>0.25?'hawk':v<-0.25?'dove':'mid';
function highlight(text,hits){
  let out=esc(text);
  [...hits].sort((a,b)=>b.m.length-a.m.length).forEach(h=>{const k=esc(h.m);if(!k)return;
    const c=h.c.w>0?'':h.c.w<0?'d':'z';out=out.split(k).join(`<mark class="${c}" title="${esc(h.c.key)}">${k}</mark>`);});
  return out;
}

// ---------- 발언 모음 ----------
const ALL=[];
REM.remarks.forEach(r=>{const sc=score(r.quote,r.adj);ALL.push({...r,kind:'c',w:1,sc});});
(AUTO?.items||[]).forEach((a,i)=>{const t=a.title+(a.desc?' — '+a.desc:'');const sc=score(t);
  // 위원 본인의 말이라는 표시(says·밝혔다·따옴표)가 없는 기사(예: 과거 인상을 다룬 해설)는 기조 계산에서 뺀다
  const spoke=SPEAK.test(a.title+' '+(a.desc||''));
  ALL.push({id:'a'+i,who:a.who,date:a.date,quote:t,src:(a.source||'뉴스')+', '+a.date,link:a.link,kind:'a',w:spoke?W_AUTO:0,sc,lang:a.lang});});
ALL.sort((a,b)=>b.date.localeCompare(a.date));
const daysAgo=d=>(new Date(TODAY)-new Date(d))/864e5;

function stance(id,win=WIN){
  const rs=ALL.filter(r=>r.who===id&&r.w>0&&daysAgo(r.date)<=win&&(r.kind==='c'||r.sc.hits.length));
  const wsum=rs.reduce((a,r)=>a+r.w,0); if(!wsum) return {idx:null,n:0,nc:0};
  // 평소 성향을 발언 1건 무게의 사전값으로 섞어, 기사 몇 건에 지수가 튀지 않게 한다
  const avg=(rs.reduce((a,r)=>a+r.w*r.sc.s,0)+PRIOR*(O[id].base*2))/(wsum+PRIOR);
  return {idx:Math.max(-3,Math.min(3,avg/2)),n:rs.length,nc:rs.filter(r=>r.kind==='c').length};
}
const ST={};OFF.officials.forEach(o=>{const s=stance(o.id);s.shift=s.idx==null?null:s.idx-o.base;ST[o.id]=s;});
function groupAvg(f){const v=OFF.officials.filter(f).map(o=>ST[o.id].idx).filter(x=>x!=null);return v.length?{v:v.reduce((a,b)=>a+b,0)/v.length,n:v.length}:{v:null,n:0};}

// ---------- 행간 자동 해석 ----------
function interpret(r,o){
  const s=r.sc.s, ids=new Set(r.sc.hits.map(h=>h.c.id)), L=[];
  if(o&&!o.bok){
    if(o.base<=-1&&s>=2) L.push(`<b>평소 비둘기 성향(${sgn(o.base)})인 ${esc(o.name)}의 매파 발언</b> → 위원회 중심이 매파 쪽으로 이동했다는 무거운 신호.`);
    else if(o.base>=2&&s>=2) L.push(`평소 매파(${sgn(o.base)})의 매파 발언이라 새 정보는 적다. 강도·구체성(몇 번, 언제)을 보라.`);
    else if(o.base>=1&&s<=-1) L.push(`<b>매파 성향 위원의 완화적 발언</b> → 피벗 경계 신호(2019년 1월 패턴).`);
    else if(o.base===0&&Math.abs(s)>=2) L.push(`중도 성향 위원이 ${s>0?'매파':'비둘기'} 쪽 언어를 썼다 → 위원회 다수 의견이 그쪽으로 움직이는지 확인.`);
    if(o.v26) L.push('2026년 투표권자.'); else if(o.v27) L.push('2027년 투표권자(내년 결정에 직접 표를 던짐).');
  }
  if(ids.has('pace')&&s>0) L.push('속도 단어(어느 정도·점진적)는 폭을 줄이는 말일 뿐 방향은 긴축.');
  if(ids.has('ai_q')&&s>0) L.push('시장의 AI 걱정을 알면서도 긴축 쪽 발언 → 매파 신호 강화.');
  if((ids.has('rmp')||ids.has('no_stim'))&&!ids.has('qe')) L.push('유동성 공급은 배관 관리일 뿐 통화 완화(QE)가 아니다.');
  if(ids.has('supply')&&(ids.has('broad')||ids.has('spread_svc')||ids.has('passthru'))) L.push('공급 충격이 다른 품목·가격으로 전이되는 단계 → 유가가 내려도 물가가 버틸 수 있다.');
  return L;
}

// ---------- 공통 렌더 ----------
function remarkHTML(r,opt={}){
  const o=O[r.who]||{name:r.who}, [tn,tc]=tone(r.sc.s);
  const cues=r.sc.hits.map(h=>`<span class="chip ${h.c.w>0?'h':h.c.w<0?'d':'z'}" title="${esc(h.c.note)}">${esc(h.c.key)} ${h.c.w?sgn(h.c.w):''}</span>`).join('');
  const auto=interpret(r,o);
  const read=r.read?`<div class="rd"><b>행간</b> ${esc(r.read)}</div>`:'';
  const autoRd=auto.length?`<div class="rd"><b>자동 해석</b> ${auto.join(' ')}</div>`:'';
  const notes=opt.notes&&r.sc.hits.length?`<ul class="cues">${r.sc.hits.map(h=>`<li><b>${esc(h.c.key)}</b>: ${esc(h.c.note)}</li>`).join('')}</ul>`:'';
  const adj=r.adj?` <span class="chip" title="${esc(r.adj_why)}">사람 보정 ${sgn(r.adj)}</span>`:'';
  const src=r.link?`<a href="${esc(r.link)}" target="_blank" rel="noopener">${esc(r.src)}</a>`:esc(r.src||'');
  return `<div class="rm"><div class="hd"><span class="sc ${tc}">${sgn(r.sc.s)}</span><b style="color:var(--ink)">${esc(o.name)}</b><span>${esc(o.role||'')}</span><span>${esc(r.date)}${r.venue?' · '+esc(r.venue):''}</span><span class="${tc}">${tn}</span>${r.kind==='a'?(r.w?'<span class="chip z">자동 수집</span>':'<span class="chip z" title="본인 발언 표시가 없어 기조 계산에서 제외">자동 수집·계산 제외</span>'):'<span class="chip">큐레이션</span>'}${adj}</div>
  <div class="q">${highlight(r.quote,r.sc.hits)}</div><div>${cues}</div>${read}${autoRd}${notes}<div class="src">출처: ${src}</div></div>`;
}

// ---------- 종합 ----------
function overview(){
  const g26=groupAvg(o=>o.v26), g27=groupAvg(o=>o.v27), gall=groupAvg(o=>!o.bok);
  const movers=OFF.officials.filter(o=>!o.bok&&ST[o.id].shift!=null&&ST[o.id].shift>=1).sort((a,b)=>ST[b.id].shift-ST[a.id].shift);
  const bok=ST.bok;
  const k=(l,v,s,c)=>`<div class="card kpi"><div class="l">${l}</div><div class="v ${c}">${v}</div><div class="s">${s}</div></div>`;
  $('#kpis').innerHTML=
    k('2026 투표권자 기조 지수',sgn(g26.v),`${tone((g26.v||0)*2)[0]} · ${g26.n}명 평균(−3~+3)`,cls(g26.v))+
    k('2027 투표권자 기조 지수',sgn(g27.v),`${tone((g27.v||0)*2)[0]} · ${g27.n}명 · 내년 결정 구도`,cls(g27.v))+
    k('평소보다 매파로 이동한 위원',movers.length+'명',movers.slice(0,4).map(o=>`${o.name} ${sgn(ST[o.id].shift)}`).join(', ')||'없음','hawk')+
    k('한국은행 총재 기조',sgn(bok.idx),bok.n?`${tone((bok.idx||0)*2)[0]} · 발언 ${bok.n}건`:'최근 발언 없음',cls(bok.idx));
  // 체크리스트
  const recent=ALL.filter(r=>r.w>0&&daysAgo(r.date)<=WIN&&r.who!=='bok');
  const cnt=ids=>recent.filter(r=>r.sc.hits.some(h=>ids.includes(h.c.id))).length;
  const last=ids=>{const r=recent.find(r=>r.sc.hits.some(h=>ids.includes(h.c.id)));return r?`${esc(O[r.who]?.name)} ${r.date}`:'';};
  const rows=[
    ['금융여건 평가','2018-12 "금융여건 긴축" → 인상 멈춤',['fci_loose'],['fci_tight'],'긴축적이지 않다'],
    ['유동성 도구','2019-03 양적긴축 중단 예고',['no_stim','not_qe','rmp'],['qe','qt_stop'],'배관(RMP)만, 부양 없음'],
    ['물가의 넓이·지속성','물가 2% 밑, 확산 없음',['broad','breadth_stat','persist','spread_svc','stall'],['easing','transitory'],'광범위·지속'],
    ['가격 전가·기대 심리','기대 인플레 안정',['passthru','expect_up'],['expect_ok'],'전가·심리 확산'],
    ['경기 체력','글로벌 둔화·무역분쟁',['strong','absorb','demand'],['weak'],'견조·감당 가능'],
    ['정책 방향 언어','"인내심" → 인하 시사',['hike','behind','upside'],['patient','cut','restrictive'],'추가 긴축·반성']];
  $('#chk').innerHTML='<div class="h">항목</div><div class="h">2018~19년(피벗)</div><div class="h">지금(최근 360일 발언 수: 긴축 근거 vs 완화 근거)</div>'+rows.map(([n,then,hk,dv,lab])=>{
    const a=cnt(hk),b=cnt(dv),diff=a>b*1.5&&a>=2,st=diff?`<span class="st hawk">다르다 · ${lab}</span>`:a>b?`<span class="st hawk">다소 다르다</span>`:b>a?`<span class="st dove">2019년과 비슷해지는 중</span>`:`<span class="st mid">판단 보류</span>`;
    return `<div><b>${n}</b></div><div>${then}</div><div>${st}<br><span class="src">긴축 근거 ${a}건 vs 완화 근거 ${b}건${last(hk)?' · 최근: '+last(hk):''}</span></div>`;}).join('');
  // 피벗 경로
  const H=REM.history_2018.items.map(x=>({...x,sc:score(x.text)}));
  const C=REM.remarks.filter(r=>r.who!=='bok').slice().sort((a,b)=>a.date.localeCompare(b.date)).map(r=>({date:r.date,who:O[r.who].name.split(' ').pop(),sc:score(r.quote,r.adj)}));
  $('#pivot').innerHTML=pathSVG(H.map(x=>({lab:x.date.slice(2,7),sub:x.who.replace(' 의장',''),v:x.sc.s,note:x.note})),C.map(x=>({lab:x.date.slice(5),sub:x.who,v:x.sc.s})));
  heat();
  $('#events').innerHTML=REM.events.map(e=>`<div class="rm"><div class="hd"><b style="color:var(--ink)">${esc(e.title)}</b><span>${esc(e.date)}</span></div><div class="rd"><b>행간</b> ${esc(e.read)}</div></div>`).join('');
}
function pathSVG(A,B){
  const n=A.length+B.length+1, Wd=Math.max(760,n*72), Ht=420, top=40, bot=80, y=v=>top+(6-v)/12*(Ht-top-bot), x=i=>40+i*(Wd-80)/(n-1);
  let s=`<svg viewBox="0 0 ${Wd} ${Ht}" width="100%" style="min-width:${Math.min(Wd,700)}px" role="img" aria-label="피벗 경로 비교">`;
  [-6,-3,0,3,6].forEach(v=>s+=`<line x1="30" x2="${Wd-20}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" ${v?'':'stroke-width="2"'}/><text x="4" y="${y(v)+4}" font-size="11" fill="var(--ink-3)">${sgn(v)}</text>`);
  const seg=(arr,off,col,title)=>{let p='';arr.forEach((d,i)=>{const X=x(i+off),Y=y(d.v);p+=(i?'L':'M')+X+' '+Y;});
    s+=`<text x="${x(off)}" y="18" font-size="12.5" font-weight="600" fill="${col}">${title}</text><path d="${p}" fill="none" stroke="${col}" stroke-width="2.5"/>`;
    arr.forEach((d,i)=>{const X=x(i+off),Y=y(d.v);s+=`<circle cx="${X}" cy="${Y}" r="5" fill="${d.v>0?'var(--hawk)':d.v<0?'var(--dove)':'var(--mid)'}"><title>${esc(d.note||'')}</title></circle><text x="${X}" y="${Y-10}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--ink)">${sgn(d.v)}</text><text x="${X}" y="${Ht-bot+22}" text-anchor="middle" font-size="11" fill="var(--ink-2)">${esc(d.lab)}</text><text x="${X}" y="${Ht-bot+38}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${esc(d.sub)}</text>`;});};
  seg(A,0,'var(--ink-2)','2018~19 파월 피벗');
  s+=`<line x1="${x(A.length)}" x2="${x(A.length)}" y1="${top-10}" y2="${Ht-bot}" stroke="var(--line)" stroke-dasharray="4 4"/>`;
  seg(B,A.length+1,'var(--accent)','2026 연준 위원');
  return `<div class="tbl">${s}</svg></div>`;
}
function heat(){
  const months=[];const d=new Date(TODAY);for(let i=11;i>=0;i--){const m=new Date(d.getFullYear(),d.getMonth()-i,1);months.push(m.getFullYear()+'-'+String(m.getMonth()+1).padStart(2,'0'));}
  const cell=(id,m)=>{const rs=ALL.filter(r=>r.who===id&&r.w>0&&r.date.startsWith(m)&&(r.kind==='c'||r.sc.hits.length));const w=rs.reduce((a,r)=>a+r.w,0);return w?{v:rs.reduce((a,r)=>a+r.w*r.sc.s,0)/w,n:rs.length}:null;};
  const bg=v=>{const a=Math.min(1,Math.abs(v)/4)*0.85;return v>0?`rgba(192,57,43,${a})`:`rgba(42,120,214,${a})`;};
  const order=OFF.officials.slice().sort((a,b)=>(ST[b.id].idx??-9)-(ST[a.id].idx??-9));
  $('#heat').innerHTML=`<table><thead><tr><th class="l">위원</th><th>투표권</th>${months.map(m=>`<th>${m.slice(2)}</th>`).join('')}</tr></thead><tbody>`+order.map(o=>`<tr><td class="l"><a href="#members" data-who="${o.id}" style="color:var(--accent)">${esc(o.name)}</a> <span class="src">${esc(o.role)}</span></td><td>${o.v26?'26':''}${o.v26&&o.v27?'·':''}${o.v27?'27':''}</td>`+months.map(m=>{const c=cell(o.id,m);return c?`<td class="num" style="background:${bg(c.v)};color:${Math.abs(c.v)>2.5?'#fff':'inherit'}" title="${c.n}건">${sgn(c.v)}</td>`:'<td class="num mid">·</td>';}).join('')+'</tr>').join('')+'</tbody></table>';
  $('#heat').querySelectorAll('a[data-who]').forEach(a=>a.onclick=e=>{e.preventDefault();go('members');member(a.dataset.who);});
}

// ---------- 위원별 ----------
function members(){
  const rows=OFF.officials.slice().sort((a,b)=>(ST[b.id].idx??-9)-(ST[a.id].idx??-9));
  $('#mtable').innerHTML=`<table><thead><tr><th class="l">위원</th><th class="l">직책</th><th>투표권</th><th>평소 성향</th><th>최근 360일 지수</th><th>이동 폭</th><th>발언 수(큐레이션)</th><th class="l">가장 최근</th></tr></thead><tbody>`+rows.map(o=>{const s=ST[o.id];const lr=ALL.find(r=>r.who===o.id);
    return `<tr class="row" data-who="${o.id}"><td class="l"><b>${esc(o.name)}</b></td><td class="l">${esc(o.role)}</td><td>${o.v26?'2026':''}${o.v26&&o.v27?' · ':''}${o.v27?'2027':''}</td><td class="num ${cls(o.base)}">${sgn(o.base)}</td><td class="num ${cls(s.idx)}"><b>${sgn(s.idx)}</b></td><td class="num ${cls(s.shift)}">${s.shift==null?'–':(s.shift>0?'▲ ':'▼ ')+sgn(s.shift)}</td><td class="num">${s.n}${s.nc?` (${s.nc})`:''}</td><td class="l src">${lr?lr.date:''}</td></tr>`;}).join('')+'</tbody></table>';
  $('#mtable').querySelectorAll('tr.row').forEach(tr=>tr.onclick=()=>member(tr.dataset.who));
}
function member(id){
  const o=O[id],s=ST[id];$('#mname').textContent=o.name+' · '+o.role;
  $('#msub').innerHTML=`평소 성향 <b class="${cls(o.base)}">${sgn(o.base)}</b> · 최근 360일 지수 <b class="${cls(s.idx)}">${sgn(s.idx)}</b> · 이동 폭 <b class="${cls(s.shift)}">${sgn(s.shift)}</b> · ${o.v26?'2026 투표권':''} ${o.v27?'2027 투표권':''}`;
  const rs=ALL.filter(r=>r.who===id);
  $('#mchart').innerHTML=timeSVG(rs.filter(r=>r.w>0&&(r.kind==='c'||r.sc.hits.length)).slice().reverse());
  $('#mlist').innerHTML=rs.slice(0,40).map(r=>remarkHTML(r,{notes:r.kind==='c'})).join('')||'<p class="src">수집된 발언이 없습니다.</p>';
  document.getElementById('mdetail').scrollIntoView({block:'start',behavior:'smooth'});
}
function timeSVG(rs){
  if(!rs.length) return '';
  const Wd=900,Ht=360,top=30,bot=40,l=36,r=16;
  const t0=new Date(rs[0].date)-864e5*3,t1=new Date(rs[rs.length-1].date)-0+864e5*3;
  const x=d=>l+(new Date(d)-t0)/(t1-t0||1)*(Wd-l-r),y=v=>top+(6-v)/12*(Ht-top-bot);
  let s=`<svg viewBox="0 0 ${Wd} ${Ht}" width="100%" role="img" aria-label="발언 점수 추이">`;
  [-6,-3,0,3,6].forEach(v=>s+=`<line x1="${l}" x2="${Wd-r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" ${v?'':'stroke-width="2"'}/><text x="2" y="${y(v)+4}" font-size="11" fill="var(--ink-3)">${sgn(v)}</text>`);
  // 이동 평균(가중, 최근 5건)
  let p='';rs.forEach((q,i)=>{const w=rs.slice(Math.max(0,i-4),i+1);const ws=w.reduce((a,z)=>a+z.w,0);const v=w.reduce((a,z)=>a+z.w*z.sc.s,0)/ws;p+=(i?'L':'M')+x(q.date)+' '+y(v);});
  s+=`<path d="${p}" fill="none" stroke="var(--accent)" stroke-width="2.5"/>`;
  rs.forEach(q=>{const X=x(q.date),Y=y(q.sc.s),c=q.sc.s>0?'var(--hawk)':q.sc.s<0?'var(--dove)':'var(--mid)';
    s+=`<circle cx="${X}" cy="${Y}" r="${q.kind==='c'?6:3.5}" fill="${c}" opacity="${q.kind==='c'?1:.55}"><title>${esc(q.date+' '+q.quote.slice(0,80))}</title></circle>`+(q.kind==='c'?`<text x="${X}" y="${Y-10}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--ink)">${sgn(q.sc.s)}</text>`:'');});
  const ticks=6;for(let i=0;i<=ticks;i++){const t=new Date(t0+(t1-t0)*i/ticks);s+=`<text x="${l+(Wd-l-r)*i/ticks}" y="${Ht-12}" text-anchor="middle" font-size="11" fill="var(--ink-3)">${t.toISOString().slice(2,10)}</text>`;}
  return s+`</svg><p class="src">큰 점 = 큐레이션 발언(숫자 표시), 작은 점 = 자동 수집 기사, 선 = 최근 5건 가중 평균.</p>`;
}

// ---------- 최근 발언 ----------
function feed(){
  const w=$('#f-who').value,k=$('#f-kind').value,t=$('#f-tone').value;
  const rs=ALL.filter(r=>(!w||r.who===w)&&(!k||r.kind===k)&&(!t||(t==='h'?r.sc.s>=2:r.sc.s<=-2))&&(r.kind==='c'||r.sc.hits.length)).slice(0,120);
  $('#feed').innerHTML=rs.map(r=>remarkHTML(r)).join('')||'<p class="src">해당 발언이 없습니다.</p>';
}

// ---------- 해석기 ----------
function lab(){
  const txt=$('#lab-in').value.trim(); if(!txt){$('#lab-out').innerHTML='';return;}
  const who=$('#lab-who').value, r={who:who||'_',date:TODAY,quote:txt,kind:'c',sc:score(txt),src:'직접 입력'};
  if(!who) O._={name:'입력한 발언',role:''};
  const killed=r.sc.killed.length?`<p class="src">문맥상 지운 반대 단서: ${r.sc.killed.map(h=>esc(h.c.key)).join(', ')}</p>`:'';
  $('#lab-out').innerHTML=remarkHTML(r,{notes:true})+killed+(r.sc.hits.length?'':'<p class="src">사전에 있는 단서가 없습니다. 단서 사전 탭의 표현을 참고하세요.</p>');
}

// ---------- 읽는 법·사전 ----------
function method(){
  $('#caveat').textContent=FW.caveat;
  $('#principles').innerHTML=FW.principles.map(p=>`<h3>${esc(p.t)}</h3><p>${esc(p.b)}</p><p>${p.cues.map(id=>{const c=CUES.find(c=>c.id===id);return c?`<span class="chip ${c.w>0?'h':c.w<0?'d':'z'}">${esc(c.key)}</span>`:''}).join('')} <span class="src">근거: ${p.src.map(s=>esc(FW.sources[s]?.t.split(' — ')[0]||s)).join(' / ')}</span></p>`).join('');
  $('#sources').innerHTML='<ul>'+Object.values(FW.sources).map(s=>`<li>${esc(s.t)}</li>`).join('')+'</ul>';
  const pretty=r=>r.replace(/\\s\*|\\s\?|\\s/g,' ').replace(/\(\?:/g,'(').replace(/\\b/g,'').replace(/\[\^\.\]\{\d+,\d+\}/g,'…').replace(/\\/g,'');
  $('#lex').innerHTML=`<table><thead><tr><th class="l">분류</th><th class="l">단서</th><th>가중치</th><th class="l">표현(일부)</th><th class="l">해석</th></tr></thead><tbody>`+CUES.map(c=>`<tr><td class="l">${esc(LEX.cats[c.cat])}</td><td class="l"><b>${esc(c.key)}</b></td><td class="num ${cls(c.w)}">${c.w?sgn(c.w):'0'}</td><td class="l src" style="white-space:normal;max-width:280px">${esc(c.re.slice(0,4).map(pretty).join(' | '))}</td><td class="l" style="white-space:normal;min-width:320px;font-size:13px">${esc(c.note)}</td></tr>`).join('')+'</tbody></table>';
}

// ---------- 탭 ----------
function go(t){document.querySelectorAll('#tabs a').forEach(a=>a.toggleAttribute('aria-current',a.dataset.t===t));document.querySelectorAll('#tabs a[aria-current]').forEach(a=>a.setAttribute('aria-current','page'));
  document.querySelectorAll('section.tab').forEach(s=>s.classList.toggle('on',s.id==='t-'+t));if(location.hash!=='#'+t)history.replaceState(null,'','#'+t);}
document.querySelectorAll('#tabs a').forEach(a=>a.onclick=()=>go(a.dataset.t));
const opts=OFF.officials.map(o=>`<option value="${o.id}">${esc(o.name)} (${esc(o.role)})</option>`).join('');
$('#f-who').insertAdjacentHTML('beforeend',opts);$('#lab-who').insertAdjacentHTML('beforeend',opts);
['#f-who','#f-kind','#f-tone'].forEach(s=>$(s).onchange=feed);
$('#lab-go').onclick=lab;
$('#meta').innerHTML=`큐레이션 발언 ${REM.remarks.length}건 · 자동 수집 ${(AUTO?.items||[]).length}건<br>자동 수집 갱신 ${esc(AUTO?.updated||'–')}`;
overview();members();feed();method();
const h=location.hash.slice(1);if(['overview','members','feed','lab','method','lexicon'].includes(h))go(h);
const qw=new URLSearchParams(location.search).get('who');if(qw&&O[qw]){go('members');member(qw);}
})();
