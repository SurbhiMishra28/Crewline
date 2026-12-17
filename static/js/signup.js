(async function () {
  const $ = id => document.getElementById(id);
  const err = $('err'), go = $('go'), f = $('f');
  try { const r = await fetch('/api/session', { credentials: 'same-origin' }); if (r.ok) return location.replace('/app.html'); } catch (e) {}
  try {
    const h = await (await fetch('/api/health')).json();
    if (h.signup === false) { err.textContent = 'New signups are closed right now.'; go.disabled = true; }
  } catch (e) { err.textContent = 'Cannot reach the server.'; }
  $('eye').onclick = () => { const s = $('pw').type === 'password'; $('pw').type = s ? 'text' : 'password'; $('eye').textContent = s ? 'Hide' : 'Show'; $('eye').setAttribute('aria-pressed', s); };
  $('pw').addEventListener('keyup', e => { $('caps').textContent = e.getModifierState && e.getModifierState('CapsLock') ? 'Caps Lock is on.' : ''; });
  f.addEventListener('submit', async ev => {
    ev.preventDefault(); err.textContent = '';
    const email = $('email').value.trim(), pw = $('pw').value;
    if (!email || !pw) { err.textContent = 'Enter your email and a password.'; return; }
    if (pw.length < 8) { err.textContent = 'Use a password with at least 8 characters.'; return; }
    go.classList.add('loading'); go.disabled = true;
    try {
      const r = await fetch('/api/signup', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password: pw, company: $('company').value, name: $('name').value }) });
      const d = await r.json().catch(() => ({}));
      if (r.ok) return location.replace('/app.html');
      err.textContent = typeof d.detail === 'string' ? d.detail : 'Could not create the account.';
      go.disabled = false;
    } catch (e) { err.textContent = 'Cannot reach the server. Check your connection.'; go.disabled = false; }
    go.classList.remove('loading');
  });
})();
