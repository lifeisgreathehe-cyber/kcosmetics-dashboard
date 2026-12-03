/* 적자·계산 보류 기업의 대체 적정가(회복 확률 가중 자산가치) — 전 대시보드 공용.
   계산은 scripts/altval.py가 하고(valuation.json companies.<code>.alt), 여기서는
   ① 표·차트가 그대로 쓰도록 dcf 모양(pure_alt)을 만들어 주고 ② 회사 화면의 설명 블록을 그린다. */
(function(){
  const fmt=(v,d=0)=>v==null||isNaN(v)?'–':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d});
  const eok=v=>v==null?null:v/100;
  const pct=v=>v==null||!isFinite(v)?'–':(v>0?'+':'')+v.toFixed(1)+'%';
  const P=x=>Math.round(x*100)+'%';
  window.altNorm=function(V){
    if(!V||!V.companies||V._altDone) return V;
    Object.values(V.companies).forEach(v=>{
      const a=v.alt; if(v.dcf||!a||!a.scenarios||!a.scenarios.base) return;
      const sc={}; ['bear','base','bull'].forEach(k=>sc[k]=Object.assign({g:'회복 '+Math.round((a.p||0)*100)},a.scenarios[k]));
      v.dcf={scenarios:sc,pure_alt:true,fwd_per:null,norm_per:null,implied_g:null,E1:null,note:a.note||'',r:a.r,c:null};
    });
    V._altDone=true; return V;
  };
  const VERD=u=>u==null?['–','neu']:u>=20?['저평가 구간','pos']:u<=-20?['기대 선반영','neg']:['적정 범위','neu'];
  window.altReport=function(v){
    const a=v&&v.alt; if(!a) return '';
    if(!a.scenarios){
      return `<h2>내재가치 리포트</h2><h3><span class="tone neu">계산하지 않음</span></h3><p>${a.note||''}</p>`;
    }
    const S=a.scenarios,[vt,vc]=VERD(S.base.upside);
    const opt=a.opt_value||{bear:0,base:0,bull:0};
    const yrs=a.opm?Object.entries(a.opm):[];
    const chips=yrs.map(([y,m])=>`<span class="chip" style="${m<0?'color:var(--neg,#c0392b)':''}">${y} ${m.toFixed(1)}%</span>`).join('');
    const noRec=!(a.v_rec>0);
    return `<h2>내재가치 리포트</h2><p class="sub">주가 ${fmt(v.price)}원 (${v.price_date||''}, ${v.price_source||''}) · 자기자본 ${v.equity_source||''}</p>
   <h3><span class="tone ${vc}">${vt}</span>기준 적정가 ${fmt(S.base.per_share)}원, 현재가 대비 ${pct(S.base.upside)}</h3>
   <p><b>평가 방법: 회복 확률 가중 자산가치.</b> 적자가 이어져 '정상 순이익 × 배수' 방식(다른 회사에 쓰는 기본 모델)이 성립하지 않아,
   ① 정상 수익력으로 회복하는 경우의 가치와 ② 회복하지 못하고 자산을 정리하는 경우의 가치(청산가치)를 따로 구해 회복 확률로 가중했어요.
   최근 1년 적자를 그대로 쓰지 않고, 이 회사가 지난 10년 동안 정상일 때 냈던 이익률과 지금의 사이클 위치로 판단했어요.</p>
   ${a.note?`<p class="sub">판단 메모: ${a.note}</p>`:''}
   ${a.check?`<p><b>확인 필요:</b> ${a.check}</p>`:''}
   <div class="tbl"><table><thead><tr><th class="l">시나리오</th><th class="l">무엇을 가정했나</th><th>주주가치(억원)</th><th>주당 적정가(원)</th><th>현재가 대비</th></tr></thead><tbody>
   <tr><td class="l">비관</td><td class="l">회복 실패, 자산을 장부가의 ${P(Math.max(0,a.h-0.1))}에 정리${opt.bear?`, 신사업 비관 ${fmt(eok(opt.bear))}억`:''}</td><td class="num">${fmt(eok(S.bear.value))}</td><td class="num">${fmt(S.bear.per_share)}</td><td class="num">${pct(S.bear.upside)}</td></tr>
   <tr><td class="l">기준</td><td class="l">회복 확률 ${P(a.p)} × 회복 가치 + ${P(1-a.p)} × 청산가치${opt.base?` + 신사업 ${fmt(eok(opt.base))}억`:''}</td><td class="num">${fmt(eok(S.base.value))}</td><td class="num">${fmt(S.base.per_share)}</td><td class="num">${pct(S.base.upside)}</td></tr>
   <tr><td class="l">낙관</td><td class="l">${a.years>1?(a.years-1)+'~'+a.years:a.years}년 안에 정상 이익률 회복(또는 자산을 장부가의 ${P(Math.min(1,a.h+0.2))}에 정리 중 큰 쪽)${opt.bull?`, 신사업 낙관 ${fmt(eok(opt.bull))}억`:''}</td><td class="num">${fmt(eok(S.bull.value))}</td><td class="num">${fmt(S.bull.per_share)}</td><td class="num">${pct(S.bull.upside)}</td></tr>
   </tbody></table></div>
   <h4>① 회복하면: ${fmt(eok(a.v_rec))}억원</h4>
   <p>${a.nopat_note?a.nopat_note+' ':''}${a.m_rec!=null?`지난 ${a.n_years}년 중 영업 흑자였던 ${a.prof_years}개 해의 영업이익률 중앙값은 ${a.m_rec.toFixed(1)}%예요. 지금 매출 ${fmt(eok(a.rev_base))}억원에 이 이익률을 적용하고 법인세(22%)를 빼면 세후 영업이익 ${fmt(eok(a.nopat_rec))}억원이에요.`:`회복 후 세후 영업이익을 ${fmt(eok(a.nopat_rec))}억원으로 가정했어요.`}
   ${a.int_cost?`여기서 순차입금 ${fmt(eok(-a.net_cash))}억원의 이자(세전 ${a.rd}%, 세후 ${fmt(eok(a.int_cost))}억원)를 빼면 정상 순이익은 ${fmt(eok(a.ni_rec))}억원이에요.`:a.net_cash>0?`순현금 ${fmt(eok(a.net_cash))}억원은 액면 그대로 더했어요.`:''}
   ${a.ni_rec>0?`이를 자기자본비용 ${a.r}%로 나눠(성장 0 가정) 회복 시점의 주주가치를 구하고,`:'회복해도 이자를 내고 나면 주주 몫 이익이 남지 않아 회복 가치는 0이에요.'}
   ${a.ni_rec>0?` 회복까지 ${a.years}년(사이클 위치 '${a.position}')을 할인했어요. 그동안 적자가 줄어드는 경로(${(a.loss_path||[]).map(x=>fmt(eok(x))).join(' → ')}억원)의 현재가치 ${fmt(eok(a.loss_pv))}억원도 뺐어요.`:''}</p>
   ${chips?`<div class="moat" style="margin:4px 0 8px">${chips}</div><p class="sub">연도별 영업이익률. 흑자였던 해의 비율(${a.prof_years}/${a.n_years})을 회복 확률의 출발점으로 썼어요.</p>`:''}
   <h4>② 회복 못 하면(청산가치): ${fmt(eok(a.v_fail))}억원</h4>
   <p>자기자본 ${fmt(eok(a.equity))}억원${a.nav_adj?` + 자산 재평가 ${fmt(eok(a.nav_adj))}억원${a.nav_note?`(${a.nav_note})`:''}`:''} 중 현금성 자산(순현금 ${fmt(eok(a.net_cash))}억원)은 100%, 나머지 순영업자산 ${fmt(eok(a.noa))}억원은 ${P(a.h)}만 회수하고 차입금은 전액 갚는다고 봤어요. ${a.h_note||'채권·재고는 70~80%, 공장·설비는 40~60% 정도만 회수되는 게 보통이라 평균 50%로 뒀어요.'} ${a.liq_add?` ${a.liq_note||''} (청산가치에 ${fmt(eok(a.liq_add))}억원 가산)`:''} 0보다 작으면 주주 몫은 0이에요(유한책임).</p>
   <h4>회복 확률 ${P(a.p)}</h4>
   <p>${a.p_note||`지난 ${a.n_years}년 중 영업 흑자였던 해의 비율 ${P(a.p_emp)}를 10~80% 범위로 묶어 썼어요. 업황·구조 판단으로 따로 정하지 않은 자동 값이에요.`}${a.p_implied!=null&&isFinite(a.p_implied)?` 지금 시가총액은 회복 확률 ${a.p_implied>1?'100% 이상':a.p_implied<0?'0% 미만':P(a.p_implied)}을 가정한 값과 같아요.`:''}</p>
   ${(a.options||[]).length?`<h4>아직 이익에 없는 신사업(위험조정 가치)</h4><ul>${a.options.map(o=>`<li><b>${o.name}</b>: 최고 매출 ${fmt(o.peak)}억원 × 이익률 ${P(o.share)}${o.stake&&o.stake<1?` × 지분 ${P(o.stake)}`:''}, ${o.launch}년 본격 매출, 성공 확률 ${P(o.pos||0)} → ${fmt(eok(o.value))}억원. ${o.note||''}</li>`).join('')}</ul>`:''}
   <h4>주가가 맞으려면</h4>
   <p>지금 시가총액 ${fmt(eok(v.mcap_eff||v.mcap))}억원을 정당화하려면 ${a.years}년 뒤부터 연 순이익 ${fmt(eok(a.ni_required))}억원${a.margin_required!=null?`(지금 매출 대비 순이익률 ${a.margin_required.toFixed(1)}%)`:''}을 꾸준히 내야 해요${(a.options||[]).length?'(신사업 가치를 뺀 나머지 기준)':''}. ${noRec?'과거 기록으로는 이 수준의 이익을 낸 적이 없어, 지금 주가는 자산이나 새 사업에 대한 기대를 담고 있어요.':''}</p>
   <p class="src">공시 실적과 공개 시세로 계산한 참고용 추정이며 투자 권유가 아니에요. 계산: scripts/altval.py, 회사별 판단은 config/&lt;업종&gt;/valuation.json의 alt 항목.</p>`;
  };
})();
