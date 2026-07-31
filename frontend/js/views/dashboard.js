import { api } from '../api.js';
import { esc, fmtMoney, compactMoney, fmtDate, currentMonth, monthBounds, monthLabel, statusColor, insightList } from '../utils.js';

export async function renderDashboard(container) {
  container.innerHTML = `
    <div class="page-head">
      <div><h2>Dashboard</h2><p class="muted">Your money at a glance.</p></div>
      <div class="page-actions"><button class="btn btn-primary" id="d-add">+ Add transaction</button></div>
    </div>
    <div id="d-body" class="stack"><div class="loading">Loading…</div></div>`;

  container.querySelector('#d-add').addEventListener('click', () => {
    location.hash = '#/transactions';
  });

  const body = container.querySelector('#d-body');
  const ym = currentMonth();
  const { start, end } = monthBounds(ym);

  try {
    const [summary, budget, recent, insights] = await Promise.all([
      api(`/analytics/summary?start_date=${start}&end_date=${end}`),
      api(`/budgets/status?month=${ym}`),
      api('/transactions?limit=7'),
      api('/analytics/insights').catch(() => null),
    ]);
    render(body, { ym, start, end, summary, budget, recent, insights });
  } catch (err) {
    body.innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
  }
}

function render(body, d) {
  const { summary, budget, recent, insights, start, end, ym } = d;
  const pct = budget.total_percent_used;
  const totalColor = statusColor(pct >= 100 ? 'over' : pct >= 80 ? 'warning' : 'ok');

  body.innerHTML = `
    <section class="cards">
      <div class="card stat expense"><div class="stat-label">Expenses</div><div class="stat-value">${compactMoney(summary.total_expenses)}</div><div class="stat-sub">${fmtDate(start)} → ${fmtDate(end)}</div></div>
      <div class="card stat income"><div class="stat-label">Income</div><div class="stat-value">${compactMoney(summary.total_income)}</div><div class="stat-sub">${summary.transaction_count} transactions</div></div>
      <div class="card stat net"><div class="stat-label">Net savings</div><div class="stat-value">${compactMoney(summary.net_savings)}</div><div class="stat-sub">${summary.top_category ? `Top: ${esc(summary.top_category)}` : 'No spending yet'}</div></div>
      <div class="card stat avg"><div class="stat-label">Avg daily expense</div><div class="stat-value">${compactMoney(summary.avg_daily_expense)}</div><div class="stat-sub">${monthLabel(ym)}</div></div>
    </section>

    <section class="grid grid-2">
      <div class="card">
        <div class="card-head"><h3>Budget — ${monthLabel(ym)}</h3><a href="#/budgets">Manage</a></div>
        ${budget.items.length ? `
          <div class="budget-total" style="margin-bottom:6px">
            <div class="progress"><div class="progress-bar" style="width:${Math.min(100, pct)}%;background:${totalColor}"></div></div>
            <div class="progress-meta"><span>${fmtMoney(budget.total_spent)} of ${fmtMoney(budget.total_limit)}</span><span>${pct}%</span></div>
          </div>
          ${budget.items
            .slice(0, 4)
            .map((item) => {
              const c = statusColor(item.status);
              return `
              <div class="budget-item">
                <div class="budget-top"><span class="budget-name">${esc(item.category_name || 'Overall')}</span><span class="budget-amt">${fmtMoney(item.spent)} / ${fmtMoney(item.limit_amount)}</span></div>
                <div class="progress"><div class="progress-bar" style="width:${Math.min(100, item.percent_used)}%;background:${c}"></div></div>
              </div>`;
            })
            .join('')}`
          : '<p class="empty">No budgets for this month. <a href="#/budgets">Set one up</a>.</p>'}
      </div>

      <div class="card">
        <div class="card-head"><h3>Recent transactions</h3><a href="#/transactions">View all</a></div>
        ${recent.items.length ? `
          <div class="tx-mini">
            ${recent.items
              .map(
                (t) => `
              <div class="tx-mini-row">
                <div>
                  <div class="tx-mini-name">${esc(t.description || t.category_name || 'Transaction')}</div>
                  <div class="tx-mini-sub">${fmtDate(t.occurred_on)} · ${esc(t.category_name || '—')}</div>
                </div>
                <div class="tx-mini-amt ${t.type}">${t.type === 'expense' ? '−' : '+'}${fmtMoney(t.amount)}</div>
              </div>`,
              )
              .join('')}
          </div>`
          : '<p class="empty">No transactions yet.</p>'}
      </div>
    </section>

    <section class="card">
      <div class="card-head"><h3>Insights</h3><a href="#/analytics">Details</a></div>
      ${insightList(insights && insights.insights)}
    </section>`;
}
