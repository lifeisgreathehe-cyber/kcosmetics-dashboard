/* 사건 성공 확률 가중 가치(바이오 밖 업종) — scripts/pipeline_ext.py → valuation.json의 rnpv.
   회사 내재가치 리포트(#co-value)가 다시 그려질 때마다 그 아래에 '성공·실패 시 주당 가치' 카드를 붙인다.
   data/valuation.json과 #co-select를 쓴다. 바이오 대시보드는 자체 화면을 써서 이 파일을 넣지 않는다. */
(function(){
  const esc=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const f=n=>n==null||isNaN(n)?'–':Math.round(n).toLocaleString('ko-KR');
  const eok=v=>v==null?null:v/100;
  const pc=v=>v==null?'–':(v>0?'+':'')+v.toFixed(1)+'%';
  const col=v=>v==null?'':v>=0?'color:var(--up,#1a7f4b)':'color:var(--down,#c2412d)';
  const lk=(t,u)=>u&&/^https:\/\//.test(u)?`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`:esc(t);
  const ps=x=>x?`${f(x.per_share)}원 <span style="${col(x.upside)}">${pc(x.upside)}</span>`:'–';
  function block(v){
    const r=v&&v.rnpv; if(!r||!(r.assets||[]).some(a=>a.stage)) return '';
    const b=r.binary, S=r.scenarios.base, pure=r.mode==='pure';
    const cards=r.assets.map(a=>{const row=(t,x)=>x?`<dt>${t}</dt><dd>${x}</dd>`:'';
      return `<div class="pipe-x"><b>${esc(a.name)}</b> <span class="sub">${esc(a.ind)}</span><dl>
       ${row('지금 단계',`<b>${esc(a.stage||a.phase)}</b>${a.trial?' — '+esc(a.trial):''}`)}
       ${row('다음 확인할 일',a.readout?esc(a.readout)+(a.rd?` <span class="sub">(${a.rd}${a.rd_est?', 추정':''})</span>`:''):'')}
       ${row('시장',esc(a.mkt))}${row('경쟁',(a.comps||[]).length?esc(a.comps.join(' · ')):'')}
       ${row('의견',(a.views||[]).length?'<ul>'+a.views.map(([w,t,u])=>`<li><b>${esc(w)}</b>: ${lk(t,u)}</li>`).join('')+'</ul>':'')}
       ${row('가정',`${esc(a.take||a.note)} <span class="sub">최고 매출 ${f(a.peak)}억원 × 회사 몫 ${(a.share*100).toFixed(0)}%, ${a.launch}년부터</span>`)}
       ${row('성공 확률',`<b>${Math.round(a.pos*100)}%</b>${a.pos_note?' — '+esc(a.pos_note):''}`)}
       ${row('확률 가중 가치',f(eok(a.value))+'억원')}
       ${row('출처',(a.src||[]).map(([t,u])=>lk(t,u)).join(' · ')+(a.checked?` <span class="sub">(확인 ${a.checked})</span>`:''))}</dl></div>`}).join('');
    const tbl=b?`<div class="tbl"><table><thead><tr><th class="l">사업</th><th class="l">다음 사건</th><th>확률</th><th>실패하면</th><th>다음 사건 성공하면</th><th>완전히 성공하면</th></tr></thead><tbody>
      ${b.assets.map(a=>`<tr><td class="l">${esc(a.name)}</td><td class="l">${a.rd||'미정'}</td><td class="num">${Math.round(a.pos*100)}% → ${Math.round(a.next_pos*100)}%</td><td class="num">${ps(a.fail)}</td><td class="num">${ps(a.next)}</td><td class="num">${ps(a.approve)}</td></tr>`).join('')}</tbody></table></div>`:'';
    return `<div class="pipe-ext" style="margin-top:18px"><h4>사건 성공 확률로 본 추가 가치 (성공하면·실패하면)</h4>
     <p>지금 이익 전망에 들어가지 않은 사업이 성공할지에 따라 가치가 크게 갈려서, 바이오 신약과 같은 방법으로 따로 평가했어요. '성공하면 벌 돈'에 성공 확률을 곱해 현재가치로 바꿨고(할인율 ${r.r}%), ${pure?'순현금을 더해 주주가치로 봤어요':'위 적정가에 이미 더했어요'}. 확률 가중 주당 가치는 <b>${f(S.per_share)}원</b>(현재가 대비 <span style="${col(S.upside)}">${pc(S.upside)}</span>), 이 사업 몫은 ${f(eok(S.pipeline))}억원이에요.</p>
     ${tbl}${cards}
     <p class="src">'다음 사건 성공하면'은 계약·출시 같은 다음 관문을 넘어 확률이 오른 경우, '완전히 성공하면'은 확률 100%로 가정한 매출이 실현된 경우예요. 최고 매출·이익률 중 출처가 없는 값은 우리가 정한 가정이라 근거와 함께 적었어요.</p></div>`;
  }
  let DATA=null, loading=null;  // 페이지마다 코드가 함수 안에 있어 전역 VAL을 못 쓰는 곳이 있어 data/valuation.json을 직접 읽는다
  function load(){return loading||(loading=fetch('data/valuation.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(j=>{DATA=j;return j}).catch(()=>null))}
  function attach(){
    const box=document.getElementById('co-value'), sel=document.getElementById('co-select');
    if(!box||box.querySelector('.pipe-ext')) return;
    const code=sel&&sel.value; if(!code) return;
    if(!DATA) return load().then(()=>DATA&&attach());
    const h=block((DATA.companies||{})[code]); if(h) box.insertAdjacentHTML('beforeend',h);
  }
  const st=document.createElement('style');
  st.textContent='.pipe-x{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:10px 0}.pipe-x dl{display:grid;grid-template-columns:110px 1fr;gap:4px 10px;margin:6px 0 0;font-size:13px}.pipe-x dt{color:var(--ink-3)}.pipe-x dd{margin:0;min-width:0;overflow-wrap:anywhere}.pipe-x ul{margin:0;padding-left:18px}@media(max-width:640px){.pipe-x dl{grid-template-columns:1fr}}';
  document.head.appendChild(st);
  function watch(){const box=document.getElementById('co-value');if(!box)return setTimeout(watch,500);new MutationObserver(()=>attach()).observe(box,{childList:true});attach()}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',watch);else watch();
  window.PipelineExt={block};
})();
