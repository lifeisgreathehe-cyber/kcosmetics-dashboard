/* 회사 이해하기 — 한섬 AI 기업분석 리포트(2026-11-25) 역엔지니어링 (채진 11/29 요청, 12/25 재실행)
   nav.js가 회사 선택 상자(#co-select)가 있는 모든 대시보드에서 자동으로 불러온다. 새 대시보드는 손댈 것 없음.
   colayout.js가 카드 순서를 정한다(id로 식별).

   카드
   #co-op1  한 장 요약   : 개요·전망·투자의견 + 지표 상자(시총·순현금·자사주·배당·10년 평균 ROIC/ROE·부채비율·PER·PBR·투자부동산)
                         + 최근 10년 + 올해·내년 전망 요약표
   #co-rq   최근 실적     : 분기 매출 증가율(전년 같은 분기 대비)·영업이익률 막대, 다음 분기 컨센서스는 연한 색
   #co-bm   비즈니스 모델 : 10년 매출 구성(원고의 제품군 구성, 없으면 매출원가·판관비·영업이익) + 영업이익률(전망 음영)
   #co-cfa  현금흐름과 자본 배분 : 10년 영업현금흐름·CAPEX·FCF, 배당·자사주 매입과 순이익 대비 환원율
   #co-px   주가의 흐름   : 2006년~ 주봉 로그 차트 + 회사 사건·변곡점(scripts/turns)·시장 충격 표시
   #co-who  어떤 회사인가 : 연혁·사업 중심 전환점·창업자/경영진·주주 구성·자사주·기업가치 제고 계획 공시
   #co-peer 경쟁사와 주요 지표 비교 : 매출·영업이익률·ROE·10년 평균 ROIC·PER·PBR·부채비율·재고/매출·배당수익률 + 막대 그림

   자료: ../report/data/c/<코드>.json(DART 10년 재무·컨센서스·주요주주) · ../report/data/prof/<코드>.json(OpenDART 주주·임원·자사주·
   현금흐름·밸류업 공시 + config/profile 원고) · ../report/data/px/<코드>.json(20년 주봉) · data/valuation.json · data/dividends.json ·
   data/turns/<코드>.json · data/realestate.json. 원고가 있으면 자동 문장보다 우선. */
