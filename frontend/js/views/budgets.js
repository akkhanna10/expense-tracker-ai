import { api } from '../api.js';
import { esc, fmtMoney, currentMonth, monthLabel, statusColor, toast } from '../utils.js';

const state = { month: currentMonth() };
let categories = [];

export async function renderBudgets(container) {
  container.innerHTML = `
    <div class="page-head">
      <div><h2>Budgets</h2><p class="muted">Set monthly limits and stay on track.</p></div>
      <div class="page-actions">
        <input type="month" class="month-input" id="b-month" value="${state.month}">
        <button class="btn btn-primary" id="b-add">+ New budget</button>
      </div>
    </div>
    <div id="b-body"><div class="loading">Loading…</div></div>
    <div id="modal-root"></div>`;

  container.querySelector('#b-month').addEventListener('change', (e) => {
    state.month = e.target.value;
    load();
  });
  container.querySelector('#b-add').addEventListener('click', () => openBudgetModal(null));
  await load();
}

async function load() {
  const body = document.getElementById('b-body');
  if (!body) return;
  body.innerHTML = '<div class="loading">Loading…</div>';
  try {
    const [status, budgets, cats] = await Promise.all([
      api(`/budgets/status?month=${state.month}`),
      api(`/budgets?month=${state.month}`),
      api('/categories'),
    ]);
    categories = cats;
    render(body, status, budgets);
  } catch (err) {
    body.innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
  }
}

function render(body, status, budgets) {
  const pct = status.total_percent_used;
  const totalColor = statusColor(pct >= 100 ? 'over' : pct >= 80 ? 'warning' : 'ok');
  body.innerHTML = `
    <div class="stack">
      <div class="card">
        <div class="card-head">
          <h3>Overall — ${monthLabel(state.month)}</h3>
          <span class="budget-status" style="color:${totalColor}">${pct}% used</span>
        </div>
        <div class="progress"><div class="progress-bar" style="width:${Math.min(100, pct)}%;background:${totalColor}"></div></div>
        <div class="progress-meta"><span>${fmtMoney(status.total_spent)} spent</span><span>${fmtMoney(status.total_limit)} limit</span></div>
        ${budgets.length === 0 ? '<p class="empty">No budgets set for this month.</p>' : ''}
      </div>
      <div class="grid grid-2">
        ${status.items.map((item) => renderItem(item)).join('')}
      </div>
    </div>`;

  body.querySelectorAll('[data-b-edit]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const item = status.items.find((i) => i.budget_id === Number(btn.dataset.bEdit));
      openBudgetModal(item);
    });
  });
  body.querySelectorAll('[data-b-del]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = Number(btn.dataset.bDel);
      if (!confirm('Delete this budget?')) return;
      try {
        await api(`/budgets/${id}`, { method: 'DELETE' });
        toast('Budget deleted', 'success');
        load();
      } catch (err) {
        toast(err.message);
      }
    });
  });
}

function renderItem(item) {
  const color = statusColor(item.status);
  return `
    <div class="card">
      <div class="budget-top">
        <div class="budget-name">${esc(item.category_name || 'Overall')}</div>
        <div class="budget-status" style="color:${color}">${item.status === 'over' ? 'Over budget' : item.status === 'warning' ? `${item.percent_used}% used` : 'On track'}</div>
      </div>
      <div class="progress"><div class="progress-bar" style="width:${Math.min(100, item.percent_used)}%;background:${color}"></div></div>
      <div class="progress-meta"><span>${fmtMoney(item.spent)} of ${fmtMoney(item.limit_amount)}</span><span>${item.percent_used}%</span></div>
      <div class="budget-actions">
        <button class="btn btn-sm" data-b-edit="${item.budget_id}">Edit</button>
        <button class="btn btn-sm btn-danger" data-b-del="${item.budget_id}">Delete</button>
      </div>
    </div>`;
}

function openBudgetModal(item) {
  const isEdit = !!item;
  const expenseCats = categories.filter((c) => c.type === 'expense');
  const root = document.getElementById('modal-root');
  if (!root) return;
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal">
        <div class="modal-head"><h3>${isEdit ? 'Edit budget' : 'New budget'}</h3><button class="modal-x" id="m-close">✕</button></div>
        <form id="m-form">
          <div class="field"><label>Month</label><input name="month" type="month" value="${state.month}" ${isEdit ? 'disabled' : 'required'}></div>
          <div class="field"><label>Category</label><select name="category_id" ${isEdit ? 'disabled' : ''}>
            <option value="">Overall</option>
            ${expenseCats.map((c) => `<option value="${c.id}" ${item && item.category_id === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}
          </select></div>
          <div class="field"><label>Limit amount</label><input name="limit_amount" type="number" step="0.01" min="0.01" value="${isEdit ? item.limit_amount : ''}" required></div>
          <div class="error-msg" id="m-error" hidden></div>
          <div class="modal-foot">
            <button type="button" class="btn" id="m-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">${isEdit ? 'Save' : 'Create budget'}</button>
          </div>
        </form>
      </div>
    </div>`;

  const modal = root.firstElementChild;
  const close = () => {
    root.innerHTML = '';
  };
  modal.querySelector('#m-close').onclick = close;
  modal.querySelector('#m-cancel').onclick = close;
  modal.addEventListener('click', (e) => {
    if (e.target === modal) close();
  });

  modal.querySelector('#m-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = isEdit
      ? { limit_amount: Number(fd.get('limit_amount')) }
      : {
          month: fd.get('month'),
          limit_amount: Number(fd.get('limit_amount')),
          ...(fd.get('category_id') ? { category_id: Number(fd.get('category_id')) } : {}),
        };
    const errEl = modal.querySelector('#m-error');
    const submitBtn = e.target.querySelector('button[type=submit]');
    submitBtn.disabled = true;
    try {
      if (isEdit) await api(`/budgets/${item.budget_id}`, { method: 'PATCH', body: JSON.stringify(body) });
      else await api('/budgets', { method: 'POST', body: JSON.stringify(body) });
      toast(isEdit ? 'Budget updated' : 'Budget created', 'success');
      close();
      load();
    } catch (err) {
      errEl.textContent = err.message;
      errEl.hidden = false;
    } finally {
      submitBtn.disabled = false;
    }
  });
}
