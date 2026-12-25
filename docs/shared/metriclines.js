/* 연간·분기 실적 꺾은선 — 지표마다 작은 차트를 따로 그린다(한 줄에 4개). 모든 산업 대시보드 공용.
   사용법: <script src="(상대경로)/shared/metriclines.js"></script> (Chart.js 4 먼저 로드)
     MetricLines.render(hostEl, keys, get, {niLabel, eok, colors:[매출,매출총이익,영업이익,순이익], prev:k=>전년 같은 기간 키, unit:'억원', height})
     keys: ['2016',...] 또는 ['2021Q4',...] (이미 원하는 개수로 잘라서 넘긴다: 연간 10년, 분기 20개)
     get(k) → {rev, gp, op, ni} (백만원) · eok(백만원) → 억원
   2026-12-25 채진 요청(12/8·11/23): 차트 크기를 절반으로 줄여 한 줄에 4개 × 2줄 = 8개.
     ① 매출액 ② 매출총이익 ③ 영업이익 ④ 순이익 ⑤ 영업현금흐름 ⑥ CAPEX(유형자산 취득) ⑦ FCF(영업현금흐름 − CAPEX) ⑧ 감가상각비
     연간 차트는 마지막 연도 다음에 '최근 4분기 합'을 한 점 더 찍어 가장 최근 실적과 비교한다.
     현금흐름은 기업분석 리포트 자료(report/data/c/<코드>.json, OpenDART 현금흐름표)에서, 분기 현금흐름은 data/qcf.json(있으면)에서 읽는다.
     점마다 값을 적어 오르내림을 바로 읽을 수 있게 했다(12/4 기준).
   값이 하나도 없는 지표(금융업 매출총이익 등)는 그리지 않는다. 화면이 좁으면 한 줄에 2개, 아주 좁으면 1개. */
