import { api } from '../api.js';
import { PALETTE, donutSvg, groupedBarsSvg, forecastSvg } from '../charts.js';
import { esc, fmtMoney, compactMoney, currentMonth, monthBounds, monthLabel, insightList } from '../utils.js';

export async function renderAnalytics(container) {
  container.innerHTML = `
    <div class="page-head">
      <div><h2>Analytics</h2><p class="muted">Understand where your money goes.</p></div>
    </div>
    <div id="a-body"><div class="loading">Loading…</div></div>`;

  const body = container.querySelector('#a-body');
  const ym = currentMonth();
  const { start, end } = monthBounds(ym);

  try {
    const [cats, trends, insights, forecast] = await Promise.all([
      api(`/analytics/categories?start_date=${start}&end_date=${end}`),
      api('/analytics/trends?months=6'),
      api('/analytics/insights').catch(() => null),
      api('/predict/expenses?months=3').catch(() => null),
    ]);
    render(body, cats, trends, insights, forecast);
  } catch (err) {
    body.innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
  }
}

function render(body, cats, trends, insights, forecast) {
  const expenses = cats
    .filter((c) => c.type === 'expense')
    .sort((a, b) => b.amount - a.amount);
  const donutItems = expenses.map((c, i) => ({
    label: c.category_name,
    value: c.amount,
    color: PALETTE[i % PALETTE.length],
  }));
  const total = donutItems.reduce((s, i) => s + i.value, 0);

  const trendGroups = trends.map((t) => ({
    label: monthLabel(t.period),
    a: t.expenses,
    b: t.income,
  }));

  const fPoints = (forecast?.points || []).map((p) => ({
    label: monthLabel(p.month),
    mean: p.mean,
    lower: p.lower,
    upper: p.upper,
  }));

  body.innerHTML = `
    <div class="stack">
      <div class="grid grid-2">
        <div class="card">
          <div class="card-head"><h3>By category · ${monthLabel(currentMonth())}</h3></div>
          <div class="donut-wrap">${donutSvg(donutItems, { centerText: compactMoney(total) })}</div>
          <div class="legend">
            ${donutItems.map((it) => `
              <div class="legend-item">
                <span class="legend-color" style="background:${it.color}"></span>
                <span class="legend-name">${esc(it.label)}</span>
                <span class="legend-amt">${fmtMoney(it.value)}</span>
                <span class="legend-pct">${total ? Math.round((it.value / total) * 100) : 0}%</span>
              </div>`).join('') || '<p class="empty">No expenses yet this month.</p>'}
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>Monthly trend</h3></div>
          <div class="legend-inline">
            <span><span class="legend-dot" style="background:#6366f1"></span>Expenses</span>
            <span><span class="legend-dot" style="background:#10b981"></span>Income</span>
          </div>
          ${groupedBarsSvg(trendGroups)}
        </div>

        <div class="card">
          <div class="card-head">
            <h3>Forecast — next ${fPoints.length || '3'} months</h3>
            ${forecast?.model_used ? `<span class="chip">${esc(forecast.model_used)}</span>` : ''}
          </div>
          ${forecast?.message ? `<p class="muted">${esc(forecast.message)}</p>` : ''}
          ${forecastSvg(fPoints)}
        </div>

        <div class="card">
          <div class="card-head"><h3>Insights</h3></div>
          ${insightList(insights && insights.insights)}
        </div>
      </div>
    </div>`;
}
