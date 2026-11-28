// Yandex.Metrika loader — included ONLY when site/analytics.toml enables it (default: off, WEB-B9).
// The counter ID and options come from data attributes written by the build; nothing is hard-coded.
(function () {
  var s = document.currentScript;
  var id = s && s.getAttribute('data-counter');
  if (!id || !/^\d+$/.test(id)) return;
  var opts = {};
  try { opts = JSON.parse(s.getAttribute('data-options') || '{}'); } catch (e) { opts = {}; }
  window.ym = window.ym || function () { (window.ym.a = window.ym.a || []).push(arguments); };
  window.ym.l = Date.now();
  var t = document.createElement('script');
  t.async = true;
  t.src = 'https://mc.yandex.ru/metrika/tag.js';
  document.head.appendChild(t);
  window.ym(Number(id), 'init', opts);
})();
