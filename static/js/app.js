(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cookie = n => ((document.cookie.split('; ').find(r => r.startsWith(n + '=')) || '').split('=')[1]) || '';
  const DEPT = { exec: 'var(--exec)', sales: 'var(--sales)', marketing: 'var(--marketing)', engineering: 'var(--engineering)', ai: 'var(--ai)' };
  const STATUS = { queued: 'Queued', planning: 'Planning', active: 'In progress', awaiting_payment: 'Awaiting payment', completed: 'Delivered', paused_cap: 'Paused: cap reached', error: 'Error' };
  const EXAMPLES = [
    ['Cafe with menu and booking', 'Brew & Bloom Cafe', 'A cafe website with a menu page, opening hours, a gallery and a table booking form. Warm, local feel. Mobile first.', 'cafe'],
    ['Dental clinic', 'BrightSmile Dental', 'A dental clinic website with services, doctor profiles, patient reviews and an appointment request form. Calm and trustworthy.', 'dental clinic'],
    ['Gym landing page', 'IronYard Fitness', 'A landing page for a neighbourhood gym: classes, trainers, membership plans and a free-trial sign-up form.', 'gym'],
    ['Boutique catalogue', 'Saanvi Boutique', 'An online catalogue for a small clothing boutique with categories, product pages and an enquiry button on WhatsApp.', 'boutique']];
  let state = null, sig = {}, idleMin = 30, lastActive = Date.now(), warned = false;
  const seen = new Set(), F = k => seen.has(k) ? '' : (seen.add(k), ' fresh');

  // ---------- talking to the server ----------
  function leave(msg) { try { sessionStorage.setItem('crewline_notice', msg || 'Please sign in again.'); } catch (e) {} location.replace('/login.html'); }
  async function api(path, opts = {}) {
    const m = opts.method || 'GET', h = { 'Content-Type': 'application/json' };
    if (m !== 'GET') h['X-CSRF-Token'] = cookie('crewline_csrf');   // the session cookie itself is HttpOnly and unreadable from here
    const r = await fetch('/api' + path, { method: m, headers: h, credentials: 'same-origin', body: opts.body ? JSON.stringify(opts.body) : undefined });
    if (r.status === 401) { const e = await r.clone().json().catch(() => ({})); leave(e.detail); throw new Error('Session ended'); }
    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      throw new Error(typeof e.detail === 'string' ? e.detail : Array.isArray(e.detail) ? 'Please check the fields and try again.' : 'Request failed.');
    }
    return r;
  }
  const j = async (p, o) => (await api(p, o)).json();
  let tt;
  function toast(m) { const t = $('toast'); t.textContent = m; t.hidden = false; t.style.animation = 'none'; void t.offsetWidth; t.style.animation = ''; clearTimeout(tt); tt = setTimeout(() => t.hidden = true, 4200); }
  const ago = ts => { const s = Math.max(0, (Date.now() - (typeof ts === 'number' ? ts * 1000 : Date.parse(ts))) / 1000); return s < 60 ? 'just now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : s < 86400 ? Math.floor(s / 3600) + ' h ago' : Math.floor(s / 86400) + ' d ago'; };
  const name = k => k === 'ceo' ? 'You' : (state && state.agents.find(a => a.key === k) || {}).name || k;
  const paint = (key, data, el, fn) => { const s = JSON.stringify(data); if (sig[key] !== s) { sig[key] = s; el.innerHTML = fn(); } };
  function count(el, to) {
    const from = +el.dataset.v || 0; el.dataset.v = to; if (from === to || reduce) { el.textContent = to.toLocaleString(); return; }
    const t0 = performance.now();
    (function tick(t) { const k = Math.min(1, (t - t0) / 650); el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))).toLocaleString(); if (k < 1) requestAnimationFrame(tick); })(t0);
  }

  // ---------- views ----------
  function chart(s) {
    const li = (a, cls = '') => `<li class="n ${cls}" style="--c:${DEPT[a.dept]}"><span class="dot ${a.busy ? 'busy' : ''}"></span><span class="nm">${esc(a.name)}</span><span class="rl">${a.busy ? 'working' : 'idle'}</span></li>`;
    const by = k => s.agents.find(a => a.key === k);
    let h = `<ul>${li(by('ceo'))}<li><ul>${li(by('orchestrator'))}<li><ul>`;
    s.agents.filter(a => a.manager === 'orchestrator').forEach(m => { h += li(m) + '<li><ul class="mgr">' + s.agents.filter(a => a.manager === m.key).map(e => li(e)).join('') + '</ul></li>'; });
    return h + '</ul></li></ul></li></ul>';
  }
  function projects(s) {
    const q = (($('projSearch') && $('projSearch').value) || '').trim().toLowerCase();
    const list = q ? s.projects.filter(p => `${p.client} ${p.status} ${p.brief || ''}`.toLowerCase().includes(q)) : s.projects;
    if (!list.length) return q ? '<p class="empty">No projects match your search.</p>' : '<p class="empty">No projects yet. Fill in the form above or tap an example to start your first client.</p>';
    return list.map(p => {
      const pct = Math.round(p.done / p.total * 100), used = p.tokens_used || 0, cap = p.token_cap || 0;
      return `<button class="proj${F('p' + p.id)}" data-p="${p.id}"><span class="t"><span>${esc(p.client)}</span><span class="st ${p.status}">${STATUS[p.status] || p.status}</span></span>
        <span class="m">${p.status === 'completed' ? 'Delivered and paid' : p.status === 'awaiting_payment' ? 'Ready. Payment pending.' : p.current ? 'Now: ' + esc(p.current) : 'Waiting to start'} · ${p.done} of ${p.total} approved</span>
        <span class="bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Progress"><i style="width:${pct}%"></i></span>
        <span class="m">${used.toLocaleString()} of ${cap.toLocaleString()} tokens</span></button>`;
    }).join('');
  }
  const feed = s => s.messages.length ? s.messages.map(m => `<li class="${F('m' + m.id).trim()}"><b>${esc(name(m.sender))}</b> to <b>${esc(name(m.receiver))}</b><time>${ago(m.ts)}</time><br>${esc(m.text)}${m.client ? ` <span class="hint">(${esc(m.client)})</span>` : ''}</li>`).join('')
    : '<li class="hint">Messages between your agents will appear here.</li>';
  const list = a => a && a.length ? `<ul>${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
  function queue(s) {
    if (!s.approvals.length) return '<p class="empty">Nothing waiting. When an employee finishes and their manager has reviewed it, it appears here.</p>';
    return s.approvals.map(t => {
      const failed = t.status === 'error', checks = t.checks || {}, items = checks.items || [], ok = !!checks.ok, r = t.review;
      const summary = checks.summary || (failed ? 'not run (task failed)' : 'not run');
      const gateNote = failed ? 'This task hit an error. Reject it with feedback so the agent tries again.' : 'You can only reject this one. The agent will redo it with your feedback.';
      return `<article class="appr${ok ? '' : ' bad'}${F('a' + t.id + '-' + t.attempts + '-' + t.rejections + '-' + (t.status || ''))}" data-t="${t.id}">
        <div><h3>${esc(t.title)}</h3><p class="by">${esc(t.agent_name)} for ${esc(t.client)}${t.rejections ? ` · redone ${t.rejections}×` : ''}${t.attempts > 1 ? ` · auto-fixed ${t.attempts - 1}×` : ''}</p></div>
        <div class="gate ${ok ? '' : 'fail'}"><b class="${ok ? 'p' : 'f'}">Automated check: ${esc(summary)}</b>
          <ul>${items.map(i => `<li class="${i.status === 'fail' ? 'f' : ''}">${i.status === 'pass' ? 'Passed' : i.status === 'fail' ? 'Failed' : 'Skipped'}: ${esc(i.file)} (${esc(i.tool)}) ${esc(i.detail)}</li>`).join('')}</ul>
          ${ok ? '' : `<p style="margin-top:.4rem"><b>${gateNote}</b></p>`}</div>
        ${r ? `<div class="rev"><b>Manager review: <span class="v ${esc(r.verdict)}">${esc(r.verdict)}</span></b>
          ${r.strengths.length ? '<h4>Strengths</h4>' + list(r.strengths) : ''}${r.problems.length ? '<h4>Problems</h4>' + list(r.problems) : ''}${r.fix ? `<h4>Suggested fix</h4><p>${esc(r.fix)}</p>` : ''}</div>` : `<div class="rev hint">${failed ? 'The task failed before review. Open the action log for details.' : 'The Orchestrator wrote this one directly.'}</div>`}
        <details data-out="${t.id}"><summary>Read the work</summary><pre class="out">Loading…</pre></details>
        ${t.agent === 'frontend_dev' && t.status !== 'error' ? `<details><summary>Website preview</summary><img class="preview" loading="lazy" src="/api/tasks/${t.id}/screenshot" alt="Preview of the generated website"></details>` : ''}
        <div class="field"><label for="fb${t.id}">Feedback if you reject</label><textarea id="fb${t.id}" placeholder="What should change?"></textarea></div>
        <div class="acts"><button class="btn primary" data-approve="${t.id}" ${ok ? '' : 'disabled'}>Approve</button><button class="btn danger" data-reject="${t.id}">Reject with feedback</button></div></article>`;
    }).join('');
  }
  const telHref = p => 'tel:' + String(p || '').replace(/[^\d+]/g, '');
  const safeUrl = u => /^https?:\/\//i.test(u || '') ? u : '';
  function emails(s) {
    if (!s.emails.length) return '<p class="empty">Approved sales tasks put their email drafts here. Calls stay as scripts for you to make yourself.</p>';
    return s.emails.map(e => {
      const phone = e.phone || '', site = safeUrl(e.website), digits = phone.replace(/\D/g, ''), wa = digits.length >= 8 ? 'https://wa.me/' + digits : '';
      const where = e.lead_type ? `${esc(e.lead_type)}${e.lead_area ? ' in ' + esc(e.lead_area) : ''}` : '';
      return `<article class="appr${F('e' + e.id)}" data-e="${e.id}"><div><h3>${esc(e.subject)}</h3><p class="by">To ${esc(e.lead)} ${e.to_addr ? '(' + esc(e.to_addr) + ')' : '(no public email: use the phone number or their website)'} · ${esc(e.client || 'direct lead')}</p>
        <p class="by">${phone ? `Phone: <a href="${esc(telHref(phone))}">${esc(phone)}</a> · ` : ''}${site ? `<a href="${esc(site)}" target="_blank" rel="noopener">Website</a> · ` : ''}${where}</p></div>
      <details data-email="${e.id}"><summary>Read the draft</summary><pre class="out">Loading…</pre></details>
      ${e.call_script ? `<details><summary>Call script</summary><pre class="out">${esc(e.call_script)}</pre></details>` : ''}
      ${e.whatsapp_msg ? `<details><summary>WhatsApp message</summary><pre class="out">${esc(e.whatsapp_msg)}</pre></details>` : ''}
      ${e.to_addr ? '' : `<div class="field"><label for="to${e.id}">Recipient email</label><input id="to${e.id}" type="email" placeholder="name@business.com"></div><div class="acts"><button class="btn" data-set-to="${e.id}">Save email</button></div>`}
      <div class="acts"><button class="btn primary" data-send="${e.id}" ${e.to_addr ? '' : 'disabled'}>Approve and send</button><button class="btn" data-discard="${e.id}">Discard</button>${phone ? `<a class="btn" href="${esc(telHref(phone))}">Call this lead</a>` : ''}${wa ? `<a class="btn" href="${esc(wa + (e.whatsapp_msg ? '?text=' + encodeURIComponent(e.whatsapp_msg) : ''))}" target="_blank" rel="noopener">WhatsApp</a>` : ''}<button class="btn" data-lead-project="${e.id}" data-lead="${esc(e.lead)}" data-ltype="${esc(e.lead_type || '')}" data-larea="${esc(e.lead_area || '')}">Start project for this lead</button></div></article>`;
    }).join('');
  }
  function replies(s) {
    const r = s.replies || [];
    if (!r.length) return '<p class="empty">No replies yet. Click "Check replies" to look in your inbox for answers from leads.</p>';
    return r.map(x => `<article class="appr" style="border-left-color:var(--ok)"><div><h3>${esc(x.subject || '(no subject)')}</h3><p class="by">From ${esc(x.from_addr)} · ${esc((x.received_at || '').slice(0, 16).replace('T', ' '))}${x.lead_name ? ' · lead: ' + esc(x.lead_name) : ''}</p></div><details><summary>Read the reply</summary><pre class="out">${esc(x.body || '')}</pre></details>${x.lead_name ? `<div class="acts"><button class="btn primary" data-reply-project="${x.id}" data-lead="${esc(x.lead_name)}">Start project for this lead</button></div>` : ''}</article>`).join('');
  }
  function leadsHtml(s) {
    const ls = s.leads || [];
    if (!ls.length) return '<p class="empty">No leads yet. Search by business type and area above. The sales team reads public OpenStreetMap listings only.</p>';
    return ls.map(l => {
      const phone = l.phone || '', digits = phone.replace(/\D/g, ''), wa = digits.length >= 8 ? 'https://wa.me/' + digits : '', site = safeUrl(l.website), src = safeUrl(l.source_url);
      return `<article class="appr" style="border-left-color:var(--sales)"><div><h3>${esc(l.name)}</h3><p class="by">${esc(l.address || '')}</p>
        <p class="by">${l.lead_type ? esc(l.lead_type) + (l.lead_area ? ' in ' + esc(l.lead_area) : '') : ''}${phone ? ` · Phone: <a href="${esc(telHref(phone))}">${esc(phone)}</a>` : ''}${site ? ` · <a href="${esc(site)}" target="_blank" rel="noopener">Website</a>` : ''}${l.email ? ` · ${esc(l.email)}` : ''}${src ? ` · <a href="${esc(src)}" target="_blank" rel="noopener">View on OpenStreetMap</a>` : ''}</p></div>
        <div class="acts"><button class="btn primary" data-lead-draft="${l.id}">Draft email</button>${phone ? `<a class="btn" href="${esc(telHref(phone))}">Call</a>` : ''}${wa ? `<a class="btn" href="${esc(wa)}" target="_blank" rel="noopener">WhatsApp</a>` : ''}<button class="btn" data-lead-project="${l.id}" data-lead="${esc(l.name)}" data-ltype="${esc(l.lead_type || '')}" data-larea="${esc(l.lead_area || '')}">Start project</button></div></article>`;
    }).join('');
  }

  function render(s) {
    state = s;
    const m = $('mode'); m.className = 'mode ' + (s.settings.llm_live ? 'live' : 'ph');
    m.textContent = s.settings.llm_live ? 'Live: ' + s.settings.model : 'Placeholder mode';
    m.title = s.settings.llm_live ? 'Real model calls' : 'No LLM_API_KEY set: agents return clearly labeled placeholder text';
    paint('chart', s.agents, $('chart'), () => chart(s));
    paint('proj', s.projects, $('projects'), () => projects(s));
    paint('feed', s.messages.map(x => x.id), $('feed'), () => feed(s));
    paint('queue', s.approvals.map(t => [t.id, t.attempts, t.rejections, t.status]), $('queue'), () => queue(s));
    paint('em', s.emails.map(e => e.id), $('emails'), () => emails(s));
    paint('replies', (s.replies || []).map(x => x.id), $('replies'), () => replies(s));
    paint('leads', (s.leads || []).map(l => [l.id, l.phone, l.website, l.email, l.source_url]), $('leads'), () => leadsHtml(s));
    const nq = s.approvals.length + s.emails.length, b = $('qBadge'); b.textContent = nq || ''; b.classList.toggle('zero', !nq);
    count($('s1'), s.projects.filter(p => !['completed', 'error', 'awaiting_payment'].includes(p.status)).length);
    count($('s2'), s.approvals.length); $('hot').classList.toggle('hot', s.approvals.length > 0);
    count($('s3'), s.projects.reduce((a, p) => a + p.done, 0)); count($('s4'), s.projects.reduce((a, p) => a + p.tokens_used, 0));
    const ap = s.settings.autopilot;
    if (document.activeElement !== $('apLimit')) $('apLimit').value = ap.daily_limit;
    $('apOn').checked = !!ap.enabled;
    $('apInfo').textContent = `Started today: ${s.settings.started_today} of ${ap.daily_limit}.`;
    if (!$('cap').value) $('cap').placeholder = s.settings.default_cap;
  }
  let polling = false;
  async function poll() {
    if (polling || document.hidden) return; polling = true;
    try { render(await j('/state')); } catch (e) { if (e.message !== 'Session ended') { $('mode').className = 'mode ph'; $('mode').textContent = 'Offline'; } }
    polling = false;
  }

  // ---------- password re-check before an irreversible action ----------
  function askPassword() {
    return new Promise(res => {
      const d = $('pwDlg'), f = $('pwForm'); $('pwIn').value = ''; $('pwErr').textContent = '';
      const done = v => { d.close(); f.onsubmit = null; $('pwCancel').onclick = null; res(v); };
      f.onsubmit = ev => { ev.preventDefault(); if (!$('pwIn').value) { $('pwErr').textContent = 'Enter your password.'; return; } done($('pwIn').value); };
      $('pwCancel').onclick = () => done(null); d.oncancel = () => done(null);
      d.showModal(); $('pwIn').focus();
    });
  }

  // ---------- actions ----------
  document.addEventListener('click', async ev => {
    const b = ev.target.closest('button'); if (!b) return;
    try {
      if (b.dataset.approve) { b.disabled = true; await j(`/tasks/${b.dataset.approve}/approve`, { method: 'POST' }); toast('Approved. The next task is starting.'); sig.queue = null; poll(); }
      else if (b.dataset.reject) {
        const id = b.dataset.reject, fb = $('fb' + id).value.trim();
        if (fb.length < 3) { $('fb' + id).focus(); return toast('Say what should change so the agent can redo it.'); }
        b.disabled = true; await j(`/tasks/${id}/reject`, { method: 'POST', body: { feedback: fb } }); toast('Sent back to the agent with your feedback.'); sig.queue = null; poll();
      }
      else if (b.dataset.send) {
        b.disabled = true;
        try { const r = await j(`/emails/${b.dataset.send}/send`, { method: 'POST' }); toast(r.detail + (r.new_project ? ' Autopilot queued a new project for this lead.' : '')); sig.em = null; poll(); } catch (e) { b.disabled = false; throw e; }
      }
      else if (b.dataset.discard) { await j(`/emails/${b.dataset.discard}/discard`, { method: 'POST' }); sig.em = null; poll(); }
      else if (b.dataset.setTo) {
        const input = $('to' + b.dataset.setTo), to = (input && input.value || '').trim();
        if (!to) { input && input.focus(); return toast('Enter the recipient email address first.'); }
        b.disabled = true;
        try { await j(`/emails/${b.dataset.setTo}/to`, { method: 'POST', body: { to_addr: to } }); toast('Recipient email saved. You can send this draft now.'); sig.em = null; poll(); } catch (e) { b.disabled = false; throw e; }
      }
      else if (b.dataset.q) { const e = EXAMPLES[+b.dataset.q]; $('client').value = e[1]; $('brief').value = e[2]; $('ltype').value = e[3]; $('client').focus(); }
      else if (b.dataset.leadProject) {
        const lead = b.dataset.lead || '';
        $('client').value = lead; $('ltype').value = b.dataset.ltype || ''; $('larea').value = b.dataset.larea || '';
        $('brief').value = `Build a new website for ${lead}. It should show their services, contact details and location, with a clear contact or booking form. Keep the look clean, modern and mobile first.`;
        tab('projects'); $('brief').focus(); toast('Lead added to the new project form. Edit the brief and start the project.');
      }
      else if (b.dataset.replyProject) {
        const r = (state.replies || []).find(x => String(x.id) === b.dataset.replyProject) || {};
        const lead = b.dataset.lead || r.lead_name || '';
        const text = `${r.subject || ''} ${r.body || ''}`.replace(/\s+/g, ' ').trim().slice(0, 700);
        $('client').value = lead; $('ltype').value = ''; $('larea').value = '';
        $('brief').value = `Build a new website for ${lead}. The client replied: ${text}. Show their services, contact details and location, with a clear contact or booking form. Keep the look clean, modern and mobile first.`;
        tab('projects'); $('brief').focus(); toast('Reply added to the new project form. Edit the brief and start the project.');
      }
      else if (b.dataset.leadDraft) {
        b.disabled = true;
        try { await j(`/leads/${b.dataset.leadDraft}/draft`, { method: 'POST' }); toast('Draft created. Open Outreach drafts to review.'); sig.em = null; poll(); } catch (e) { b.disabled = false; throw e; }
      }
      else if (b.dataset.tab) tab(b.dataset.tab);
      else if (b.dataset.revoke) { await j(`/sessions/${b.dataset.revoke}/revoke`, { method: 'POST' }); toast('That device is signed out.'); security(); }
      else if (b.dataset.revokeOthers !== undefined) { await j('/sessions/revoke-others', { method: 'POST' }); toast('All other devices are signed out.'); security(); }
    } catch (e) { b.disabled = false; toast(e.message); }
    const p = ev.target.closest('[data-p]'); if (p) openProject(+p.dataset.p);
  });
  document.addEventListener('toggle', async ev => {
    const d = ev.target; if (!d.dataset || !d.open || (!d.dataset.out && !d.dataset.email)) return;
    if (d.dataset.out) { const t = await j('/tasks/' + d.dataset.out); d.querySelector('pre').textContent = t.output || ''; }
    else { const e = await j('/emails/' + d.dataset.email); d.querySelector('pre').textContent = e.body || ''; }
  }, true);

  $('quick').innerHTML = EXAMPLES.map((e, i) => `<button type="button" class="chip" data-q="${i}">${esc(e[0])}</button>`).join('');
  $('projSearch').addEventListener('input', () => { if (state) { sig.proj = null; paint('proj', state.projects, $('projects'), () => projects(state)); } });
  $('backupBtn').onclick = async () => { try { const r = await api('/backup'); const u = URL.createObjectURL(await r.blob()); const a = document.createElement('a'); a.href = u; a.download = 'crewline-backup.zip'; a.click(); setTimeout(() => URL.revokeObjectURL(u), 4000); toast('Backup downloaded.'); } catch (e) { toast(e.message); } };
  $('checkReplies').onclick = async () => { const b = $('checkReplies'); b.disabled = true; try { const r = await j('/replies/check', { method: 'POST' }); toast(r.detail || 'Inbox checked.'); sig.replies = null; poll(); } catch (e) { toast(e.message); } b.disabled = false; };
  $('leadForm').addEventListener('submit', async ev => {
    ev.preventDefault(); const err = $('leadErr'), btn = ev.submitter || $('leadForm').querySelector('button[type=submit]'); err.textContent = '';
    const kind = $('leadKind').value.trim(), area = $('leadArea').value.trim();
    if (kind.length < 2) { err.textContent = 'Enter a kind of business, for example cafe.'; return; }
    if (area.length < 2) { err.textContent = 'Enter a city or area.'; return; }
    btn.classList.add('loading');
    try { const r = await j('/leads/search', { method: 'POST', body: { kind, area } }); toast(r.detail || 'Search done.'); sig.leads = null; poll(); }
    catch (e) { err.textContent = e.message; }
    btn.classList.remove('loading');
  });
  $('np').addEventListener('submit', async ev => {
    ev.preventDefault(); const err = $('npErr'), btn = ev.submitter || $('np').querySelector('button[type=submit]'); err.textContent = '';
    const cap = parseInt($('cap').value, 10);
    try {
      if (!$('client').value.trim()) throw new Error('Enter the client’s name.');
      if ($('brief').value.trim().length < 10) throw new Error('Describe the project in at least a sentence.');
      btn.classList.add('loading');
      const services = [...$('np').querySelectorAll('input[name=svc]:checked')].map(i => i.value);
      const r = await j('/projects', { method: 'POST', body: { client: $('client').value, brief: $('brief').value, lead_type: $('ltype').value, lead_area: $('larea').value, services, token_cap: cap || null } });
      toast(r.queued_for_autopilot ? 'Queued. Autopilot will start it when your queue is empty.' : 'Project started. The Orchestrator is planning.');
      $('np').reset(); poll();
    } catch (e) { err.textContent = e.message; }
    btn.classList.remove('loading');
  });

  async function openProject(id) {
    const p = await j('/projects/' + id);
    const st = p.stats || {};
    const tokenCap = p.token_cap || 0, tokensUsed = p.tokens_used || 0, costCap = p.cost_cap ?? 0;
    const maxCap = (state && state.settings && state.settings.max_token_cap) || tokenCap;
    const raiseBy = Math.min(50000, Math.max(0, maxCap - tokenCap));
    const raiseHtml = p.status !== 'paused_cap' ? '' : raiseBy > 0
      ? `<button class="btn" id="raise">Add ${raiseBy.toLocaleString()} tokens and continue</button>`
      : '<span class="hint">Token cap is at your plan maximum. Upgrade your plan to continue this project.</span>';
    const price = p.price_inr || (state && state.settings && state.settings.project_price_inr) || 5000;
    const paid = p.payment_status === 'paid';
    const payUrl = safeUrl(p.payment_link);
    const payLine = paid
      ? `<p class="hint">Payment: ₹${price.toLocaleString('en-IN')} received${p.payment_paid_at ? ' on ' + esc(p.payment_paid_at.slice(0, 10)) : ''}.</p>`
      : `<p class="hint">Payment: ₹${price.toLocaleString('en-IN')} pending${payUrl ? ` · <a href="${esc(payUrl)}" target="_blank" rel="noopener">Open payment link</a>` : ''}.</p>`;
    const razorQr = safeUrl(p.payment_qr);
    const upiQr = !paid && state && state.settings && state.settings.upi_payment ? `/api/projects/${id}/payment/qr.svg` : '';
    const qrSrc = razorQr || upiQr;
    const qrHtml = !paid && qrSrc && ['awaiting_payment', 'completed'].includes(p.status)
      ? `<div style="margin:.6rem 0"><img src="${esc(qrSrc)}" alt="Payment QR code" width="220" height="220" style="background:#fff;padding:8px;border-radius:10px;max-width:100%"><p class="hint">Scan with Paytm or any UPI app to pay ₹${price.toLocaleString('en-IN')}.</p></div>` : '';
    const payBtns = !paid && ['awaiting_payment', 'completed'].includes(p.status)
      ? `${p.payment_link ? '' : '<button class="btn" id="payLink">Create payment link</button>'}<button class="btn" id="markPaid">Mark payment received</button>` : '';
    const dlBtn = paid && p.tasks.some(t => t.status === 'approved') ? '<button class="btn primary" id="dl">Download website zip</button>' : '';
    $('dlgBody').innerHTML = `<h2>${esc(p.client)}</h2><p><span class="st ${p.status}">${STATUS[p.status] || p.status}</span> <span class="hint">${tokensUsed.toLocaleString()} of ${tokenCap.toLocaleString()} tokens · cost cap $${costCap.toFixed(2)}</span></p>
      <p class="hint">Model calls: ${st.llm_calls || 0} · model tokens: ${(st.llm_tokens || 0).toLocaleString()} · emails sent: ${st.emails_sent || 0}</p>
      ${p.status === 'awaiting_payment' || paid ? payLine : ''}
      ${qrHtml}
      <p style="margin-top:.7rem">${esc(p.brief)}</p>
      <details><summary>Edit brief</summary><div class="field" style="margin-top:.5rem"><label class="sr" for="editBrief">Project brief</label><textarea id="editBrief" maxlength="4000">${esc(p.brief)}</textarea></div><div class="acts" style="margin-top:.5rem"><button class="btn" id="saveBrief" type="button">Save brief</button></div></details>
      ${p.plan ? `<details><summary>Orchestrator’s plan</summary><pre class="out">${esc(p.plan)}</pre></details>` : ''}
      <ul class="tl">${p.tasks.map(t => `<li><span>${esc(t.title)} <span class="hint">by ${esc(t.agent_name)}</span></span><span>${esc(t.status)}${t.check_summary ? ' · ' + esc(t.check_summary.split(':')[0]) : ''}</span></li>`).join('') || '<li>Planning…</li>'}</ul>
      <div class="acts">${dlBtn}${payBtns}
      ${raiseHtml}
      <button class="btn danger" id="delProj">Delete project</button>
      ${p.status === 'awaiting_payment' && !paid ? '<span class="hint">Send the payment link to the client. Download unlocks after payment.</span>' : ''}
      ${p.tasks.some(t => t.status === 'error') ? '<span class="hint">A task hit an error. Open the action log for details, then reject it from the queue.</span>' : ''}</div>`;
    $('dlg').showModal();
    const dl = $('dl'); if (dl) dl.onclick = async () => {
      try { const r = await api(`/projects/${id}/download`); const u = URL.createObjectURL(await r.blob()); const a = document.createElement('a'); a.href = u; a.download = (p.client.replace(/\W+/g, '-').toLowerCase() || 'client') + '-website.zip'; a.click(); setTimeout(() => URL.revokeObjectURL(u), 4000); } catch (e) { toast(e.message); }
    };
    const rs = $('raise'); if (rs) rs.onclick = async () => {
      rs.disabled = true;
      try { await j(`/projects/${id}/cap`, { method: 'POST', body: { token_cap: tokenCap + raiseBy } }); $('dlg').close(); toast('Cap raised. Work continues.'); poll(); }
      catch (e) { rs.disabled = false; toast(e.message); }
    };
    const sb = $('saveBrief'); if (sb) sb.onclick = async () => { try { await j(`/projects/${id}/brief`, { method: 'POST', body: { brief: $('editBrief').value } }); $('dlg').close(); toast('Brief saved.'); poll(); } catch (e) { toast(e.message); } };
    const dp = $('delProj'); if (dp) dp.onclick = async () => { if (!confirm('Delete this project and its saved files? This cannot be undone.')) return; try { await j(`/projects/${id}/delete`, { method: 'POST' }); $('dlg').close(); toast('Project deleted.'); poll(); } catch (e) { toast(e.message); } };
    const pl = $('payLink'); if (pl) pl.onclick = async () => {
      pl.disabled = true;
      try { await j(`/projects/${id}/payment/link`, { method: 'POST' }); $('dlg').close(); sig.proj = null; poll(); toast('Payment link created.'); openProject(id).catch(e => toast(e.message)); }
      catch (e) { pl.disabled = false; toast(e.message); }
    };
    const mp = $('markPaid'); if (mp) mp.onclick = async () => {
      if (!confirm(`Mark the ₹${price.toLocaleString('en-IN')} payment as received?`)) return;
      mp.disabled = true;
      try { await j(`/projects/${id}/payment/mark-paid`, { method: 'POST' }); $('dlg').close(); sig.proj = null; poll(); toast('Payment recorded. The project is delivered.'); }
      catch (e) { mp.disabled = false; toast(e.message); }
    };
  }
  $('dlgClose').onclick = () => $('dlg').close();
  $('logBtn').onclick = async () => {
    const l = await j('/log');
    $('dlgBody').innerHTML = `<h2>Action log</h2><p class="hint">Every agent action and sign-in event, newest first.</p><ul class="tl">${l.map(a => `<li><span><b>${esc(name(a.agent))}</b> ${esc(a.action)} <span class="hint">${esc(a.detail || '')}</span></span><span>${a.tokens ? a.tokens + ' tok · ' : ''}${ago(a.ts)}</span></li>`).join('') || '<li>Nothing yet.</li>'}</ul>`;
    closeDrawer(); $('dlg').showModal();
  };
  const dev = ua => { const b = (/(Edg|Chrome|Firefox|Safari)\//.exec(ua) || [, 'Browser'])[1].replace('Edg', 'Edge'), o = (/(Windows|Android|iPhone|iPad|Mac OS X|Linux)/.exec(ua) || [, 'device'])[1]; return `${b} on ${o}`; };
  async function security() {
    const [me, ss] = await Promise.all([j('/session'), j('/sessions')]);
    $('dlgBody').innerHTML = `<h2>Security and sessions</h2>
      <p class="hint">Signed in as ${esc(me.email)}${me.workspace ? ' in ' + esc(me.workspace) : ''}. Two-step code: ${me.totp ? 'on' : 'off'}. You are signed out after ${me.idle_minutes} minutes without activity.</p>
      <div>${ss.map(s => `<div class="sess"><div><b>${esc(dev(s.ua || ''))}</b>${s.current ? '<span class="me">This device</span>' : ''}<small>${esc(s.ip)} · active ${ago(s.last_seen)}</small></div>${s.current ? '' : `<button class="btn danger" data-revoke="${s.id}">Sign out</button>`}</div>`).join('')}</div>
      ${ss.length > 1 ? '<div class="acts" style="margin-top:1rem"><button class="btn danger" data-revoke-others>Sign out all other devices</button></div>' : ''}`;
    closeDrawer(); if (!$('dlg').open) $('dlg').showModal();
  }
  $('secBtn').onclick = () => security().catch(e => toast(e.message));
  async function planDialog() {
    const [me, s, pl] = await Promise.all([j('/session'), j('/state'), j('/plans')]);
    const active = s.projects.filter(p => !['completed', 'error', 'awaiting_payment'].includes(p.status)).length;
    const lim = me.limits || {};
    const cards = (pl.plans || []).map(p => {
      const cur = p.key === me.plan;
      const cta = cur ? '<span class="hint">Current plan</span>' : `<a class="btn" href="mailto:${esc(pl.contact || '')}?subject=${encodeURIComponent('Crewline plan change to ' + p.name)}">Request ${esc(p.name)}</a>`;
      return `<div class="sess"><div><b>${esc(p.name)} · $${p.price_usd}/month</b>${cur ? '<span class="me">Current</span>' : ''}<small>${esc(p.summary)}</small></div><div>${cta}</div></div>`;
    }).join('');
    $('dlgBody').innerHTML = `<h2>Plan and usage</h2>
      <p class="hint">Workspace: <b>${esc(me.workspace || '')}</b> · Current plan: <b>${esc(me.plan_name || me.plan)}</b></p>
      <ul class="tl"><li><span>Active projects</span><span>${active} of ${lim.max_active_projects}</span></li>
      <li><span>Default tokens per project</span><span>${(lim.default_token_cap || 0).toLocaleString()}</span></li>
      <li><span>Maximum tokens per project</span><span>${(lim.max_token_cap || 0).toLocaleString()}</span></li>
      <li><span>Email drafts you can send per day</span><span>${lim.daily_emails}</span></li></ul>
      <h3 style="margin-top:1rem">Plans</h3><div>${cards}</div>
      <p class="hint">At launch, upgrades are handled by our team. Send a plan request and we will switch your workspace.</p>`;
    closeDrawer(); if (!$('dlg').open) $('dlg').showModal();
  }
  $('planBtn').onclick = () => planDialog().catch(e => toast(e.message));
  const ap = async () => { try { await j('/settings', { method: 'POST', body: { enabled: $('apOn').checked, daily_limit: Math.max(1, parseInt($('apLimit').value, 10) || 6) } }); toast($('apOn').checked ? 'Autopilot on. It waits for an empty queue.' : 'Autopilot off.'); } catch (e) { toast(e.message); } };
  $('apOn').onchange = ap; $('apLimit').onchange = ap;
  async function signOut() {
    if (signOut.busy) return; signOut.busy = true;
    ['logout', 'logoutTop'].forEach(id => { const b = $(id); if (b) b.disabled = true; });
    try { await api('/logout', { method: 'POST' }); } catch (e) {}
    try { sessionStorage.setItem('crewline_notice', 'You are signed out.'); } catch (e) {}
    location.replace('/login.html');
  }
  $('logout').onclick = signOut; $('logoutTop').onclick = signOut;

  // ---------- navigation ----------
  function tab(n) {
    ['projects', 'approvals', 'leads'].forEach((k, i) => { $('tab-' + k).classList.toggle('on', k === n); $('t' + (i + 1)).setAttribute('aria-selected', k === n); });
    scrollTo({ top: 0 });
  }
  const dr = $('drawer'), sc = $('scrim');
  function openDrawer() { dr.classList.add('open'); sc.classList.add('open'); $('burger').setAttribute('aria-expanded', 'true'); $('closeDrawer').focus(); }
  function closeDrawer() { dr.classList.remove('open'); sc.classList.remove('open'); $('burger').setAttribute('aria-expanded', 'false'); }
  $('burger').onclick = openDrawer; $('closeDrawer').onclick = closeDrawer; sc.onclick = closeDrawer;
  addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); });

  // ---------- keep the session honest ----------
  // Background polling does not count as activity on the server; real input does (throttled to one ping a minute).
  let lastPing = 0;
  ['pointerdown', 'keydown', 'touchstart'].forEach(ev => addEventListener(ev, () => {
    lastActive = Date.now(); warned = false;
    if (lastActive - lastPing > 60000) { lastPing = lastActive; api('/session/ping', { method: 'POST' }).catch(() => {}); }
  }, { passive: true }));
  setInterval(() => {
    if (!warned && Date.now() - lastActive > (idleMin - 2) * 60000) { warned = true; toast('You will be signed out in about 2 minutes. Tap anywhere to stay signed in.'); }
  }, 20000);

  (async function boot() {
    try { const me = await j('/session'); idleMin = me.idle_minutes; $('who').textContent = `Signed in as ${me.email}${me.workspace ? ' · ' + me.workspace : ''} · ${me.plan_name || me.plan} plan`; } catch (e) { return; }
    poll(); setInterval(poll, 3000);
    document.addEventListener('visibilitychange', () => !document.hidden && poll());
  })();
})();
