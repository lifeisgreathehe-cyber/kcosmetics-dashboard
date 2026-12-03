/* 연간·분기 실적 꺾은선 — 매출액 · 매출총이익 · 영업이익 · 지배주주순이익을 지표마다 따로 그린다. 모든 산업 대시보드 공용.
   사용법: <script src="(상대경로)/shared/metriclines.js"></script> (Chart.js 4 먼저 로드)
     MetricLines.render(hostEl, keys, get, {niLabel, eok, colors:[매출,매출총이익,영업이익,순이익], prev:k=>전년 같은 기간 키, unit:'억원', height:450})
     keys: ['2016',...] 또는 ['2021Q4',...] (이미 원하는 개수로 잘라서 넘긴다: 연간 10년, 분기 20개)
     get(k) → {rev, gp, op, ni} (백만원) · eok(백만원) → 억원
   한 지표에 한 차트. 값이 하나도 없는 지표(금융업 매출총이익 등)는 그리지 않는다.
   세로는 기본 450px(기존 막대 차트 300px의 1.5배). 화면이 좁으면 한 줄에 하나씩. */
(function () {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const f0 = n => n == null ? '–' : Math.round(n).toLocaleString('ko-KR');
  const pct = r => r == null ? '' : `${r >= 0 ? '+' : ''}${r.toFixed(1)}%`;
  const yoy = (a, b) => a == null || b == null || b === 0 ? null : (a - b) / Math.abs(b) * 100;
  const CH = new WeakMap();   // host → Chart[]
  let styled = false;
  function style() {
    if (styled) return; styled = true;
    const s = document.createElement('style');
    s.textContent = `.ml-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 18px;margin-top:6px}
.ml-p{min-width:0;border:1px solid var(--line);border-radius:10px;padding:10px 12px 6px}
.ml-h{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.ml-h b{font-size:14px;color:var(--ink)}
.ml-h span{font-size:12px;color:var(--ink-3)}
.ml-h .ml-v{font:13px var(--font-mono,monospace);color:var(--ink-2)}
.ml-c{position:relative;margin-top:4px}
@media (max-width:760px){.ml-grid{grid-template-columns:minmax(0,1fr)}}`;
    document.head.appendChild(s);
  }

  function render(host, keys, get, o) {
    if (!host || !window.Chart) return;
    o = o || {};
    style();
    (CH.get(host) || []).forEach(c => c.destroy());
    const eok = o.eok || (x => x == null ? null : x / 100);
    const col = o.colors || [css('--s1'), css('--s3'), css('--s2'), css('--s7')];
    const H = o.height || 450, unit = o.unit || '억원';
    const M = [['rev', '매출액'], ['gp', '매출총이익'], ['op', '영업이익'], ['ni', o.niLabel || '지배주주순이익']];
    const val = (k, m) => { const x = (get(k) || {})[m]; return x == null ? null : eok(x); };
    const raw = (k, m) => k == null ? null : (get(k) || {})[m];
    const show = M.map((x, i) => [...x, col[i]]).filter(([m]) => keys.some(k => raw(k, m) != null));
    if (!keys.length || !show.length) { host.innerHTML = '<p class="sub">데이터 없음</p>'; CH.set(host, []); return; }
    const last = keys[keys.length - 1];
    host.innerHTML = `<div class="ml-grid">${show.map(([m, l]) => {
      const v = val(last, m), r = o.prev ? yoy(raw(last, m), raw(o.prev(last), m)) : null;
      return `<div class="ml-p"><div class="ml-h"><b>${l}</b><span>${last} <span class="ml-v">${f0(v)}${unit === '억원' ? '억' : ''}</span>${r != null ? ` <span class="${r > 0 ? 'up' : r < 0 ? 'down' : ''}">${pct(r)}</span>` : ''}</span></div>
        <div class="ml-c" style="height:${H}px"><canvas></canvas></div></div>`;
    }).join('')}</div>`;
    const cs = [...host.querySelectorAll('canvas')];
    const ink2 = css('--ink-2'), ink3 = css('--ink-3'), line = css('--line');
    const charts = show.map(([m, l, c], i) => {
      const data = keys.map(k => val(k, m));
      const neg = data.some(x => x != null && x < 0);
      return new Chart(cs[i], {
        type: 'line',
        data: { labels: keys, datasets: [{ label: l, data, borderColor: c, backgroundColor: c, borderWidth: 2.5,
          pointRadius: keys.length > 14 ? 2.5 : 3.5, pointHoverRadius: 6, tension: 0, spanGaps: true, fill: false }] },
        options: {
          responsive: true, maintainAspectRatio: false, animation: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { display: false },
            tooltip: { callbacks: { label: x => {
              const k = keys[x.dataIndex], r = o.prev ? yoy(raw(k, m), raw(o.prev(k), m)) : null;
              return `${l}: ${f0(x.raw)}${unit}${r != null ? ` (전년 대비 ${pct(r)})` : ''}`;
            } } }
          },
          scales: {
            x: { ticks: { color: ink3, maxRotation: 0, autoSkip: true, autoSkipPadding: 6, font: { size: 11 } }, grid: { display: false } },
            y: { beginAtZero: false, ticks: { color: ink3, callback: v => f0(v) },
              grid: { color: ctx => neg && ctx.tick.value === 0 ? ink2 : line }, border: { display: false } }
          }
        }
      });
    });
    CH.set(host, charts);
  }
  window.MetricLines = { render };
})();
