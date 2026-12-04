/* 회사 표: 5년 연 기대수익률 3종(내재가치 리포트 환산 · 리포트식 점검 · 평균) + 순현금이 큰 회사 표시.
   - 리포트(환산): 기준 시나리오 적정가와의 괴리가 5년에 걸쳐 메워지고, 그동안 요구수익률(할인율 r)만큼 가치가 자란다고 보고 연율로 바꾼 값.
     (1 + 괴리율)^(1/5) × (1 + r) − 1. 적정가 = 현재가이면 r이 나오고, 저평가일수록 r보다 높아요.
   - 점검: 리포트식 점검(lens)의 기본 시나리오 5년 연 기대수익률. 2026-12 통일: 같은 적정가 모델로 5년 뒤 적정가 + 5년간 주주 현금(이익×현금전환율)을
     계산하되, 5년 뒤 PER은 과거 시장 PER 평균을 넘지 않게, 비관엔 팔 때 불황을 넣어요. 상한·불황이 안 걸리면 '리포트(환산)'와 같은 값이에요.
   - 평균: 두 값을 더해 2로 나눈 값. 둘 중 하나만 있으면 비워 둬요.
   괴리율(적정가 ÷ 현재가 − 1)은 '지금 한 번에' 차이라 연 수익률과 단위가 달라서, 같은 단위(연 %)로 맞춘 뒤 평균을 내요. */
(function(){
  const fin=x=>x!=null&&isFinite(x);
  const sg=v=>fin(v)?(v>=0?'+':'')+v.toFixed(1)+'%':'–';
  const cl=v=>fin(v)?(v>=0?'up':'down'):'';
  const base=v=>v&&v.dcf&&v.dcf.scenarios&&v.dcf.scenarios.base;
  const R=v=>(v.lens&&v.lens.er5&&v.lens.er5.r)||(v.dcf&&v.dcf.r)||10;
  const ERC={
    dcf(v){const b=base(v);if(!b||!fin(b.upside)||b.upside<=-100)return null;
      return (Math.pow(1+b.upside/100,1/5)*(1+R(v)/100)-1)*100},
    lens(v){const e=v&&v.lens&&v.lens.er5;const b=e&&e.sc&&e.sc.base;return b&&fin(b.ret)?b.ret:null},
    avg(v){const a=ERC.dcf(v),b=ERC.lens(v);return fin(a)&&fin(b)?(a+b)/2:null},
    cells(v){const a=ERC.dcf(v),b=ERC.lens(v),m=ERC.avg(v);
      return `<td class="num ${cl(a)}">${sg(a)}</td><td class="num ${cl(b)}">${sg(b)}</td><td class="num ${cl(m)}" style="font-weight:600">${sg(m)}</td>`},
    /* 순현금이 시가총액의 절반 이상이고 괴리율이 30% 이상이면: 높은 괴리율의 큰 몫이 순현금에서 나온다는 표시 */
    flag(v,big){const b=base(v);const nc=v&&(v.dcf&&v.dcf.net_cash_added!=null?v.dcf.net_cash_added:v.net_cash),mc=v&&(v.mcap_eff||v.mcap);
      if(!b||!fin(nc)||!fin(mc)||mc<=0||nc<=0)return '';
      const r=nc/mc;if(r<0.5||!(b.upside>=30))return '';
      const t=`순현금 ${Math.round(nc/100).toLocaleString()}억(시총의 ${Math.round(r*100)}%)이 많아서 괴리율이 커요`;
      return big?`<p style="color:#d32f2f;font-weight:600;margin:4px 0 8px;font-size:13.5px">${t}. 적정가에는 순현금이 전액 더해지는데, 이 현금이 주주에게 돌아오지 않고 회사에 쌓여 있기만 하면 시장은 할인해서 봐요. 배당·자사주 정책과 현금의 성격(선수금·보증금 등 갚아야 할 돈인지)을 함께 확인하세요.</p>`
        :`<div style="color:#d32f2f;font-size:10.5px;white-space:normal;max-width:130px;margin-left:auto;line-height:1.3;margin-top:2px">${t}</div>`},
    title:'5년 연 기대수익률. 리포트: 내재가치 리포트 괴리율이 5년에 걸쳐 메워진다고 보고 연율로 환산((1+괴리율)^(1/5)×(1+할인율)−1). 점검: 리포트식 점검 기본 시나리오(같은 적정가 모델, 5년 뒤 PER은 과거 시장 평균 상한). 평균: 두 값의 평균'
  };
  window.ERC=ERC;
})();
