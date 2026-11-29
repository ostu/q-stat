// Q-Stat — consent for Yandex.Metrika (152-FZ art. 9; QSTAT_SIMPLIFIED_BUILD_PLAN §6; Stage 21b).
// Loaded only when analytics.toml enables Metrika. Nothing is requested from mc.yandex.ru and no counter cookie is
// set before the visitor presses "Accept". The choice is kept in localStorage ("qstat-consent"); "Cookie settings"
// in the footer reopens the banner; declining after accepting removes the counter cookies of this site and
// reloads the page so that the counter is no longer running.
(function () {
  'use strict';
  var me = document.currentScript;
  if (!me) return;
  var KEY = 'qstat-consent';
  var counter = me.getAttribute('data-counter');
  var options = JSON.parse(me.getAttribute('data-options') || '{}');
  var texts = JSON.parse(me.getAttribute('data-texts') || '{}');
  var consentUrl = me.getAttribute('data-consent-url');
  var loaded = false;

  function read() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || 'null'); return v && v.v; } catch (e) { return null; }
  }
  function write(v) {
    try { localStorage.setItem(KEY, JSON.stringify({ v: v, t: new Date().toISOString().slice(0, 10) })); } catch (e) { /* private mode */ }
  }
  function load() {
    if (loaded || !/^\d+$/.test(counter || '')) return;
    loaded = true;
    window.ym = window.ym || function () { (window.ym.a = window.ym.a || []).push(arguments); };
    window.ym.l = 1 * new Date();
    var s = document.createElement('script');
    s.async = true;
    s.src = 'https://mc.yandex.ru/metrika/tag.js';
    document.head.appendChild(s);
    window.ym(Number(counter), 'init', options);
  }
  function clearCookies() {
    var host = location.hostname.split('.');
    document.cookie.split(';').forEach(function (c) {
      var name = c.split('=')[0].trim();
      if (!/^_ym/.test(name)) return;
      for (var i = 0; i < host.length; i++) {
        var domain = host.slice(i).join('.');
        document.cookie = name + '=; Max-Age=0; path=/; domain=' + domain;
        document.cookie = name + '=; Max-Age=0; path=/';
      }
    });
  }
  function close(banner) { if (banner && banner.parentNode) banner.parentNode.removeChild(banner); }
  function show() {
    if (document.getElementById('qs-consent')) return;
    var b = document.createElement('section');
    b.id = 'qs-consent';
    b.className = 'consent';
    b.setAttribute('role', 'dialog');
    b.setAttribute('aria-live', 'polite');
    b.setAttribute('aria-label', texts.more || 'Cookies');
    var p = document.createElement('p');
    p.textContent = texts.text || '';
    var a = document.createElement('a');
    a.href = consentUrl;
    a.textContent = texts.more || '';
    p.appendChild(document.createTextNode(' '));
    p.appendChild(a);
    var row = document.createElement('div');
    row.className = 'consent__actions';
    [['accept', 'granted'], ['decline', 'denied']].forEach(function (x) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn';
      btn.setAttribute('data-consent', x[1]);
      btn.textContent = texts[x[0]] || x[0];
      btn.addEventListener('click', function () {
        var before = read();
        write(x[1]);
        close(b);
        if (x[1] === 'granted') { load(); return; }
        clearCookies();
        if (before === 'granted' || loaded) location.reload();
      });
      row.appendChild(btn);
    });
    b.appendChild(p);
    b.appendChild(row);
    document.body.appendChild(b);
  }
  function init() {
    var v = read();
    if (v === 'granted') load();
    else if (v !== 'denied') show();
    Array.prototype.forEach.call(document.querySelectorAll('[data-consent-settings]'), function (el) {
      el.addEventListener('click', show);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
