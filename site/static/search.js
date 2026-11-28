// Q-Stat local search: loads a static JSON index from the same site and ranks matches in the browser.
// Index fields: t title, u url, d date, l language, c topics, s study, x text, e excerpt.
// Matching runs on a normalised copy (lower case, ё→е) that keeps character positions, so snippets show the original text.
(function () {
  var script = document.currentScript;
  var indexUrl = script && script.getAttribute('data-index');

  function norm(s) { return (s || '').toLowerCase().replace(/ё/g, 'е'); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  // a light stemmer: cut common Russian / English endings so that "отходов" finds "отходы"
  var ENDINGS = ['иями', 'ями', 'ами', 'ого', 'его', 'ому', 'ему', 'ыми', 'ими', 'ией', 'иях', 'ах', 'ях', 'ов', 'ев', 'ей', 'ой', 'ий', 'ый', 'ая', 'ое', 'ые', 'ие', 'ам', 'ям', 'ом', 'ем', 'ую', 'юю', 'ия', 'ие', 'ть', 'а', 'я', 'ы', 'и', 'у', 'ю', 'е', 'о', 'ing', 'ies', 'es', 's'];
  function stem(w) {
    if (w.length < 5) return w;
    for (var i = 0; i < ENDINGS.length; i++) {
      var e = ENDINGS[i];
      if (w.length - e.length >= 4 && w.slice(-e.length) === e) return w.slice(0, -e.length);
    }
    return w;
  }
  function tokens(q) { return norm(q).split(/[^0-9a-zа-я]+/i).filter(function (w) { return w.length > 1; }).map(stem); }

  function score(item, toks) {
    var t = norm(item.t), c = norm((item.c || []).join(' ')), s = norm(item.s), x = item._x;
    var total = 0;
    for (var i = 0; i < toks.length; i++) {
      var k = toks[i], hit = 0;
      if (t.indexOf(k) >= 0) hit += 6;
      if (c.indexOf(k) >= 0) hit += 3;
      if (s.indexOf(k) >= 0) hit += 3;
      if (x.indexOf(k) >= 0) hit += 1;
      if (!hit) return 0; // every word must be found somewhere
      total += hit;
    }
    return total + (item.k === 'study' ? 0.5 : 0);
  }
  function snippet(item, toks) {
    var x = item._x, pos = -1;
    for (var i = 0; i < toks.length && pos < 0; i++) pos = x.indexOf(toks[i]);
    var text = pos < 0 ? item.e : '…' + item.x.slice(Math.max(0, pos - 80), pos + 160) + '…';
    var html = esc(text);
    toks.forEach(function (k) { if (k.length > 2) html = html.replace(new RegExp('(' + k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi'), '<mark>$1</mark>'); });
    return html;
  }

  document.addEventListener('DOMContentLoaded', function () {
    var input = document.getElementById('q');
    var out = document.getElementById('search-results');
    var status = document.getElementById('search-status');
    if (!input || !out || !indexUrl) return;
    var params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    var data = null;

    function run() {
      var q = input.value.trim();
      out.innerHTML = '';
      if (!q) { status.textContent = ''; return; }
      var toks = tokens(q);
      var res = data.map(function (it) { return { it: it, s: score(it, toks) }; })
        .filter(function (r) { return r.s > 0; })
        .sort(function (a, b) { return b.s - a.s || (b.it.d > a.it.d ? 1 : -1); });
      status.textContent = res.length ? status.getAttribute('data-found') + ': ' + res.length : status.getAttribute('data-empty');
      res.slice(0, 50).forEach(function (r) {
        var li = document.createElement('li');
        var meta = [r.it.d, (r.it.c || []).join(', ')].filter(Boolean).join(' · ');
        li.innerHTML = '<h2><a href="' + esc(r.it.u) + '">' + esc(r.it.t) + '</a></h2>' +
          (meta ? '<p class="muted">' + esc(meta) + '</p>' : '') + '<p>' + snippet(r.it, toks) + '</p>';
        out.appendChild(li);
      });
    }

    fetch(indexUrl).then(function (r) { return r.json(); }).then(function (j) {
      data = j;
      data.forEach(function (it) { it._x = norm(it.x); });
      run();
      input.addEventListener('input', function () {
        var u = new URL(location.href);
        if (input.value.trim()) u.searchParams.set('q', input.value.trim()); else u.searchParams.delete('q');
        history.replaceState(null, '', u);
        run();
      });
      document.querySelector('.search-form').addEventListener('submit', function (e) { e.preventDefault(); run(); });
    });
  });
})();
