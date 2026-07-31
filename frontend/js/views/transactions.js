import { api } from '../api.js';
import { esc, fmtMoney, fmtDate, todayISO, toast } from '../utils.js';

const state = { offset: 0, limit: 25, type: '', categoryId: '', start: '', end: '' };
let categories = [];

export async function renderTransactions(container) {
  container.innerHTML = `
    <div class="page-head">
      <div><h2>Transactions</h2><p class="muted">Record and manage your money in one place.</p></div>
      <div class="page-actions">
        <button class="btn" id="t-manage-cats">Categories</button>
        <button class="btn btn-primary" id="t-add">+ Add transaction</button>
      </div>
    </div>
    <div class="card">
      <div class="filters">
        <div class="field"><label>Type</label><select id="f-type"><option value="">All</option><option value="expense">Expense</option><option value="income">Income</option></select></div>
        <div class="field"><label>Category</label><select id="f-cat"></select></div>
        <div class="field"><label>From</label><input type="date" id="f-start"></div>
        <div class="field"><label>To</label><input type="date" id="f-end"></div>
        <button class="btn btn-sm" id="f-clear">Clear</button>
      </div>
      <div id="t-body"><div class="loading">Loading…</div></div>
    </div>
    <div id="modal-root"></div>`;

  try {
    categories = await api('/categories');
  } catch {
    categories = [];
  }
  const catSel = container.querySelector('#f-cat');
  catSel.innerHTML = `<option value="">All</option>${categories
    .map((c) => `<option value="${c.id}">${esc(c.name)}</option>`)
    .join('')}`;

  container.querySelector('#t-add').addEventListener('click', () => openTxModal(null));
  container.querySelector('#t-manage-cats').addEventListener('click', openCatModal);

  container.querySelector('#f-type').addEventListener('change', (e) => {
    state.type = e.target.value;
    state.offset = 0;
    loadTx();
  });
  catSel.addEventListener('change', (e) => {
    state.categoryId = e.target.value;
    state.offset = 0;
    loadTx();
  });
  container.querySelector('#f-start').addEventListener('change', (e) => {
    state.start = e.target.value;
    state.offset = 0;
    loadTx();
  });
  container.querySelector('#f-end').addEventListener('change', (e) => {
    state.end = e.target.value;
    state.offset = 0;
    loadTx();
  });
  container.querySelector('#f-clear').addEventListener('click', () => {
    state.type = '';
    state.categoryId = '';
    state.start = '';
    state.end = '';
    container.querySelector('#f-type').value = '';
    catSel.value = '';
    container.querySelector('#f-start').value = '';
    container.querySelector('#f-end').value = '';
    state.offset = 0;
    loadTx();
  });

  await loadTx();
}

async function loadTx() {
  const body = document.getElementById('t-body');
  if (!body) return;
  body.innerHTML = '<div class="loading">Loading…</div>';
  try {
    const params = new URLSearchParams({ limit: state.limit, offset: state.offset });
    if (state.type) params.set('type', state.type);
    if (state.categoryId) params.set('category_id', state.categoryId);
    if (state.start) params.set('start_date', state.start);
    if (state.end) params.set('end_date', state.end);
    const data = await api(`/transactions?${params}`);
    renderTable(body, data);
  } catch (err) {
    body.innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
  }
}

function renderTable(body, data) {
  const page = Math.floor(data.offset / data.limit) + 1;
  const pages = Math.max(1, Math.ceil(data.total / data.limit));
  const rows = data.items
    .map(
      (t) => `
      <tr>
        <td>${fmtDate(t.occurred_on)}</td>
        <td><span class="badge ${t.type === 'expense' ? 'badge-expense' : 'badge-income'}">${t.type === 'expense' ? 'Exp' : 'Inc'}</span> ${esc(t.category_name || '—')}</td>
        <td>${esc(t.description || '—')}</td>
        <td class="amt ${t.type === 'expense' ? 'neg' : 'pos'}">${t.type === 'expense' ? '−' : '+'}${fmtMoney(t.amount)}</td>
        <td class="actions">
          <button class="icon-btn" data-act="edit" data-id="${t.id}" title="Edit">✎</button>
          <button class="icon-btn danger" data-act="del" data-id="${t.id}" title="Delete">🗑</button>
        </td>
      </tr>`,
    )
    .join('');

  body.innerHTML = `
    ${data.items.length ? `
      <div class="table-wrap"><table class="table">
        <thead><tr><th>Date</th><th>Category</th><th>Description</th><th class="num">Amount</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>`
      : '<p class="empty">No transactions found. Add your first one.</p>'}
    <div class="pager">
      <button class="btn btn-sm" id="t-prev" ${state.offset === 0 ? 'disabled' : ''}>← Prev</button>
      <span class="page-info">Page ${page} of ${pages} · ${data.total} total</span>
      <button class="btn btn-sm" id="t-next" ${state.offset + data.limit >= data.total ? 'disabled' : ''}>Next →</button>
    </div>`;

  body.querySelector('#t-prev')?.addEventListener('click', () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadTx();
  });
  body.querySelector('#t-next')?.addEventListener('click', () => {
    state.offset += state.limit;
    loadTx();
  });

  body.querySelectorAll('[data-act]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = Number(btn.dataset.id);
      const tx = data.items.find((x) => x.id === id);
      if (btn.dataset.act === 'edit') {
        openTxModal(tx);
      } else if (confirm('Delete this transaction?')) {
        try {
          await api(`/transactions/${id}`, { method: 'DELETE' });
          toast('Transaction deleted', 'success');
          loadTx();
        } catch (err) {
          toast(err.message);
        }
      }
    });
  });
}

