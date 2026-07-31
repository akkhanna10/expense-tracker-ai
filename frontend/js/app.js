import { getToken, getUser, clearSession } from './auth.js';
import { esc } from './utils.js';
import { renderLogin } from './views/login.js';
import { renderDashboard } from './views/dashboard.js';
import { renderTransactions } from './views/transactions.js';
import { renderBudgets } from './views/budgets.js';
import { renderAnalytics } from './views/analytics.js';
import { renderAssistant } from './views/assistant.js';

const ICONS = {
  dashboard: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
  transactions: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7h13M13 3l4 4-4 4M4 17h13M13 13l4 4-4 4"/></svg>',
  budgets: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/></svg>',
  analytics: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
  assistant: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z"/></svg>',
};

const NAV = [
  { path: '/', label: 'Dashboard', icon: ICONS.dashboard },
  { path: '/transactions', label: 'Transactions', icon: ICONS.transactions },
  { path: '/budgets', label: 'Budgets', icon: ICONS.budgets },
  { path: '/analytics', label: 'Analytics', icon: ICONS.analytics },
  { path: '/assistant', label: 'Assistant', icon: ICONS.assistant },
];

const routes = {
  '/': renderDashboard,
  '/transactions': renderTransactions,
  '/budgets': renderBudgets,
  '/analytics': renderAnalytics,
  '/assistant': renderAssistant,
};

function currentPath() {
  return (location.hash.replace(/^#/, '') || '/').split('?')[0];
}

function renderShell() {
  const app = document.getElementById('app');
  const user = getUser() || {};
  const path = currentPath();
  app.innerHTML = `
  <aside class="sidebar">
    <div class="brand"><span class="brand-mark">¥</span><span class="brand-text">Expense Tracker</span></div>
    <nav class="nav">
      ${NAV.map((n) => `<a class="nav-link ${path === n.path ? 'active' : ''}" href="#${n.path}">${n.icon}<span>${n.label}</span></a>`).join('')}
    </nav>
    <div class="sidebar-foot">
      <div class="user">
        <div class="avatar">${esc((user.email || '?')[0].toUpperCase())}</div>
        <div class="user-meta">
          <div class="user-name">${esc(user.full_name || '')}</div>
          <div class="user-email">${esc(user.email || '')}</div>
        </div>
      </div>
      <button class="btn btn-ghost btn-sm logout">Sign out</button>
    </div>
  </aside>
  <main class="main"><div id="view" class="view"></div></main>`;
  app.querySelector('.logout').onclick = () => {
    clearSession();
    route();
  };
}

function navigate() {
  const viewEl = document.getElementById('view');
  const path = currentPath();
  const render = routes[path] || routes['/'];
  if (!routes[path]) {
    location.hash = '#/';
    return;
  }
  if (viewEl) viewEl.innerHTML = '<div class="loading">Loading…</div>';
  render(viewEl).catch((err) => {
    if (viewEl) viewEl.innerHTML = `<div class="error-box">${esc(err.message || 'Something went wrong')}</div>`;
  });
}

export function route() {
  const app = document.getElementById('app');
  const path = currentPath();
  if (getToken()) {
    if (path === '/login') {
      location.hash = '#/';
      return;
    }
    renderShell();
    navigate();
  } else {
    if (path !== '/login') {
      location.hash = '#/login';
      return;
    }
    app.innerHTML = '';
    renderLogin(app);
  }
}

window.addEventListener('hashchange', route);
route();
