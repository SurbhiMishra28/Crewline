// Landing page motion: 3D crew chart (Three.js from cdnjs, local copy as fallback), live message ticker, counters, scroll effects.
(function () {
  const $ = id => document.getElementById(id);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const stage = $('stage');

  // ---- header gets a surface once you scroll ----
  const head = $('head');
  const onScroll = () => {
    head.classList.toggle('scrolled', scrollY > 8);
    const fl = $('flow'); if (!fl) return;
    const r = fl.getBoundingClientRect(), p = Math.min(1, Math.max(0, (innerHeight * .7 - r.top) / r.height));
    fl.style.setProperty('--p', p.toFixed(3));
    [...fl.children].forEach((li, i) => li.classList.toggle('on', p >= (i + .4) / fl.children.length));
  };
  addEventListener('scroll', onScroll, { passive: true }); onScroll();

  // ---- stat counters ----
  document.querySelectorAll('[data-count]').forEach(el => {
    const to = +el.dataset.count; if (reduce || !('IntersectionObserver' in window) || to === 0) return;
    el.textContent = '0';
    new IntersectionObserver((es, io) => es.forEach(e => {
      if (!e.isIntersecting) return; io.disconnect();
      const t0 = performance.now();
      (function tick(t) { const k = Math.min(1, (t - t0) / 1100); el.textContent = Math.round(to * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(tick); })(t0);
    })).observe(el);
  });

  // ---- live company messages ----
  const LINES = [['Orchestrator', 'Marketing Manager', 'Brief sent for Brew & Bloom Cafe.'], ['Content Writer', 'Marketing Manager', 'Finished “Website copy”.'],
    ['Marketing Manager', 'Orchestrator', 'Review: approve. Add opening hours.'], ['Orchestrator', 'You', '“Website copy” is in your approval queue.'],
    ['You', 'Orchestrator', 'Approved. Start the frontend.'], ['Frontend Developer', 'Engineering Manager', 'Check passed: HTML, links, JS syntax.'],
    ['Backend Developer', 'Engineering Manager', 'Check failed. Fixing, attempt 2.'], ['Sales Executive', 'Sales Manager', '3 public listings found, drafts ready.']];
  const tk = $('ticker'); let n = 0;
  function say() {
    const [a, b, t] = LINES[n++ % LINES.length], d = document.createElement('div');
    d.className = 'tk'; d.innerHTML = '<b></b> to <b></b>: <span></span>';
    const bs = d.querySelectorAll('b'); bs[0].textContent = a; bs[1].textContent = b; d.querySelector('span').textContent = t;
    tk.appendChild(d);
    if (tk.children.length > 3) { const o = tk.firstElementChild; o.classList.add('out'); setTimeout(() => o.remove(), 450); }
  }
  say(); if (!reduce) setInterval(say, 2600); else { say(); say(); }

  // ---- 3D chart ----
  function loadThree(ok, bad) {
    if (window.THREE) return ok();
    const s = document.createElement('script');
    s.src = 'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js';
    s.onload = ok;
    s.onerror = () => { const l = document.createElement('script'); l.src = '/vendor/three.min.js'; l.onload = ok; l.onerror = bad; document.head.appendChild(l); };
    document.head.appendChild(s);
  }
  loadThree(build, () => stage.classList.add('nogl'));

  function build() {
    const canvas = $('gl'); let renderer;
    try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); } catch (e) { return stage.classList.add('nogl'); }
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(38, 1, .1, 100), group = new THREE.Group();
    camera.position.set(0, .6, 12.5); scene.add(group);
    const C = { exec: 0xF4B63F, sales: 0xE0A31F, marketing: 0xDA5F7E, engineering: 0x3A87AD, ai: 0x7B6BD0, orch: 0xEEF3F1 };
    const label = (text, size) => {
      const c = document.createElement('canvas'), x = c.getContext('2d'), f = size * 2, font = `600 ${f}px "Hanken Grotesk",system-ui,sans-serif`;
      x.font = font; const w = Math.ceil(x.measureText(text).width) + f, h = Math.ceil(f * 1.7); c.width = w; c.height = h; x.font = font;
      x.fillStyle = 'rgba(15,43,46,.92)'; x.beginPath(); if (x.roundRect) x.roundRect(0, 0, w, h, h / 2); else x.rect(0, 0, w, h); x.fill();
      x.fillStyle = '#EEF3F1'; x.textBaseline = 'middle'; x.fillText(text, f / 2, h / 2 + 2);
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthTest: false }));
      s.scale.set(w / h * size * .034, size * .034, 1); return s;
    };
    const nodes = {}, links = [], rings = [];
    const add = (key, text, pos, color, r, ls, parent) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 24, 16), new THREE.MeshStandardMaterial({ color, roughness: .4, metalness: .1, emissive: color, emissiveIntensity: .12 }));
      m.position.set(...pos); group.add(m);
      const ring = new THREE.Mesh(new THREE.RingGeometry(r * 1.25, r * 1.4, 32), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: .5, side: THREE.DoubleSide }));
      ring.position.copy(m.position); ring.userData = { ph: Math.random() * 6, r }; group.add(ring); rings.push(ring);
      const l = label(text, ls); l.position.set(pos[0], pos[1] - r - .42, pos[2]); l.renderOrder = 2; group.add(l);
      nodes[key] = m;
      if (parent) {
        group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([nodes[parent].position, m.position]), new THREE.LineBasicMaterial({ color: 0x6FA396, transparent: true, opacity: .7 })));
        links.push([nodes[parent].position, m.position]);
      }
    };
    add('ceo', 'You, the CEO', [0, 3.6, 0], C.exec, .5, 15);
    add('orch', 'Orchestrator', [0, 2.2, 0], C.orch, .38, 13, 'ceo');
    [['Sales Manager', C.sales, ['Sales Executive']], ['Marketing Manager', C.marketing, ['Content Writer', 'SEO Analyst', 'Keyword Research', 'On-Page SEO', 'Off-Page SEO', 'Technical SEO', 'SEO Specialist', 'Social Media']],
     ['Engineering Manager', C.engineering, ['Frontend Dev', 'Backend Dev', 'QA Engineer']], ['AI Team Lead', C.ai, ['AI Engineer']]].forEach(([m, col, kids], i) => {
      const a = i / 4 * Math.PI * 2 + .4, R = 2.6, mk = 'm' + i, step = kids.length > 1 ? Math.min(.42, 2.5 / (kids.length - 1)) : .42;
      add(mk, m, [Math.cos(a) * R, .5, Math.sin(a) * R], col, .3, 11, 'orch');
      kids.forEach((k, j) => { const aa = a + (j - (kids.length - 1) / 2) * step, RR = 4.2; add(mk + k, k, [Math.cos(aa) * RR, -1.9, Math.sin(aa) * RR], col, .2, 10, mk); });
    });
    // data pulses travelling along the reporting lines
    const pulses = [], pg = new THREE.SphereGeometry(.07, 10, 8), pm = new THREE.MeshBasicMaterial({ color: 0xF4B63F });
    const spawn = () => { const l = links[Math.floor(Math.random() * links.length)], up = Math.random() < .35, m = new THREE.Mesh(pg, pm); group.add(m); pulses.push({ m, a: up ? l[1] : l[0], b: up ? l[0] : l[1], t: 0 }); };
    // drifting dust
    const N = 90, pos = new Float32Array(N * 3); for (let i = 0; i < N * 3; i++) pos[i] = (Math.random() - .5) * 14;
    const dg = new THREE.BufferGeometry(); dg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const dust = new THREE.Points(dg, new THREE.PointsMaterial({ color: 0x6FA396, size: .04, transparent: true, opacity: .55 })); scene.add(dust);
    scene.add(new THREE.AmbientLight(0xffffff, .75)); const dl = new THREE.DirectionalLight(0xffffff, .9); dl.position.set(4, 6, 8); scene.add(dl);
    group.rotation.x = .12; group.rotation.y = .5;
    let mx = 0, my = 0, tx = 0, ty = 0;
    if (!reduce) addEventListener('pointermove', e => { mx = e.clientX / innerWidth - .5; my = e.clientY / innerHeight - .5; }, { passive: true });
    const size = () => { const w = stage.clientWidth, h = stage.clientHeight; renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); };
    new ResizeObserver(size).observe(stage); size();
    let on = true, last = performance.now(), sp = 0; new IntersectionObserver(e => on = e[0].isIntersecting).observe(stage);
    (function loop(t) {
      requestAnimationFrame(loop); const dt = t - last; last = t;
      if (!on || document.hidden) return;
      if (!reduce) {
        group.rotation.y += dt * .00035; tx += (mx - tx) * .04; ty += (my - ty) * .04;
        camera.position.x = tx * 2.2; camera.position.y = .6 - ty * 1.6; camera.lookAt(0, .5, 0);
        dust.rotation.y += dt * .00006;
        sp += dt; if (sp > 380 && pulses.length < 14) { sp = 0; spawn(); }
        for (let i = pulses.length - 1; i >= 0; i--) { const p = pulses[i]; p.t += dt * .0009; p.m.position.lerpVectors(p.a, p.b, p.t); if (p.t >= 1) { group.remove(p.m); pulses.splice(i, 1); } }
        rings.forEach(r => { const k = 1 + Math.sin(t * .002 + r.userData.ph) * .12; r.scale.set(k, k, k); r.lookAt(camera.position); r.material.opacity = .35 + Math.sin(t * .002 + r.userData.ph) * .2; });
      }
      renderer.render(scene, camera);
    })(last);
  }
})();