function openTxModal(tx) {
  const isEdit = !!tx;
  const type = tx?.type || 'expense';
  const catOptions = categories.filter((c) => c.type === type);
  const root = document.getElementById('modal-root');
  if (!root) return;
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal">
        <div class="modal-head"><h3>${isEdit ? 'Edit transaction' : 'Add transaction'}</h3><button class="modal-x" id="m-close">✕</button></div>
        <form id="m-form">
          <div class="field-row">
            <div class="field"><label>Type</label><select name="type"><option value="expense" ${type === 'expense' ? 'selected' : ''}>Expense</option><option value="income" ${type === 'income' ? 'selected' : ''}>Income</option></select></div>
            <div class="field"><label>Amount</label><input name="amount" type="number" step="0.01" min="0.01" value="${tx ? tx.amount : ''}" required></div>
          </div>
          <div class="field"><label>Category</label><select name="category_id" required><option value="">Choose…</option>${catOptions.map((c) => `<option value="${c.id}" ${tx?.category_id === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></div>
          <div class="field"><label>Date</label><input name="occurred_on" type="date" value="${tx ? tx.occurred_on : todayISO()}" required></div>
          <div class="field"><label>Description</label><input name="description" maxlength="255" value="${tx ? esc(tx.description || '') : ''}" placeholder="Optional"></div>
          <div class="error-msg" id="m-error" hidden></div>
          <div class="modal-foot">
            <button type="button" class="btn" id="m-cancel">Cancel</button>
            <button type="submit" class="btn btn-primary">${isEdit ? 'Save changes' : 'Add transaction'}</button>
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

  const typeSel = modal.querySelector('[name=type]');
  typeSel.addEventListener('change', () => {
    const opts = categories.filter((c) => c.type === typeSel.value);
    modal.querySelector('[name=category_id]').innerHTML =
      `<option value="">Choose…</option>` +
      opts.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
  });

  modal.querySelector('#m-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {
      type: fd.get('type'),
      amount: Number(fd.get('amount')),
      category_id: Number(fd.get('category_id')),
      occurred_on: fd.get('occurred_on'),
      description: fd.get('description').trim() || null,
    };
    const errEl = modal.querySelector('#m-error');
    const submitBtn = e.target.querySelector('button[type=submit]');
    submitBtn.disabled = true;
    try {
      if (isEdit) await api(`/transactions/${tx.id}`, { method: 'PATCH', body: JSON.stringify(body) });
      else await api('/transactions', { method: 'POST', body: JSON.stringify(body) });
      toast(isEdit ? 'Transaction updated' : 'Transaction added', 'success');
      close();
      loadTx();
    } catch (err) {
      errEl.textContent = err.message;
      errEl.hidden = false;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

function openCatModal() {
  const root = document.getElementById('modal-root');
  if (!root) return;
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal">
        <div class="modal-head"><h3>Categories</h3><button class="modal-x" id="c-close">✕</button></div>
        <form id="c-form" class="filters">
          <div class="field" style="flex:1"><label>Name</label><input name="name" maxlength="50" required></div>
          <div class="field"><label>Type</label><select name="type"><option value="expense">Expense</option><option value="income">Income</option></select></div>
          <div class="field" style="flex:1"><label>Icon (emoji)</label><input name="icon" maxlength="50" placeholder="🍕"></div>
          <button class="btn btn-primary" type="submit">Add</button>
        </form>
        <div class="cat-list">
          ${categories.map((c) => `<div class="cat-row"><span class="cat-name"><span>${esc(c.icon || '📁')}</span>${esc(c.name)}</span><span class="badge ${c.type === 'expense' ? 'badge-expense' : 'badge-income'}">${c.type}</span></div>`).join('')}
        </div>
      </div>
    </div>`;

  const modal = root.firstElementChild;
  modal.querySelector('#c-close').onclick = () => {
    root.innerHTML = '';
  };
  modal.addEventListener('click', (e) => {
    if (e.target === modal) root.innerHTML = '';
  });

  modal.querySelector('#c-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api('/categories', {
        method: 'POST',
        body: JSON.stringify({ name: fd.get('name').trim(), type: fd.get('type'), icon: fd.get('icon').trim() || null }),
      });
      categories = await api('/categories');
      toast('Category added', 'success');
      openCatModal();
    } catch (err) {
      toast(err.message);
    }
  });
}
