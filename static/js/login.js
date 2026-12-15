(async function () {
  const $ = id => document.getElementById(id);
  const err = $('err'), go = $('go'), f = $('f');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  // ----- message left by the dashboard when a session ended -----
  try { const n = sessionStorage.getItem('crewline_notice'); if (n) { $('notice').textContent = n; $('notice').hidden = false; sessionStorage.removeItem('crewline_notice'); } } catch (e) {}
  // ----- already signed in? -----
  try { const r = await fetch('/api/session', { credentials: 'same-origin' }); if (r.ok) return location.replace('/app.html'); } catch (e) {}
  try {
    const h = await (await fetch('/api/health')).json();
    if (h.totp_required) $('codeField').hidden = false;
    if (!h.login_configured) { err.textContent = 'Login is not set up yet. ' + (h.login_problem || '') + ' Fix your .env and restart the server.'; go.disabled = true; }
  } catch (e) { err.textContent = 'Cannot reach the server.'; }
  // ----- show/hide password, caps lock -----
  $('eye').onclick = () => { const s = $('pw').type === 'password'; $('pw').type = s ? 'text' : 'password'; $('eye').textContent = s ? 'Hide' : 'Show'; $('eye').setAttribute('aria-pressed', s); $('eye').setAttribute('aria-label', s ? 'Hide password' : 'Show password'); };
  $('pw').addEventListener('keyup', e => { $('caps').textContent = e.getModifierState && e.getModifierState('CapsLock') ? 'Caps Lock is on.' : ''; });
  // ----- submit -----
  let lockTimer;
  function fail(msg) { err.textContent = msg; f.classList.remove('shake'); void f.offsetWidth; if (!reduce) f.classList.add('shake'); }
  function lock(sec) {
    go.disabled = true; clearInterval(lockTimer);
    const end = Date.now() + sec * 1000;
    lockTimer = setInterval(() => {
      const left = Math.ceil((end - Date.now()) / 1000);
      if (left <= 0) { clearInterval(lockTimer); go.disabled = false; err.textContent = ''; $('goTxt').textContent = 'Sign in'; return; }
      $('goTxt').textContent = `Try again in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
    }, 500);
  }
  f.addEventListener('submit', async ev => {
    ev.preventDefault(); err.textContent = '';
    if (!$('email').value.trim() || !$('pw').value) return fail('Enter your email and password.');
    go.classList.add('loading'); go.disabled = true;
    try {
      const r = await fetch('/api/login', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: $('email').value, password: $('pw').value, code: $('code').value }) });
      const d = await r.json().catch(() => ({}));
      if (r.ok) return location.replace('/app.html');
      $('pw').value = ''; $('code').value = '';
      if (r.status === 429) { fail(d.detail); lock(parseInt(r.headers.get('Retry-After') || '60', 10)); }
      else { fail(typeof d.detail === 'string' ? d.detail : 'Sign-in failed.'); go.disabled = false; }
    } catch (e) { fail('Cannot reach the server. Check your connection.'); go.disabled = false; }
    go.classList.remove('loading');
  });

  // ----- drifting network on the art panel -----
  const cv = $('net'); if (!cv || getComputedStyle(cv.parentElement).display === 'none') return;
  const x = cv.getContext('2d'); if (!x) return; let W, H, pts = [];
  const size = () => { const r = cv.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2); W = cv.width = r.width * d; H = cv.height = r.height * d; x.setTransform(d, 0, 0, d, 0, 0); W /= d; H /= d; };
  size(); addEventListener('resize', size);
  for (let i = 0; i < 46; i++) pts.push({ x: Math.random() * W, y: Math.random() * H, vx: (Math.random() - .5) * .3, vy: (Math.random() - .5) * .3, r: Math.random() * 2 + 1.2, hot: i < 3 });
  let pulse = 0;
  (function draw() {
    x.clearRect(0, 0, W, H); pulse += .02;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i]; if (!reduce) { a.x += a.vx; a.y += a.vy; if (a.x < 0 || a.x > W) a.vx *= -1; if (a.y < 0 || a.y > H) a.vy *= -1; }
      for (let j = i + 1; j < pts.length; j++) {
        const b = pts[j], d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < 140) { x.strokeStyle = `rgba(111,163,150,${(1 - d / 140) * .55})`; x.lineWidth = 1; x.beginPath(); x.moveTo(a.x, a.y); x.lineTo(b.x, b.y); x.stroke(); }
      }
      x.fillStyle = a.hot ? '#F4B63F' : '#CFE0DB'; x.beginPath(); x.arc(a.x, a.y, a.hot ? 4 + Math.sin(pulse * 2 + i) * 1.2 : a.r, 0, 6.283); x.fill();
    }
    if (!reduce) requestAnimationFrame(draw);
  })();
})();
