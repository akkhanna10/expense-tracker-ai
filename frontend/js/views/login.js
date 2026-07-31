import { api } from '../api.js';
import { setSession } from '../auth.js';
import { toast } from '../utils.js';

export function renderLogin(container) {
  let mode = 'login';

  const view = document.createElement('div');
  view.className = 'auth-wrap';
  view.innerHTML = `
    <div class="auth-card">
      <div class="auth-brand">¥</div>
      <h1 class="auth-title" id="a-title">Welcome back</h1>
      <p class="auth-sub" id="a-sub">Sign in to see your finances.</p>
      <form class="auth-form" id="a-form" novalidate>
        <div class="field" id="a-name" hidden>
          <label for="a-full">Full name (optional)</label>
          <input id="a-full" name="full_name" type="text" autocomplete="name" maxlength="255">
        </div>
        <div class="field">
          <label for="a-email">Email</label>
          <input id="a-email" name="email" type="email" required autocomplete="email">
        </div>
        <div class="field">
          <label for="a-pass">Password</label>
          <input id="a-pass" name="password" type="password" required minlength="8" autocomplete="current-password">
        </div>
        <div class="error-msg" id="a-error" hidden></div>
        <button class="btn btn-primary btn-block" type="submit" id="a-submit">Sign in</button>
      </form>
      <button class="switch-mode" id="a-switch" type="button">Don't have an account? <span>Sign up</span></button>
    </div>`;

  container.appendChild(view);

  const form = view.querySelector('#a-form');
  const title = view.querySelector('#a-title');
  const sub = view.querySelector('#a-sub');
  const nameField = view.querySelector('#a-name');
  const errorEl = view.querySelector('#a-error');
  const submitBtn = view.querySelector('#a-submit');
  const switchBtn = view.querySelector('#a-switch');
  const passInput = view.querySelector('#a-pass');

  function applyMode() {
    const isLogin = mode === 'login';
    title.textContent = isLogin ? 'Welcome back' : 'Create your account';
    sub.textContent = isLogin ? 'Sign in to see your finances.' : 'Set up your tracker in seconds.';
    nameField.hidden = isLogin;
    submitBtn.textContent = isLogin ? 'Sign in' : 'Create account';
    switchBtn.innerHTML = isLogin
      ? "Don't have an account? <span>Sign up</span>"
      : 'Already registered? <span>Sign in</span>';
    passInput.autocomplete = isLogin ? 'current-password' : 'new-password';
  }

  switchBtn.addEventListener('click', () => {
    mode = mode === 'login' ? 'register' : 'login';
    errorEl.hidden = true;
    applyMode();
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    errorEl.hidden = true;
    submitBtn.disabled = true;
    try {
      const isLogin = mode === 'login';
      const res = await api(isLogin ? '/auth/login' : '/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          email: fd.get('email').trim().toLowerCase(),
          password: fd.get('password'),
          full_name: fd.get('full_name')?.trim() || undefined,
        }),
      });
      setSession(res.access_token);
      const me = await api('/auth/me');
      setSession(res.access_token, me);
      toast(isLogin ? 'Welcome back!' : 'Account created', 'success');
      location.hash = '#/';
    } catch (err) {
      errorEl.textContent = err.message;
      errorEl.hidden = false;
    } finally {
      submitBtn.disabled = false;
    }
  });

  passInput.focus();
}
