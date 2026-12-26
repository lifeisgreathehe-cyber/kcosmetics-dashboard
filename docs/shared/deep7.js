/* 7단계 심층 분석 탭 — SESO 기업분석 리포트 분석틀(채진 12/26 요청, 첨부 index.html v2에서 분석 틀·기능만 가져옴)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 손댈 것 없음.
   colayout.js가 #co-d7 카드를 '실적이 오르내린 이유' 바로 아래에 둔다(실적표는 계속 회사 화면 맨 위).

   탭: 1 개요·지배구조 / 2 사업·자회사 / 3 산업·경쟁사·해자 / 4 재무·수익모델 / 5 사이클·민감도·밸류에이션
       / 6 3대 거장(버핏·피셔·린치) 체크리스트 / 7 출처·방법론

   데이터는 두 갈래로 나눠 읽기만 한다(이 파일은 아무것도 쓰지 않는다. 체크리스트 점수만 브라우저 localStorage에 저장).
   - 정량(자동 수집, 손대지 않음): data/valuation.json(적정가·lens 5년 기대수익률·민감도·이익률 충격), data/deep.json(피셔 16문항·진단),
     ../report/data/c/<코드>.json(OpenDART 10년 재무·현금흐름·주주·배당)
   - 정성(사람이 쓰는 원고): ../qual/<코드>.json, 목록은 ../qual/index.json. 없으면 deep.json의 해설로 대신 채운다. 형식은 docs/qual/README.md.

   계산(같은 숫자가 다른 카드와 두 값으로 보이지 않게, 기존 카드와 같은 식을 쓴다)
   - 순차입금 = 이자발생부채(차입금·사채, 리스부채 제외) − (현금성자산 + 단기금융상품)   ← valuation.json net_cash와 같은 식
   - NOPLAT = 영업이익 × (1 − 24.2%),  ROIC = NOPLAT ÷ 평균 투하자본(전년말·당해말 평균, 자본총계 + 차입 + 리스 − 현금 − 단기금융) ← profile.js와 같은 식
   - FCF = 영업활동현금흐름 − 유형자산 취득(CAPEX)   ← colayout.js 실적표 FCF 행과 같은 식
   - 5년 기대수익률 = lens.er5(적정가 모델과 통일된 값). 2031E EPS = 5년 뒤 정상 순이익 ÷ 주식수, 회수액 = EPS × 목표 PER + 5년 누적 주주 현금
     연환산 = (회수액 ÷ 현재가)^(1/5) − 1 → 슬라이더 기본값에서 lens 기본 시나리오와 정확히 같은 값이 나온다. */
