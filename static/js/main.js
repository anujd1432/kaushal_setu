// ── Utility Functions ─────────────────────────────────────────────

function showError(msg) {
  const el = document.getElementById('error-msg');
  if (el) { el.textContent = msg; el.style.display = 'block'; }
}

function showSuccess(msg) {
  const el = document.getElementById('success-msg');
  if (el) { el.textContent = msg; el.style.display = 'block'; }
}

function hideMessages() {
  const e = document.getElementById('error-msg');
  const s = document.getElementById('success-msg');
  if (e) e.style.display = 'none';
  if (s) s.style.display = 'none';
}

function togglePass(id) {
  const input = document.getElementById(id);
  input.type = input.type === 'password' ? 'text' : 'password';
}

function getToken() {
  return localStorage.getItem('token');
}

function getStudent() {
  const s = localStorage.getItem('student');
  return s ? JSON.parse(s) : null;
}

function logout() {
  localStorage.removeItem('token');
  localStorage.removeItem('student');
  window.location.href = '/login';
}

function requireAuth() {
  if (!getToken()) {
    window.location.href = '/login';
    return false;
  }
  return true;
}

async function apiFetch(url, options = {}) {
  const token = getToken();
  if (token) {
    options.headers = options.headers || {};
    options.headers['Authorization'] = `Bearer ${token}`;
  }
  const res = await fetch(url, options);
  if (res.status === 401) {
    logout();
    return null;
  }
  return res;
}