// ---- Meet the crew: hover members (adapted from Skiper UI skiper6; plain JS port) ----
(function () {
  const grid = document.getElementById('hmGrid'); if (!grid) return;
  const line = document.getElementById('hmLine'), sub = document.getElementById('hmSub'), live = document.getElementById('hmLive'), cf = document.getElementById('cf'), sec = document.getElementById('crew');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches, fine = matchMedia('(pointer: fine)').matches;
  const DEFAULT = 'Meet the crew';
  const D = { sales: ['#E0A31F', '#7A5600'], marketing: ['#DA5F7E', '#7A2540'], engineering: ['#3A87AD', '#173F55'], ai: ['#7B6BD0', '#32286E'], exec: ['#F4B63F', '#7A5600'] };
  const CREW = [['Orchestrator', 'Runs the company for you', 'exec'], ['Sales Manager', 'Leads sales', 'sales'], ['Sales Executive', 'Finds leads, drafts outreach', 'sales'],
    ['Marketing Manager', 'Leads marketing', 'marketing'], ['Content Writer', 'Writes the website copy', 'marketing'],
    ['SEO Analyst', 'SEO audit, strategy and KPIs', 'marketing'], ['Keyword Researcher', 'Keyword plan mapped to pages', 'marketing'], ['On-Page SEO Specialist', 'Titles, meta, headings and schema', 'marketing'], ['Off-Page SEO Specialist', 'Citations, reviews and links plan', 'marketing'], ['Technical SEO Specialist', 'Crawl, speed, index and sitemap', 'marketing'], ['SEO Specialist', 'Google Business Profile and DP kits', 'marketing'], ['Social Media Manager', 'Launch posts and calendar', 'marketing'],
    ['Engineering Manager', 'Leads engineering', 'engineering'], ['Frontend Developer', 'Builds the website', 'engineering'], ['Backend Developer', 'Builds the API', 'engineering'], ['QA Engineer', 'Tests and reports', 'engineering'],
    ['AI Team Lead', 'Leads AI work', 'ai'], ['AI Engineer', 'Builds the FAQ assistant', 'ai']];
  const avatar = (name, dept) => {
    const [a, b] = D[dept], ini = name.split(' ').map(w => w[0]).slice(0, 2).join('');
    return `<svg viewBox="0 0 100 140" aria-hidden="true"><defs><linearGradient id="g${ini}${dept}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs>
      <rect width="100" height="140" fill="url(#g${ini}${dept})"/><circle cx="50" cy="56" r="40" fill="none" stroke="rgba(255,255,255,.28)" stroke-width="2"/><circle cx="50" cy="56" r="24" fill="none" stroke="rgba(255,255,255,.28)" stroke-width="2"/>
      <circle cx="50" cy="56" r="7" fill="rgba(255,255,255,.9)"/><text x="50" y="124" text-anchor="middle" font-family="Bricolage Grotesque,system-ui,sans-serif" font-weight="700" font-size="30" fill="#fff">${ini}</text></svg>`;
  };
  grid.innerHTML = CREW.map((c, i) => `<li data-i="${i}"><button type="button" aria-label="${c[0]}, ${c[1]}"><span class="av">${avatar(c[0], c[2])}</span></button></li>`).join('');

  // rolling text: letters slide up in, previous letters slide up out
  function roll(text, hot) {
    const old = line.cloneNode(false); old.removeAttribute('id');
    const prev = [...line.children]; line.textContent = '';
    if (prev.length && !reduce) { old.className = 'hm-line out' + (line.classList.contains('hot') ? ' hot' : ''); prev.forEach(p => old.appendChild(p)); line.parentNode.insertBefore(old, line); setTimeout(() => old.remove(), 500); }
    line.classList.toggle('hot', !!hot);
    [...text].forEach((ch, i) => { const s = document.createElement('span'); s.className = 'ch'; s.style.setProperty('--i', i); s.textContent = ch; line.appendChild(s); });
  }
  let cur = -1;
  function select(i) {
    if (i === cur) return; cur = i;
    grid.querySelectorAll('li').forEach((li, k) => li.classList.toggle('on', k === i)); grid.classList.toggle('has-on', i >= 0);
    if (i < 0) { roll(DEFAULT, false); sub.textContent = ''; cf.classList.remove('big'); cf.textContent = ''; live.textContent = ''; return; }
    roll(CREW[i][0], true); sub.textContent = CREW[i][1]; live.textContent = CREW[i][0] + ', ' + CREW[i][1];
    cf.textContent = CREW[i][2] === 'exec' ? 'CEO’s right hand' : CREW[i][2];
  }
  roll(DEFAULT, false);
  grid.addEventListener('pointerover', e => { const li = e.target.closest('li'); if (li) select(+li.dataset.i); });
  grid.addEventListener('pointerleave', () => { if (fine) select(-1); });
  grid.addEventListener('focusin', e => { const li = e.target.closest('li'); if (li) select(+li.dataset.i); });
  grid.addEventListener('focusout', () => select(-1));
  grid.addEventListener('click', e => { const li = e.target.closest('li'); if (li) select(+li.dataset.i); });

  // cursor follower (mouse only)
  if (fine && !reduce) {
    let x = 0, y = 0, tx = 0, ty = 0, on = false, raf;
    const tick = () => { x += (tx - x) * .18; y += (ty - y) * .18; cf.style.transform = `translate3d(${x}px,${y}px,0) scale(${cur >= 0 ? 1 : .22})`; raf = requestAnimationFrame(tick); };
    sec.addEventListener('pointerenter', () => { on = true; cf.classList.add('show'); if (!raf) tick(); });
    sec.addEventListener('pointermove', e => { tx = e.clientX; ty = e.clientY; if (!on) { x = tx; y = ty; } });
    sec.addEventListener('pointerleave', () => { on = false; cf.classList.remove('show'); cancelAnimationFrame(raf); raf = 0; });
  }
})();