(function(){
  if(window.__coD7) return; window.__coD7=true;
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const ROOT=src.replace(/shared\/deep7\.js.*$/,'');
  const $=q=>document.querySelector(q);
  const C={};
  const J=u=>C[u]||(C[u]=fetch(u).then(r=>r.ok?r.json():null).catch(()=>null));
  const H=()=>Math.floor(Date.now()/6e5);
  // 장중 실시간: update-quotes.yml이 10분마다 live-data 브랜치에 올리는 시세·적정가(같은 계산식) — 업종 화면 본문과 같은 출처
  const SEG=(()=>{try{const b=new URL(ROOT||'./',location.href).pathname, r=location.pathname.slice(b.length).split('/')[0];return /^[a-z0-9_]+$/.test(r)?r+'/':''}catch(e){return ''}})();
  const LIVE='https://raw.githubusercontent.com/lifeisgreathehe-cyber/kcosmetics-dashboard/live-data/'+SEG;
  const JL=n=>fetch(LIVE+n+'?t='+Math.floor(Date.now()/12e4),{cache:'no-store'}).then(r=>r.ok?r.json():null).catch(()=>null);
  const tsOf=t=>{if(!t)return null;const m=String(t).match(/(\d{4})-?(\d{2})-?(\d{2})(?:[ T](\d{2}):(\d{2}))?/);if(!m)return null;return new Date(`${m[1]}-${m[2]}-${m[3]}T${m[4]||'00'}:${m[5]||'00'}:00+09:00`).getTime()};
  const ago=ms=>{const h=(Date.now()-ms)/36e5;return h<1?Math.max(1,Math.round(h*60))+'분 전':h<48?Math.round(h)+'시간 전':Math.round(h/24)+'일 전'};
  // 오래된 값 표시: lim 시간보다 오래되면 붉은 '오래됨' 표시
  const fresh=(label,t,lim,src)=>{const ms=tsOf(t);if(!ms)return `<span class="fr"><b>${label}</b> 기준 시각 없음${src?' · '+src:''}</span>`;
    const old=(Date.now()-ms)/36e5>lim;return `<span class="fr${old?' old':''}"><b>${label}</b> ${String(t).slice(0,16)} (${ago(ms)})${src?' · '+src:''}${old?' · 오래됨':''}</span>`};
  const fin=x=>x!=null&&isFinite(x);
  const f0=n=>fin(n)?Math.round(n).toLocaleString('ko-KR'):'–';
  const f1=n=>fin(n)?(+n).toLocaleString('ko-KR',{maximumFractionDigits:1,minimumFractionDigits:1}):'–';
  const pc=(n,d=1)=>fin(n)?(+n).toFixed(d)+'%':'–';
  const sg=(x,d=1)=>fin(x)?(x>=0?'+':'')+(+x).toFixed(d)+'%':'–';
  const eok=v=>{if(!fin(v))return '–';const e=v/100,a=Math.abs(e);return a>=10000?(e/10000).toLocaleString('ko-KR',{maximumFractionDigits:2})+'조':f0(e)+'억'};   // 백만원 → 억·조
  const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // 원고의 <strong>·<b>·<br>만 살리고 나머지 태그는 글자로 보이게(원고에 스크립트가 섞여도 실행되지 않음)
  const rich=t=>esc(t).replace(/&lt;(\/?)(strong|b|br)\s*\/?&gt;/g,'<$1$2>');
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const K=()=>({a:css('--s1')||'#2a78d6',b:css('--s2')||'#eb6834',c:css('--s3')||'#1baf7a',d:css('--s7')||'#6250d6',ink:css('--ink-2')||'#444',line:css('--line')||'#ddd',up:css('--up')||'#d0312d',down:css('--down')||'#1c5fc4'});
  const TAX=0.242;

  const st=document.createElement('style');
  st.textContent=`
#co-d7 .d7-tabs{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}
#co-d7 .d7-tabs button{border:1px solid var(--line);border-radius:999px;padding:4px 12px;background:transparent;color:var(--ink-2);cursor:pointer;font-size:13px}
#co-d7 .d7-tabs button.on{background:var(--ink);color:var(--bg,#fff);border-color:var(--ink)}
#co-d7 .d7-tabs button:hover:not(.on){background:var(--accent-soft)}
#co-d7 .d7-p{display:none}#co-d7 .d7-p.on{display:block}
#co-d7 h4{margin:14px 0 6px;font-size:14px}
#co-d7 .d7-lead{font-size:14px;line-height:1.75;margin:4px 0 8px;max-width:none}
#co-d7 .d7-2c{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px 26px}
#co-d7 .d7-2c>div{min-width:0}
#co-d7 ul.d7-l{margin:0;padding-left:18px}#co-d7 ul.d7-l li{font-size:13.5px;line-height:1.65;margin:0 0 5px}
#co-d7 .d7-fr{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--ink-2);margin:2px 0 8px}#co-d7 .d7-fr .fr.old{color:var(--down,#c33);font-weight:600}
#co-d7 .d7-btn{display:inline-block;font-size:12px;padding:3px 10px;margin:0 6px 6px 0;border:1px solid var(--line);border-radius:6px;text-decoration:none;color:var(--accent,#3b6fd8)}
#co-d7 .d7-k{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;margin:6px 0 4px}
#co-d7 .d7-k .k{border:1px solid var(--line);border-radius:8px;padding:8px 10px;background:var(--panel);min-width:0}
#co-d7 .d7-k .l{font-size:11.5px;color:var(--ink-2)}
#co-d7 .d7-k .x{font-family:var(--font-mono,ui-monospace,monospace);font-size:18px;font-weight:500;margin:2px 0 1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#co-d7 .d7-k .s{font-size:11px;color:var(--ink-3);line-height:1.45}
#co-d7 .d7-t{overflow-x:auto}
#co-d7 .d7-t table{border-collapse:collapse;font-size:13px;width:100%}
#co-d7 .d7-t th,#co-d7 .d7-t td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
#co-d7 .d7-t th:first-child,#co-d7 .d7-t td:first-child{text-align:left}
#co-d7 .d7-t thead th{border-bottom:2px solid var(--ink-2);color:var(--ink-2);font-weight:600}
#co-d7 .d7-t td.w{white-space:normal;text-align:left;min-width:160px;color:var(--ink-2)}
#co-d7 .d7-t tr.me td{background:var(--accent-soft,rgba(80,120,255,.08));font-weight:600}
#co-d7 .d7-t tr.sep td{border-top:2px solid var(--line)}
#co-d7 .d7-t td.hl{background:var(--accent-soft,rgba(80,120,255,.10));font-weight:600}
#co-d7 .d7-ch{position:relative;height:440px;margin-top:6px}
#co-d7 .d7-n{font-size:12px;color:var(--ink-3);margin:6px 0 0;line-height:1.55}
#co-d7 .d7-chip{display:inline-block;font-size:11.5px;font-weight:600;padding:0 8px;border-radius:99px;border:1px solid currentColor;margin-right:6px}
#co-d7 .d7-box{border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:var(--panel);min-width:0}
#co-d7 .d7-sim label{display:flex;justify-content:space-between;font-size:13px;margin:10px 0 2px}
#co-d7 .d7-sim input[type=range]{width:100%}
#co-d7 .d7-sim .out{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
#co-d7 .d7-sim .out div{border:1px solid var(--line);border-radius:8px;padding:8px 10px;text-align:center}
#co-d7 .d7-sim .out b{display:block;font-size:20px;font-family:var(--font-mono,ui-monospace,monospace)}
#co-d7 .d7-btn{border:1px solid var(--line);border-radius:999px;padding:2px 10px;background:transparent;color:var(--ink-2);cursor:pointer;font-size:12px;margin:6px 6px 0 0}
#co-d7 .d7-g{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
#co-d7 .d7-g .d7-box h4{margin:0 0 6px}
#co-d7 .d7-row{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;padding:6px 0;border-bottom:1px solid var(--line)}
#co-d7 .d7-row .q{font-size:13px;line-height:1.45}
#co-d7 .d7-row .q small{display:block;color:var(--ink-3);font-size:11.5px;margin-top:2px}
#co-d7 .d7-sc{display:flex;gap:3px;flex-shrink:0}
#co-d7 .d7-sc button{width:24px;height:24px;border-radius:5px;border:1px solid var(--line);background:transparent;color:var(--ink-3);cursor:pointer;font-size:12px;font-weight:600;padding:0}
#co-d7 .d7-sc button.on{background:var(--gc,#2a78d6);border-color:var(--gc,#2a78d6);color:#fff}
#co-d7 .d7-bar{height:6px;border-radius:3px;background:var(--line);overflow:hidden;margin:4px 0 2px}
#co-d7 .d7-bar i{display:block;height:100%;background:var(--gc,#2a78d6)}
#co-d7 .d7-tot{display:flex;gap:18px;align-items:center;flex-wrap:wrap;margin:4px 0 10px}
#co-d7 .d7-tot b.big{font-size:26px;font-family:var(--font-mono,ui-monospace,monospace)}
@media(max-width:860px){#co-d7 .d7-2c,#co-d7 .d7-g{grid-template-columns:minmax(0,1fr)}#co-d7 .d7-k{grid-template-columns:repeat(2,minmax(0,1fr))}#co-d7 .d7-ch{height:360px}}`;
  document.head.appendChild(st);

  // ---------- 차트(모든 점·막대에 값 표시: 채진 12/4)
  const charts={};
  const LBL={id:'d7Lbl',afterDatasetsDraw(ch){
    const ctx=ch.ctx;ctx.save();ctx.font=`500 10.5px ${getComputedStyle(document.body).fontFamily}`;ctx.textAlign='center';ctx.textBaseline='bottom';ctx.fillStyle=K().ink;
    ch.data.datasets.forEach((ds,di)=>{const m=ch.getDatasetMeta(di);if(m.hidden)return;const fmt=ds._fmt||f0;
      const hz=ch.options.indexAxis==='y';m.data.forEach((el,i)=>{const v=ds.data[i];if(!fin(v))return;if(hz){ctx.textAlign='left';ctx.textBaseline='middle';ctx.fillText(fmt(v),el.x+5,el.y);return}const y=(m.type==='bar'&&v<0)?el.y+14:el.y-5;ctx.fillText(fmt(v),el.x,y)})});
    ctx.restore()}};
  function chart(id,cv,cfg){
    if(!cv||!window.Chart) return null;
    if(charts[id]){try{charts[id].destroy()}catch(e){}}
    const o=cfg.options=cfg.options||{};
    o.responsive=true;o.maintainAspectRatio=false;o.animation=false;o.layout={padding:{top:22,right:10}};
    o.plugins=Object.assign({legend:{labels:{boxWidth:12,font:{size:11.5}}}},o.plugins||{});
    cfg.plugins=(cfg.plugins||[]).concat([LBL]);
    return charts[id]=new Chart(cv,cfg);
  }
  const tbl=(head,rows,cls)=>`<div class="d7-t"><table><thead><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr${r._c?` class="${r._c}"`:''}>${r.map((c,i)=>`<td${r._w&&r._w.includes(i)?' class="w"':''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const list=a=>a&&a.length?`<ul class="d7-l">${a.map(x=>`<li>${rich(x)}</li>`).join('')}</ul>`:'';

  // ---------- 계산
  const yrs=A=>Object.keys(A||{}).filter(y=>/^\d{4}$/.test(y)&&(fin((A[y]||{}).rev)||fin((A[y]||{}).op))).sort();   // 금융사는 매출 칸이 없어 영업이익으로도 인정
  const netDebt=a=>fin(a.debt)||fin(a.cash)?(a.debt||0)-((a.cash||0)+(a.st_fin||0)):null;
  const icOf=a=>fin(a.equity_total)?a.equity_total+(a.debt||0)+(a.lease||0)-(a.cash||0)-(a.st_fin||0):null;
  function fins(c){
    const A=c.annual||{}, ys=yrs(A), out={};
    ys.forEach(y=>{
      const a=A[y], p=A[String(+y-1)]||{};
      const ic=icOf(a), icp=icOf(p), aic=fin(ic)&&fin(icp)?(ic+icp)/2:ic;
      const nop=fin(a.op)?a.op*(1-TAX):null;
      const etr=fin(a.tax)&&fin(a.pretax)&&a.pretax>0?a.tax/a.pretax*100:null;
      const fcf=fin(a.ocf)&&fin(a.capex)?a.ocf-a.capex:null;
      out[y]={rev:a.rev,op:a.op,ni:a.ni,opm:fin(a.op)&&a.rev?a.op/a.rev*100:null,etr,nop,aic,
        roic:fin(nop)&&aic>0?nop/aic*100:null,ocf:a.ocf,capex:a.capex,fcf,
        fcfc:fin(fcf)&&a.ni>0&&a.rev&&a.ni/a.rev>=0.01?fcf/a.ni*100:null,debt:a.debt,lease:a.lease,liq:fin(a.cash)?(a.cash||0)+(a.st_fin||0):null,nd:netDebt(a),
        ndop:fin(netDebt(a))&&a.op>0?netDebt(a)/a.op:null,cogsr:fin(a.cogs)&&a.rev?a.cogs/a.rev*100:null,sgar:fin(a.sga)&&a.rev?a.sga/a.rev*100:null,
        inv:a.inv,invr:fin(a.inv)&&a.rev?a.inv/a.rev*100:null,div:a.div_paid,buyback:a.buyback};
    });
    return {ys,R:out};
  }
  const avgN=(F,k,n)=>{const v=F.ys.slice(-n).map(y=>F.R[y][k]).filter(fin);return v.length>=3?v.reduce((s,x)=>s+x,0)/v.length:null};
  function ttm(c){
    const Q=c.quarterly||{}, qk=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort(), l4=qk.slice(-4);
    if(l4.length<4) return null;
    const sum=m=>{const xs=l4.map(k=>(Q[k]||{})[m]);return xs.every(fin)?xs.reduce((a,b)=>a+b,0):null};
    const r=sum('rev'),o=sum('op'); const lq=Q[qk[qk.length-1]]||{}, pq=Q[qk[qk.length-2]]||{};
    return {q:qk[qk.length-1],rev:r,op:o,opm:fin(r)&&r&&fin(o)?o/r*100:null,lqm:fin(lq.op)&&lq.rev?lq.op/lq.rev*100:null,pqm:fin(pq.op)&&pq.rev?pq.op/pq.rev*100:null};
  }

  // ---------- 정성 원고 합치기: docs/qual(이 탭 전용) > 리포트 원고(config/report → report/data/c의 manual) > 기업 설명 원고(config/biz → data/biz.json)
  //   매일 쌓이는 두 원고가 자동으로 들어오므로 원고가 늘수록 이 탭도 깊어진다. 칸마다 어느 원고에서 왔는지 _src에 남긴다.
  function merge(Q,M,B){
    const E=Object.assign({},Q), S={};
    Object.keys(Q).forEach(k=>{if(!k.startsWith('_'))S[k]='q'});
    const has=v=>v!=null&&v!==''&&!(Array.isArray(v)&&!v.length)&&!(typeof v==='object'&&!Array.isArray(v)&&!Object.keys(v).length);
    const put=(k,v,src)=>{if(!has(E[k])&&has(v)){E[k]=v;S[k]=src}};
    const sec=(M&&M.sections)||{}, cov=(M&&M.cover)||{};
    const splitN=t=>String(t||'').split(/(?:^|\s+)(?=(?:\d\)|[①②③④⑤⑥⑦⑧⑨⑩])\s)/).map(x=>x.replace(/^(\d\)|[①②③④⑤⑥⑦⑧⑨⑩])\s*/,'').trim()).filter(Boolean);
    const fromM={
      overview:cov.overview, outlook:cov.outlook,
      timeline:sec.history?String(sec.history).split(/\s+\/\s+/).map(x=>{const m=x.match(/^(\d{4}(?:[~.\/·]\d{1,4})?)\s+(.*)$/);return m?[m[1],m[2]]:['',x]}).filter(x=>x[1]):null,
      governance:sec.alloc?[sec.alloc]:null,
      strategy:sec.drivers_future?splitN(sec.drivers_future):null,
      subsidiaries:sec.subs?{headers:['법인·사업장','역할·실적'],rows:splitN(sec.subs).map(x=>{const i=x.search(/[:：]/);return i>0&&i<40?[x.slice(0,i),x.slice(i+1).trim()]:['',x]})}:null,
      competition:sec.competition,
      catalysts:(M&&M.points||[]).map(x=>`<b>${x.h}:</b> ${x.body}`),
      risks:(M&&M.risks||[]).map(x=>`<b>${x.h}:</b> ${x.body}`),
      signals:(M&&M.points||[]).filter(x=>x.check).map(x=>`<b>${x.h}:</b> ${x.check}`),
      judgment:cov.opinion||sec.judgment,
      moat_text:sec.moat_sum,
      essence_text:[sec.products?'<b>제품:</b> '+sec.products:'',sec.essence?'<b>이익을 정하는 변수:</b> '+sec.essence:'',sec.customers?'<b>고객:</b> '+sec.customers:'',sec.upstream?'<b>원재료·공급망:</b> '+sec.upstream:''].filter(Boolean)
    };
    const bsrc=B&&B.src||{};
    const fromB=B?{
      overview:B.summary,
      essence:[B.chain?'<b>가치사슬:</b> '+B.chain:''].concat((B.products||[]).map(x=>`<b>${x.name}</b>${x.share?` (${x.share})`:''}: ${x.how||''}${x.customers?` · 고객: ${x.customers}`:''}`)).filter(Boolean),
      moat:(B.moat||[]).map(x=>`<b>${x.title}:</b> ${(x.points||[]).join(' ')}`),
      catalysts:(B.invest&&B.invest.pos)||null, risks:(B.invest&&B.invest.risk)||null,
      signals:(B.checkpoints||[]).map(x=>`<b>${x.name}:</b> ${x.now||x.how||''}`),
      swot:B.swot, caveats:B.caveats
    }:{};
    const MS='m', BS='b';
    // 칸별 우선순위: 회사 개요·전망·연혁·전략·자회사·경쟁은 리포트 원고 먼저, 제품·해자·투자 포인트는 매일 쓰는 기업 설명 원고 먼저
    ['overview','outlook','timeline','governance','strategy','subsidiaries','competition','judgment','moat_text'].forEach(k=>{put(k,fromM[k],MS);put(k,fromB[k],BS)});
    ['essence','moat','catalysts','risks','signals','swot','caveats'].forEach(k=>{put(k,fromB[k],BS);put(k,fromM[k],MS)});
    if(!has(E.essence)&&has(fromM.essence_text)) put('essence',fromM.essence_text,MS);
    if(!has(E.moat)&&has(fromM.moat_text)) {E.moat=[fromM.moat_text];S.moat=MS}
    const srcs=[];
    if(M) (M.sources||[]).forEach(x=>srcs.push(['리포트 원고',x.u?`<b>${x.nm}</b>`:x.nm,`기업분석 리포트 원고(${M.asof||''})`,x.u]));
    if(B) Object.values(bsrc).forEach(x=>srcs.push(['기업 설명 원고',x.t,`사업 구조 한눈에 보기(${B.asof||''})`,x.u]));
    E._extraSrc=srcs;
    E._src=S; E._lab={q:`${Q.source?String(Q.source).split('·')[0].trim():'이 탭 원고'}${Q.asof?` (${Q.asof} 기준 — 글 속 숫자는 그날 값, 최신 숫자는 공시·시세 칸)`:''}`,m:`리포트 원고${M&&M.asof?' '+M.asof:''}`,b:`기업 설명 원고${B&&B.asof?' '+B.asof:''}`};
    return E;
  }
  // 사업보고서 본문에서 표 조각을 빼고 문장만 앞에서 n자까지
  function prose(t,n){
    const lines=String(t||'').split('\n').map(x=>x.trim()).filter(x=>x&&!x.includes('|')&&x.length>=25&&!/^[가-하]\.\s*\S{0,20}$/.test(x)&&!/^\(?단위/.test(x));
    let out='';
    for(const ln of lines){for(const sn of ln.replace(/^[가-하]\.\s*[^\s]+\s+[^\s]+\s*(?=\S)/,'').split(/(?<=다\.)\s+/)){if(sn.length<15)continue;if((out+sn).length>n)return out.trim();out+=sn+' '}}
    return out.trim();
  }
  function fromDart(E,c){
    const S=E._src||(E._src={}), b=c.biz||[], ds=c.dart_sections||{};
    const ov=b.find(x=>x.k==='overview');
    if(!E.overview&&ov){const t=prose(ov.text,420);if(t){E.overview=t;S.overview='d'}}
    if(!(E.governance&&E.governance.length)&&ds.dividend){const t=prose(String(ds.dividend).replace(/^.*?배당정책에 관한 사항/,''),300);if(t){E.governance=['<b>배당 정책(사업보고서):</b> '+t];S.governance='d'}}
    E._lab=Object.assign(E._lab||{},{d:`${ds.report_nm||'사업보고서'} 본문 발췌`});
  }
  // 원고가 하나도 없을 때 숫자로 만드는 촉매·리스크·확인 신호(라벨로 '숫자 기준 자동'이라고 밝힌다)
  function autoPts(c,v,F){
    const T=ttm(c)||{}, o10=avgN(F,'opm',10), r10=avgN(F,'roic',10), last=F.ys[F.ys.length-1], R=last?F.R[last]:{}, i5=avgN(F,'invr',5);
    const nd=fin(v&&v.net_cash)?-v.net_cash:R.nd, op=fin(T.op)?T.op:R.op, ndop=fin(nd)&&op>0?nd/op:null;
    const f3=F.ys.slice(-3).map(y=>F.R[y].fcf).filter(fin);
    const pos=[],neg=[],sig=[];
    if(fin(T.opm)&&fin(o10)){(T.opm<o10?pos:neg).push(T.opm<o10?`이익률 회복 여지: 최근 4분기 영업이익률 ${pc(T.opm)}가 10년 평균 ${pc(o10)}보다 낮아, 평균으로만 돌아와도 이익이 ${f0((o10/T.opm-1)*100)}% 늘어나는 구간이에요.`:`이익률이 평균보다 높은 구간: 최근 4분기 ${pc(T.opm)} vs 10년 평균 ${pc(o10)}. 업황이 꺾이면 이익이 평균 쪽으로 내려갈 수 있어요.`);
      sig.push(`분기 영업이익률이 10년 평균 ${pc(o10)} 위에서 2개 분기 이상 유지(최근 분기 ${pc(T.lqm)})`);}
    if(fin(r10)) (r10>=8?pos:neg).push(r10>=8?`평균 ROIC ${pc(r10)}로 자본비용(약 8%)을 넘어요.`:`평균 ROIC ${pc(r10)}로 자본비용(약 8%)에 못 미쳐요. 성장해도 주주 가치가 크게 늘지 않을 수 있어요.`);
    if(fin(nd)) {if(nd<=0) pos.push(`순현금 ${eok(-nd)}원으로 재무 위험이 낮아요.`); else if(ndop!=null&&ndop>3) neg.push(`순차입금이 영업이익의 ${f1(ndop)}배(${eok(nd)}원)로 금리·업황 충격에 약해요.`);
      sig.push(nd<=0?'순현금 유지와 주주환원(배당·자사주) 확대':`순차입금 ${eok(nd)}원이 줄어드는지(분기 재무상태표)`);}
    if(f3.length){const neg3=f3.filter(x=>x<0).length;(neg3?neg:pos).push(neg3?`최근 3년 중 ${neg3}년 FCF 적자예요. 투자가 끝나야 현금이 남아요.`:`최근 3년 FCF가 모두 흑자예요(합 ${eok(f3.reduce((a,b)=>a+b,0))}원).`);if(neg3)sig.push('FCF 흑자 전환(영업현금흐름 > CAPEX)')}
    if(fin(R.invr)&&fin(i5)&&R.invr>i5*1.15){neg.push(`재고/매출 ${pc(R.invr)}가 5년 평균 ${pc(i5)}보다 높아요. 재고 평가손실·할인 판매 위험을 봐야 해요.`);sig.push(`재고/매출이 5년 평균 ${pc(i5)} 아래로 내려오는지`)}
    return {pos,neg,sig};
  }
  const from=(Q,k)=>Q._src&&Q._src[k]?`<p class="d7-n">출처: ${esc(Q._lab[Q._src[k]])}</p>`:'';

  // ---------- 3대 거장 자동 점수(원고가 없을 때). 각 항목은 [이름, 점수, 근거]
  const band=(x,cuts)=>{if(!fin(x))return 3;let s=1;cuts.forEach(c=>{if(x>=c)s++});return Math.max(1,Math.min(5,s))};
  function autoGurus(c,v,dp,F,DQ){
    const L=(v&&v.lens)||{}, e=L.er5, b=e&&e.sc&&e.sc.base, r10=avgN(F,'roic',10), last=F.ys[F.ys.length-1], R=last?F.R[last]:{};
    const T=ttm(c)||{}, opm10=avgN(F,'opm',10);
    const ms=(dp&&dp.moat&&fin(dp.moat.score))?dp.moat.score:null;
    const nd=fin(v&&v.net_cash)?-v.net_cash:R.nd, op=fin(T.op)?T.op:R.op;
    const ndop=fin(nd)&&op>0?nd/op:(fin(nd)&&nd<=0?-1:null);
    const pays=F.ys.slice(-3).map(y=>{const x=(c.dividends||{})[y];return x&&fin(x.payout)?x.payout:null}).filter(fin);
    const pay=pays.length?pays.reduce((a,b2)=>a+b2,0)/pays.length:null;
    const bb=F.ys.slice(-3).some(y=>(F.R[y].buyback||0)>0);
    const up=v&&v.dcf&&v.dcf.scenarios&&v.dcf.scenarios.base?v.dcf.scenarios.base.upside:(b?b.up:null);
    const per=v&&v.per, g=b?b.g:null, peg=fin(per)&&per>0&&fin(g)&&g>0?per/g:null;
    const inv5=avgN(F,'invr',5);
    const fcf3=F.ys.slice(-3).map(y=>F.R[y].fcf).filter(fin), fcfOld=F.ys.slice(-8,-3).map(y=>F.R[y].fcf).filter(fin);
    const fs=fcf3.length?fcf3.reduce((a,x)=>a+x,0):null, fo=fcfOld.length?fcfOld.reduce((a,x)=>a+x,0)/fcfOld.length:null;
    // 피셔: deep.json 16문항(각 0~2점)을 5묶음으로 → 1~5점
    const fq=(dp&&dp.fisher)||[];
    const grp=(ix,lab)=>{const xs=ix.map(i=>fq[i]&&fin(fq[i].s)?fq[i].s:null).filter(fin);
      const sc=xs.length?Math.round(1+4*xs.reduce((a,x)=>a+x,0)/(2*xs.length)):3;
      const why=ix.map(i=>fq[i]&&fq[i].a).filter(Boolean).slice(0,2).join(' ');
      return [lab,sc,xs.length?`피셔 ${ix.map(i=>i+1).join('·')}번 문항 ${xs.reduce((a,x)=>a+x,0)}/${2*xs.length}점. ${why}`:'피셔 문항 원고가 아직 없어 중간값(3점)으로 두었어요.']};
    const roicW=fin(r10)?`10년 평균 ROIC ${pc(r10)} (자본비용 약 8%)`:'ROIC 자료 부족';
    return {
      buffett:[
        ['경제적 해자', ms!=null?[1,2,3,5][Math.max(0,Math.min(3,ms))]:band(r10,[5,8,12,15]), ms!=null?`해자 판정 '${dp.moat.grade}'${dp.moat.sources&&dp.moat.sources.length?' · 원천: '+dp.moat.sources.join(', '):''}`:roicW],
        ['자본배분 효율성 (ROIC vs 자본비용)', band(r10,[5,8,12,15]), roicW],
        ['재무 건전성 (순차입금 ÷ 영업이익)', ndop==null?3:(ndop<=0?5:ndop<=1?4:ndop<=3?3:ndop<=5?2:1), ndop==null?'자료 부족':ndop<=0?'순현금 상태예요.':`순차입금이 영업이익의 ${f1(ndop)}배예요.`],
        ['주주친화성 (배당·자사주)', Math.min(5,(pay==null?1:band(pay,[0.01,15,25,40]))+(bb?1:0)), `최근 3년 평균 배당성향 ${pc(pay)}${bb?' · 자사주 매입 있음':''}`],
        ['가격의 안전마진 (적정가 괴리율)', band(up,[-20,0,25,50]), fin(up)?`기본 적정가 대비 ${sg(up)}`:'적정가 계산 보류']
      ],
      fisher:[grp([0,1],'매출 성장 잠재력·신제품'),grp([2,10],'연구개발·제품 경쟁력'),grp([3,11],'영업조직·장기 시각'),grp([4,5,9],'이익률과 원가 관리'),grp([6,7,8,12,13,14,15],'경영진·투명성·주주 배분')],
      lynch:[
        ['이익 사이클 바닥 확인', !fin(T.opm)||!fin(opm10)?3:(T.opm<opm10?(fin(T.lqm)&&fin(T.pqm)&&T.lqm>T.pqm?4:2):(T.opm>opm10*1.4?2:3)),
          fin(T.opm)&&fin(opm10)?`최근 4분기 영업이익률 ${pc(T.opm)} vs 10년 평균 ${pc(opm10)}${fin(T.lqm)&&fin(T.pqm)?` · 직전 분기 ${pc(T.pqm)} → 최근 ${pc(T.lqm)}`:''}`:'자료 부족'],
        ['저평가 매력 (PEG = PER ÷ 성장률)', peg==null?(fin(per)&&per>0&&per<8?4:2):(peg<=0.5?5:peg<=1?4:peg<=1.5?3:peg<=2?2:1), peg!=null?`PER ${f1(per)}배 ÷ 기본 성장률 ${f1(g)}% = PEG ${f1(peg)}`:`PER ${fin(per)?f1(per)+'배':'–'} (성장률 0 이하라 PEG 계산 안 함)`],
        ['기대수익률 vs 요구수익률', b&&fin(e.r)?(b.ret>=e.r+5?5:b.ret>=e.r?4:b.ret>=e.r-4?3:b.ret>=0?2:1):3, b?`5년 기본 연 ${pc(b.ret)} · 요구수익률 ${pc(e.r)}`:'5년 기대수익률 계산 보류'],
        ['재고·운전자본 관리', !fin(R.invr)||!fin(inv5)?3:(R.invr<=inv5*0.9?5:R.invr<=inv5?4:R.invr<=inv5*1.15?3:R.invr<=inv5*1.3?2:1), fin(R.invr)&&fin(inv5)?`${last}년 재고/매출 ${pc(R.invr)} vs 5년 평균 ${pc(inv5)}`:'재고 자료 없음(서비스·금융업 등)'],
        ['대형 투자 종료·FCF 전환', fs==null?3:(fs>0&&fin(fo)&&fs/3>fo?5:fs>0?4:fcf3.length&&fcf3[fcf3.length-1]>0?3:2), fs==null?'현금흐름 자료 부족':`최근 3년 FCF 합 ${eok(fs)}원${fin(fo)?` (이전 연평균 ${eok(fo)}원)`:''}`]
      ]
    };
  }

  // ---------- 패널
  function pOverview(c,v,dp,Q,F){
    const ex=dp&&dp.explain, dg=dp&&dp.diagnosis, ol=dp&&dp.outlook;
    const last=F.ys[F.ys.length-1], R=last?F.R[last]:{};
    const lt=c.latest||{}, ndNow=fin(v&&v.net_cash)?-v.net_cash:(netDebt(lt)!=null?netDebt(lt):R.nd);
    const r10=avgN(F,'roic',10), price=(v&&v.price)||c.price, mc=(v&&(v.mcap_eff||v.mcap))||c.mcap;
    const dv=c.dividends||{}, dy=Object.keys(dv).sort().filter(y=>dv[y]&&fin(dv[y].dps)), ld=dy[dy.length-1];
    const k=(l,x,s2)=>`<div class="k"><div class="l">${l}</div><div class="x">${x}</div><div class="s">${s2||''}</div></div>`;
    let h=`<p class="d7-lead">${Q.overview?rich(Q.overview):ex?`<b>${esc(ex.title)}</b> ${(ex.sections||[]).slice(0,2).map(x=>esc(x.p)).join(' ')}`:'회사 개요 원고가 아직 없어요.'}</p>${from(Q,'overview')}
    <div class="d7-k">${k('주가',fin(price)?f0(price)+'원':'–',esc((v&&v.price_date)||c.price_time||''))}${k('시가총액',fin(mc)?eok(mc)+'원':'–','희석 반영 시총은 위 시총 타일 참고')}
      ${k('순차입금',ndNow==null?'–':(ndNow<=0?'순현금 '+eok(-ndNow):eok(ndNow))+'원',(lt.period||'')+' · 리스부채 제외')}${k('평균 ROIC',pc(r10),'최근 최대 10년, 평균 투하자본')}
      ${k(`FCF(${last||''})`,fin(R.fcf)?eok(R.fcf)+'원':'–','영업현금흐름 − CAPEX')}${k('주당배당금',ld?f0(dv[ld].dps)+'원':'–',ld?`${ld}년${fin(dv[ld].payout)?' · 배당성향 '+pc(dv[ld].payout):''}`:'')}</div>`;
    h+=`<div class="d7-2c"><div><h4>실적·산업 전망</h4><p class="d7-lead">${Q.outlook?rich(Q.outlook):ol&&ol.summary?esc(ol.summary):autoOutlook(c)}</p>${from(Q,'outlook')}</div>
      <div><h4>지금 판단 ${dg&&dg.verdict?`<span class="d7-chip" style="color:var(--ink-2)">${esc(dg.verdict)}</span>`:''}</h4><p class="d7-lead">${dg?esc(dg.summary):''}${Q.judgment?(dg?'<br>':'')+rich(Q.judgment):''}${!dg&&!Q.judgment?'–':''}</p>${Q.judgment?from(Q,'judgment'):''}${opinion(v)}</div></div>`;
    // 주주 구성
    const ho=c.holders, m5=c.major5||[];
    h+=`<div class="d7-2c"><div><h4>최대주주와 특수관계인${ho&&ho.year?` (${ho.year}년말 사업보고서)`:''}</h4>`+(ho&&ho.list&&ho.list.length?tbl(['주주','관계','지분율'],ho.list.slice(0,8).map(x=>[esc(x.nm),esc(String(x.rel||'').replace(/\s+/g,' ')),pc(x.pct,2)]).concat([Object.assign(['<b>합계</b>','',`<b>${pc(ho.total,2)}</b>`],{_c:'sep'})])):'<p class="d7-n">주주 자료 없음</p>')
      +(Q.shareholder_note?`<p class="d7-n">${rich(Q.shareholder_note)}</p>`:'')+`</div><div><h4>최근 5% 이상 지분 변동</h4>`+(m5.length?tbl(['날짜','주주','지분율','변동','사유'],m5.slice(0,6).map(x=>Object.assign([esc(x.date),esc(x.nm),pc(x.pct,2),fin(x.chg)?(x.chg>=0?'+':'')+x.chg.toFixed(2)+'%p':'–',esc(x.reason||'')],{_w:[4]}))):'<p class="d7-n">최근 공시 없음</p>')+`</div></div>`;
    // 연혁·지배구조
    const dps=dy.slice(-6);
    h+=`<div class="d7-2c"><div><h4>핵심 연혁</h4>${Q.timeline&&Q.timeline.length?tbl(['시기','사건'],Q.timeline.map(t=>Object.assign([esc(t[0]),rich(t[1])],{_w:[1]})))+from(Q,'timeline'):`<p class="d7-n">연혁 원고가 아직 없어요.${c.dart_sections&&c.dart_sections.url?` <a href="${esc(c.dart_sections.url)}" target="_blank" rel="noopener">사업보고서 '회사의 연혁'</a>을 보세요.`:''}</p>`}</div>
      <div><h4>지배구조·주주환원</h4>${list(Q.governance)}${from(Q,'governance')}${dps.length?tbl(['연도'].concat(dps),[['주당배당금(원)'].concat(dps.map(y=>f0(dv[y].dps))),['배당성향'].concat(dps.map(y=>pc(dv[y].payout)))]):''}</div></div>`;
    return h;
  }
  function autoOutlook(c){
    const Q=c.quarterly||{}, qk=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort();
    if(qk.length<8) return '전망 원고가 아직 없어요.';
    const s4=(ks,m)=>{const x=ks.map(k=>(Q[k]||{})[m]);return x.every(fin)?x.reduce((a,b)=>a+b,0):null};
    const a=qk.slice(-4), b=qk.slice(-8,-4), g=(x,y)=>fin(x)&&fin(y)&&y?(x-y)/Math.abs(y)*100:null;
    const r=s4(a,'rev'),r0=s4(b,'rev'),o=s4(a,'op'),o0=s4(b,'op');
    return `전망 원고가 아직 없어 숫자만 적어요. 최근 4분기(${a[0]}~${a[3]}) 매출 ${eok(r)}원(${sg(g(r,r0))}), 영업이익 ${eok(o)}원(${fin(o)&&fin(o0)&&o0>0&&o>0?sg(g(o,o0)):o0<=0&&o>0?'흑자 전환':o<0?'적자':'–'})이에요.`;
  }
  function opinion(v){
    const e=v&&v.lens&&v.lens.er5; if(!e||!e.sc||!e.sc.base) return '';
    const b=e.sc.base;
    return `<p class="d7-n">5년 기대수익률(아래 5번 탭과 같은 값): 비관 ${sg(e.sc.bear.ret)} · 기본 <b>${sg(b.ret)}</b> · 낙관 ${sg(e.sc.bull.ret)}, 확률 가중 ${sg(e.weighted)} · 요구수익률 ${pc(e.r)}</p>`;
  }
  function pBiz(c,v,dp,Q,F,code){
    const last=F.ys[F.ys.length-1], R=last?F.R[last]:{}, cg=F.ys.slice(-10).map(y=>F.R[y].cogsr).filter(fin);
    const autoEss=[];
    if(dp&&dp.products) autoEss.push('<b>무엇을 파나:</b> '+esc(dp.products));
    if(fin(R.cogsr)) autoEss.push(`<b>원가 구조(${last}년):</b> 매출 100원 중 매출원가 ${f1(R.cogsr)}원${fin(R.sgar)?`, 판관비 ${f1(R.sgar)}원`:''}, 영업이익 ${f1(R.opm)}원${cg.length>=3?` · 최근 ${cg.length}년 매출원가율 ${f1(Math.min(...cg))}~${f1(Math.max(...cg))}%`:''}.`);
    if(dp&&dp.sourcing) autoEss.push('<b>원재료·조달:</b> '+esc(dp.sourcing));
    if(dp&&dp.customers) autoEss.push('<b>고객:</b> '+esc(dp.customers));
    const ess=Q.essence&&Q.essence.length?Q.essence.map(rich):autoEss;
    const strat=Q.strategy&&Q.strategy.length?Q.strategy:(dp&&dp.outlook&&dp.outlook.upside||[]).map(x=>esc(x));
    const sub=Q.subsidiaries;
    const subsCard=document.getElementById('co-an-subs');
    let h=`<div class="d7-2c"><div><h4>사업의 본질·원가 구조</h4>${ess.length?`<ul class="d7-l">${ess.map(x=>`<li>${x}</li>`).join('')}</ul>`:'<p class="d7-n">원고 없음</p>'}${from(Q,'essence')}${!Q.essence&&fin(R.cogsr)?'<p class="d7-n">원가 비율은 DART 연결 손익(아래 \'손익과 비용 구조\' 카드와 같은 값)으로 계산했어요.</p>':''}</div>
      <div><h4>성장 전략</h4>${strat.length?list(strat):'<p class="d7-n">원고 없음</p>'}${from(Q,'strategy')}</div></div>`;
    h+=`<h4>종속기업별 실적 분해</h4>`;
    if(sub&&sub.rows&&sub.rows.length) h+=tbl(sub.headers||['법인','지분율','역할·비고'],sub.rows.map(r=>Object.assign(r.map((x,i)=>i===r.length-1?rich(x):esc(x)),{_w:[r.length-1]})))+(sub.note?`<p class="d7-n">${rich(sub.note)}</p>`:'')+from(Q,'subsidiaries');
    h+=`<p class="d7-n">${subsCard&&!subsCard.hidden?'법인별 매출·순손익 숫자는 <a href="#co-an-subs" data-go="co-an-subs">아래 \'해외 법인·자회사 손익\' 카드</a>(DART 연결재무제표 주석)에 있어요.':'DART 종속기업 요약재무 자료가 들어오면 아래 \'해외 법인·자회사 손익\' 카드에 법인별 숫자가 나타나요.'}</p>`;
    return h;
  }
  function pIndustry(c,v,dp,Q,F){
    const P=v&&v.lens&&v.lens.peers, r10=avgN(F,'roic',10);
    let h=`<p class="d7-lead">${Q.competition?rich(Q.competition):dp&&dp.competition?esc(dp.competition):''}</p>${Q.competition?from(Q,'competition'):''}`;
    if(P&&P.rows&&P.rows.length){
      const rows=P.rows.slice().sort((a,b)=>(b.mcap||0)-(a.mcap||0));
      h+=`<h4>동종 기업 비교 (${esc(P.group||'')} · 최근 4분기 기준)</h4>`+tbl(['회사','시가총액','매출','영업이익률','ROE','PER','PBR'],rows.map(r=>Object.assign([esc(r.name),eok(r.mcap),eok(r.rev),pc(r.opm),pc(r.roe),fin(r.per)?f1(r.per)+'배':'–',fin(r.pbr)?r.pbr.toFixed(2)+'배':'–'],{_c:r.self?'me':''})))
        +`<div class="d7-ch" style="height:${Math.max(260,rows.length*34+60)}px"><canvas data-c="peer"></canvas></div><p class="d7-n">리포트식 점검 카드의 동종 비교와 같은 값이에요.</p>`;
    }
    const mo=dp&&dp.moat;
    const auto=fin(r10)?(r10>=12?'넓음':r10>=8?'좁음':'좁고 얕음'):null;
    h+=`<h4>해자(Moat) 판정 ${mo&&mo.grade?`<span class="d7-chip" style="color:var(--ink-2)">${esc(mo.grade)}</span>`:''}${auto?`<span class="d7-chip" style="color:${r10>=8?K().up:K().down}">숫자 기준 ${auto}</span>`:''}</h4>`;
    h+=Q.moat&&Q.moat.length?list(Q.moat):(mo?`<ul class="d7-l">${mo.sources&&mo.sources.length?`<li><b>해자 원천:</b> ${mo.sources.map(esc).join(', ')}</li>`:''}${mo.reason?`<li><b>판단 이유:</b> ${esc(mo.reason)}</li>`:''}</ul>`:'');
    h+=from(Q,'moat');
    const sw=Q.swot; if(sw&&(sw.s||sw.w)) h+=`<h4>SWOT</h4><div class="d7-2c"><div><b style="font-size:13px">강점</b>${list(sw.s)}<b style="font-size:13px">기회</b>${list(sw.o)}</div><div><b style="font-size:13px">약점</b>${list(sw.w)}<b style="font-size:13px">위협</b>${list(sw.t)}</div></div>${from(Q,'swot')}`;
    h+=`<p class="d7-n">숫자 기준: 평균 ROIC ${pc(r10)}가 자본비용(약 8%)보다 ${fin(r10)?(r10>=12?'넉넉히 높으면 넓음':r10>=8?'조금 높으면 좁음':'낮으면 좁고 얕음'):'–'}. 정성 판정과 다르면 이익률이 아직 경쟁력을 숫자로 보여 주지 못한다는 뜻이에요.</p>`;
    if(Q.special&&Q.special.title) h+=`<h4>${rich(Q.special.title)}</h4><p class="d7-lead">${rich(Q.special.html)}</p>`;
    return h;
  }
  function pFin(c,v,dp,Q,F){
    const ys=F.ys.slice(-8), lt=c.latest||{}, lp=lt.period&&!F.R[lt.period]?lt.period:null;
    if(!ys.length) return '<p class="d7-n">DART 재무 자료가 아직 없어요.</p>';
    const ndL=netDebt(lt), lab=lp?lp.replace(/^(\d{4})Q(\d)$/,'$1.$2Q')+' 누적':'';
    const row=(n,k,fm,lv)=>[n].concat(ys.map(y=>fm(F.R[y][k]))).concat(lp?[lv!==undefined?lv:'']:[]);
    const rows=[
      row('매출액','rev',eok,eok(lt.rev)),row('영업이익','op',eok,eok(lt.op)),row('영업이익률','opm',pc,fin(lt.op)&&lt.rev?pc(lt.op/lt.rev*100):'–'),
      Object.assign(row('유효 법인세율(참고)','etr',pc,''),{_c:'sep'}),row('NOPLAT (영업이익 × 75.8%)','nop',eok,fin(lt.op)?eok(lt.op*(1-TAX)):'–'),row('평균 투하자본','aic',eok,''),row('<b>ROIC</b>','roic',x=>`<b>${pc(x)}</b>`,''),
      Object.assign(row('영업활동현금흐름','ocf',eok,eok(lt.ocf)),{_c:'sep'}),row('CAPEX(유형자산 취득)','capex',eok,eok(lt.capex)),row('<b>FCF</b>','fcf',x=>`<b>${eok(x)}</b>`,fin(lt.ocf)&&fin(lt.capex)?`<b>${eok(lt.ocf-lt.capex)}</b>`:'–'),row('FCF ÷ 순이익','fcfc',pc,''),
      Object.assign(row('이자발생부채(리스 제외)','debt',eok,eok(lt.debt)),{_c:'sep'}),row('리스부채(참고, 순차입금에서 제외)','lease',eok,eok(lt.lease)),row('현금성자산 + 단기금융상품','liq',eok,fin(lt.cash)?eok((lt.cash||0)+(lt.st_fin||(c.bs_latest&&c.bs_latest.st_fin)||0)):'–'),
      row('<b>순차입금</b>','nd',x=>`<b>${fin(x)?(x<0?'순현금 '+eok(-x):eok(x)):'–'}</b>`,fin(v&&v.net_cash)?`<b>${v.net_cash>0?'순현금 '+eok(v.net_cash):eok(-v.net_cash)}</b>`:(fin(ndL)?`<b>${eok(ndL)}</b>`:'')),row('순차입금 ÷ 영업이익','ndop',x=>fin(x)?f1(x)+'배':'–','')];
    const r10=avgN(F,'roic',10), f5=F.ys.slice(-5).map(y=>F.R[y].fcf).filter(fin);
    const finCo=c.industry==='finance'||/은행|증권|보험|카드|금융/.test(c.group||'');
    let h=(finCo?'<p class="d7-n" style="color:var(--down)">금융회사는 예금·차입이 곧 영업 재료라 순차입금·ROIC·FCF가 일반 기업처럼 의미가 있지 않아요. ROE·P/B와 내재가치 리포트(P/B-ROE 적정가)를 기준으로 보세요.</p>':'')+`<p class="d7-lead">평균 ROIC ${pc(r10)}${fin(r10)?(r10>=8?'로 자본비용(약 8%)을 넘어 벌어들인 돈이 가치를 만들고 있어요.':'로 자본비용(약 8%)에 못 미쳐, 성장해도 주주 가치가 크게 늘지 않는 구조예요.'):''}${f5.length?` 최근 ${f5.length}년 FCF 합계는 ${eok(f5.reduce((a,b)=>a+b,0))}원${f5.filter(x=>x<0).length?`(적자 ${f5.filter(x=>x<0).length}년)`:''}이에요.`:''}${Q.revenue_model?' '+rich(Q.revenue_model):''}</p>`;
    h+=tbl(['단위: 원'].concat(ys).concat(lp?[lab]:[]),rows);
    h+=`<div class="d7-ch"><canvas data-c="roic"></canvas></div>
      <p class="d7-n">${c._pageFin?'기업분석 리포트 수집본에 연간 실적이 없어 이 화면 위쪽 실적표와 같은 값(매출·영업이익·순이익)만 썼어요. 현금흐름·투하자본 칸은 비어 ROIC·FCF는 계산하지 않았어요. ':''}DART 연결 기준(${esc((c.annual&&c.annual[ys[ys.length-1]]&&c.annual[ys[ys.length-1]]._fs)||'연결')}) · 순차입금 = 이자발생부채(차입금·사채, 리스부채 제외) − (현금성자산 + 단기금융상품) · ROIC = 영업이익 × (1 − 24.2%) ÷ 평균 투하자본(자본총계 + 차입 + 리스 − 현금 − 단기금융, 전년말·당해말 평균). 한 장 요약·경쟁사 비교 카드의 평균 ROIC와 같은 식이에요. ${lp?`${lab} 열의 손익·현금흐름은 연초부터 누적, 부채·현금은 분기말 값이에요. 마지막 순차입금은 적정가 모델이 쓰는 값과 같아요.`:''}</p>`;
    return h;
  }
  function pVal(c,v,dp,Q,F,code){
    const L=(v&&v.lens)||{}, e=L.er5, T=ttm(c), opm10=avgN(F,'opm',10), dg=dp&&dp.diagnosis;
    const om=F.ys.slice(-10).map(y=>F.R[y].opm).filter(fin);
    let h=`<h4>사이클 위치</h4><p class="d7-lead">${dg&&dg.verdict?`<span class="d7-chip" style="color:var(--ink-2)">${esc(dg.verdict)}</span>`:''}최근 4분기 영업이익률 <b>${pc(T&&T.opm)}</b>${fin(opm10)?`, 최근 ${om.length}년 평균 ${pc(opm10)} (범위 ${pc(Math.min(...om))}~${pc(Math.max(...om))})`:''}.
      ${T&&fin(T.opm)&&fin(opm10)?(T.opm<opm10?'평균보다 낮은 <b>하강·바닥 구간</b>이라 정상 이익은 지금보다 높게 봐야 해요.':T.opm>opm10*1.3?'평균보다 크게 높은 <b>호황 구간</b>이라 지금 이익을 정상으로 보면 비싸게 살 수 있어요.':'평균 부근의 <b>중간 구간</b>이에요.'):''}</p>`;
    if(dg&&(dg.cycle||dg.structural)) h+=`<div class="d7-2c"><div><b style="font-size:13px">사이클 요인</b>${list((dg.cycle||[]).map(esc))}</div><div><b style="font-size:13px">구조적 요인</b>${list((dg.structural||[]).map(esc))}</div></div>`;
    // 과거 위기 vs 현재
    // 공시 수집 파일(c.shocks, 진행 중인 충격 포함)을 먼저, 없으면 lens.shocks. 둘 다 매출총이익률 기준
    const SH=(c.shocks&&c.shocks.length?c.shocks.map(x=>({start:x.start,drop:x.drop,recovered:x.recovered,quarters:x.quarters,ongoing:!x.recovered,path:x.path||[]})):(L.shocks&&L.shocks.list||[])).filter(x=>x.path&&x.path.length>=2);
    const basis=(L.shocks&&L.shocks.basis)||'매출총이익률';
    if(SH.length>=2){
      const cur=SH.filter(x=>x.ongoing).pop()||SH[SH.length-1];
      const past=SH.filter(x=>x!==cur&&!x.ongoing).sort((a,b)=>b.drop-a.drop)[0];
      if(past){
        h+=`<h4>과거 위기 사이클 vs ${cur.ongoing?'지금 진행 중인 충격':'가장 최근 충격'}</h4>
          <p class="d7-lead">분기 ${esc(basis)} 기준. 과거 가장 컸던 ${past.start} 충격은 ${f1(past.drop)}%p 떨어져 ${past.recovered?`${past.quarters}분기 만에 회복(${past.recovered})했어요`:'아직 회복하지 못했어요'}. ${cur.ongoing?`지금은 ${cur.start}부터 ${f1(cur.drop)}%p 떨어졌고 아직 회복 전이에요.`:`가장 최근 충격(${cur.start})은 ${f1(cur.drop)}%p 하락 후 ${cur.quarters}분기 만에 회복했어요. 지금 진행 중인 충격은 없어요.`}${Q.cycle_note&&Q.cycle_note.desc?` <br><b>리포트 해석</b>(${rich(Q.cycle_note.title||'')}): `+rich(Q.cycle_note.desc):''}</p>
          <div class="d7-ch" style="height:400px"><canvas data-c="cyc"></canvas></div>`;
        h+=`<script type="application/json" data-cyc>${JSON.stringify({past,cur,basis}).replace(/</g,'\\u003c')}</script>`;
      }
    }
    // 민감도
    const S=L.sens;
    if(S&&S.grid&&S.gs&&S.ms){
      const mi=Math.floor(S.ms.length/2), gi=Math.min(1,S.gs.length-1);
      h+=`<h4>핵심 변수 민감도 — 다음 해 영업이익</h4><p class="d7-lead">매출 증가율(세로)과 ${S.kind==='gpm'?'매출총이익률':'영업이익률'}(가로)에 따른 다음 해 영업이익이에요. ${S.kind==='gpm'?`판관비 ${eok(S.sga)}원은 고정으로 봤어요. 매출총이익률 1%p가 영업이익 약 ${eok(S.base_rev*0.01*(1+(S.gs[gi]||0)/100))}원을 움직여요.`:''}</p>`
        +tbl(['매출 증가율 \\ '+(S.kind==='gpm'?'GPM':'OPM')].concat(S.ms.map((m,i)=>pc(m)+(i===mi?' (기본)':''))),S.gs.map((g,i)=>[sg(g)+(i===gi?' (기본)':'')].concat(S.grid[i].map((x,j)=>i===gi&&j===mi?`<span>${eok(x)}</span>`:eok(x)))))
          .replace(/<td><span>([^<]*)<\/span><\/td>/,'<td class="hl">$1</td>')
        +'<p class="d7-n">리포트식 점검 카드의 민감도와 같은 값이에요.</p>';
    }
    if(Q.sensitivity_factors&&Q.sensitivity_factors.rows) h+=`<h4>${rich(Q.sensitivity_factors.title||'핵심 변수와 선행 지표')}</h4>`+tbl(Q.sensitivity_factors.headers.map(esc),Q.sensitivity_factors.rows.map(r=>Object.assign(r.map(rich),{_w:[2,3]})))+(Q.asof?`<p class="d7-n">원고 기준일 ${esc(Q.asof)}</p>`:'');
    // 5년 시나리오
    const price=(v&&v.price)||c.price, sh=(v&&v.shares)||c.shares;
    const Y5=new Date().getFullYear()+5;
    if(e&&e.sc&&e.sc.base&&price&&sh){
      const nm={bear:'비관',base:'기본',bull:'낙관'}, w=e.weights||{bear:.25,base:.5,bull:.25};
      const rows=['bear','base','bull'].map(k=>{const x=e.sc[k], eps=x.E_T*1e6/sh;
        return Object.assign([`<b>${nm[k]}</b>`,f0((w[k]||0)*100)+'%',sg(x.g,0)+'/년',f0(eps)+'원',f1(x.per)+'배'+(x.capped?' <small>(상한)</small>':'')+(x.stress?' <small>(불황 반영)</small>':''),f0(x.value_ps)+'원',f0(x.div_ps)+'원',f0(x.cash_ps)+'원',`<b style="color:${x.ret>=0?K().up:K().down}">${sg(x.ret)}</b>`],{_c:k==='base'?'me':''})});
      h+=`<h4>5년 연환산 기대수익률 시나리오 (${Y5}E) <span class="d7-chip" style="color:var(--accent,#2a78d6)">확률 가중 ${sg(e.weighted)}</span></h4>`
        +tbl(['시나리오','확률','이익 성장','EPS','목표 PER',`${Y5} 주가`,'누적 배당','누적 주주 현금','연 기대수익률'],rows)
        +`<p class="d7-n">현재가 ${f0(price)}원 · 요구수익률 ${pc(e.r)} · 현금전환율 ${f1(e.c)} · 연 기대수익률 = ((${Y5} 주가 + 누적 주주 현금) ÷ 현재가)<sup>1/5</sup> − 1. 누적 주주 현금 = 5년 이익 × 현금전환율(배당 + 회사에 쌓이는 순현금), 실제 배당만은 '누적 배당'. ${Y5} 주가에는 EPS × PER 밖에 회사가 이미 가진 초과 순현금 등이 더해질 수 있어요. 내재가치 리포트·리포트식 점검과 같은 값이에요.</p>`
        +`<div class="d7-2c"><div><div class="d7-ch" style="height:340px"><canvas data-c="sc"></canvas></div></div>`
        +sim(e,price,sh,Y5,code)+`</div>`;
    } else {
      h+=`<h4>5년 기대수익률 — 계산하지 않은 이유</h4><p class="d7-lead">${noErWhy(v,c)}</p>`+(price&&sh?`<p class="d7-n">아래에서 회복 뒤 EPS·PER을 직접 넣어 볼 수는 있어요.</p><div class="d7-2c"><div></div>${sim(null,price,sh,Y5,code,{ttm:{ni:(()=>{const Qd=c.quarterly||{},k4=Object.keys(Qd).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort().slice(-4),x=k4.map(k=>(Qd[k]||{}).ni);return k4.length===4&&x.every(fin)?x.reduce((a,b)=>a+b,0):(v&&v.ttm&&v.ttm.ni)})()}})}</div>`:'');
    }
    // 촉매·리스크·신호
    const ol=dp&&dp.outlook||{};
    const cat=(Q.catalysts&&Q.catalysts.length?Q.catalysts:(ol.upside||[]).map(esc)).slice();
    const rk=(Q.risks&&Q.risks.length?Q.risks:(ol.risks||[]).map(esc)).slice();
    const sgn0=Q.signals&&Q.signals.length?Q.signals:(dg&&dg.check||[]).map(esc);
    const AP=autoPts(c,v,F), AL='<p class="d7-n">출처: 공시 숫자로 자동 작성(원고가 생기면 원고로 바뀌어요)</p>';
    const catA=!cat.length&&AP.pos.length, rkA=!rk.length&&AP.neg.length, sgA=!sgn0.length&&AP.sig.length;
    if(catA) cat.push(...AP.pos.map(esc)); if(rkA) rk.push(...AP.neg.map(esc)); const sgn=sgA?AP.sig.map(esc):sgn0;
    h+=`<div class="d7-2c"><div><h4>주가 촉매</h4>${cat.length?list(cat):'<p class="d7-n">원고 없음</p>'}${catA?AL:Q.catalysts?from(Q,'catalysts'):''}</div><div><h4>핵심 리스크</h4>${rk.length?list(rk):'<p class="d7-n">원고 없음</p>'}${rkA?AL:Q.risks?from(Q,'risks'):''}</div></div>
      <h4>비중 확대 확인 신호</h4>${sgn.length?list(sgn):'<p class="d7-n">원고 없음</p>'}${sgA?AL:Q.signals?from(Q,'signals'):''}`;
    return h;
  }
  // 5년 시나리오가 없는 회사: 억지로 숫자를 만들지 않고 이유를 밝힌다(적정가 모델 valuation.json의 기록을 그대로 읽음)
  function noErWhy(v,c){
    const alt=v&&v.alt, ab=alt&&alt.scenarios&&alt.scenarios.base, altTxt=ab&&fin(ab.upside)?` 대신 <b>대체 적정가</b>(자산가치·회복 확률 가중)로는 기본 ${f0(ab.per_share)}원, 현재가 대비 ${sg(ab.upside)}예요(내재가치 리포트 카드).`:'';
    if(!v) return '이 회사는 아직 적정가 계산 목록에 없어요.';
    if(!v.price) return (v.price_note?esc(v.price_note):'현재가·주식수가 아직 수집되지 않은 회사예요(업종 시세 목록 밖). 시가총액을 알 수 없어 기대수익률을 계산하지 않아요.')+altTxt;
    if(v.price_stale) return esc(v.price_note||`최근 시세가 ${v.price_stale} 이후 없어요(거래정지·상장폐지 가능).`);
    if(v.rnpv||v.skip==='rNPV') return '신약 파이프라인 가치(rNPV)로 평가하는 회사라 \'이익 × PER\' 방식의 5년 수익률은 쓰지 않아요. 바이오 임상 후보 카드의 확률 가중 rNPV를 보세요.';
    if(v.fin) return '금융회사는 P/B-ROE 적정가로 평가해요(내재가치 리포트 카드). 이익 × PER 방식의 5년 수익률은 따로 계산하지 않아요.';
    const ni=v.ttm&&v.ttm.ni;
    if(fin(ni)&&ni<=0) return `최근 4분기 순이익이 ${eok(ni)}원 적자라 이익을 바탕으로 한 5년 수익률은 의미가 없어요.${alt&&alt.note?' '+esc(alt.note):''}${altTxt}`;
    if(typeof v.skip==='string') return esc(v.skip)+altTxt;
    if(v.pending) return esc(v.pending)+altTxt;
    if(v.dcf&&!(v.dcf.E1>0)) return '사이클 평균(정상) 이익이 0 이하로 계산돼 5년 수익률을 내지 않아요. 흑자가 이어지면 다음 계산 때 자동으로 생겨요.'+altTxt;
    return '적정가 모델에 이 회사의 정상 이익 가정이 아직 없어요. 가정이 생기면 자동으로 나타나요.'+altTxt;
  }
  function sim(e,price,sh,Y5,code,v){
    const b=e&&e.sc.base;
    let eps0,per0,cash0,div0,adj=0;
    if(b){eps0=b.E_T*1e6/sh;per0=b.per;cash0=b.cash_ps;div0=b.div_ps;adj=fin(b.value_ps)?b.value_ps-eps0*per0:0;if(Math.abs(adj)<1)adj=0;}
    else{const ni=v&&v.ttm&&v.ttm.ni;eps0=fin(ni)&&ni>0?ni*1e6/sh:0;per0=10;cash0=0;div0=0;}
    const epsMax=Math.max(eps0*3,price/3);
    const cashMax=Math.max(cash0*3,price*0.6);
    return `<div class="d7-box d7-sim" data-sim='${JSON.stringify({eps0,per0,cash0,div0,price,adj}).replace(/'/g,'&#39;')}'>
      <b style="font-size:14px">직접 가정해 보기</b><p class="d7-n" style="margin-top:2px">${b?'처음 값은 기본 시나리오와 같아요. 움직이면 바로 다시 계산돼요.':(eps0>0?'처음 값은 최근 4분기 EPS(5년 동안 그대로라는 가정)와 PER 10배예요. 직접 움직여 보세요.':'최근 4분기가 적자라 EPS 0에서 시작해요. 회복 뒤 EPS를 직접 넣어 보세요.')}</p>
      <label><span>${Y5}년 예상 EPS</span><b data-o="eps"></b></label><input type="range" data-i="eps" min="0" max="${Math.round(epsMax)}" step="any" value="${eps0}">
      <label><span>목표 PER</span><b data-o="per"></b></label><input type="range" data-i="per" min="2" max="40" step="any" value="${per0}">
      <label><span>5년 누적 배당·주주 현금(주당${cash0<0?', 음수 = 투자가 이익보다 커서 현금이 빠져나감':''})</span><b data-o="cash"></b></label><input type="range" data-i="cash" min="${Math.min(0,Math.floor(cash0*2))}" max="${Math.round(cashMax)}" step="any" value="${cash0}">
      <div><button class="d7-btn" data-a="reset">기본값으로</button>${b?`<button class="d7-btn" data-a="div">실제 배당만(${f0(div0)}원)</button>`:''}</div>
      <div class="out"><div><span class="d7-n">${Y5}년 목표 주가</span><b data-o="tp"></b></div><div><span class="d7-n">5년 연환산 기대수익률</span><b data-o="cagr"></b></div></div>
      <p class="d7-n" data-o="note"></p></div>`;
  }
  function wireSim(root){
    const box=root.querySelector('.d7-sim'); if(!box) return;
    const P=JSON.parse(box.dataset.sim), I=k=>box.querySelector(`[data-i="${k}"]`), O=k=>box.querySelector(`[data-o="${k}"]`);
    const up=()=>{const eps=+I('eps').value, per=+I('per').value, cash=+I('cash').value, tp=Math.max(0,eps*per+(P.adj||0)), tot=tp+cash;
      const cg=tot>0&&P.price>0?(Math.pow(tot/P.price,1/5)-1)*100:null;
      O('eps').textContent=f0(eps)+'원';O('per').textContent=f1(per)+'배';O('cash').textContent=f0(cash)+'원';
      O('tp').textContent=f0(tp)+'원';O('cagr').textContent=fin(cg)?sg(cg):'–';O('cagr').style.color=fin(cg)?(cg>=0?K().up:K().down):'';
      O('note').innerHTML=`${P.adj?`목표 주가 = EPS × PER ${P.adj>0?'+':'−'} ${f0(Math.abs(P.adj))}원(${P.adj>0?'초과 순현금 등':'불황·조정 차감'}, 모델 고정값) · `:''}(${f0(tp)} + ${f0(cash)}) ÷ 현재가 ${f0(P.price)}원 = ${fin(tot/P.price)?(tot/P.price).toFixed(2):'–'}배 → 5년 연환산 ${fin(cg)?sg(cg):'–'}`;};
    ['eps','per','cash'].forEach(k=>I(k).addEventListener('input',()=>{root.dataset.touch='1';up()}));
    box.querySelector('[data-a="reset"]').addEventListener('click',()=>{I('eps').value=P.eps0;I('per').value=P.per0;I('cash').value=P.cash0;up()});
    const dv=box.querySelector('[data-a="div"]'); if(dv) dv.addEventListener('click',()=>{I('cash').value=P.div0;up()});
    up();
  }
  // ---------- 3대 거장 체크리스트
  const GN={buffett:['워런 버핏','--s1','#2a78d6','해자·자본배분·재무·주주·안전마진'],fisher:['필립 피셔','--s3','#1baf7a','성장·연구개발·영업·이익률·경영진'],lynch:['피터 린치','--s7','#6250d6','사이클·PEG·촉매·재고·FCF']};
  const LS='d7guru:';
  function gurusOf(c,v,dp,Q,F){
    const A=autoGurus(c,v,dp,F), G={};
    Object.keys(GN).forEach(g=>{G[g]=Q.gurus&&Q.gurus[g]&&Q.gurus[g].length?Q.gurus[g].map(x=>[x[0],x[1],x[2]||(Q.asof?`원고 판단(${Q.asof})`:'원고 판단')]):A[g]});
    return G;
  }
  const sigOf=G=>Object.keys(GN).map(g=>G[g].map(x=>x[0]).join('|')).join('#');
  function loadS(code,G){
    try{const s=JSON.parse(localStorage.getItem(LS+code)||'null');if(s&&s.sig===sigOf(G))return s}catch(e){}
    return null;
  }
  function pGuru(){return `<div class="d7-tot"><div><span class="d7-n">종합 점수</span><br><b class="big" data-g="tot"></b></div><div><span class="d7-n">판정</span><br><b data-g="verdict" style="font-size:16px"></b></div><div class="d7-n" data-g="saved" style="flex:1;min-width:200px"></div><button class="d7-btn" data-g="reset">자동·원고 점수로 되돌리기</button></div>
    <div class="d7-g">${Object.keys(GN).map(g=>`<div class="d7-box" style="--gc:var(${GN[g][1]},${GN[g][2]})"><h4>${GN[g][0]} <span data-g="p-${g}" style="float:right"></span></h4><div class="d7-bar"><i data-g="b-${g}"></i></div><p class="d7-n" style="margin:0 0 4px">${GN[g][3]}</p><div data-g="l-${g}"></div></div>`).join('')}</div>
    <p class="d7-n">점수를 누르면 바로 다시 계산되고 이 브라우저(localStorage)에 종목별로 저장돼요. 서버로는 아무것도 보내지 않아요. 처음 점수는 원고(docs/qual)가 있으면 원고 판단, 없으면 공시 숫자로 자동 계산한 값이에요(근거는 항목 아래 작은 글씨). 피셔 점수는 회사 표의 '피셔 n/32'와 같은 16문항을 5묶음으로 환산했어요. 75점 이상 '강한 매수 검토', 60점 이상 '분할 매수·관찰', 그 아래 '보수적 관망' — 참고용이며 투자 권유가 아니에요.</p>`;}
  function wireGuru(root,code,G){
    const q=k=>root.querySelector(`[data-g="${k}"]`);
    let S=loadS(code,G);
    const base=()=>({sig:sigOf(G),...Object.fromEntries(Object.keys(GN).map(g=>[g,G[g].map(x=>Math.max(1,Math.min(5,Math.round(x[1]||3))))]))});
    const draw=()=>{
      const cur=S||base(); const pct=g=>Math.round(cur[g].reduce((a,b)=>a+b,0)/(cur[g].length*5)*100);
      Object.keys(GN).forEach(g=>{
        q('l-'+g).innerHTML=G[g].map((x,i)=>`<div class="d7-row"><div class="q">${rich(x[0])}${x[2]?`<small>${esc(x[2])}</small>`:''}</div><div class="d7-sc">${[1,2,3,4,5].map(n=>`<button data-s="${g}:${i}:${n}" class="${n<=cur[g][i]?'on':''}" title="${n}점">${n}</button>`).join('')}</div></div>`).join('');
        q('p-'+g).textContent=pct(g)+'%'; q('b-'+g).style.width=pct(g)+'%';
      });
      const tot=Math.round(Object.keys(GN).reduce((a,g)=>a+pct(g),0)/3);
      q('tot').textContent=tot+' / 100';
      q('verdict').textContent=tot>=75?'강한 매수 검토 구간':tot>=60?'분할 매수 · 관찰 유효 구간':'보수적 관망 구간';
      q('verdict').style.color=tot>=75?K().up:tot>=60?'var(--s4,#c98500)':K().ink;
      q('saved').textContent=S?'내가 고친 점수예요(이 브라우저에 저장됨).':'자동·원고 점수예요. 누르면 내 점수로 저장돼요.';
    };
    root.querySelector('.d7-g').addEventListener('click',ev=>{const b=ev.target.closest('button[data-s]');if(!b)return;
      const [g,i,n]=b.dataset.s.split(':'); S=S||base(); S[g][+i]=+n; S.at=new Date().toISOString().slice(0,10);
      try{localStorage.setItem(LS+code,JSON.stringify(S))}catch(e){} draw();});
    q('reset').addEventListener('click',()=>{S=null;try{localStorage.removeItem(LS+code)}catch(e){} draw();});
    draw();
  }
  function pSrc(c,v,dp,Q,DQ,code){
    const rows=[];
    (Q.sources||[]).forEach(r=>rows.push(Object.assign([esc(r[0]),rich(r[1]),rich(r[2]||''),'정성 원고'],{_w:[1,2]})));
    (Q._extraSrc||[]).forEach(r=>rows.push(Object.assign([esc(r[0]),r[3]&&/^https?:/.test(r[3])?`<a href="${esc(r[3])}" target="_blank" rel="noopener">${esc(String(r[1]).replace(/<[^>]+>/g,''))}</a>`:esc(String(r[1]).replace(/<[^>]+>/g,'')),esc(r[2]),'원고'],{_w:[1,2]})));
    const ds=c.dart_sections;
    if(ds&&ds.url) rows.push(Object.assign(['공시','<a href="'+esc(ds.url)+'" target="_blank" rel="noopener">'+esc(ds.report_nm||'사업보고서')+'</a>','연혁·주주·사업 내용','자동'],{_w:[1,2]}));
    (c.biz_src||[]).forEach(b=>{if(b.url&&(!ds||b.url!==ds.url)) rows.push(Object.assign(['공시',`<a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.nm)}</a>`,'분기 재무·사업 내용','자동'],{_w:[1,2]}))});
    rows.push(Object.assign(['재무','OpenDART 단일회사 전체 재무제표(연결 우선)',`연 손익·재무상태·현금흐름 ${(c.built||'')?'· 갱신 '+esc(c.built):''}`,'자동'],{_w:[1,2]}));
    rows.push(Object.assign(['시세',esc((v&&v.price_source)||'네이버 금융'),'현재가 '+esc((v&&v.price_date)||c.price_time||''),'자동'],{_w:[1,2]}));
    if(v&&v.lens) rows.push(Object.assign(['밸류에이션','적정가 모델(scripts/build_valuation.py)·리포트식 점검(scripts/lens.py)','정상 이익·할인율·5년 시나리오·민감도·이익률 충격','자동'],{_w:[1,2]}));
    if(dp) rows.push(Object.assign(['정성 해설','업종별 심층 원고(data/deep.json)','진단·해자·피셔 16문항·전망'+(DQ&&DQ.updated?' · '+esc(DQ.updated):''),'원고'],{_w:[1,2]}));
    return `<h4>데이터 출처</h4>`+tbl(['구분','출처','내용','방식'],rows)+(Q.caveats&&Q.caveats.length?`<h4>원문으로 확인하지 못한 부분</h4>${list(Q.caveats)}`:'')+
    `<h4>핵심 재무 가공 공식 (보수적 기준)</h4><ul class="d7-l">
      <li><b>순차입금:</b> 이자발생부채(차입금·사채, 리스부채 제외) − (현금성자산 + 단기금융상품). 회사 IR의 순차입금보다 엄격할 수 있어요.</li>
      <li><b>NOPLAT:</b> 영업이익 × (1 − 법인세율 24.2%, 법정 최고세율 근사). 유효세율은 해마다 크게 흔들려 참고 행으로만 보여요.</li>
      <li><b>ROIC:</b> NOPLAT ÷ 평균 투하자본(자본총계 + 차입 + 리스 − 현금 − 단기금융상품의 전년말·당해말 평균).</li>
      <li><b>FCF:</b> 영업활동현금흐름 − 유형자산 취득(CAPEX). 무형자산 투자는 빠져 있어 소프트웨어·바이오는 실제보다 높게 나올 수 있어요.</li>
      <li><b>5년 기대수익률:</b> 비관·기본·낙관 = 정상 이익에서 출발한 5년 뒤 이익 × 목표 PER(과거 연말 PER 평균이 상한) + 5년 주주 현금, 현재가 대비 연환산. 확률 가중 = 25%·50%·25%.</li>
      <li><b>적정가는 최근 1년 이익만 쓰지 않아요:</b> 사이클 평균(정상화) 이익과 일회성 손익 보정을 쓰고, 사이클 위치는 5번 탭에 표시해요.</li></ul>
     <h4>데이터 분리와 보안</h4><ul class="d7-l">
      <li><b>정량</b>(자동 수집): 각 대시보드 data/*.json과 report/data/c/<코드>.json. 이 탭은 읽기만 하고 수집 스크립트·워크플로는 그대로예요.</li>
      <li><b>정성</b>(사람이 쓰는 원고): <code>docs/qual/${esc(code)}.json</code>${Q.code?` — 이 회사는 이 탭 전용 원고가 있어요(${esc(Q.asof||'')}).`:' — 이 탭 전용 원고는 없어요.'} 비어 있는 칸은 리포트 원고(config/report) → 기업 설명 원고(config/biz) → 업종 심층 해설(deep.json) 순서로 자동으로 채워요. 이 회사가 쓴 원고: ${['q','m','b'].filter(k=>Object.values(Q._src||{}).includes(k)).map(k=>esc(Q._lab[k])).join(', ')||'없음(심층 해설·공시 숫자만)'}. 형식은 <code>docs/qual/README.md</code>.</li>
      <li><b>보안:</b> 이 탭은 API 키를 쓰지 않고 외부 AI에 아무것도 보내지 않아요. 체크리스트 점수만 이 브라우저 localStorage에 저장돼요.</li></ul>`;
  }

  // ---------- 그리기
  const TABS=[['ov','1. 개요·지배구조'],['biz','2. 사업·자회사'],['ind','3. 산업·경쟁사·해자'],['fin','4. 재무·수익모델'],['val','5. 사이클·민감도·밸류에이션'],['guru','6. 3대 거장 체크리스트'],['src','7. 출처·방법론']];
  let tab=(()=>{try{return localStorage.getItem('d7tab')||'ov'}catch(e){return 'ov'}})();
  let cur=null, run=0, ctx=null;
  function drawCharts(p){
    if(!ctx||!window.Chart) return;
    const {F,v}=ctx, k=K();
    if(p==='fin'){const ys=F.ys.slice(-10);
      chart('roic',$('#co-d7 canvas[data-c="roic"]'),{type:'bar',data:{labels:ys,datasets:[
        {type:'line',label:'ROIC(%)',data:ys.map(y=>fin(F.R[y].roic)?+F.R[y].roic.toFixed(1):null),borderColor:k.b,backgroundColor:k.b,yAxisID:'y1',pointRadius:3,tension:0,_fmt:x=>f1(x)+'%'},
        {label:'FCF(억원)',data:ys.map(y=>fin(F.R[y].fcf)?Math.round(F.R[y].fcf/100):null),backgroundColor:ys.map(y=>(F.R[y].fcf||0)>=0?k.a:k.down),yAxisID:'y'}]},
        options:{plugins:{title:{display:true,text:'FCF(막대, 억원)와 ROIC(선, %)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{position:'left',grid:{color:k.line},ticks:{callback:f0}},y1:{position:'right',grid:{display:false},ticks:{callback:x=>x+'%'}}}}});}
    if(p==='ind'){const P=v&&v.lens&&v.lens.peers;if(P&&P.rows){const rows=P.rows.filter(r=>fin(r.opm)).sort((a,b)=>b.opm-a.opm);
      chart('peer',$('#co-d7 canvas[data-c="peer"]'),{type:'bar',data:{labels:rows.map(r=>r.name),datasets:[{label:'영업이익률(%)',data:rows.map(r=>+r.opm.toFixed(1)),backgroundColor:rows.map(r=>r.self?k.b:k.a),_fmt:x=>f1(x)+'%'}]},
        options:{indexAxis:'y',plugins:{legend:{display:false},title:{display:true,text:'동종 기업 영업이익률(최근 4분기, %)',font:{size:13,weight:'500'}}},scales:{x:{grid:{color:k.line}},y:{grid:{display:false}}}}});}}
    if(p==='val'){
      const sj=$('#co-d7 script[data-cyc]');
      if(sj){const {past,cur:cu,basis}=JSON.parse(sj.textContent);const n=Math.max(past.path.length,cu.path.length);
        chart('cyc',$('#co-d7 canvas[data-c="cyc"]'),{type:'line',data:{labels:Array.from({length:n},(_,i)=>i?'+'+i+'Q':'t0'),datasets:[
          {label:`과거 ${past.start}~${past.path[past.path.length-1][0]}`,data:past.path.map(x=>x[1]),borderColor:k.a,backgroundColor:k.a,borderDash:[5,4],pointRadius:3,tension:0,_fmt:x=>f1(x)},
          {label:`현재 ${cu.start}~${cu.path[cu.path.length-1][0]}`,data:cu.path.map(x=>x[1]),borderColor:k.b,backgroundColor:k.b,pointRadius:3,borderWidth:2.4,tension:0,_fmt:x=>f1(x)}]},
          options:{plugins:{title:{display:true,text:`충격 시작(t0) 기준 분기 ${basis||'이익률'}(%)`,font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{grid:{color:k.line},ticks:{callback:x=>x+'%'}}}}});}
      const e=v&&v.lens&&v.lens.er5;
      if(e&&e.sc&&e.sc.base){const ks=['bear','base','bull'];
        chart('sc',$('#co-d7 canvas[data-c="sc"]'),{type:'bar',data:{labels:['비관','기본','낙관'],datasets:[{label:'5년 연환산 기대수익률(%)',data:ks.map(x=>e.sc[x].ret),backgroundColor:[k.b,k.a,k.c],_fmt:x=>sg(x)}]},
          options:{plugins:{legend:{display:false},title:{display:true,text:`5년 연 기대수익률(%) · 가로선 = 요구수익률 ${pc(e.r)}`,font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{grid:{color:k.line},ticks:{callback:x=>x+'%'}}}},
          plugins:[{id:'req',afterDatasetsDraw(ch){const y=ch.scales.y.getPixelForValue(e.r),c2=ch.ctx;c2.save();c2.strokeStyle=k.ink;c2.setLineDash([4,4]);c2.beginPath();c2.moveTo(ch.chartArea.left,y);c2.lineTo(ch.chartArea.right,y);c2.stroke();c2.restore()}}]});}
    }
  }
  function show(p){
    tab=p; try{localStorage.setItem('d7tab',p)}catch(e){}
    document.querySelectorAll('#co-d7 .d7-tabs button').forEach(b=>b.classList.toggle('on',b.dataset.t===p));
    document.querySelectorAll('#co-d7 .d7-p').forEach(d=>d.classList.toggle('on',d.dataset.p===p));
    drawCharts(p);
  }
  // 리포트 수집본(report/data/c)에 연간 실적이 없는 회사: 업종 대시보드가 이미 화면 실적표에 쓰는 data/companies.json 값을 그대로 빌려 온다.
  //   수집기는 건드리지 않고, 화면에 이미 보이는 숫자만 쓰므로 두 카드가 서로 다른 값을 보일 일이 없다.
  async function withPageFin(c,code){
    if(c&&yrs(c.annual).length) return c;
    const L=await J('data/companies.json?v='+H());
    const x=L&&(L.companies||L).find&&(L.companies||L).find(o=>o&&o.code===code);
    if(!x||!yrs(x.annual).length) return c;
    const qn=o=>Object.keys(o||{}).filter(k=>/^\d{4}Q[1-4]$/.test(k)).length;
    const bsOk=o=>o&&Object.keys(o).some(k=>k!=='period'&&fin(o[k]));
    return Object.assign({code,name:x.name},c||{},{annual:x.annual,quarterly:c&&qn(c.quarterly)>=qn(x.quarterly)?c.quarterly:(x.quarterly||{}),
      bs_latest:c&&bsOk(c.bs_latest)?c.bs_latest:(x.bs||{}),_pageFin:true});
  }
  function lastQ(c){const k=Object.keys(c.quarterly||{}).filter(x=>/^\d{4}Q[1-4]$/.test(x)).sort();return k[k.length-1]||null}
  // 분기말 + 법정 공시 기한(분기 45일, 4분기 90일) + 여유 15일이 지나도 다음 분기가 없으면 '오래됨'
  function qStale(q){if(!q)return true;const y=+q.slice(0,4),n=+q.slice(5);const nx=n===4?[y+1,1]:[y,n+1];const end=new Date(Date.UTC(nx[0],nx[1]*3,0));const due=end.getTime()+((nx[1]===4)?105:60)*864e5;return Date.now()>due}
  function freshStrip(c,v,NW,RS){
    const q=lastQ(c);
    return [fresh('시세',v&&v.price_date,72,v?(v._live?'장중 10분 갱신본':'종가 저장본')+(v.price_source?' '+v.price_source:''):'없음'),
      `<span class="fr${qStale(q)?' old':''}"><b>실적</b> ${q?q.replace('Q',' ')+'분기':'없음'} (DART${c._pageFin?' · 업종 실적표':''})${qStale(q)?' · 다음 분기 공시가 늦음':''}</span>`,
      fresh('뉴스 수집',NW&&NW.fetched,36,NW&&NW.source),
      fresh('증권사 리포트 수집',RS&&RS.updated,48),
      fresh('분석 데이터 조립',c.built,36,'공시 발췌·주주·배당')].join('');
  }
  function pNews(c,NWc,NW,RS,code){
    const nm=c.name||code, q=encodeURIComponent(nm);
    const items=(NWc||[]).slice().sort((a,b)=>String(b.date+(b.time||'')).localeCompare(String(a.date+(a.time||'')))).slice(0,8);
    const rs=((RS&&RS.items)||[]).slice(0,4);
    const safeUrl=u=>/^https:\/\//.test(u||'')?u:'#';
    let h=`<h3>최신 뉴스·증권사 리포트</h3><div class="d7-fr">${fresh('뉴스 수집',NW&&NW.fetched,36,NW&&NW.source)}${fresh('리포트 수집',RS&&RS.updated,48,'네이버페이 증권 리서치')}</div>`;
    h+=items.length?`<ul class="d7-l">${items.map(x=>`<li><span class="d7-n" style="display:inline">${esc(x.date||'')} ${esc(x.time||'')} · ${esc(x.office||'')}</span> <a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener">${esc(x.title||'')}</a></li>`).join('')}</ul>`:'<p class="d7-n">수집된 최근 뉴스가 없어요.</p>';
    if(rs.length) h+=`<ul class="d7-l">${rs.map(x=>`<li><span class="d7-n" style="display:inline">${esc(x.d||'')} · ${esc(x.b||'')}${x.op?' · '+esc(x.op):''}${fin(x.tp)?' · 목표가 '+f0(x.tp)+'원':''}</span> ${x.pdf?`<a href="${esc(safeUrl(x.pdf))}" target="_blank" rel="noopener">${esc(x.t||'')}</a>`:esc(x.t||'')}</li>`).join('')}</ul>`;
    h+=`<p class="d7-n">지금 이 순간의 결과는 아래 버튼으로 새 창에서 바로 열어요(키 없이 공식 검색 화면으로 연결).</p>
      <a class="d7-btn" target="_blank" rel="noopener" href="https://search.naver.com/search.naver?where=news&sort=1&query=${q}">네이버 뉴스 최신순</a><a class="d7-btn" target="_blank" rel="noopener" href="https://news.google.com/search?q=${q}&hl=ko&gl=KR&ceid=KR:ko">구글 뉴스</a><a class="d7-btn" target="_blank" rel="noopener" href="https://www.google.com/search?q=${q}&tbs=qdr:w">구글 최근 1주</a><a class="d7-btn" target="_blank" rel="noopener" href="https://dart.fss.or.kr/dsab007/main.do?option=corp&textCrpNm=${q}">DART 공시</a><a class="d7-btn" target="_blank" rel="noopener" href="https://m.stock.naver.com/domestic/stock/${encodeURIComponent(code)}/notice">네이버 종목 공시</a><a class="d7-btn" target="_blank" rel="noopener" href="https://m.stock.naver.com/domestic/stock/${encodeURIComponent(code)}/total">네이버 실시간 시세</a>`;
    return h;
  }
  async function render(code){
    const my=++run;
    const det=$('#co-detail'); if(!det) return;
    let [VL,NW,RS,V,DP,c,QI,BZ]=await Promise.all([JL('valuation.json'),J('data/news.json?v='+H()),J(ROOT+'report/data/research/'+code+'.json?v='+H()),J('data/valuation.json?v='+H()),J('data/deep.json?v='+H()),J(ROOT+'report/data/c/'+code+'.json?v='+Math.floor(Date.now()/36e5)),J(ROOT+'qual/index.json?v='+H()),J('data/biz.json?v='+H())]);
    if(my!==run) return;
    const old=document.getElementById('co-d7');
    c=await withPageFin(c,code);   // 리포트 수집본에 연간 실적이 비면 이 업종 화면의 실적표(data/companies.json)로 채움
    if(my!==run) return;
    if(!c||!c.annual){if(old)old.hidden=true;return}
    const Q0=(QI&&(QI.codes||[]).includes(code)?await J(ROOT+'qual/'+code+'.json?v='+H()):null)||{};
    const Q=merge(Q0,c.manual&&Object.keys(c.manual).length?c.manual:null,BZ&&BZ.companies&&BZ.companies[code]||null);
    if(my!==run) return;
    fromDart(Q,c);
    const vs=(V&&V.companies&&V.companies[code])||null, vl=(VL&&VL.companies&&VL.companies[code])||null;
    // 실시간 사본과 저장본 중 시세 시각이 늦은 쪽(둘 다 같은 build_valuation 계산식)
    const useLive=vl&&(!vs||String(vl.price_date||'')>=String(vs.price_date||''));
    const v=useLive?vl:vs; if(v) v._live=!!useLive;
    const NWc=(NW&&NW.companies&&NW.companies[code])||c.news||[];
    const dp=DP&&(DP.companies?DP.companies[code]:DP[code])||null;
    const F=fins(c);
    ctx={c,v,dp,Q,F,code};
    const safe=(f,...a)=>{try{return f(...a)}catch(e){console.warn('[deep7]',f.name,e);return '<p class="d7-n">이 부분을 그리지 못했어요.</p>'}};
    const G=gurusOf(c,v,dp,Q,F);
    const P={ov:safe(pOverview,c,v,dp,Q,F)+safe(pNews,c,NWc,NW,RS,code),biz:safe(pBiz,c,v,dp,Q,F,code),ind:safe(pIndustry,c,v,dp,Q,F),fin:safe(pFin,c,v,dp,Q,F),val:safe(pVal,c,v,dp,Q,F,code),guru:pGuru(),src:safe(pSrc,c,v,dp,Q,DP,code)};
    let box=old; if(!box){box=document.createElement('div');box.className='card full';box.id='co-d7';det.appendChild(box);}
    box.hidden=false;
    box.innerHTML=`<h2>7단계 심층 분석 — ${esc(c.name||code)}</h2><p class="sub">개요 → 사업 → 산업·해자 → 재무 → 사이클·밸류에이션 → 3대 거장 체크리스트 → 출처 순서로 한 회사를 끝까지 읽는 틀 · 숫자는 공시 자동 수집, 해석은 ${['q','m','b'].filter(k=>Object.values(Q._src||{}).includes(k)).map(k=>esc(Q._lab[k])).concat(dp?['업종 심층 해설']:[]).join(' · ')||'공시 숫자만'}</p>
      <div class="d7-fr">${safe(freshStrip,c,v,NW,RS)}</div>
      <div class="d7-tabs">${TABS.map(([k2,n])=>`<button data-t="${k2}">${n}</button>`).join('')}</div>
      ${TABS.map(([k2])=>`<div class="d7-p" data-p="${k2}">${P[k2]}</div>`).join('')}`;
    box.querySelector('.d7-tabs').addEventListener('click',ev=>{const b=ev.target.closest('button[data-t]');if(b)show(b.dataset.t)});
    box.addEventListener('click',ev=>{const a=ev.target.closest('a[data-go]');if(!a)return;const t=document.getElementById(a.dataset.go);if(t){ev.preventDefault();t.scrollIntoView({block:'start',behavior:'smooth'})}});
    wireSim(box); safe(wireGuru,box,code,G);
    show(TABS.some(t=>t[0]===tab)?tab:'ov');
  }
  function tick(){
    const sel=$('#co-select'); const code=sel&&sel.value; if(!code||!$('#co-detail')) return;
    if(code===cur&&document.getElementById('co-d7')) return;
    cur=code; render(code);
  }
  function start(){
    const det=$('#co-detail'); if(!det) return;
    const go=()=>{if(window.Chart) tick(); else setTimeout(go,300)};
    go();
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(()=>{cur=null;go()},250));
    new MutationObserver(()=>{if(!document.getElementById('co-d7')){cur=null;setTimeout(go,250)}}).observe(det,{childList:true});
    setInterval(()=>{const v=sel&&sel.value;if(v&&v!==cur&&window.Chart)tick()},1500);
    // 5분마다 실시간 사본 확인: 이 회사 시세 시각이 바뀌었고 슬라이더를 만지는 중이 아니면 다시 그린다(PER·기대수익률·슬라이더 기준 주가 함께 갱신)
    setInterval(async()=>{const box=document.getElementById('co-d7');if(!box||box.hidden||!ctx||document.hidden)return;
      const VL=await JL('valuation.json'), vl=VL&&VL.companies&&VL.companies[ctx.code];
      if(vl&&ctx.v&&String(vl.price_date||'')>String(ctx.v.price_date||'')&&!box.dataset.touch){cur=null;tick()}},3e5);
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
