/* 리포트식 추가 점검 — 넥센타이어 AI 리포트(2026-11-29)를 역엔지니어링해 모든 회사에 자동 적용한 다섯 가지 점검.
   자료: docs/report/data/c/<코드>.json (DART 10년 재무·배당·주주, 월말 주가, 같은 업종 경쟁사). 단위는 백만원.
   사용법(산업 대시보드):  <script src="../shared/deepcheck.js"></script>
     DeepCheck.render(afterCardEl, code, '../report/data/c/')   // afterCardEl 바로 아래에 카드 하나를 만들어 채운다
   리포트 대시보드는 DeepCheck.hyp(d)·rerate(d)·debt(d)·returns(d)·roic(d) 가 돌려주는 HTML 조각을 각 장에 끼워 넣는다.
   ① 이익은 왜 변했나: 영업이익 변화 = 매출 효과 + 매출원가율 효과 + 판관비율 효과(정확히 더해짐). "판가가 떨어졌나·원가가 올랐나·비용이 늘었나"를 숫자로 확인
   ② 이익이 회복될 때 주가는 따라왔나: 순이익이 20% 넘게 는 해마다 이 회사 주가와 경쟁사 주가 변화(12월 말 종가) 비교 + PBR 비교
   ③ 빚과 금리: 순차입금, 순차입금/시가총액·영업이익, 금리 1%p 상승 시 연 이자 증가, 현금전환주기 추이
   ④ 주주에게 돌아온 돈: 연속 배당 연수, 적자 해 배당, 평균 배당성향 vs 경쟁사, 자사주 비중, 10년 배당/순이익
   ⑤ ROIC와 자본비용: NOPLAT = 영업이익 × (1−24%), 투하자본 = 자본총계 + 순차입금, 10년 평균을 자본비용 8%와 비교 */
