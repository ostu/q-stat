// Applies the stored / requested theme before first paint (classic script, CSP-compatible: no inline code).
(function () {
  var m = null;
  try { m = localStorage.getItem('qstat-theme'); } catch (e) { /* storage unavailable */ }
  var p = new URLSearchParams(location.search).get('theme') || m || 'system';
  var dark = p === 'dark' || (p === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
})();