// ---- signed-in users: show Dashboard and Sign out in the header ----
(function () {
  var dash = document.getElementById('navDash'), out = document.getElementById('navOut');
  var signIn = document.getElementById('navIn'), start = document.getElementById('navStart');
  if (!dash || !out || !signIn || !start) return;
  fetch('/api/session', { credentials: 'same-origin' }).then(function (r) {
    if (!r.ok) return;
    [signIn, start].forEach(function (el) { el.hidden = true; });
    [dash, out].forEach(function (el) { el.hidden = false; });
  }).catch(function () {});
  out.addEventListener('click', async function () {
    out.disabled = true;
    var c = ((document.cookie.split('; ').find(function (r) { return r.startsWith('crewline_csrf='); }) || '').split('=')[1]) || '';
    try {
      await fetch('/api/logout', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRF-Token': c } });
    } catch (e) {}
    location.reload();
  });
})();


// ---- landing navbar: mobile hamburger menu ----
(function () {
  var nav = document.getElementById('siteNav'), btn = document.getElementById('navBurger');
  if (!nav || !btn) return;
  function set(open) {
    nav.classList.toggle('open', open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  }
  btn.addEventListener('click', function (e) { e.stopPropagation(); set(!nav.classList.contains('open')); });
  nav.addEventListener('click', function (e) { if (e.target.closest('a')) set(false); });
  document.addEventListener('click', function (e) {
    if (nav.classList.contains('open') && !nav.contains(e.target) && !btn.contains(e.target)) set(false);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') set(false); });
  addEventListener('resize', function () { if (innerWidth >= 720) set(false); });
})();
