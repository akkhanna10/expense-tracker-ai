export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

export function fmtMoney(value) {
  const n = Number(value) || 0;
  return Math.abs(n).toLocaleString('en-US', { style: 'currency', currency: 'USD' });
}

export function compactMoney(value) {
  const n = Number(value) || 0;
  const abs = Math.abs(n);
  if (abs >= 1e6) return `$${fmtMoney(n / 1e6).replace('$', '')}M`;
  if (abs >= 1e3) return `$${fmtMoney(n / 1e3).replace('$', '')}k`;
  return fmtMoney(n);
}

export function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso.length === 10 ? iso + 'T00:00:00' : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function currentMonth() {
  return todayISO().slice(0, 7);
}

export function addMonths(ym, delta) {
  const [y, m] = ym.split('-').map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

export function monthLabel(ym) {
  if (!ym) return '';
  const [y, m] = ym.split('-').map(Number);
  if (!y || !m) return ym;
  return new Date(y, m - 1, 1).toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
}

export function monthBounds(ym) {
  const [y, m] = ym.split('-').map(Number);
  const lastDay = new Date(y, m, 0).getDate();
  return {
    start: `${ym}-01`,
    end: `${ym}-${String(lastDay).padStart(2, '0')}`,
  };
}

export function statusColor(status) {
  if (status === 'over') return 'var(--expense)';
  if (status === 'warning') return 'var(--warning)';
  return 'var(--income)';
}

export function insightList(items) {
  if (!items || !items.length) return '<p class="empty">No insights yet — start tracking transactions.</p>';
  const labels = { info: 'Info', warning: 'Warning', danger: 'Alert', positive: 'Great' };
  return `<ul class="insights">${items
    .map(
      (i) => `
      <li class="insight ${esc(i.severity)}">
        <span class="insight-badge">${labels[i.severity] || 'Info'}</span>
        <div>
          <div class="insight-title">${esc(i.title)}</div>
          <div class="insight-detail">${esc(i.detail)}</div>
        </div>
      </li>`,
    )
    .join('')}</ul>`;
}

let toastWrap = null;
export function toast(message, type = 'error') {
  if (!toastWrap) {
    toastWrap = document.createElement('div');
    toastWrap.className = 'toast-wrap';
    document.body.appendChild(toastWrap);
  }
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  t.textContent = message;
  toastWrap.appendChild(t);
  setTimeout(() => {
    t.classList.add('hide');
    setTimeout(() => t.remove(), 300);
  }, 3500);
}
