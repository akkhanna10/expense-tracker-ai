import { api } from '../api.js';
import { esc } from '../utils.js';

const messages = [];
let thinking = false;

export async function renderAssistant(container) {
  container.innerHTML = `
    <div class="page-head">
      <div><h2>Assistant</h2><p class="muted">Ask about your spending in plain language.</p></div>
    </div>
    <div class="card chat-card">
      <div class="chat-log" id="chat-log"></div>
      <form class="chat-form" id="chat-form">
        <input id="chat-input" placeholder="e.g. How much did I spend on food this month?" maxlength="2000" autocomplete="off">
        <button class="btn btn-primary" type="submit">Send</button>
      </form>
    </div>`;

  renderLog();

  const form = container.querySelector('#chat-form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = container.querySelector('#chat-input');
    const text = input.value.trim();
    if (!text || thinking) return;
    input.value = '';
    messages.push({ role: 'user', text });
    renderLog();

    thinking = true;
    input.disabled = true;
    const sendBtn = form.querySelector('button[type=submit]');
    sendBtn.disabled = true;
    try {
      const res = await api('/chat', { method: 'POST', body: JSON.stringify({ message: text }) });
      messages.push({ role: 'assistant', text: res.reply, source: res.source });
    } catch (err) {
      messages.push({ role: 'assistant', text: err.message, source: 'error' });
    } finally {
      thinking = false;
      input.disabled = false;
      sendBtn.disabled = false;
      input.focus();
    }
    renderLog();
  });
}

function renderLog() {
  const log = document.getElementById('chat-log');
  if (!log) return;
  if (!messages.length) {
    messages.push({
      role: 'assistant',
      text: 'Hi! I can answer questions about your spending, budgets, and habits. Try asking something like "How much did I spend this month?"',
    });
  }
  const sourceLabels = { llm: 'AI', rules: 'Local', error: 'Error' };
  log.innerHTML = messages
    .map(
      (m) => `
    <div class="chat-bubble ${m.role}">${esc(m.text)}
      ${m.source ? `<div class="chat-src">${sourceLabels[m.source] || ''}</div>` : ''}
    </div>`,
    )
    .join('');
  log.scrollTop = log.scrollHeight;
}
