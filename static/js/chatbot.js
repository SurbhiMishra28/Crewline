// Crew, the in-app assistant: chat panel, animated face, voice input (English/Hindi) and voice replies.
(function () {
  if (window.__crewChat) return; window.__crewChat = true;

  var FACE = '<svg class="cb-face" viewBox="0 0 64 64" aria-hidden="true" focusable="false">' +
    '<circle class="cb-ring" cx="32" cy="32" r="28.5" fill="none" stroke="#6FA396" stroke-width="2.6"/>' +
    '<circle class="cb-head" cx="32" cy="32" r="21" fill="#F4B63F" stroke="#0F2B2E" stroke-width="2.4"/>' +
    '<circle cx="20" cy="36.5" r="3" fill="#DA5F7E" opacity=".55"/>' +
    '<circle cx="44" cy="36.5" r="3" fill="#DA5F7E" opacity=".55"/>' +
    '<circle class="cb-eye" cx="24.5" cy="28" r="3.1" fill="#0F2B2E"/>' +
    '<circle class="cb-eye" cx="39.5" cy="28" r="3.1" fill="#0F2B2E"/>' +
    '<ellipse class="cb-mouth" cx="32" cy="39.5" rx="6.5" ry="2.8" fill="#0F2B2E"/></svg>';
  var MIC = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8"/></svg>';
  var SOUND_ON = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/></svg>';
  var SOUND_OFF = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/></svg>';
  var CLOSE = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';

  var T = {
    en: {
      state: 'Ask me anything', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…',
      placeholder: 'Type a message…', welcome: 'Hello! I am Crew. Ask me about your projects, approvals, leads, emails or plan. You can type or use the mic.',
      chips: ['How are my projects doing?', 'What is waiting for approval?', 'What is my plan and usage?'],
      err: 'Sorry, I could not answer. Please try again.', micDenied: 'Microphone access is blocked. Allow the mic in your browser and try again.',
      micErr: 'I could not hear you. Please try again.', unsupported: 'Voice input is not supported in this browser. Please type instead.'
    },
    hi: {
      state: 'कुछ भी पूछें', listening: 'सुन रहा हूँ…', thinking: 'सोच रहा हूँ…', speaking: 'बोल रहा हूँ…',
      placeholder: 'संदेश लिखें…', welcome: 'नमस्ते! मैं Crew हूँ। प्रोजेक्ट, मंजूरी, लीड, ईमेल या प्लान के बारे में पूछें। आप लिख सकते हैं या माइक दबा सकते हैं।',
      chips: ['मेरे प्रोजेक्ट कैसे चल रहे हैं?', 'कौन सी मंजूरी बाकी है?', 'मेरा प्लान और टोकन कितना है?'],
      err: 'माफ़ कीजिए, मैं जवाब नहीं दे सका। फिर कोशिश करें।', micDenied: 'माइक की अनुमति बंद है। ब्राउज़र में माइक चालू करें और फिर कोशिश करें।',
      micErr: 'मैं आपकी आवाज़ नहीं सुन सका। फिर कोशिश करें।', unsupported: 'इस ब्राउज़र में आवाज़ से इनपुट नहीं चलता। कृपया लिखें।'
    }
  };
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var canSpeak = 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
  var lang = 'en', soundOn = true, open = false, busy = false, listening = false, greeted = false, mode = 'idle', rec = null;

  try { var saved = localStorage.getItem('crewline_chat_lang'); if (saved === 'hi' || saved === 'en') lang = saved; } catch (e) {}
  var cookie = function (n) { return ((document.cookie.split('; ').find(function (r) { return r.startsWith(n + '='); }) || '').split('=')[1]) || ''; };
  var txt = function () { return T[lang]; };

  // ---------- DOM ----------
  var fab = document.createElement('button');
  fab.type = 'button'; fab.id = 'cbFab'; fab.className = 'cb-fab'; fab.setAttribute('aria-label', 'Open assistant'); fab.setAttribute('aria-expanded', 'false');
  fab.dataset.state = 'idle'; fab.innerHTML = FACE;

  var panel = document.createElement('section');
  panel.id = 'cbPanel'; panel.className = 'cb-panel'; panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', 'Crew assistant'); panel.hidden = true;
  panel.innerHTML =
    '<header class="cb-head">' +
      '<div class="cb-avatar" id="cbAvatar" data-state="idle">' + FACE + '</div>' +
      '<div class="cb-title"><b>Crew</b><small id="cbState" aria-live="polite"></small></div>' +
      '<div class="cb-lang" role="group" aria-label="Language">' +
        '<button type="button" data-lang="en">EN</button><button type="button" data-lang="hi">हिं</button>' +
      '</div>' +
      '<button type="button" id="cbSound" class="cb-icon" aria-label="Turn voice replies off" aria-pressed="true" title="Voice replies on">' + SOUND_ON + '</button>' +
      '<button type="button" id="cbClose" class="cb-icon" aria-label="Close assistant">' + CLOSE + '</button>' +
    '</header>' +
    '<div id="cbMsgs" class="cb-msgs" aria-live="polite"></div>' +
    '<div id="cbChips" class="cb-chips"></div>' +
    '<form id="cbForm" class="cb-form" novalidate>' +
      '<label class="sr" for="cbIn">Message</label>' +
      '<input id="cbIn" type="text" maxlength="1200" autocomplete="off" placeholder="Type a message…">' +
      '<button type="button" id="cbMic" class="cb-icon cb-mic" aria-label="Speak your question" aria-pressed="false" title="Speak your question">' + MIC + '</button>' +
      '<button type="submit" class="btn primary cb-send">Send</button>' +
    '</form>';

  document.body.appendChild(fab);
  document.body.appendChild(panel);

  var $ = function (id) { return document.getElementById(id); };
  var msgs = $('cbMsgs'), chips = $('cbChips'), input = $('cbIn'), form = $('cbForm'), mic = $('cbMic'), soundBtn = $('cbSound'), stateEl = $('cbState'), avatar = $('cbAvatar');

  function setState(s) {
    mode = s;
    fab.dataset.state = s; avatar.dataset.state = s;
    stateEl.textContent = s === 'listening' ? txt().listening : s === 'thinking' ? txt().thinking : s === 'speaking' ? txt().speaking : txt().state;
    mic.classList.toggle('on', s === 'listening');
    mic.setAttribute('aria-pressed', s === 'listening' ? 'true' : 'false');
  }

  function addMsg(who, text) {
    var div = document.createElement('div');
    div.className = 'cb-msg ' + (who === 'user' ? 'user' : 'bot');
    div.textContent = text;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    return div;
  }
  function addTyping() {
    var div = document.createElement('div');
    div.className = 'cb-msg bot cb-typing';
    div.innerHTML = '<span></span><span></span><span></span>';
    div.setAttribute('aria-label', txt().thinking);
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    return div;
  }

  function paintLang() {
    panel.querySelectorAll('[data-lang]').forEach(function (b) { b.classList.toggle('on', b.dataset.lang === lang); b.setAttribute('aria-pressed', b.dataset.lang === lang ? 'true' : 'false'); });
    input.placeholder = txt().placeholder;
    chips.innerHTML = '';
    txt().chips.forEach(function (q) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'chip'; b.textContent = q;
      b.onclick = function () { send(q); };
      chips.appendChild(b);
    });
    if (!busy) setState(mode === 'speaking' ? 'idle' : mode === 'listening' ? 'listening' : 'idle');
  }

  // ---------- voice out ----------
  function stopSpeak() {
    if (canSpeak) { try { speechSynthesis.cancel(); } catch (e) {} }
    if (mode === 'speaking') setState('idle');
  }
  function speak(text) {
    if (!soundOn || !canSpeak) return;
    try { speechSynthesis.cancel(); } catch (e) {}
    var u = new SpeechSynthesisUtterance(String(text).replace(/[•·]/g, ' '));
    u.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
    var voices = [];
    try { voices = speechSynthesis.getVoices() || []; } catch (e) {}
    var wants = lang === 'hi' ? ['hi-IN', 'hi'] : ['en-IN', 'en-GB', 'en-US', 'en'];
    var pick = null;
    for (var i = 0; i < wants.length && !pick; i++) {
      var w = wants[i].toLowerCase();
      pick = voices.find(function (v) { return (v.lang || '').replace('_', '-').toLowerCase().indexOf(w) === 0; }) || null;
    }
    if (pick) u.voice = pick;
    u.rate = 1; u.pitch = 1;
    u.onstart = function () { if (!listening) setState('speaking'); };
    u.onend = function () { if (mode === 'speaking') setState('idle'); };
    u.onerror = function () { if (mode === 'speaking') setState('idle'); };
    setState('speaking');
    try { speechSynthesis.speak(u); } catch (e) { setState('idle'); }
  }
  if (canSpeak) { try { speechSynthesis.getVoices(); speechSynthesis.onvoiceschanged = function () { speechSynthesis.getVoices(); }; } catch (e) {} }

  // ---------- voice in ----------
  function stopListen() {
    if (rec) { try { rec.abort(); } catch (e) {} }
    listening = false; mic.classList.remove('on'); mic.setAttribute('aria-pressed', 'false');
    if (mode === 'listening') setState('idle');
  }
  function startListen() {
    if (!SR) { addMsg('bot', txt().unsupported); return; }
    if (listening) { stopListen(); return; }
    stopSpeak();
    try {
      rec = new SR();
      rec.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = function (ev) {
        var t = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : '';
        t = (t || '').trim();
        if (t) { input.value = t; send(t); }
      };
      rec.onerror = function (ev) {
        listening = false; mic.classList.remove('on'); mic.setAttribute('aria-pressed', 'false');
        if (mode === 'listening') setState('idle');
        if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') addMsg('bot', txt().micDenied);
        else if (ev.error !== 'aborted' && ev.error !== 'no-speech') addMsg('bot', txt().micErr);
      };
      rec.onend = function () {
        listening = false; mic.classList.remove('on'); mic.setAttribute('aria-pressed', 'false');
        if (mode === 'listening') setState('idle');
      };
      listening = true; mic.classList.add('on'); mic.setAttribute('aria-pressed', 'true');
      setState('listening');
      rec.start();
    } catch (e) {
      listening = false; mic.classList.remove('on'); mic.setAttribute('aria-pressed', 'false');
      setState('idle');
    }
  }

  // ---------- send ----------
  async function send(text) {
    text = (text || '').trim();
    if (!text || busy) return;
    if (!open) togglePanel(true);
    stopListen(); stopSpeak();
    addMsg('user', text);
    input.value = '';
    busy = true; setState('thinking');
    var typing = addTyping();
    try {
      var r = await fetch('/api/chatbot', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': cookie('crewline_csrf') },
        body: JSON.stringify({ message: text, lang: lang })
      });
      var d = await r.json().catch(function () { return {}; });
      if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : txt().err);
      typing.remove();
      busy = false; setState('idle');
      var reply = d.reply || txt().err;
      addMsg('bot', reply);
      speak(reply);
    } catch (e) {
      typing.remove();
      busy = false; setState('idle');
      addMsg('bot', e && e.message && e.message !== 'Failed to fetch' ? e.message : txt().err);
    }
  }

  // ---------- open / close ----------
  function togglePanel(force) {
    open = typeof force === 'boolean' ? force : !open;
    panel.hidden = !open;
    fab.setAttribute('aria-expanded', open ? 'true' : 'false');
    fab.setAttribute('aria-label', open ? 'Close assistant' : 'Open assistant');
    if (open) {
      if (!greeted) { greeted = true; addMsg('bot', txt().welcome); }
      setTimeout(function () { input.focus(); }, 40);
    } else { stopListen(); stopSpeak(); }
  }

  fab.onclick = function () { togglePanel(); };
  $('cbClose').onclick = function () { togglePanel(false); fab.focus(); };
  form.onsubmit = function (ev) { ev.preventDefault(); send(input.value); };
  mic.onclick = startListen;
  soundBtn.onclick = function () {
    soundOn = !soundOn;
    soundBtn.innerHTML = soundOn ? SOUND_ON : SOUND_OFF;
    soundBtn.setAttribute('aria-pressed', soundOn ? 'true' : 'false');
    soundBtn.setAttribute('aria-label', soundOn ? 'Turn voice replies off' : 'Turn voice replies on');
    soundBtn.title = soundOn ? 'Voice replies on' : 'Voice replies off';
    if (!soundOn) stopSpeak();
  };
  panel.querySelectorAll('[data-lang]').forEach(function (b) {
    b.onclick = function () {
      lang = b.dataset.lang === 'hi' ? 'hi' : 'en';
      try { localStorage.setItem('crewline_chat_lang', lang); } catch (e) {}
      stopListen(); stopSpeak();
      paintLang();
    };
  });
  addEventListener('keydown', function (e) { if (e.key === 'Escape' && open) { togglePanel(false); fab.focus(); } });
  document.addEventListener('visibilitychange', function () { if (document.hidden && open) stopSpeak(); });
  if (!SR) { mic.hidden = true; }
  if (!canSpeak) { soundBtn.hidden = true; }

  setState('idle');
  paintLang();
})();