(function(){
  if(window.__coProfile) return; window.__coProfile=true;
  const s=document.currentScript, src=s?s.getAttribute('src'):'';
  const ROOT=src.replace(/shared\/profile\.js.*$/,'');
  const RP=ROOT+'report/data/';
  const $=q=>document.querySelector(q);
  const C={};
  const J=u=>C[u]||(C[u]=fetch(u).then(r=>r.ok?r.json():null).catch(()=>null));
  const H=()=>Math.floor(Date.now()/36e5);
  const fin=x=>x!=null&&isFinite(x);
  const f0=n=>fin(n)?Math.round(n).toLocaleString('ko-KR'):'–';
  const f1=(n,d=1)=>fin(n)?(+n).toFixed(d):'–';
  const pc=(n,d=1)=>fin(n)?(+n).toFixed(d)+'%':'–';
  const sg=(x,d=1)=>fin(x)?(x>=0?'+':'')+(+x).toFixed(d)+'%':'–';
  const eok=v=>fin(v)?f0(v/100):'–';               // 백만원 → 억원 숫자
  const eokT=v=>{if(!fin(v))return '–';const e=v/100,a=Math.abs(e);return a>=10000?(e/10000).toLocaleString('ko-KR',{maximumFractionDigits:2})+'조원':f0(e)+'억원'};
  const esc=t=>String(t==null?'':t).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const mean=a=>{a=a.filter(fin);return a.length?a.reduce((x,y)=>x+y,0)/a.length:null};
  const median=a=>{a=a.filter(fin).sort((x,y)=>x-y);if(!a.length)return null;const m=a.length>>1;return a.length%2?a[m]:(a[m-1]+a[m])/2};
  const TAX=0.242;

  const st=document.createElement('style');
  st.textContent=`
.pf-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(280px,1fr);gap:14px 26px;align-items:start}
.pf-grid h4{margin:10px 0 3px;font-size:14px;color:var(--ink)}.pf-grid h4:first-child{margin-top:0}
.pf-grid p{margin:0 0 6px;font-size:14px;line-height:1.7;max-width:none}
.pf-title{font-size:17px;font-weight:600;color:var(--ink);margin:2px 0 10px;line-height:1.45}
.pf-kv{width:100%;border-collapse:collapse;font-size:13.5px;border-top:2px solid var(--ink-2)}
.pf-kv td{padding:6px 4px;border-bottom:1px solid var(--line)}.pf-kv td:last-child{text-align:right;font-family:var(--font-mono,ui-monospace,monospace);white-space:nowrap}
.pf-kv td small{display:block;font-family:inherit;font-size:10.5px;color:var(--ink-3);white-space:normal}
.pf-kv tr.hl td{color:var(--down);font-weight:600}
.pf-tbl{overflow-x:auto;margin-top:12px;max-width:100%}.pf-tbl table{border-collapse:separate;border-spacing:0;font-size:13px;width:auto}
.pf-tbl th,.pf-tbl td{padding:5px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
.pf-tbl th:first-child,.pf-tbl td:first-child{text-align:left;position:sticky;left:0;z-index:1;background:var(--panel,var(--bg,#fff));padding-right:14px}
.pf-peer table{width:100%}
.pf-tbl thead th{border-bottom:2px solid var(--ink-2);color:var(--ink-2);font-weight:600}
.pf-tbl .e{background:rgba(42,120,214,.07)}.pf-tbl .t{background:rgba(127,127,127,.09);font-weight:600}.pf-tbl td.sub1{padding-left:18px;color:var(--ink-2)}
.pf-2c{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px 24px}
.pf-2c>div{min-width:0}.pf-ch{position:relative;height:400px}.pf-ch.tall{height:460px}
.pf-cap{font-size:12px;color:var(--ink-3);margin:6px 0 0;font-style:italic;line-height:1.5}
.pf-lead{font-size:14px;line-height:1.7;margin:4px 0 10px;max-width:none}
.pf-tl{list-style:none;margin:0;padding:0;border-left:2px solid var(--line)}
.pf-tl li{position:relative;padding:3px 0 6px 14px;font-size:13.5px;line-height:1.55}
.pf-tl li:before{content:'';position:absolute;left:-6px;top:9px;width:10px;height:10px;border-radius:50%;background:var(--s1,#2a78d6)}
.pf-tl b{display:inline-block;min-width:44px;color:var(--ink)}
.pf-turn{border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin:0 0 8px;background:var(--panel)}
.pf-turn .p{font-size:11.5px;color:var(--ink-3)}.pf-turn .t{font-weight:600;font-size:14px;margin:1px 0 3px}.pf-turn .b{font-size:13.5px;line-height:1.65}
.pf-ex{width:100%;border-collapse:collapse;font-size:12.5px}.pf-ex th,.pf-ex td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.pf-ex thead th{border-bottom:2px solid var(--ink-2);color:var(--ink-2)}
.pf-vu{margin:4px 0 0;padding-left:18px;font-size:13px;line-height:1.6}
.pf-note{font-size:11.5px;color:var(--ink-3);margin:8px 0 0;line-height:1.55}
.pf-tag{display:inline-block;font-size:11px;padding:0 7px;border-radius:99px;border:1px solid var(--line);color:var(--ink-3);margin-left:6px;vertical-align:2px;font-weight:400}
.pf-peer tr.me td{background:var(--accent-soft,rgba(42,120,214,.08));font-weight:600}
@media(max-width:1000px){.pf-grid,.pf-2c{grid-template-columns:minmax(0,1fr)}.pf-ch{height:340px}}`;
  document.head.appendChild(st);

  // ---------- 막대·점 위 숫자(채진 12/4: 모든 점·막대에 값 표시)
  const LAB={id:'pfLab',afterDatasetsDraw(ch){
    const ctx=ch.ctx, font=getComputedStyle(document.body).fontFamily;
    ch.data.datasets.forEach((ds,i)=>{
      if(!ds._lab||!ch.isDatasetVisible(i)) return;
      const meta=ch.getDatasetMeta(i);
      ctx.save();ctx.font=`500 10.5px ${font}`;ctx.fillStyle=ds._labColor||css('--ink-2')||'#555';ctx.textAlign='center';
      meta.data.forEach((el,j)=>{
        const v=ds.data[j]; const y=v&&typeof v==='object'?v.y:v; if(!fin(y)) return;
        if(ds._labEvery&&j%ds._labEvery&&j!==meta.data.length-1) return;
        const t=ds._lab(y,j); if(t==null||t==='') return;
        const p=el.tooltipPosition?el.tooltipPosition():el;
        const neg=meta.type==='bar'&&y<0;
        ctx.textBaseline=neg?'top':'bottom';
        const ty=p.y+(neg?4:-4)+(ds._labDy||0);
        if(ds._labBg){const w=ctx.measureText(t).width;const fs=ctx.fillStyle;ctx.fillStyle=ds._labBg;ctx.fillRect(p.x-w/2-2,neg?ty-1:ty-12,w+4,13);ctx.fillStyle=fs}
        ctx.fillText(t,p.x,ty);
      });
      ctx.restore();
    });
  }};
  const charts={};
  function chart(id,cv,cfg){
    if(charts[id]){try{charts[id].destroy()}catch(e){}}
    if(!window.Chart) return null;
    cfg.plugins=[...(cfg.plugins||[]),LAB];
    const o=cfg.options=cfg.options||{};
    o.responsive=true;o.maintainAspectRatio=false;o.animation=false;
    o.plugins=Object.assign({legend:{labels:{boxWidth:12,font:{size:11.5}}}},o.plugins||{});
    o.layout={padding:{top:18,right:8}};
    return charts[id]=new Chart(cv,cfg);
  }
  const COL=()=>({a:css('--s1')||'#2a78d6',b:css('--s2')||'#eb6834',c:css('--s3')||'#1baf7a',d:css('--s4')||'#eda100',e:css('--s7')||'#6250d6',g:css('--ink-3')||'#999',ink:css('--ink')||'#222',line:css('--line')||'#ddd',up:css('--up')||'#d33',down:css('--down')||'#36c'});
  const lighten=(hex,a)=>{const m=hex.replace('#','');if(m.length!==6)return hex;const n=parseInt(m,16);return `rgba(${n>>16},${(n>>8)&255},${n&255},${a})`};

  // ---------- 카드 만들기
  function card(id,title,sub){
    const det=$('#co-detail'); if(!det) return null;
    let c=document.getElementById(id);
    if(!c){c=document.createElement('div');c.className='card full';c.id=id;det.appendChild(c);}
    c.hidden=false;
    c.innerHTML=`<h2>${title}</h2>${sub?`<p class="sub">${sub}</p>`:''}<div class="pf-body"></div>`;
    return c.querySelector('.pf-body');
  }
  const hide=id=>{const c=document.getElementById(id);if(c)c.hidden=true};

  // ---------- 계산
  function yearsOf(A){return Object.keys(A||{}).filter(y=>/^\d{4}$/.test(y)&&fin((A[y]||{}).rev)).sort()}
  function ratios(A){
    const ys=yearsOf(A), out={};
    ys.forEach((y,i)=>{
      const a=A[y], p=A[String(+y-1)]||{};
      const eq=a.equity_parent??a.equity_total, eqp=p.equity_parent??p.equity_total;
      const ic=x=>fin(x.equity_total)?x.equity_total+(x.debt||0)+(x.lease||0)-(x.cash||0)-(x.st_fin||0):null;
      const avg=(u,v)=>fin(u)&&fin(v)?(u+v)/2:(fin(u)?u:null);
      const ae=avg(eq,eqp), ai=avg(ic(a),ic(p));
      out[y]={
        opm:fin(a.op)&&a.rev?a.op/a.rev*100:null,
        roe:fin(a.ni)&&ae>0?a.ni/ae*100:null,
        roic:fin(a.op)&&ai>0?a.op*(1-TAX)/ai*100:null,
        debt:fin(a.liab)&&a.equity_total>0?a.liab/a.equity_total*100:null,
        invr:fin(a.inv)&&a.rev?a.inv/a.rev*100:null
      };
    });
    return out;
  }
  function avgN(R,k,n){const ys=Object.keys(R).sort().slice(-n);const v=ys.map(y=>R[y][k]).filter(fin);return v.length>=3?{v:mean(v),from:ys[0],to:ys[ys.length-1],n:v.length}:null}
  function monthsClose(px,sh,d,code){
    // 연말 종가 찾기용: {YYYY-MM: close}
    const M={};
    if(px&&px.s&&px.c){const s=new Date(px.s+'T00:00:00');px.c.forEach((v,i)=>{if(v){const t=new Date(s.getTime()+i*7*864e5);M[t.toISOString().slice(0,7)]=v}})}
    const S=sh&&sh.series&&sh.series[code]; if(S) S.months.forEach((m,i)=>{if(!M[m]&&S.close[i])M[m]=S.close[i]});
    const P=d&&d.prices; if(P&&P.months) P.months.forEach((m,i)=>{if(!M[m]&&P.close[i])M[m]=P.close[i]});
    return M;
  }
  function priceSeries(px,sh,d,code){
    if(px&&px.s&&px.c&&px.c.length>50){const s=new Date(px.s+'T00:00:00');return {src:px.src||'주봉',pts:px.c.map((v,i)=>v?{x:new Date(s.getTime()+i*7*864e5),y:v}:null).filter(Boolean),wk:true}}
    const S=sh&&sh.series&&sh.series[code];
    if(S&&S.months.length) return {src:'네이버 금융 월봉(수정주가)',pts:S.months.map((m,i)=>S.close[i]?{x:new Date(m+'-15T00:00:00'),y:S.close[i]}:null).filter(Boolean)};
    const P=d&&d.prices; if(P&&P.months) return {src:'월말 종가',pts:P.months.map((m,i)=>P.close[i]?{x:new Date(m+'-15T00:00:00'),y:P.close[i]}:null).filter(Boolean)};
    return null;
  }

  // ---------- 1) 한 장 요약
  function onepage(code,d,P,v,dv,re,px,sh){
    const body=card('co-op1','한 장 요약 — 개요 · 전망 · 투자의견','리포트 첫 장처럼 회사 전체를 한눈에 · 원고가 있으면 원고, 없으면 대시보드 자료로 자동 작성');
    if(!body) return;
    const A=d.annual||{}, R=ratios(A), ys=yearsOf(A), M=(P&&P.manual)||{}, O=M.onepage||{};
    const L=d.latest||{}, mc=v.mcap_eff||v.mcap||d.mcap, price=v.price||d.price;
    const r10=avgN(R,'roic',10), e10=avgN(R,'roe',10);
    const debtNow=fin(L.liab)&&L.equity_total>0?L.liab/L.equity_total*100:(ys.length?R[ys[ys.length-1]].debt:null);
    const nc=v.dcf&&fin(v.dcf.net_cash_added)?v.dcf.net_cash_added:v.net_cash;
    // 자사주 비중
    let tr=null, trTxt='';
    const T=(P&&P.treasury)||[]; const sd=d.shares_dart||{};
    if(T.length&&fin(T[0].end)&&sd.common_issued){tr=T[0].end/sd.common_issued*100;trTxt=`${T[0].year}년 말 ${f0(T[0].end)}주`}
    else if(sd.common_issued&&sd.common){tr=(sd.common_issued-sd.common)/sd.common_issued*100;trTxt='발행 − 유통 보통주'}
    // 배당
    const dvc=dv&&dv.companies&&dv.companies[code], dys=dvc&&dvc.years?Object.keys(dvc.years).sort():[];
    const dl=dys.length?dvc.years[dys[dys.length-1]]:null;
    const dy=dvc&&dvc.warn&&dl&&fin(dl.yield)?dl.yield:dl&&fin(dl.dps)&&price?dl.dps/price*100:v.dividend_yield; // warn = 이례적 고배당 점검(divadjust.py) → 공시 수익률
    // 투자부동산
    const ra=M.assets, rr=re&&re.companies&&re.companies[code];
    let reFv=null,reBv=null,reSrc='';
    if(ra&&fin(ra.invest_re_fv)){reFv=ra.invest_re_fv;reBv=ra.invest_re_bv;reSrc=ra.src||''}
    else if(rr&&fin(rr.inv_fv)){reFv=rr.inv_fv*100;reBv=fin(rr.inv_book)?rr.inv_book*100:null;reSrc=rr.report||''}
    const reMeaning=fin(reFv)&&mc&&reFv>=mc*0.2;
    const ncMeaning=fin(nc)&&mc&&nc>=mc*0.2;
    const cons=(d.cons_hist||[]).length?d.cons_hist[d.cons_hist.length-1][1]:null;
    const kv=[
      ['기준일 주가',price?f0(price)+'원':'–',v.price_date?String(v.price_date).slice(0,10):''],
      ['시가총액',mc?eokT(mc):'–',''],
      ['순현금',fin(nc)?eokT(nc):'–',fin(nc)&&mc?`시총의 ${Math.round(nc/mc*100)}% · 현금+단기금융−차입금(리스 제외)`:'',ncMeaning],
      reFv?['투자부동산 공정가치',eokT(reFv),`${reBv?`장부가 ${eokT(reBv)} · `:''}시총의 ${Math.round(reFv/mc*100)}% · ${esc(reSrc)}`,reMeaning]:null,
      ['자사주 비중',fin(tr)?pc(tr):'–',trTxt],
      ['배당수익률',fin(dy)?pc(dy,2):'–',dl?`${dys[dys.length-1]}년 주당 ${f0(dl.dps)}원 ÷ 현재가`:''],
      [`평균 ROIC${r10?` (${r10.from}~${r10.to})`:''}`,r10?pc(r10.v):'–','세후 영업이익 ÷ 투하자본(자본+차입−현금)'],
      [`평균 ROE${e10?` (${e10.from}~${e10.to})`:''}`,e10?pc(e10.v):'–','지배주주순이익 ÷ 평균 자본'],
      ['부채비율',fin(debtNow)?pc(debtNow,0):'–',L.period?`${L.period} 부채 ÷ 자본`:''],
      ['PER · 최근 4분기',fin(v.per)?f1(v.per)+'배':'–',v.dcf&&fin(v.dcf.fwd_per)?`정상 이익 기준 ${f1(v.dcf.fwd_per)}배`:''],
      ['PBR',fin(v.pbr)?f1(v.pbr,2)+'배':'–',v.equity_source||'']
    ].filter(Boolean);
    // 자동 문장
    const dp=(d.src&&d.src.deep)||{}, cyc=v.cycle||{}, lens=v.lens&&v.lens.er5&&v.lens.er5.sc;
    const nm=d.name||code;
    const lastY=ys[ys.length-1], la=A[lastY]||{};
    const auto={
      overview:[dp.products?`${nm}의 주력은 ${dp.products}`:`${nm}은(는) ${d.group||d.industry_name||''} 회사예요.`,
        dp.competition||'',
        r10?`최근 ${r10.n}년 평균 ROIC는 ${pc(r10.v)}${e10?`, 평균 ROE는 ${pc(e10.v)}`:''}예요.`:'',
        fin(debtNow)?`부채비율은 ${pc(debtNow,0)}${fin(nc)?(nc>0?`이고 순현금 ${eokT(nc)}(시총의 ${Math.round(nc/mc*100)}%)을 가진 회사예요.`:`이고 순차입금이 ${eokT(-nc)}이에요.`):'예요.'}`:'',
        reMeaning?`투자부동산 공정가치(${eokT(reFv)})가 시가총액의 ${Math.round(reFv/mc*100)}%로 의미 있는 숨은 자산이에요.`:''].filter(Boolean).join(' '),
      outlook:[cyc.industry||'', d.src&&d.src.rev&&d.src.rev.title?`최근 실적 판단: ${d.src.rev.title}.`:'',
        cons&&cons.cy&&fin(cons.cy.op)?`시장 평균(컨센서스)은 ${cons.cy.y}년 영업이익을 ${f0(cons.cy.op)}억원${fin(la.op)?`(${lastY}년 ${eok(la.op)}억원 대비 ${sg((cons.cy.op*100-la.op)/Math.abs(la.op)*100,0)})`:''}으로 봐요.`:'',
        cyc.note?`적정가 모델은 ${cyc.note}`:''].filter(Boolean).join(' '),
      opinion:[cyc.phase?`업황 사이클 위치: ${cyc.phase}.`:'',
        lens?`5년 연환산 기대수익률(배당 포함)은 비관 ${sg(lens.bear&&lens.bear.ret)}, 기본 ${sg(lens.base&&lens.base.ret)}, 낙관 ${sg(lens.bull&&lens.bull.ret)}이에요.`:'',
        v.dcf&&v.dcf.scenarios&&v.dcf.scenarios.base?`기준 적정가 ${f0(v.dcf.scenarios.base.per_share)}원(현재가 대비 ${sg(v.dcf.scenarios.base.upside)}).`:'',
        v.lens&&v.lens.plan&&v.lens.plan.zone?`투자 방법: ${v.lens.plan.zone}.`:'',
        fin(dy)&&dy>=3?`배당수익률 ${pc(dy,2)}가 기다리는 동안의 수익을 받쳐 줘요.`:''].filter(Boolean).join(' ')
    };
    const txt=k=>O[k]?esc(O[k]):esc(auto[k]);
    const tag=k=>O[k]?`<span class="pf-tag">원고${M.asof?' '+esc(M.asof):''}</span>`:'<span class="pf-tag">자동</span>';
    body.innerHTML=`${O.title?`<div class="pf-title">${esc(O.title)}</div>`:''}
      <div class="pf-grid"><div><h4>개요${tag('overview')}</h4><p>${txt('overview')}</p><h4>전망${tag('outlook')}</h4><p>${txt('outlook')}</p><h4>투자의견${tag('opinion')}</h4><p>${txt('opinion')}</p></div>
      <div><table class="pf-kv">${kv.map(([l,x,s2,h])=>`<tr class="${h?'hl':''}"><td>${l}${s2?`<small>${s2}</small>`:''}</td><td>${x}</td></tr>`).join('')}</table>
      <div class="pf-ch" style="height:150px;margin-top:10px"><canvas></canvas></div><p class="pf-cap" style="margin-top:2px">장기 주가(로그 눈금) · 자세한 그림은 아래 '주가의 흐름'</p></div></div>
      <div class="pf-tbl"></div>
      <p class="pf-note">붉은 줄 = 순현금·투자부동산 공정가치가 시가총액의 20% 이상이라 투자 판단에 의미 있는 수준. ROIC 세율은 24.2%(법정 최고세율 근사)로 계산. 판단 보조용이며 매수·매도 추천이 아니에요.</p>`;
    // 작은 장기 주가
    const ps=priceSeries(px,sh,d,code);
    if(ps){const K=COL();chart('op1px',body.querySelector('canvas'),{type:'line',data:{datasets:[{data:ps.pts.map(p=>({x:p.x.getTime(),y:p.y})),borderColor:K.a,borderWidth:1.2,pointRadius:0,tension:0}]},
      options:{plugins:{legend:{display:false},tooltip:{enabled:false}},scales:{x:{type:'linear',ticks:{callback:x=>"'"+String(new Date(x).getFullYear()).slice(2),maxTicksLimit:8,font:{size:10}},grid:{display:false}},y:{type:'logarithmic',ticks:{font:{size:10},callback:y=>y>=10000?(y/10000).toFixed(y%10000?1:0)+'만':f0(y),maxTicksLimit:4}}}}});
    }
    // 요약표
    const shares=v.shares||d.shares;
    const MC=monthsClose(px,sh,d,code);
    const show=ys.slice(-10);   // 채진 12/26: 최근 10년 + 맨 오른쪽 최근 4분기 합
    const cols=show.map(y=>({y,lab:y,a:A[y],r:R[y],e:false}));
    const ratio=median(show.slice(-3).map(y=>A[y]&&A[y].op>0?A[y].ni/A[y].op:null));
    const curY=new Date().getFullYear();
    if(cons&&cons.cy&&fin(cons.cy.op)&&cons.cy.y>+lastY){const op=cons.cy.op*100, rev=fin(cons.cy.rev)?cons.cy.rev*100:null;cols.push({y:String(cons.cy.y),lab:cons.cy.y+'E',e:true,src:'컨센서스',a:{rev,op,ni:fin(ratio)?op*ratio:null,_ni_est:true},r:{opm:rev?op/rev*100:null}})}
    const ny=cons&&cons.ny&&fin(cons.ny.op)?cons.ny:null;
    if(!cols.length){body.querySelector('.pf-tbl').innerHTML='<p class="pf-note">연간 매출 자료가 없는 회사(금융사 등)라 요약표를 생략했어요.</p>';return}
    const lastCol=cols[cols.length-1].y;
    if(ny&&ny.y>+lastCol){const op=ny.op*100,rev=fin(ny.rev)?ny.rev*100:null;cols.push({y:String(ny.y),lab:ny.y+'E',e:true,src:'컨센서스',a:{rev,op,ni:fin(ratio)?op*ratio:null,_ni_est:true},r:{opm:rev?op/rev*100:null}})}
    else{
      const path=v.dcf&&v.dcf.cycle&&v.dcf.cycle.ni_paths&&v.dcf.cycle.ni_paths.base;
      const asof=String(v.price_date||'').slice(0,7), ay=+asof.slice(0,4)||curY, am=+asof.slice(5,7)||12;
      const y1=am>=7?ay+1:ay;
      if(path&&path.length&&y1>+lastCol){const ni=path[0];cols.push({y:String(y1),lab:y1+'E',e:true,src:'우리 모델',a:{ni,op:fin(ratio)&&ratio>0?ni/ratio:null,rev:null,_ni_est:false},r:{}})}
    }
    // 최근 4분기 합 열(채진 12/26: 맨 오른쪽에 항상). 연속 4개 분기가 모두 있어야 계산, 없으면 비움
    {
      const Q=d.quarterly||{}, qk=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)).sort();
      const qn=k=>+k.slice(0,4)*4+(+k.slice(5)-1);
      const l4=qk.slice(-4);
      const ok=l4.length===4&&l4.every((k,i)=>!i||qn(k)===qn(l4[i-1])+1);
      const sum=m=>ok&&l4.every(k=>fin((Q[k]||{})[m]))?l4.reduce((a,k)=>a+Q[k][m],0):null;
      const rev=sum('rev'), op=sum('op'), ni=sum('ni');
      const bs=(d.latest&&fin(d.latest.equity_total))?d.latest:null, bl=d.bs_latest||{};
      const eq=bs?(bs.equity_parent??bs.equity_total):bl.equity;
      const ic=bs?bs.equity_total+(bs.debt||0)+(bs.lease||0)-(bs.cash||0)-(bs.st_fin||0):(fin(bl.equity)?bl.equity+(bl.debt||0)-(bl.cash||0)-(bl.st_fin||0):null);
      const bsP=(bs&&bs.period)||bl.period||'';
      cols.push({y:'ttm',lab:'최근 4분기 합',ttm:true,e:false,src:ok?`${l4[0]}~${l4[3]}`:'분기 자료 부족',bsP,
        a:{rev,op,ni},r:{opm:fin(op)&&rev?op/rev*100:null,roe:fin(ni)&&eq>0?ni/eq*100:null,roic:fin(op)&&ic>0?op*(1-TAX)/ic*100:null}});
    }
    const dps=y=>{if(y==='ttm'){const k=dvc&&dvc.years?Object.keys(dvc.years).sort().pop():null;return k?dvc.years[k].dps:null}return dvc&&dvc.years&&dvc.years[y]?dvc.years[y].dps:null};
    const row=(l,f,cls)=>`<tr><td class="${cls||''}">${l}</td>${cols.map(c=>`<td class="${c.e?'e':''}${c.ttm?' t':''}">${f(c)}</td>`).join('')}</tr>`;
    const yePer=c=>{if(c.e||c.ttm)return fin(c.a.ni)&&mc&&c.a.ni>0?f1(mc/c.a.ni):'–';const p=MC[c.y+'-12'];return p&&shares&&c.a.ni>0?f1(p*shares/1e6/c.a.ni):'–'};
    body.querySelector('.pf-tbl').innerHTML=`<table><thead><tr><th>억원</th>${cols.map(c=>`<th class="${c.e?'e':''}${c.ttm?' t':''}">${c.lab}${c.e||c.ttm?`<br><span style="font-size:10px;font-weight:400">${c.src}</span>`:''}</th>`).join('')}</tr></thead><tbody>
      ${row('매출액',c=>eok(c.a.rev))}
      ${row('영업이익',c=>eok(c.a.op))}
      ${row('영업이익률',c=>pc(c.r.opm),'sub1')}
      ${row('지배주주 순이익',c=>fin(c.a.ni)?(c.a._ni_est?'≈':'')+eok(c.a.ni):'–')}
      ${row('EPS(원)',c=>fin(c.a.ni)&&shares?(c.a._ni_est?'≈':'')+f0(c.a.ni*1e6/shares):'–','sub1')}
      ${row('DPS(원)',c=>f0(dps(c.y)),'sub1')}
      ${row('ROE',c=>pc(c.r.roe))}
      ${row('ROIC',c=>pc(c.r.roic))}
      ${row('PER(배)',yePer)}
    </tbody></table><p class="pf-note">실적은 DART 연결. EPS는 현재 주식 수 기준(과거 증자·소각 미반영). PER = 연말 주가 기준(전망 열은 현재 시총 기준). 전망 순이익 앞 ≈ = 컨센서스 영업이익 × 최근 3년 순이익/영업이익 비율. '우리 모델' 열 = 적정가 모델의 향후 1년 순이익 경로(사이클 위치 반영), 영업이익은 같은 비율로 역산. 맨 오른쪽 '최근 4분기 합' = 연속 4개 분기 실적의 합(분기 자료가 모자라면 비움). 그 열의 영업이익률 = 4분기 합 영업이익 ÷ 매출, ROE = 4분기 순이익 ÷ 최신 재무상태표(${esc(cols[cols.length-1].bsP)}) 지배주주 자본, ROIC = 4분기 영업이익×(1−24.2%) ÷ 같은 시점 투하자본, PER = 현재 시총 ÷ 4분기 순이익, DPS = 최근 사업연도 주당배당금(배당 카드와 같은 값).</p>`;
  }

  // ---------- 2) 최근 실적
  function recent(code,d){
    const Q=d.quarterly||{}, ks=Object.keys(Q).filter(k=>/^\d{4}Q[1-4]$/.test(k)&&fin(Q[k].rev)).sort();
    if(ks.length<6){hide('co-rq');return}
    const body=card('co-rq','최근 실적 — 분기 매출 증가율 · 영업이익률','최근 11개 분기 실적 + 다음 분기 시장 평균 전망(연한 색) · 출처: 분기·반기보고서(DART), 컨센서스(네이버 금융)');
    const last=ks.slice(-11);
    const yoy=k=>{const p=Q[`${+k.slice(0,4)-1}${k.slice(4)}`];return p&&p.rev?(Q[k].rev-p.rev)/Math.abs(p.rev)*100:null};
    const L=last.map(k=>({k,g:yoy(k),m:Q[k].op!=null&&Q[k].rev?Q[k].op/Q[k].rev*100:null,e:false}));
    const cons=(d.cons_hist||[]).length?d.cons_hist[d.cons_hist.length-1][1]:null;
    if(cons&&cons.nq&&cons.nq.q&&!Q[cons.nq.q]&&fin(cons.nq.rev)){const k=cons.nq.q,p=Q[`${+k.slice(0,4)-1}${k.slice(4)}`];L.push({k:k+'E',g:p&&p.rev?(cons.nq.rev*100-p.rev)/Math.abs(p.rev)*100:null,m:fin(cons.nq.op)?cons.nq.op/cons.nq.rev*100:null,e:true})}
    const K=COL(), lab=L.map(x=>{const q=x.k.slice(5,6),y=x.k.slice(2,4);return `${q}Q${y}${x.e?'E':''}`});
    const lg=L[L.length-1], lq=L.filter(x=>!x.e).pop();
    body.innerHTML=`<p class="pf-lead">${lq?`${lq.k} 매출은 전년 같은 분기 대비 <b>${sg(lq.g)}</b>, 영업이익률은 <b>${pc(lq.m)}</b>예요.`:''} ${lg.e?`시장은 ${lg.k.replace('E','')}에 매출 ${sg(lg.g)}, 영업이익률 ${pc(lg.m)}를 예상해요.`:''} 계절성이 큰 회사는 같은 분기끼리(전년 대비) 비교하세요.</p>
      <div class="pf-2c"><div><div class="pf-ch"><canvas data-k="g"></canvas></div></div><div><div class="pf-ch"><canvas data-k="m"></canvas></div></div></div>`;
    const bar=(key,vals,ttl,col)=>chart('rq'+key,body.querySelector(`canvas[data-k="${key}"]`),{type:'bar',data:{labels:lab,datasets:[{label:ttl,data:vals,backgroundColor:L.map(x=>x.e?lighten(col,.45):col),_lab:y=>y.toFixed(1)}]},
      options:{plugins:{legend:{display:false},title:{display:true,text:ttl,font:{size:13,weight:'500'}}},scales:{y:{ticks:{callback:y=>y+'%'},grid:{color:K.line}},x:{grid:{display:false},ticks:{font:{size:10.5}}}}}});
    bar('g',L.map(x=>x.g),'매출 증가율(전년 같은 분기 대비, %)',K.a);
    bar('m',L.map(x=>x.m),'영업이익률(%)',K.b);
  }

  // ---------- 3) 비즈니스 모델
  function bizModel(code,d,P,v){
    const A=d.annual||{}, ys=yearsOf(A).slice(-10); if(ys.length<4){hide('co-bm');return}
    const M=(P&&P.manual)||{}, mix=M.mix, R=ratios(A);
    const body=card('co-bm','비즈니스 모델 — 10년 매출 구성과 영업이익률','결국 중요한 건 무엇으로 돈을 버는가 · 출처: DART 사업보고서'+(mix?' 주요 제품 등의 현황':' 손익계산서'));
    const cons=(d.cons_hist||[]).length?d.cons_hist[d.cons_hist.length-1][1]:null;
    const K=COL(), labs=[...ys], est=[];
    if(cons&&cons.cy&&cons.cy.y>+ys[ys.length-1]&&fin(cons.cy.rev)){labs.push(cons.cy.y+'E');est.push(cons.cy)}
    if(cons&&cons.ny&&cons.ny.y>+(est.length?est[0].y:ys[ys.length-1])&&fin(cons.ny.rev)){labs.push(cons.ny.y+'E');est.push(cons.ny)}
    let ds, lead;
    const last=A[ys[ys.length-1]], first=A[ys[0]];
    if(mix&&mix.years){
      const pal=[K.a,lighten(K.a,.55),K.g,K.d,K.c];
      ds=mix.cols.map((nm,i)=>({label:nm,data:[...ys.map(y=>mix.years[y]?mix.years[y][i]:null),...est.map(()=>null)],backgroundColor:pal[i%pal.length],stack:'s',_lab:i===0?(y=>f0(y)):null}));
      const ly=Object.keys(mix.years).sort().pop(), lv=mix.years[ly], tot=lv.reduce((a,b)=>a+(b||0),0);
      lead=`${ly}년 매출 구성: ${mix.cols.map((c,i)=>`${c} ${f0(lv[i])}${mix.unit||''}(${Math.round(lv[i]/tot*100)}%)`).join(', ')}.`;
      if(est.length) ds.push({label:'시장 전망(합계)',data:[...ys.map(()=>null),...est.map(e=>e.rev)],backgroundColor:lighten(K.a,.25),stack:'s',_lab:y=>f0(y)});
    }else{
      const g=y=>A[y]||{};
      const cogs=y=>fin(g(y).cogs)?g(y).cogs:(fin(g(y).gp)?g(y).rev-g(y).gp:null);
      const sga=y=>fin(g(y).sga)?g(y).sga:(fin(g(y).gp)&&fin(g(y).op)?g(y).gp-g(y).op:null);
      const has=ys.filter(y=>fin(cogs(y))&&fin(sga(y))).length>=ys.length/2;
      if(has){
        ds=[{label:'매출원가',data:[...ys.map(y=>fin(cogs(y))?cogs(y)/100:null),...est.map(()=>null)],backgroundColor:K.g,stack:'s'},
            {label:'판관비',data:[...ys.map(y=>fin(sga(y))?sga(y)/100:null),...est.map(()=>null)],backgroundColor:lighten(K.a,.5),stack:'s'},
            {label:'영업이익',data:[...ys.map(y=>fin(g(y).op)?g(y).op/100:null),...est.map(e=>fin(e.op)?e.op:null)],backgroundColor:ys.map(y=>(g(y).op||0)<0?K.down:K.a).concat(est.map(()=>lighten(K.a,.45))),stack:'s',_lab:y=>f0(y)},
            {label:'매출(전망)',data:[...ys.map(()=>null),...est.map(e=>fin(e.op)?e.rev-e.op:e.rev)],backgroundColor:lighten(K.g,.35),stack:'s'}];
        const cr=last.rev?cogs(ys[ys.length-1])/last.rev*100:null, sr=last.rev?sga(ys[ys.length-1])/last.rev*100:null;
        lead=`매출 100원 중 원가 ${f1(cr,0)}원, 판관비 ${f1(sr,0)}원을 쓰고 ${f1(R[ys[ys.length-1]].opm)}원이 영업이익으로 남아요(${ys[ys.length-1]}년). 제품군별 매출 구성은 아래 '사업 구조 한눈에 보기'와 사업보고서 표를 참고하세요.`;
      }else{
        ds=[{label:'매출액',data:[...ys.map(y=>g(y).rev/100),...est.map(e=>e.rev)],backgroundColor:[...ys.map(()=>K.a),...est.map(()=>lighten(K.a,.45))],_lab:y=>f0(y)}];
        lead='';
      }
    }
    const cagr=first&&last&&first.rev>0&&last.rev>0?(Math.pow(last.rev/first.rev,1/(ys.length-1))-1)*100:null;
    const opms=ys.map(y=>R[y].opm), hiI=opms.indexOf(Math.max(...opms.filter(fin))), loI=opms.indexOf(Math.min(...opms.filter(fin)));
    body.innerHTML=`<p class="pf-lead">${lead} ${fin(cagr)?`${ys[0]}~${ys[ys.length-1]}년 매출 연평균 성장률 <b>${sg(cagr)}</b>.`:''} 영업이익률은 ${ys[hiI]}년 ${pc(opms[hiI])}가 가장 높았고 ${ys[loI]}년 ${pc(opms[loI])}가 가장 낮았어요${fin(opms[opms.length-1])?` (최근 ${pc(opms[opms.length-1])})`:''}. 이익률이 어느 국면에 있는지가 적정 이익 판단의 출발점이에요.</p>
      <div class="pf-2c"><div><div class="pf-ch tall"><canvas data-k="r"></canvas></div></div><div><div class="pf-ch tall"><canvas data-k="m"></canvas></div></div></div>
      <p class="pf-cap">${ys[0]}~${ys[ys.length-1]}년 실적(억원)${est.length?`, ${est.map(e=>e.y).join('·')}년은 시장 평균 전망(연한 색)`:''}. ${mix?esc(mix.src||''):'매출원가+판관비+영업이익 = 매출액.'}</p>`;
    chart('bmr',body.querySelector('canvas[data-k="r"]'),{type:'bar',data:{labels:labs,datasets:ds},options:{plugins:{title:{display:true,text:mix?'매출 구성':'매출액 = 매출원가 + 판관비 + 영업이익',font:{size:13,weight:'500'}}},scales:{x:{stacked:true,grid:{display:false}},y:{stacked:true,ticks:{callback:y=>f0(y)},grid:{color:K.line},title:{display:true,text:'억원'}}}}});
    const om=[...opms,...est.map(e=>fin(e.op)&&e.rev?e.op/e.rev*100:null)];
    chart('bmm',body.querySelector('canvas[data-k="m"]'),{type:'line',data:{labels:labs,datasets:[{label:'영업이익률',data:om,borderColor:K.b,backgroundColor:K.b,pointRadius:4,borderWidth:2.2,tension:0,segment:{borderDash:c=>c.p1DataIndex>=ys.length?[5,4]:undefined},_lab:y=>y.toFixed(1)+'%'},
      {label:'ROIC',data:[...ys.map(y=>R[y].roic),...est.map(()=>null)],borderColor:K.c,backgroundColor:K.c,pointRadius:3,borderWidth:1.6,tension:0,hidden:false,_lab:null}]},
      options:{plugins:{title:{display:true,text:'영업이익률 · ROIC (%)',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:y=>y+'%'},grid:{color:K.line}}}}});
  }

  // ---------- 4) 현금흐름과 자본 배분
  function cashAlloc(code,d,P,dv){
    const A0=d.annual||{}, CF=(P&&P.cf)||{};
    const A={};yearsOf(A0).forEach(y=>{A[y]=Object.assign({},CF[y]||{},A0[y])});
    const ys=yearsOf(A).slice(-10).filter(y=>fin(A[y].ocf)); if(ys.length<4){hide('co-cfa');return}
    const body=card('co-cfa','현금흐름과 자본 배분 — 10년','영업으로 번 현금을 어디에 썼나 · 출처: DART 현금흐름표(연결), 배당·자기주식 공시');
    const K=COL();
    const hasCap=ys.filter(y=>fin(A[y].capex)).length>=ys.length*0.6;
    const capex=y=>hasCap?(fin(A[y].capex)?A[y].capex+(A[y].capex_intang||0):null):(fin(A[y].icf)?-A[y].icf:null);
    const fcf=y=>fin(A[y].ocf)&&fin(capex(y))?A[y].ocf-capex(y):null;
    const dvc=dv&&dv.companies&&dv.companies[code];
    const divT=y=>dvc&&dvc.years&&dvc.years[y]&&fin(dvc.years[y].total)?dvc.years[y].total:((d.dividends||{})[y]||{}).div_total??(fin(A[y].div_paid)?A[y].div_paid:null);
    const bb=y=>fin(A[y].buyback)?A[y].buyback:null;
    const sum=f=>ys.reduce((a,y)=>a+(fin(f(y))?f(y):0),0);
    const so=sum(y=>A[y].ocf), sc=sum(capex), sd=sum(divT), sb=sum(bb), sn=sum(y=>A[y].ni);
    body.innerHTML=`<p class="pf-lead">${ys[0]}~${ys[ys.length-1]}년 누적 영업현금흐름 <b>${eokT(so)}</b>, ${hasCap?'설비·무형자산 투자(CAPEX)':'투자활동 순지출'} <b>${eokT(sc)}</b>, 잉여현금흐름(FCF) <b>${eokT(so-sc)}</b>. 같은 기간 배당 ${eokT(sd)}${sb?`, 자사주 매입 ${eokT(sb)}`:''}로 순이익 합계(${eokT(sn)})의 <b>${sn>0?Math.round((sd+sb)/sn*100):'–'}%</b>를 주주에게 돌려줬어요. 영업현금흐름이 순이익보다 꾸준히 작으면 이익이 재고·외상으로 묶이고 있다는 신호예요(누적 영업현금흐름 ÷ 순이익 = ${sn>0?f1(so/sn,2):'–'}배).</p>
      <div class="pf-2c"><div><div class="pf-ch tall"><canvas data-k="c"></canvas></div></div><div><div class="pf-ch tall"><canvas data-k="s"></canvas></div></div></div>
      <p class="pf-cap">${hasCap?'CAPEX = 유형자산 취득 + 무형자산 취득':'CAPEX 자료 수집 전이라 투자활동현금흐름 전체(금융상품 운용 포함)를 대신 표시 — OpenDART 현금흐름표 자동 수집(scripts/profile/collect.py)이 끝나면 바뀌어요'}. 주주환원 막대 위 % = 그해 (배당+자사주 매입) ÷ 지배주주 순이익. 배당은 해당 사업연도분, 자사주는 그해 현금흐름표의 자기주식 취득액.</p>`;
    const big=Math.max(...ys.map(y=>Math.abs(A[y].ocf||0)))>=5e6, U=big?1e6:100, UL=big?'조원':'억원', fu=y=>big?(+y).toFixed(1):f0(y);
    chart('cfc',body.querySelector('canvas[data-k="c"]'),{type:'bar',data:{labels:ys,datasets:[
      {label:'영업현금흐름',data:ys.map(y=>A[y].ocf/U),backgroundColor:K.a,_lab:fu},
      {label:hasCap?'CAPEX':'투자활동 순지출',data:ys.map(y=>fin(capex(y))?-capex(y)/U:null),backgroundColor:K.g,_lab:fu},
      {type:'line',label:'FCF',data:ys.map(y=>fin(fcf(y))?fcf(y)/U:null),borderColor:K.b,backgroundColor:K.b,pointRadius:4,borderWidth:2,tension:0,_lab:fu,_labDy:-6,_labColor:K.b,_labBg:'rgba(255,255,255,.85)'}]},
      options:{plugins:{title:{display:true,text:'영업현금흐름 · CAPEX · FCF ('+UL+')',font:{size:13,weight:'500'}}},scales:{x:{grid:{display:false}},y:{ticks:{callback:fu},grid:{color:K.line}}}}});
    const pay=ys.map(y=>{const n=A[y].ni;const t=(divT(y)||0)+(bb(y)||0);return n>0&&t?t/n*100:null});
    chart('cfs',body.querySelector('canvas[data-k="s"]'),{type:'bar',data:{labels:ys,datasets:[
      {label:'배당',data:ys.map(y=>fin(divT(y))?divT(y)/U:null),backgroundColor:K.a,stack:'s'},
      {label:'자사주 매입',data:ys.map(y=>fin(bb(y))?bb(y)/U:null),backgroundColor:K.d,stack:'s',_lab:null},
      {label:'합계',data:ys.map(y=>{const t=(divT(y)||0)+(bb(y)||0);return t?t/U:null}),backgroundColor:'rgba(0,0,0,0)',stack:'t',grouped:false,_lab:(y,j)=>`${fu(y)}${fin(pay[j])?` (${Math.round(pay[j])}%)`:''}`}]},
      options:{plugins:{title:{display:true,text:'주주환원: 배당 + 자사주 매입 ('+UL+', 괄호 = 순이익 대비)',font:{size:13,weight:'500'}},legend:{labels:{filter:i=>i.text!=='합계'}}},scales:{x:{stacked:true,grid:{display:false}},y:{stacked:true,ticks:{callback:fu},grid:{color:K.line}}}}});
  }

  // ---------- 5) 주가의 흐름(20년, 로그)
  const MARKET=[['2008-10','금융위기'],['2020-03','코로나 폭락']];
  function shortLab(e){
    const s=String(e.sum||''); const m=s.match(/①\s*[^—]*—\s*([^,②.]+)/);
    let t=m?m[1].trim():(e.title||'');
    t=t.replace(/\(.*?\)/g,'').replace(/추정$/,'').trim();
    return t.length>18?t.slice(0,17)+'…':t;
  }
  function priceFlow(code,d,P,px,sh,tu){
    const ps=priceSeries(px,sh,d,code); if(!ps||ps.pts.length<24){hide('co-px');return}
    const body=card('co-px','주가의 흐름 — '+ps.pts[0].x.getFullYear()+'년 이후 (로그 눈금)','로그 눈금이라 같은 높이 = 같은 상승·하락률 · 점 = 회사 사건·변곡점·시장 충격 · 출처: '+esc(ps.src));
    const pts=ps.pts, K=COL();
    const near=(ym)=>{const t=new Date(ym+'-15T00:00:00').getTime();let b=null,bd=1e18;pts.forEach(p=>{const dd=Math.abs(p.x.getTime()-t);if(dd<bd){bd=dd;b=p}});return bd<62*864e5?b:null};
    const M=(P&&P.manual)||{};
    const ev=[];
    (M.events||[]).forEach(([ym,l])=>ev.push({ym,l,k:'co'}));
    const used=new Set(ev.map(e=>e.ym.slice(0,7)));
    ((tu&&tu.events)||[]).filter(e=>e.kind==='leg'&&e.pivot!==false&&String(e.pivot)!=='False').forEach(e=>{
      const ym=e.t==='up'?e.m1:e.m1; if(!ym||[...used].some(u=>Math.abs((+u.slice(0,4)*12+ +u.slice(5))-(+ym.slice(0,4)*12+ +ym.slice(5)))<=3)) return;
      ev.push({ym,l:(e.t==='up'?'▲ ':'▼ ')+shortLab(e),k:'turn',e});used.add(ym)});
    MARKET.forEach(([ym,l])=>{if(![...used].some(u=>Math.abs((+u.slice(0,4)*12+ +u.slice(5))-(+ym.slice(0,4)*12+ +ym.slice(5)))<=4))ev.push({ym,l,k:'mkt'})});
    const evp=ev.map(e=>({...e,p:near(e.ym)})).filter(e=>e.p).sort((a,b)=>a.p.x-b.p.x);
    // 요약 수치
    const f=pts[0], l=pts[pts.length-1], yrs=(l.x-f.x)/(365.25*864e5);
    const cagr=(Math.pow(l.y/f.y,1/yrs)-1)*100;
    let pk=pts[0].y,mdd=0,pkAt=pts[0].x,ddFrom=null,ddTo=null;pts.forEach(p=>{if(p.y>pk){pk=p.y;pkAt=p.x}const dd=(p.y/pk-1)*100;if(dd<mdd){mdd=dd;ddFrom=pkAt;ddTo=p.x}});
    const hi=Math.max(...pts.map(p=>p.y)), hiAt=pts.find(p=>p.y===hi).x;
    const yr=x=>x.getFullYear()+'년'+(x.getMonth()+1)+'월';
    // 흐름 설명 문단(넥센타이어 리포트식, 12/26): 큰 상승·하락 구간마다 '왜'를 한 줄씩 — scripts/turns 해설에서
    const legs=((tu&&tu.events)||[]).filter(e=>e.kind==='leg'&&String(e.pivot)!=='False').slice(-6);
    const ymK=m=>m?(+m.slice(0,4))+'년 '+(+m.slice(5,7))+'월':'';
    const why=e=>{const m=String(e.sum||'').match(/①\s*(.+?)(?:,\s*②\s*(.+?))?(?:\.\s|\.$|$)/);if(!m)return '';const cut=t=>t.replace(/\s*\(발표 달[^)]*\)/g,'').replace(/\s+—\s+/,': ').trim().slice(0,80);return cut(m[1])+(m[2]?' · '+cut(m[2]):'')};
    const story=legs.length>=2?'<p class="pf-lead">'+legs.map((e,i)=>{const pct=(e.title.match(/([+-]\d+%)/)||[])[1]||'';const w=why(e);
      return `${i===0?'':' '}${ymK(e.m0)}부터 ${ymK(e.m1)}${String(e.open)==='True'?'(진행 중)':''}까지 ${e.t==='up'?'<b style="color:var(--up)">'+pct+' 올랐어요</b>':'<b style="color:var(--down)">'+pct+' 내렸어요</b>'}${w?` (${esc(w)})`:''}.`}).join('')+'</p>':'';
    body.innerHTML=story+`<p class="pf-lead">${yr(f.x)} ${f0(f.y)}원 → 지금 ${f0(l.y)}원, 연평균 <b>${sg(cagr)}</b>(배당 제외). 최고가는 ${yr(hiAt)} ${f0(hi)}원으로 지금은 그보다 <b>${sg((l.y/hi-1)*100,0)}</b>. 가장 크게 빠진 구간은 ${ddFrom?yr(ddFrom):''}~${ddTo?yr(ddTo):''} <b>${sg(mdd,0)}</b>이에요. 점에 마우스를 올리면 그때 무슨 일이 있었는지 보여요.</p>
      <div class="pf-ch" style="height:520px"><canvas></canvas></div>
      <details style="margin-top:8px"><summary style="cursor:pointer;font-size:13px">표시한 사건 ${evp.length}개 보기</summary><ul class="pf-vu">${evp.map(e=>`<li><b>${e.ym}</b> ${esc(e.l)}${e.e&&e.e.sum?` — <span class="sub">${esc(e.e.sum)}</span>`:''}${e.k==='mkt'?' <span class="sub">(시장 전체 충격)</span>':''}</li>`).join('')}</ul></details>
      <p class="pf-cap">${esc(ps.src)}${ps.wk?' · 주봉':''} · 사건: ${M.events?'원고(config/profile) · ':''}변곡점 해설(scripts/turns, 30~50% 이상 움직인 구간의 끝) · 시장 충격.</p>`;
    const colOf=e=>e.k==='mkt'?K.g:(e.l.startsWith('▼')?K.down:(e.l.startsWith('▲')?K.up:K.d));
    const LBL={id:'pfEv',afterDatasetsDraw(ch){
      const ctx=ch.ctx,xs=ch.scales.x,ysc=ch.scales.y,font=getComputedStyle(document.body).fontFamily;ctx.save();ctx.font=`500 11px ${font}`;
      const placed=[];
      evp.forEach((e,i)=>{const x=xs.getPixelForValue(e.p.x.getTime()),y=ysc.getPixelForValue(e.p.y);
        ctx.fillStyle=colOf(e);ctx.beginPath();ctx.arc(x,y,4.5,0,7);ctx.fill();
        const w=ctx.measureText(e.l).width;let up=(i%2===0);let ty=up?y-30:y+34;
        ty=Math.max(ysc.top+10,Math.min(ysc.bottom-6,ty));
        let tx=Math.max(xs.left+w/2,Math.min(xs.right-w/2,x));
        for(let k=0;k<4;k++){if(placed.some(p=>Math.abs(p.x-tx)<(p.w+w)/2+4&&Math.abs(p.y-ty)<14)){ty+=up?-15:15}}
        placed.push({x:tx,y:ty,w});
        ctx.strokeStyle=lighten(colOf(e).startsWith('#')?colOf(e):'#888888',.6);ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(tx,ty+(up?4:-12));ctx.stroke();
        ctx.fillStyle=css('--ink-2')||'#444';ctx.textAlign='center';ctx.textBaseline='bottom';ctx.fillText(e.l,tx,ty+(up?0:0));});
      ctx.restore();}};
    chart('pxl',body.querySelector('canvas'),{type:'line',data:{datasets:[{label:'종가',data:pts.map(p=>({x:p.x.getTime(),y:p.y})),borderColor:K.a,borderWidth:1.4,pointRadius:0,tension:0}]},
      plugins:[LBL],
      options:{interaction:{mode:'nearest',intersect:false,axis:'x'},plugins:{legend:{display:false},tooltip:{callbacks:{title:i=>{const t=new Date(i[0].parsed.x);return t.getFullYear()+'-'+String(t.getMonth()+1).padStart(2,'0')},label:i=>f0(i.parsed.y)+'원',
        afterLabel:i=>{const t=i[0]?i[0].parsed.x:i.parsed.x;const e=evp.find(e=>Math.abs(e.p.x.getTime()-t)<40*864e5);return e?e.l:''}}}},
        scales:{x:{type:'linear',ticks:{callback:x=>new Date(x).getFullYear(),stepSize:365.25*864e5*2,maxTicksLimit:12},grid:{display:false}},
          y:{type:'logarithmic',title:{display:true,text:'주가(원, 로그)'},ticks:{callback:y=>{const m=String(y)[0];if(!['1','2','3','5'].includes(m))return '';return y>=10000?(y/10000)+'만':f0(y)}},grid:{color:K.line}}}}});
  }

  // ---------- 6) 어떤 회사인가
  function who(code,d,P){
    const M=(P&&P.manual)||{}, co=(P&&P.company)||{}, HO=P&&P.holders, EX=P&&P.execs, T=(P&&P.treasury)||[], VU=(P&&P.valueup)||[];
    const m5=d.major5||[];
    if(!M.history&&!co.est_dt&&!HO&&!m5.length&&!EX){hide('co-who');return}
    const body=card('co-who','어떤 회사인가 — 연혁 · 전환점 · 경영진 · 주주 구성','창업과 성장, 사업 중심의 전환점, 누가 회사를 움직이는지 · 출처: OpenDART(기업개황·최대주주·임원·자기주식·공시), 원고는 뉴스·IR 확인 후 출처 표기');
    const est=co.est_dt?`${co.est_dt.slice(0,4)}년 ${+co.est_dt.slice(4,6)}월 설립`:'';
    // 연혁
    let hist=M.history;
    if(!hist){hist=[];if(co.est_dt)hist.push([co.est_dt.slice(0,4),'설립']);
      (VU.length?[[VU[VU.length-1].date.slice(0,4),'기업가치 제고 계획 첫 공시']]:[]).forEach(x=>hist.push(x));}
    const turns=M.turns;
    // 주주
    const rows=[];let maxGroup=null;
    if(HO&&HO.list&&HO.list.length){
      const L=HO.list.filter(r=>r.kind&&/보통|의결권 있는/.test(r.kind)||!r.kind);
      const tot=L.find(r=>/^계$|합계|^총계/.test(String(r.nm||'').trim()));
      L.filter(r=>r!==tot&&fin(r.pct)).sort((a,b)=>b.pct-a.pct).slice(0,6).forEach(r=>rows.push([r.nm,r.rel||'',r.pct]));
      maxGroup=tot&&fin(tot.pct)?tot.pct:rows.reduce((a,r)=>a+r[2],0);
    }
    const latest5={};m5.forEach(x=>{if(!latest5[x.nm]||x.date>latest5[x.nm].date)latest5[x.nm]=x});
    const nn=t=>String(t||'').replace(/\(주\)|㈜|주식회사|\s/g,'');
    const inGroup=new Set((HO&&HO.list||[]).map(r=>nn(r.nm)));
    // 5% 공시는 보고자+특별관계자 합계라, 최대주주 그룹에 든 이름이면 이미 그룹 지분에 들어 있음(삼성물산 19.7% 중복 방지)
    const others=Object.values(latest5).filter(x=>!inGroup.has(nn(x.nm))).sort((a,b)=>b.pct-a.pct);
    const sd=d.shares_dart||{};
    const trPct=T.length&&fin(T[0].end)&&sd.common_issued?T[0].end/sd.common_issued*100:null;
    const pie=[];
    if(fin(maxGroup))pie.push(['최대주주 및 특수관계인',maxGroup]);
    else if(rows.length===0&&Object.values(latest5).length){const top=Object.values(latest5).sort((a,b)=>b.pct-a.pct)[0];pie.push([top.nm+'(5% 공시)',top.pct]);others.splice(others.indexOf(top),1)}
    others.forEach(x=>{if(!pie.some(p=>p[0].startsWith(x.nm)))pie.push([x.nm,x.pct])});
    if(fin(trPct)&&trPct>0.05)pie.push(['자사주',trPct]);
    const rest=100-pie.reduce((a,p)=>a+p[1],0); if(rest>0)pie.push(['기타(소액·외국인 등)',rest]);
    const ex=(EX&&EX.list)||[];
    const burn=T.filter(t=>fin(t.burn)&&t.burn>0);
    body.innerHTML=`<div class="pf-grid"><div>
        ${est||co.ceo_nm?`<p class="pf-lead">${esc(est)}${co.ceo_nm?` · 대표이사 ${esc(co.ceo_nm)}`:''}${co.hm_url?` · <a href="${esc(/^https?:/.test(co.hm_url)?co.hm_url:'http://'+co.hm_url)}" target="_blank" rel="noopener">홈페이지</a>`:''}${co.ir_url?` · <a href="${esc(/^https?:/.test(co.ir_url)?co.ir_url:'http://'+co.ir_url)}" target="_blank" rel="noopener">IR</a>`:''}</p>`:''}
        ${M.founder?`<h4 style="margin:6px 0 3px">창업과 성장</h4><p style="font-size:14px;line-height:1.7">${esc(M.founder)}</p>`:''}
        ${turns&&turns.length?`<h4 style="margin:10px 0 6px">사업 중심 전환점</h4>${turns.map(t=>`<div class="pf-turn"><div class="p">${esc(t.period)}</div><div class="t">${esc(t.title)}</div><div class="b">${esc(t.body)}</div></div>`).join('')}`:`<p class="pf-note">사업 중심 전환점 원고가 아직 없어요. 위 '실적이 오르내린 이유'(국면별 원인 분해)와 아래 주가 변곡점 해설을 함께 보세요.</p>`}
        ${M.mgmt?`<h4 style="margin:10px 0 3px">경영진</h4><p style="font-size:14px;line-height:1.7">${esc(M.mgmt)}</p>`:''}
        ${M.governance?`<h4 style="margin:10px 0 3px">지배구조</h4><p style="font-size:14px;line-height:1.7">${esc(M.governance)}</p>`:''}
      </div><div>
        ${hist&&hist.length?`<h4 style="margin:0 0 6px">연혁</h4><ul class="pf-tl">${hist.map(([y,t])=>`<li><b>${esc(y)}</b> ${esc(t)}</li>`).join('')}</ul>`:''}
        ${pie.length>1?`<h4 style="margin:14px 0 4px">주주 구성${HO?` <span class="pf-tag">${HO.year}년 사업보고서</span>`:''}</h4><div class="pf-ch" style="height:260px"><canvas data-k="pie"></canvas></div>`:''}
        ${rows.length?`<table class="pf-ex" style="margin-top:6px"><thead><tr><th>최대주주·특수관계인</th><th>관계</th><th style="text-align:right">지분</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td><td style="text-align:right">${pc(r[2],2)}</td></tr>`).join('')}</tbody></table>`:''}
        ${Object.values(latest5).length?`<p class="pf-note">5% 이상 주주 최근 공시: ${Object.values(latest5).sort((a,b)=>b.pct-a.pct).slice(0,5).map(x=>`${esc(x.nm)} ${pc(x.pct,2)}(${esc(x.date)}${fin(x.chg)&&x.chg?`, ${x.chg>0?'+':''}${x.chg}%p`:''})`).join(' · ')}</p>`:''}
        ${T.length?`<p class="pf-note">자기주식: ${T.map(t=>`${t.year}년 말 ${f0(t.end)}주${fin(t.acq)&&t.acq?` · 취득 ${f0(t.acq)}`:''}${fin(t.burn)&&t.burn?` · 소각 ${f0(t.burn)}`:''}`).join(' / ')}${burn.length?' — 사서 없애는(소각) 회사는 주당 가치가 커져요.':''}</p>`:''}
      </div></div>
      ${M.valueup||VU.length?`<h4 style="margin:14px 0 4px">기업가치 제고 계획·이행현황</h4>${M.valueup?`<p style="font-size:14px;line-height:1.7;margin:0 0 4px">${esc(M.valueup)}</p>`:''}${VU.length?`<ul class="pf-vu">${VU.slice(0,8).map(x=>`<li>${esc(x.date?x.date.slice(0,4)+'-'+x.date.slice(4,6)+'-'+x.date.slice(6):'')} <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a></li>`).join('')}</ul>`:''}`:''}
      ${ex.length?`<h4 style="margin:14px 0 4px">등기임원·대표 <span class="pf-tag">${EX.year}년 사업보고서</span></h4><div style="overflow-x:auto"><table class="pf-ex"><thead><tr><th>이름</th><th>직위</th><th>출생</th><th>담당</th><th>주요 경력</th><th>최대주주와 관계</th><th>재직</th></tr></thead><tbody>${ex.map(e=>`<tr><td>${esc(e.nm)}</td><td>${esc(e.ofcps)}${/사외/.test(e.rgist_exctv_at||'')?' <span class="sub">(사외)</span>':''}</td><td>${esc((e.birth_ym||'').replace(/(\d{4})\D*(\d{2}).*/,'$1.$2'))}</td><td>${esc(e.chrg_job)}</td><td style="min-width:220px">${esc(String(e.main_career||'').replace(/\s+/g,' ').slice(0,120))}</td><td>${esc(e.mxmm_shrholdr_relate)}</td><td>${esc(e.hffc_pd)}</td></tr>`).join('')}</tbody></table></div>`:''}
      ${M.sources&&M.sources.length?`<p class="pf-note">원고 출처: ${M.sources.map(([n,u])=>u?`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(n)}</a>`:esc(n)).join(' · ')}</p>`:''}`;
    if(pie.length>1){const K=COL();const pal=[K.a,K.c,K.d,K.e,K.b,lighten(K.a,.5),K.g];
      chart('who',body.querySelector('canvas[data-k="pie"]'),{type:'doughnut',data:{labels:pie.map(p=>`${p[0].length>16?p[0].slice(0,15)+'…':p[0]} ${p[1].toFixed(1)}%`),datasets:[{data:pie.map(p=>+p[1].toFixed(2)),backgroundColor:pie.map((p,i)=>p[0].startsWith('기타')?lighten(K.g,.35):pal[i%pal.length]),borderWidth:1}]},
        options:{cutout:'58%',plugins:{legend:{position:'right',labels:{font:{size:11.5},boxWidth:11}}}}});}
  }

  // ---------- 7) 경쟁사 비교
  async function peers(code,d,V,DV){
    const list=(d.peers||[]).slice(0,7); if(list.length<2){hide('co-peer');return}
    const reps=await Promise.all(list.map(p=>p.self?Promise.resolve(d):J(RP+'c/'+p.code+'.json')));
    const sel=$('#co-select'); if(!sel||sel.value!==code) return;
    const VC=(V&&V.companies)||{};
    const rows=list.map((p,i)=>{
      const r=reps[i]||{}, A=r.annual||{}, R=ratios(A), ys=yearsOf(A), ly=ys[ys.length-1], la=A[ly]||{}, v=VC[p.code]||{};
      const r10=avgN(R,'roic',10);
      const mc=p.mcap||r.mcap||v.mcap;
      const lt=r.latest||{};
      const debt=fin(lt.liab)&&lt.equity_total>0?lt.liab/lt.equity_total*100:(ly?R[ly].debt:null);
      const dps=null;
      return {code:p.code,name:p.name||r.name,me:!!p.self,mc,rev:p.rev??la.rev,opm:fin(p.op)&&p.rev?p.op/p.rev*100:(ly?R[ly].opm:null),
        roe:fin(p.ni)&&p.equity>0?p.ni/p.equity*100:(ly?R[ly].roe:null),r10:r10&&r10.v,per:fin(p.ni)&&p.ni>0&&mc?mc/p.ni:null,pbr:p.equity>0&&mc?mc/p.equity:null,debt,invr:ly?R[ly].invr:null,
        dy:(()=>{const dc=DV&&DV.companies&&DV.companies[p.code];const k=dc&&dc.years?Object.keys(dc.years).sort().pop():null;const pr=r.price||v.price;
          if(k&&fin(dc.years[k].dps)&&pr)return dc.years[k].dps/pr*100;return fin(r.div_yield)?r.div_yield:(v.dividend_yield??null)})(),fy:p.fy||ly};
    }).filter(r=>fin(r.rev));
    if(rows.length<2){hide('co-peer');return}
    const body=card('co-peer','경쟁사와 주요 지표 비교','같은 업종 회사와 나란히 놓으면 이 회사가 어디서 강하고 약한지 보여요 · 최근 사업연도(DART 연결) · 시총·PER·PBR은 현재 시총 기준');
    const K=COL();
    const best=(k,hi)=>{const v=rows.map(r=>r[k]).filter(fin);return v.length?(hi?Math.max(...v):Math.min(...v)):null};
    const mark=(r,k,hi,t)=>{const b=best(k,hi);return fin(r[k])&&r[k]===b&&rows.length>2?`<b>${t}</b>`:t};
    const me=rows.find(r=>r.me)||rows[0];
    const rk=(k,hi)=>{const s=rows.filter(r=>fin(r[k])).sort((a,b)=>hi?b[k]-a[k]:a[k]-b[k]);const i=s.indexOf(me);return i>=0?`${s.length}곳 중 ${i+1}위`:'–'};
    body.innerHTML=`<p class="pf-lead">${esc(me.name)}: 영업이익률 ${rk('opm',true)}, ROE ${rk('roe',true)}, 10년 평균 ROIC ${rk('r10',true)}, PBR ${rk('pbr',false)}(낮을수록 싼 쪽), 부채비율 ${rk('debt',false)}(낮을수록 튼튼). 이익률이 낮은데 PBR도 낮다면 시장이 그 차이를 이미 가격에 넣은 거예요. 이익률 차이의 원인은 '같은 업종 회사와 이익률 비교' 칸(있는 회사만)과 각 회사 화면에서 확인하세요.</p>
      <div class="pf-tbl pf-peer" style="margin-top:4px"><table><thead><tr><th>회사</th><th>매출(억원)</th><th>영업이익률</th><th>ROE</th><th>10년 평균 ROIC</th><th>시총(억원)</th><th>PER</th><th>PBR</th><th>부채비율</th><th>재고/매출</th><th>배당수익률</th></tr></thead><tbody>
      ${rows.map(r=>`<tr class="${r.me?'me':''}"><td>${esc(r.name)} <span class="sub" style="font-size:10.5px">${esc(r.fy||'')}</span></td><td>${eok(r.rev)}</td><td>${mark(r,'opm',true,pc(r.opm))}</td><td>${mark(r,'roe',true,pc(r.roe))}</td><td>${mark(r,'r10',true,pc(r.r10))}</td><td>${eok(r.mc)}</td><td>${fin(r.per)?f1(r.per)+'배':'–'}</td><td>${fin(r.pbr)?f1(r.pbr,2)+'배':'–'}</td><td>${pc(r.debt,0)}</td><td>${pc(r.invr)}</td><td>${fin(r.dy)?pc(r.dy,2):'–'}</td></tr>`).join('')}
      </tbody></table></div>
      <div class="pf-2c" style="margin-top:10px"><div><div class="pf-ch" style="height:${Math.max(240,rows.length*40+60)}px"><canvas data-k="o"></canvas></div></div><div><div class="pf-ch" style="height:${Math.max(240,rows.length*40+60)}px"><canvas data-k="p"></canvas></div></div></div>
      <p class="pf-note">굵은 글씨 = 그 항목 1위. PER = 현재 시총 ÷ 최근 사업연도 순이익(맨 위 'PER · 최근 4분기'와 기준이 달라요). ROIC = 세후 영업이익 ÷ (자본+차입−현금), 최근 최대 10년 평균. 재고/매출은 재고가 중요한 업종에서만 의미가 있어요.</p>`;
    const hbar=(key,k,ttl,col,fmt)=>chart('peer'+key,body.querySelector(`canvas[data-k="${key}"]`),{type:'bar',data:{labels:rows.map(r=>r.name),datasets:[{label:ttl,data:rows.map(r=>fin(r[k])?+r[k].toFixed(2):null),backgroundColor:rows.map(r=>r.me?col:lighten(col,.4)),_lab:fmt}]},
      options:{indexAxis:'y',plugins:{legend:{display:false},title:{display:true,text:ttl,font:{size:13,weight:'500'}}},scales:{x:{grid:{color:K.line}},y:{grid:{display:false}}}},
      plugins:[{id:'hl',afterDatasetsDraw(ch){const ctx=ch.ctx;const m=ch.getDatasetMeta(0);ctx.save();ctx.font='500 10.5px sans-serif';ctx.fillStyle=css('--ink-2')||'#555';ctx.textBaseline='middle';
        m.data.forEach((el,j)=>{const v=ch.data.datasets[0].data[j];if(!fin(v))return;ctx.textAlign=v<0?'right':'left';ctx.fillText(fmt(v),el.x+(v<0?-4:4),el.y)});ctx.restore()}}]});
    // 가로 막대는 값 라벨을 오른쪽에 따로 그림(_lab 끔)
    const fo=y=>y.toFixed(1)+'%', fb=y=>y.toFixed(2)+'배';
    hbar('o','opm','영업이익률(최근 사업연도)',K.a,fo); charts.peero.data.datasets[0]._lab=null; charts.peero.update();
    hbar('p','pbr','PBR(현재 시총 ÷ 자본)',K.b,fb); charts.peerp.data.datasets[0]._lab=null; charts.peerp.update();
  }

  // ---------- 실행
  let cur=null, run=0;
  async function render(code){
    const my=++run;
    const [d,P,px,V,DV,RE,SH,TU]=await Promise.all([J(RP+'c/'+code+'.json'),J(RP+'prof/'+code+'.json'),J(RP+'px/'+code+'.json'),
      J('data/valuation.json?v='+H()),J('data/dividends.json?t='+H()),J('data/realestate.json?t='+H()),J('data/stock_hist.json?t='+H()),J('data/turns/'+code+'.json?t='+H())]);
    if(my!==run) return;
    if(!d){['co-op1','co-rq','co-bm','co-cfa','co-px','co-who','co-peer'].forEach(hide);return}
    const v=(V&&V.companies&&V.companies[code])||{};
    const safe=(f,...a)=>{try{return f(...a)}catch(e){console.warn('[profile]',f.name,e)}};
    safe(onepage,code,d,P,v,DV,RE,px,SH);
    safe(recent,code,d);
    safe(bizModel,code,d,P,v);
    safe(cashAlloc,code,d,P,DV);
    safe(priceFlow,code,d,P,px,SH,TU);
    safe(who,code,d,P);
    try{await peers(code,d,V,DV)}catch(e){console.warn('[profile] peers',e)}
  }
  function tick(){
    const sel=$('#co-select'); const code=sel&&sel.value; if(!code||!$('#co-detail')) return;
    if(code===cur&&document.getElementById('co-op1')) return;
    cur=code; render(code);
  }
  function start(){
    const det=$('#co-detail'); if(!det) return;
    const go=()=>{if(window.Chart) tick(); else setTimeout(go,300)};
    go();
    const sel=$('#co-select'); if(sel) sel.addEventListener('change',()=>setTimeout(()=>{cur=null;go()},200));
    new MutationObserver(()=>{if(!document.getElementById('co-op1')&&cur){cur=null;setTimeout(go,200)}}).observe(det,{childList:true});
    setInterval(()=>{const v=sel&&sel.value;if(v&&v!==cur&&window.Chart)tick()},1500);   // 값만 바꾸고 change를 안 쏘는 화면(화장품 첫 화면) 12/26
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',start); else start();
})();
