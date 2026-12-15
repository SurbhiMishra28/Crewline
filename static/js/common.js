// Shared by every page: theme toggle, scroll reveal, service worker, install prompt.
(function () {
  const root = document.documentElement;
  const btn = document.getElementById('themeBtn');
  if (btn) btn.addEventListener('click', () => {
    const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('crewline_theme', next); } catch (e) {}
  });
  const rv = document.querySelectorAll('.rv');
  if (rv.length) {
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: .15, rootMargin: '0px 0px -6% 0px' });
      rv.forEach(el => io.observe(el));
    } else rv.forEach(el => el.classList.add('in'));
  }
  if ('serviceWorker' in navigator) addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
  let deferred = null;
  addEventListener('beforeinstallprompt', e => { e.preventDefault(); deferred = e; document.querySelectorAll('.install').forEach(b => b.hidden = false); });
  addEventListener('appinstalled', () => document.querySelectorAll('.install').forEach(b => b.hidden = true));
  document.querySelectorAll('.install').forEach(b => b.addEventListener('click', async () => {
    if (!deferred) return; deferred.prompt(); await deferred.userChoice; deferred = null; b.hidden = true;
  }));
})();
