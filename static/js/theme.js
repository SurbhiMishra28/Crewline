(function () {
  var d = document.documentElement;
  d.classList.add('js');
  try {
    var t = localStorage.getItem('crewline_theme');
    if (t) d.dataset.theme = t;
    else if (matchMedia('(prefers-color-scheme: dark)').matches) d.dataset.theme = 'dark';
  } catch (e) {}
})();
