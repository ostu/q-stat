// Q-Stat site behaviour: theme switch (shared key with the reports), mobile menu, language preference,
// study filters, 404 language choice. No external requests; works without it (progressive enhancement).
(function () {
  var root = document.documentElement;
  root.classList.add('js');
  function store(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* storage unavailable */ } }
  function read(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function resolve(mode) { return mode === 'light' || mode === 'dark' ? mode : (mq && mq.matches ? 'dark' : 'light'); }
  function applyTheme(mode, save) {
    root.setAttribute('data-theme', resolve(mode));
    if (save) store('qstat-theme', mode);
    document.querySelectorAll('[data-theme-set]').forEach(function (b) {
      b.setAttribute('aria-pressed', String(b.getAttribute('data-theme-set') === mode));
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var mode = read('qstat-theme') || 'system';
    applyTheme(mode, false);
    document.querySelectorAll('.site-theme').forEach(function (g) { g.hidden = false; });
    document.querySelectorAll('[data-theme-set]').forEach(function (b) {
      b.addEventListener('click', function () { mode = b.getAttribute('data-theme-set'); applyTheme(mode, true); });
    });
    if (mq && mq.addEventListener) mq.addEventListener('change', function () { if ((read('qstat-theme') || 'system') === 'system') applyTheme('system', false); });

    // mobile menu
    var btn = document.querySelector('.site-menu-btn');
    var nav = document.getElementById('site-nav');
    if (btn && nav) {
      btn.hidden = false;
      btn.addEventListener('click', function () {
        var open = btn.getAttribute('aria-expanded') !== 'true';
        btn.setAttribute('aria-expanded', String(open));
        nav.classList.toggle('is-open', open);
      });
    }

    // the language of the page being read becomes the shared preference (reports read 'qstat-lang')
    if (!document.querySelector('.nf[data-lang]') && (root.lang === 'ru' || root.lang === 'en')) store('qstat-lang', root.lang);
    // remember the chosen interface language (used by the bilingual 404 page)
    document.querySelectorAll('[data-lang-set]').forEach(function (a) {
      a.addEventListener('click', function () { store('qstat-lang', a.getAttribute('data-lang-set')); });
    });

    // study catalogue filters
    var filters = document.querySelector('.filters');
    if (filters) {
      filters.hidden = false;
      filters.addEventListener('click', function (e) {
        var b = e.target.closest('button[data-filter]');
        if (!b) return;
        var f = b.getAttribute('data-filter');
        filters.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        document.querySelectorAll('.study-grid--catalogue .study-card').forEach(function (c) {
          c.hidden = !!f && c.getAttribute('data-theme-filter') !== f;
        });
      });
    }

    // 404: show one language
    var nf = document.querySelectorAll('.nf[data-lang]');
    if (nf.length > 1) {
      var lang = read('qstat-lang') || ((navigator.language || 'ru').toLowerCase().indexOf('ru') === 0 ? 'ru' : 'en');
      nf.forEach(function (s) { s.hidden = s.getAttribute('data-lang') !== lang; });
      root.setAttribute('lang', lang);
    }
  });
})();