(function () {
  const isNum = v => typeof v === 'number' && isFinite(v);
  const fmt = v => isNum(v) ? Math.round(v).toLocaleString('ko-KR') : '–';
  const eok = v => { if (!isNum(v)) return '–'; const e = v / 100, a = Math.abs(e); return a >= 10000 ? (e / 10000).toLocaleString('ko-KR', { maximumFractionDigits: a >= 100000 ? 1 : 2 }) + '조원' : fmt(e) + '억원'; };
  const pct = (v, d = 1) => isNum(v) ? (v > 0 ? '+' : '') + (v * 100).toFixed(d) + '%' : '–';
  const pp = v => isNum(v) ? (v > 0 ? '+' : '') + (v * 100).toFixed(1) + '%p' : '–';
  const med = a => { const v = a.filter(isNum).sort((x, y) => x - y); if (!v.length) return null; const m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
  const esc = t => String(t == null ? '' : t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const tbl = (head, rows) => `<div class="dc-tw"><table class="dc-t"><thead><tr>${head.map((h, i) => `<th${i ? '' : ' class="l"'}>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${i ? '' : ' class="l"'}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const P = t => `<p class="dc-p">${t}</p>`;
  const NOTE = t => `<p class="dc-n">${t}</p>`;
  const cls = v => isNum(v) ? (v >= 0 ? 'dc-up' : 'dc-dn') : '';
  const sp = (v, s) => `<span class="${cls(v)}">${s}</span>`;
  const iye = w => { const c = w.charCodeAt(w.length - 1) - 0xAC00; return c >= 0 && c < 11172 && c % 28 ? '이에요' : '예요'; };
  const years = d => Object.keys(d.annual || {}).filter(y => /^\d{4}$/.test(y)).sort();

  // ① 이익 변화 분해(두 시점의 rev·gp·op)
  function split(a, b) {
    if (!a || !b || !isNum(a.rev) || !isNum(b.rev) || !isNum(a.op) || !isNum(b.op) || a.rev <= 0 || b.rev <= 0) return null;
    const hasGp = isNum(a.gp) && isNum(b.gp);
    const opm0 = a.op / a.rev, opm1 = b.op / b.rev;
    const r = { d: b.op - a.op, rev: (b.rev - a.rev) * opm0, gRev: b.rev / a.rev - 1, opm0, opm1 };
    if (hasGp) {
      const c0 = 1 - a.gp / a.rev, c1 = 1 - b.gp / b.rev, s0 = (a.gp - a.op) / a.rev, s1 = (b.gp - b.op) / b.rev;
      Object.assign(r, { c0, c1, s0, s1, cost: -(c1 - c0) * b.rev, sga: -(s1 - s0) * b.rev });
    } else r.margin = (opm1 - opm0) * b.rev;
    return r;
  }
  function hypRows(r) {
    const parts = [['매출(판가·물량)이 변했나', r.rev, `매출 ${pct(r.gRev)}`, r.gRev >= 0 ? '매출 증가' : '매출 감소']];
    if ('cost' in r) {
      parts.push(['원가가 올랐나(매출원가율)', r.cost, `${(r.c0 * 100).toFixed(1)}% → ${(r.c1 * 100).toFixed(1)}% (${pp(r.c1 - r.c0)})`, r.c1 >= r.c0 ? '매출원가율 상승' : '매출원가율 하락']);
      parts.push(['비용이 늘었나(판관비율)', r.sga, `${(r.s0 * 100).toFixed(1)}% → ${(r.s1 * 100).toFixed(1)}% (${pp(r.s1 - r.s0)})`, r.s1 >= r.s0 ? '판관비율 상승' : '판관비율 하락']);
    } else parts.push(['이익률이 변했나', r.margin, `${(r.opm0 * 100).toFixed(1)}% → ${(r.opm1 * 100).toFixed(1)}%`, r.opm1 >= r.opm0 ? '이익률 상승' : '이익률 하락']);
    const big = parts.reduce((m, p) => Math.abs(p[1]) > Math.abs(m[1]) ? p : m, parts[0]);
    const rows = parts.map(p => {
      const v = Math.abs(p[1]) < Math.abs(r.d) * 0.15 && p !== big ? '영향 작음' : (p === big ? '<b>결정적</b>' : (p[1] >= 0) === (r.d >= 0) ? '원인 중 하나' : '반대 방향(상쇄)');
      return [p[0], p[2], sp(p[1], (p[1] >= 0 ? '+' : '') + eok(p[1])), v];
    });
    return { rows, big };
  }
  function hyp(d) {
    const Q = d.quarterly || {}, qk = Object.keys(Q).filter(k => /^\d{4}Q[1-4]$/.test(k)).sort();
    let out = '';
    const k1 = qk[qk.length - 1], k0 = k1 && `${+k1.slice(0, 4) - 1}${k1.slice(4)}`;
    const rq = k1 && split(Q[k0], Q[k1]);
    if (rq) {
      const h = hypRows(rq);
      out += P(`${k1} 영업이익은 ${eok(Q[k0].op)}에서 ${eok(Q[k1].op)}으로 ${sp(rq.d, (rq.d >= 0 ? '+' : '') + eok(rq.d))} 변했어요. 세 가지 가설을 숫자로 확인하면 가장 큰 원인은 <b>${h.big[3]}</b>${iye(h.big[3])}.`)
        + tbl(['가설(전년 같은 분기 대비)', '확인한 숫자', '영업이익 영향', '판정'], h.rows);
      const q = Q[k1];
      if (isNum(q.ni) && isNum(q.op) && q.op > 0 && q.ni < q.op * 0.4) out += NOTE(`같은 분기 순이익은 ${eok(q.ni)}으로 영업이익보다 크게 작아요. 외화환산·이자·평가손실 같은 영업외 손익을 분기보고서에서 확인하세요.`);
    }
    const ys = years(d).filter(y => isNum((d.annual[y] || {}).rev) && isNum((d.annual[y] || {}).op));
    if (ys.length >= 4) {
      const y1 = ys[ys.length - 1], y0 = ys[ys.length - 4], ra = split(d.annual[y0], d.annual[y1]);
      if (ra) {
        const h = hypRows(ra);
        const odd = ra.gRev > 0.05 && ra.d < 0 ? ` 매출이 ${pct(ra.gRev, 0)} 늘었는데 영업이익은 줄었어요.` : '';
        out += P(`${y0}→${y1} 3년을 같은 방법으로 보면 영업이익이 ${sp(ra.d, (ra.d >= 0 ? '+' : '') + eok(ra.d))} 변했고,${odd} 가장 큰 원인은 <b>${h.big[3]}</b>${iye(h.big[3])}.`)
          + tbl([`가설(${y0}→${y1})`, '확인한 숫자', '영업이익 영향', '판정'], h.rows);
      }
    }
    return out ? out + NOTE('계산: 영업이익 변화 = 매출 변화 × 이전 영업이익률 + 매출 × (−매출원가율 변화) + 매출 × (−판관비율 변화). 세 칸을 더하면 실제 변화와 같아요. 판관비율에는 기타 영업손익이 섞여 있어요.') : '';
  }

  // ② 이익 회복기 주가 반응
  function decClose(d) {
    const o = {}, P = d.prices || {};
    (P.months || []).forEach((m, i) => { const v = (P.close || [])[i]; if (/-12$/.test(m) && v > 0) o[m.slice(0, 4)] = v; });
    return o;
  }
  function rerate(d) {
    const A = d.annual || {}, dc = decClose(d), peers = (d.peers || []).filter(p => !p.self && p.hist);
    const ys = years(d);
    const rows = [];
    let lag = 0, n = 0;
    ys.forEach((y, i) => {
      const p = ys[i - 1]; if (!p) return;
      const n0 = (A[p] || {}).ni, n1 = (A[y] || {}).ni;
      const turn = isNum(n0) && isNum(n1) && n0 <= 0 && n1 > 0;   // 적자→흑자 전환도 회복한 해로 본다
      if (!isNum(n0) || !isNum(n1) || (!turn && (n0 <= 0 || n1 < n0 * 1.2)) || !dc[p] || !dc[y]) return;
      const me = dc[y] / dc[p] - 1;
      const pc = med(peers.map(q => { const a = q.hist[p], b = q.hist[y]; return a && b && a[1] && b[1] ? b[1] / a[1] - 1 : null; }));
      rows.push([y, turn ? '흑자 전환' : pct(n1 / n0 - 1, 0), sp(me, pct(me, 0)), isNum(pc) ? sp(pc, pct(pc, 0)) : '–', isNum(pc) ? (me < pc - 0.1 ? '덜 올랐어요' : me > pc + 0.1 ? '더 올랐어요' : '비슷해요') : '–']);
      if (isNum(pc)) { n++; if (me < pc - 0.1) lag++; }
    });
    const eq = (d.bs_latest || {}).equity, pbr = d.mcap && eq > 0 ? d.mcap / eq : null;
    const pp_ = med(peers.map(q => q.mcap && q.equity > 0 ? q.mcap / q.equity : null));
    let out = '';
    if (rows.length) {
      out += P(n && lag * 2 >= n
        ? `순이익이 20% 넘게 늘거나 흑자로 돌아선 ${n}개 해 가운데 ${lag}번은 경쟁사보다 주가가 덜 올랐어요. 시장이 이 회사의 '좋은 해'가 오래가지 않는다고 본다는 뜻이라, 주가가 오르려면 한 해 실적보다 높은 이익률이 여러 해 유지되는 모습이 필요해요.`
        : `순이익이 크게 회복한 해에 주가도 대체로 경쟁사만큼 따라왔어요. 이익 회복이 주가로 이어지는 회사예요.`)
        + tbl(['이익이 회복한 해', '순이익', '이 회사 주가', '경쟁사 중앙값', '판정'], rows);
    } else out += P('최근 몇 년 안에 순이익이 20% 넘게 늘거나 흑자로 돌아선 해가 없어 이 비교는 건너뛰어요.');
    if (isNum(pbr)) out += P(`지금 PBR은 ${pbr.toFixed(2)}배${isNum(pp_) ? `, 경쟁사 중앙값은 ${pp_.toFixed(2)}배예요. ${pbr < pp_ * 0.7 ? '시장이 경쟁사보다 크게 할인하고 있어요. 이익의 질·지배구조·구조적 약점 가운데 무엇 때문인지 확인할 차례예요.' : pbr > pp_ * 1.3 ? '경쟁사보다 높게 평가받고 있어요.' : '경쟁사와 비슷한 수준이에요.'}` : '예요.'}`);
    return out + NOTE('주가는 12월 말 종가(수정주가), 경쟁사는 같은 업종·그룹 상위 회사예요.');
  }

  // ③ 빚과 금리
  function debt(d) {
    const B = d.bs_latest || {}, L = d.latest || {}, A = d.annual || {}, ys = years(d);
    const dbt = isNum(B.debt) ? B.debt : (A[ys[ys.length - 1]] || {}).debt;
    if (!isNum(dbt)) return '';
    const cash = (B.cash || 0) + (B.st_fin || 0), nd = dbt - cash;
    const Q = d.quarterly || {}, qk = Object.keys(Q).sort().slice(-4);
    const ttm = f => qk.length === 4 && qk.every(k => isNum(Q[k][f])) ? qk.reduce((s, k) => s + Q[k][f], 0) : null;
    const op4 = ttm('op'), ni4 = ttm('ni');
    const rows = [
      ['차입금(리스 제외)', eok(dbt)], ['현금·단기금융상품', eok(cash)], ['순차입금', `<b>${eok(nd)}</b>${nd < 0 ? ' (순현금)' : ''}`],
    ];
    if (nd > 0 && d.mcap) rows.push(['순차입금 ÷ 시가총액', (nd / d.mcap).toFixed(2) + '배']);
    if (nd > 0 && op4 > 0) rows.push(['순차입금 ÷ 최근 4분기 영업이익', (nd / op4).toFixed(1) + '년']);
    const r1 = dbt * 0.01;
    rows.push(['금리 1%p 상승 시 연 이자 증가', `${eok(r1)}${ni4 > 0 ? ` (최근 4분기 순이익의 ${Math.round(r1 / ni4 * 100)}%)` : ''}`]);
    const cc = ys.slice(-6).map(y => { const a = A[y] || {}; if (!(a.rev > 0) || !(a.cogs > 0) || !isNum(a.ar) || !isNum(a.inv)) return null; return [y, a.ar / a.rev * 365 + a.inv / a.cogs * 365 - (a.ap || 0) / a.cogs * 365]; }).filter(Boolean);
    let out = '';
    out += P(nd <= 0 ? `빚보다 현금이 ${eok(-nd)} 많아요. 금리가 올라도 이익이 흔들리지 않는 구조예요.`
      : `순차입금은 ${eok(nd)}${d.mcap ? `으로 시가총액의 ${(nd / d.mcap).toFixed(1)}배` : ''}예요. ${nd > (d.mcap || Infinity) ? '시가총액보다 빚이 많아, 이익이 줄어드는 시기에 차환 금리가 오르면 주주 몫이 크게 줄어요.' : '금리와 차환 조건을 함께 봐야 해요.'}`);
    out += tbl(['항목', `${B.period || L.period || ys[ys.length - 1]} 기준`], rows);
    if (cc.length >= 3) {
      const f = cc[0], l = cc[cc.length - 1];
      out += P(`현금전환주기(매출채권+재고−매입채무 회전일수)는 ${f[0]}년 ${Math.round(f[1])}일 → ${l[0]}년 ${Math.round(l[1])}일로 ${l[1] > f[1] + 20 ? '<b>길어졌어요</b>. 물건을 팔고 돈을 받기까지 더 오래 걸려 운전자본에 현금이 묶이고 있어요.' : l[1] < f[1] - 20 ? '짧아졌어요. 현금 회수가 빨라졌어요.' : '큰 변화가 없어요.'}`);
    }
    return out + NOTE('1년 안에 갚을 차입금과 대출별 금리·만기(금리스와프 포함)는 분기보고서 주석에 있어요. 대규모 차입의 만기가 가까우면 차환 금리를 따로 확인하세요.');
  }

  // ④ 주주환원
  function returns(d) {
    const D = d.dividends || {}, A = d.annual || {}, ys = Object.keys(D).sort();
    if (!ys.length) return '';
    let streak = 0;
    for (let i = ys.length - 1; i >= 0; i--) { if ((D[ys[i]] || {}).dps > 0) streak++; else break; }
    const lossDiv = ys.filter(y => (D[y] || {}).dps > 0 && isNum((A[y] || {}).ni) && A[y].ni < 0);
    const po = ys.slice(-5).map(y => (D[y] || {}).payout).filter(v => isNum(v) && v > 0 && v < 100);
    const myPo = po.length ? po.reduce((s, v) => s + v, 0) / po.length : null;
    const peerPo = med((d.peers || []).filter(p => !p.self).map(p => p.payout).filter(v => isNum(v) && v > 0 && v < 100));
    const S = d.shares_dart || {}, tre = S.common_issued > 0 && isNum(S.common) ? (S.common_issued - S.common) / S.common_issued : null;
    const ay = Object.keys(A).sort().slice(-10);
    const dsum = ay.reduce((s, y) => s + ((A[y] || {}).div_paid || 0), 0), nsum = ay.reduce((s, y) => s + ((A[y] || {}).ni || 0), 0);
    const rows = [
      ['배당을 끊지 않은 기간', `${streak}년 연속${streak >= ys.length ? ` (자료가 있는 ${ys[0]}년부터 매년)` : ''}`],
      ['적자인 해에도 배당', lossDiv.length ? `했어요 (${lossDiv.join(', ')})` : '해당 없음'],
      ['최근 5년 평균 배당성향', isNum(myPo) ? `${myPo.toFixed(1)}%` : '–'],
      ['경쟁사 배당성향 중앙값', isNum(peerPo) ? `${peerPo.toFixed(1)}%` : '–'],
      ['자사주 비중(보통주)', isNum(tre) ? `${(tre * 100).toFixed(1)}%` : '–'],
    ];
    if (nsum > 0 && dsum > 0) rows.push([`${ay[0]}~${ay[ay.length - 1]} 배당 합계 ÷ 순이익 합계`, `${Math.round(dsum / nsum * 100)}%`]);
    const last = D[ys[ys.length - 1]] || {}, prev = D[ys[ys.length - 2]] || {};
    let txt = streak >= 8 ? `${streak}년 동안 배당을 끊지 않은 회사예요.` : streak ? `최근 ${streak}년 연속 배당했어요.` : '최근 배당이 없어요.';
    if (isNum(myPo) && isNum(peerPo)) txt += myPo < peerPo * 0.6 ? ` 다만 배당성향은 ${myPo.toFixed(0)}%로 경쟁사(${peerPo.toFixed(0)}%)의 절반 남짓이라 '끊기지 않지만 적은 배당'이에요.` : myPo > peerPo * 1.3 ? ` 배당성향 ${myPo.toFixed(0)}%로 경쟁사(${peerPo.toFixed(0)}%)보다 후해요.` : ` 배당성향은 경쟁사와 비슷해요.`;
    if (last.dps > 0 && prev.dps > 0 && last.dps >= prev.dps * 1.3) txt += ` ${ys[ys.length - 1]}년 주당 배당을 ${fmt(prev.dps)}원에서 ${fmt(last.dps)}원으로 크게 올린 건 변화의 신호예요.`;
    if (isNum(tre) && tre >= 0.03) txt += ` 자사주가 ${(tre * 100).toFixed(1)}% 있어 소각하는지가 다음 확인거리예요.`;
    return P(txt) + tbl(['항목', '값'], rows) + NOTE('배당은 DART 배당에 관한 사항, 자사주는 발행주식 − 유통주식(보통주) 기준이에요.');
  }

  // ⑤ ROIC와 자본비용
  function roic(d) {
    const A = d.annual || {}, ys = years(d).slice(-10);
    const pts = ys.map(y => { const a = A[y] || {}; if (!isNum(a.op) || !isNum(a.equity_total)) return null; const ic = a.equity_total + (a.debt || 0) - (a.cash || 0); return ic > 0 ? [y, a.op * 0.76 / ic] : null; }).filter(Boolean);
    if (pts.length < 3) return '';
    const avg = pts.reduce((s, p) => s + p[1], 0) / pts.length, last = pts[pts.length - 1];
    const above = pts.filter(p => p[1] >= 0.08).length;
    const txt = avg >= 0.12 ? `${pts.length}년 평균 ROIC ${(avg * 100).toFixed(1)}%로 자본비용(약 8%)을 넉넉히 넘어요. 숫자로 확인되는 경쟁력(해자)이 있는 회사예요.`
      : avg >= 0.08 ? `${pts.length}년 평균 ROIC ${(avg * 100).toFixed(1)}%로 자본비용(약 8%)을 조금 넘어요. 해자는 있지만 넓지는 않아요.`
      : `${pts.length}년 평균 ROIC ${(avg * 100).toFixed(1)}%로 자본비용(약 8%)에 못 미쳐요. 숫자로는 해자가 확인되지 않고 '좁고 얕다'고 보는 게 맞아요. ${last[1] > avg + 0.02 ? `다만 ${last[0]}년 ${(last[1] * 100).toFixed(1)}%로 올라오고 있어, 큰 투자가 끝난 뒤 ROIC가 올라오는지가 해자의 실체를 확인하는 기준이에요.` : ''}`;
    return P(txt + ` 자본비용을 넘은 해는 ${pts.length}년 중 ${above}년이에요.`) + NOTE('ROIC = 영업이익 × (1 − 24%) ÷ (자본총계 + 순차입금). 자본비용 8%는 국내 상장사에 흔히 쓰는 기준이에요.');
  }

  const CSS = `.dc-card h2{margin:0 0 4px}.dc-card h3{font-size:14.5px;margin:18px 0 6px;color:var(--ink,#222)}
.dc-p{margin:6px 0;line-height:1.65;font-size:13.5px}.dc-n{margin:4px 0 10px;font-size:11.5px;color:var(--ink-3,#888)}
.dc-tw{overflow-x:auto;-webkit-overflow-scrolling:touch}.dc-t{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0}
.dc-t th,.dc-t td{padding:5px 8px;border-bottom:1px solid var(--line,#e5e5e5);text-align:right;white-space:nowrap}
.dc-t th{color:var(--ink-3,#888);font-weight:500}.dc-t .l{text-align:left;white-space:normal}
.dc-up{color:var(--up,#1a7f5a)}.dc-dn{color:var(--down,#c0392b)}.dc-m{color:var(--ink-3,#888);font-size:11px}`;
  function style() { if (document.getElementById('dc-css')) return; const s = document.createElement('style'); s.id = 'dc-css'; s.textContent = CSS; document.head.appendChild(s); }

  const CACHE = {};
  function render(after, code, base) {
    if (!after || !code) return;
    style();
    let card = document.getElementById('co-dc');
    if (!card) { card = document.createElement('div'); card.id = 'co-dc'; card.className = 'card full dc-card'; after.insertAdjacentElement('afterend', card); }
    card.dataset.code = code;
    card.innerHTML = '<h2>리포트식 추가 점검</h2><p class="sub">불러오는 중…</p>';
    const url = (base || '../report/data/c/') + code + '.json';
    (CACHE[url] || (CACHE[url] = fetch(url).then(r => r.ok ? r.json() : null).catch(() => null))).then(d => {
      if (card.dataset.code !== code) return;
      if (!d) { card.innerHTML = '<h2>리포트식 추가 점검</h2><p class="sub">이 회사의 리포트 자료가 아직 없어요.</p>'; return; }
      const parts = [['이익은 왜 변했나: 가설별 확인', hyp(d)], ['이익이 회복될 때 주가는 따라왔나', rerate(d)], ['빚과 금리', debt(d)], ['주주에게 돌아온 돈', returns(d)], ['ROIC와 자본비용', roic(d)]].filter(p => p[1]);
      const rp = (base || '../report/data/c/').replace(/data\/c\/$/, '');
      card.innerHTML = `<h2>리포트식 추가 점검</h2><p class="sub">AI 기업분석 리포트(넥센타이어·이엔에프)에서 쓴 점검 방법을 이 회사 숫자로 자동 계산했어요 · DART 재무·배당, 월말 주가, 같은 업종 경쟁사 기준 · <a href="${rp}index.html#${code}">전체 리포트 보기</a></p>`
        + parts.map(p => `<h3>${p[0]}</h3>${p[1]}`).join('');
    });
  }

  window.DeepCheck = { render, hyp, rerate, debt, returns, roic, style };
})();