(function () {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const f0 = n => n == null ? '–' : Math.round(n).toLocaleString('ko-KR');
  const short = n => { if (n == null || !isFinite(n)) return ''; const a = Math.abs(n); return a >= 10000 ? (n / 10000).toLocaleString('ko-KR', { maximumFractionDigits: a >= 100000 ? 1 : 2 }) + '조' : Math.round(n).toLocaleString('ko-KR'); };
  const pct = r => r == null ? '' : `${r >= 0 ? '+' : ''}${Math.abs(r) >= 1000 ? Math.round(r).toLocaleString('ko-KR') : r.toFixed(1)}%`;
  const yoy = (a, b) => a == null || b == null || b === 0 ? null : (a - b) / Math.abs(b) * 100;
  const CH = new WeakMap();   // host → Chart[]
  const s0 = document.currentScript, src0 = s0 ? s0.getAttribute('src') : '';
  const ROOT = src0.replace(/shared\/metriclines\.js.*$/, '');      // docs/ 기준 상대경로
  const RC = {};
  const jget = u => RC[u] || (RC[u] = fetch(u).then(r => r.ok ? r.json() : null).catch(() => null));
  const rep = code => jget(ROOT + 'report/data/c/' + code + '.json');
  const qcf = () => jget('data/qcf.json?v=' + Math.floor(Date.now() / 36e5));
  let styled = false;
  function style() {
    if (styled) return; styled = true;
    const s = document.createElement('style');
    s.textContent = `.ml-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px 12px;margin-top:6px}
.ml-p{min-width:0;border:1px solid var(--line);border-radius:10px;padding:8px 10px 4px}
.ml-h{display:flex;justify-content:space-between;align-items:baseline;gap:6px;flex-wrap:wrap}
.ml-h b{font-size:13px;color:var(--ink)}
.ml-h span{font-size:11px;color:var(--ink-3)}
.ml-h .ml-v{font:12px var(--font-mono,monospace);color:var(--ink-2)}
.ml-c{position:relative;margin-top:2px}
.ml-n{font-size:11.5px;color:var(--ink-3);margin:6px 0 0;line-height:1.5}
@media (max-width:1100px){.ml-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:560px){.ml-grid{grid-template-columns:minmax(0,1fr)}}`;
    document.head.appendChild(s);
  }
  // 점 위에 값 적기
  const labelPlugin = { id: 'mlLabels', afterDatasetsDraw(ch) {
    const ds = ch.data.datasets[0], meta = ch.getDatasetMeta(0); if (!ds || !meta) return;
    const c = ch.ctx, n = ds.data.length, w = ch.chartArea.right - ch.chartArea.left, step = w / Math.max(1, n) < 26 ? 2 : 1;
    c.save(); c.font = '9.5px ' + (css('--font-mono') || 'monospace'); c.textAlign = 'center'; c.fillStyle = css('--ink-2') || '#555';
    meta.data.forEach((pt, i) => { const v = ds.data[i]; if (v == null || pt.skip) return; if (step > 1 && (n - 1 - i) % step) return;
      const up = i === 0 || ds.data[i - 1] == null || v >= ds.data[i - 1];
      c.fillText(short(v), pt.x, up ? pt.y - 6 : pt.y + 13); });
    c.restore(); } };

  const CFM = [['ocf', '영업현금흐름'], ['capex', 'CAPEX(유형자산 취득)'], ['fcf', 'FCF(영업현금흐름−CAPEX)'], ['dep', '감가상각비']];
  const qn = k => +k.slice(0, 4) * 4 + (+k.slice(5) - 1);

  function draw(host, keys, get, o, extra) {
    (CH.get(host) || []).forEach(c => c.destroy());
    const eok = o.eok || (x => x == null ? null : x / 100);
    const col = o.colors || [css('--s1'), css('--s3'), css('--s2'), css('--s7')];
    const H = o.height || 225, unit = o.unit || '억원';
    const ccol = [css('--s4') || '#eda100', css('--s8') || '#e34948', css('--s6') || '#008300', css('--s5') || '#e87ba4'];
    const M = [['rev', '매출액'], ['gp', '매출총이익'], ['op', '영업이익'], ['ni', o.niLabel || '지배주주순이익']].map((x, i) => [...x, col[i]]);
    if (extra) CFM.forEach((x, i) => M.push([...x, ccol[i]]));
    const K = keys.concat(extra && extra.tkey ? [extra.tkey] : []);
    const raw = (k, m) => { if (k == null) return null; if (extra && k === extra.tkey) return (extra.ttm || {})[m]; const b = (get(k) || {})[m]; if (b != null) return b; return extra && extra.cf[k] ? extra.cf[k][m] : null; };
    const val = (k, m) => { const x = raw(k, m); return x == null ? null : eok(x); };
    const prevOf = k => extra && k === extra.tkey ? extra.tprev : (o.prev ? o.prev(k) : null);
    const rawP = (k, m) => extra && k === extra.tkey ? (extra.tprevV || {})[m] : raw(prevOf(k), m);
    const show = M.filter(([m]) => K.some(k => raw(k, m) != null));
    if (!keys.length || !show.length) { host.innerHTML = '<p class="sub">데이터 없음</p>'; CH.set(host, []); return; }
    const lastOf = m => { for (let i = K.length - 1; i >= 0; i--) if (raw(K[i], m) != null) return K[i]; return null; };
    const lab = k => extra && k === extra.tkey ? '최근 4분기' : k;
    host.innerHTML = `<div class="ml-grid">${show.map(([m, l]) => {
      const last = lastOf(m), v = val(last, m), r = yoy(raw(last, m), rawP(last, m));
      return `<div class="ml-p"><div class="ml-h"><b>${l}</b><span>${lab(last)} <span class="ml-v">${short(v)}${unit === '억원' && v != null && Math.abs(v) < 10000 ? '억' : ''}</span>${r != null ? ` <span class="${r > 0 ? 'up' : r < 0 ? 'down' : ''}">${pct(r)}</span>` : ''}</span></div>
        <div class="ml-c" style="height:${H}px"><canvas></canvas></div></div>`;
    }).join('')}</div>${extra && extra.note ? `<p class="ml-n">${extra.note}</p>` : ''}`;
    const cs = [...host.querySelectorAll('canvas')];
    const ink2 = css('--ink-2'), ink3 = css('--ink-3'), line = css('--line');
    const charts = show.map(([m, l, c], i) => {
      const data = K.map(k => val(k, m));
      const neg = data.some(x => x != null && x < 0);
      const isT = K.map(k => extra && k === extra.tkey);
      return new Chart(cs[i], {
        type: 'line',
        data: { labels: K.map(lab), datasets: [{ label: l, data, borderColor: c, backgroundColor: c, borderWidth: 2,
          pointRadius: K.map((k, j) => isT[j] ? 4.5 : (K.length > 14 ? 2 : 2.8)), pointStyle: K.map((k, j) => isT[j] ? 'rectRot' : 'circle'),
          pointHoverRadius: 5, tension: 0, spanGaps: true, fill: false,
          segment: { borderDash: ctx => isT[ctx.p1DataIndex] ? [4, 3] : undefined } }] },
        options: {
          responsive: true, maintainAspectRatio: false, animation: false,
          layout: { padding: { top: 14, right: 6, left: 0, bottom: 0 } },
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { display: false },
            tooltip: { callbacks: { label: x => {
              const k = K[x.dataIndex], r = yoy(raw(k, m), rawP(k, m));
              return `${l}: ${f0(x.raw)}${unit}${r != null ? ` (${extra && k === extra.tkey ? '직전 4분기' : '전년'} 대비 ${pct(r)})` : ''}`;
            } } }
          },
          scales: {
            x: { ticks: { color: ink3, maxRotation: 0, autoSkip: true, autoSkipPadding: 4, font: { size: 9.5 },
                callback: function (v) { const t = this.getLabelForValue(v); return /^\d{4}$/.test(t) ? "'" + t.slice(2) : /^\d{4}Q/.test(t) ? t.slice(2) : t; } }, grid: { display: false } },
            y: { beginAtZero: false, grace: '12%', ticks: { color: ink3, maxTicksLimit: 4, font: { size: 9.5 }, callback: v => short(v) },
              grid: { color: ctx => neg && ctx.tick.value === 0 ? ink2 : line }, border: { display: false } }
          }
        },
        plugins: [labelPlugin]
      });
    });
    CH.set(host, charts);
  }

  // 연간: 최근 4분기 합 + 연간 현금흐름 / 분기: 분기 현금흐름(qcf.json)
  async function extraFor(host, keys, code) {
    const annual = /^\d{4}$/.test(keys[keys.length - 1] || '');
    const d = await rep(code);
    const out = { cf: {}, note: '' };
    if (annual) {
      const A = (d && d.annual) || {};
      keys.forEach(y => { const a = A[y]; if (!a) return; const r = {};
        if (a.ocf != null) r.ocf = a.ocf; if (a.capex != null) r.capex = a.capex;
        if (a.ocf != null && a.capex != null) r.fcf = a.ocf - a.capex;
        const dep = a.dep != null ? a.dep + (a.amort || 0) : null; if (dep != null) r.dep = dep;
        out.cf[y] = r; });
      const Q = (d && d.quarterly) || {}, qk = Object.keys(Q).filter(k => /^\d{4}Q[1-4]$/.test(k)).sort();
      const l4 = qk.slice(-4), p4 = qk.slice(-8, -4);
      const consec = ks => ks.length === 4 && ks.every((k, i) => !i || qn(k) === qn(ks[i - 1]) + 1);
      if (consec(l4) && qn(l4[3]) > qn(keys[keys.length - 1] + 'Q4')) {
        const sum = (ks, m) => { const v = ks.map(k => (Q[k] || {})[m]); return v.every(x => x != null) ? v.reduce((a, b) => a + b, 0) : null; };
        out.tkey = '__ttm'; out.ttm = {}; out.tprevV = {};
        ['rev', 'gp', 'op', 'ni'].forEach(m => { out.ttm[m] = sum(l4, m); out.tprevV[m] = consec(p4) ? sum(p4, m) : null; });
        // 현금흐름 TTM: 분기 현금흐름 자료가 있으면 4분기 합
        const qc = await qcf(); const C = qc && qc.companies && qc.companies[code];
        if (C) ['ocf', 'capex', 'dep'].forEach(m => { const v = l4.map(k => (C[k] || {})[m]); if (v.every(x => x != null)) out.ttm[m] = v.reduce((a, b) => a + b, 0); });
        if (out.ttm.ocf != null && out.ttm.capex != null) out.ttm.fcf = out.ttm.ocf - out.ttm.capex;
        out.note = `◆ 마지막 점 = 최근 4분기 합(${l4[0]}~${l4[3]}), 오른쪽 위 증감은 직전 4분기 합 대비. `;
      }
      out.note += '현금흐름: OpenDART 현금흐름표(연결 우선) · FCF = 영업현금흐름 − 유형자산 취득(CAPEX) · 감가상각비는 현금흐름표에 따로 적힌 회사만(무형자산상각 포함).';
    } else {
      const qc = await qcf(); const C = qc && qc.companies && qc.companies[code];
      if (C) keys.forEach(k => { const a = C[k]; if (!a) return; const r = {};
        ['ocf', 'capex', 'dep'].forEach(m => { if (a[m] != null) r[m] = a[m]; });
        if (a.ocf != null && a.capex != null) r.fcf = a.ocf - a.capex; out.cf[k] = r; });
      out.note = C ? '분기 현금흐름: OpenDART 분기·반기·사업보고서 누적값의 차이로 계산(연결 우선) · FCF = 영업현금흐름 − CAPEX.' : '분기 현금흐름은 자동 수집이 끝나면 여기에 함께 그려져요(매일 OpenDART 수집).';
    }
    return out;
  }

  function render(host, keys, get, o) {
    if (!host || !window.Chart) return;
    o = o || {};
    style();
    draw(host, keys, get, o, null);
    const sel = document.getElementById('co-select'), code = sel && sel.value;
    if (!code || !keys.length) return;
    const tok = (host.__mlTok = (host.__mlTok || 0) + 1);
    extraFor(host, keys, code).then(ex => { if (host.__mlTok !== tok || !ex) return; draw(host, keys, get, o, ex); }).catch(() => {});
  }
  window.MetricLines = { render };
})();
