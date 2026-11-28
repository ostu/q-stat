"""Stage 20c, O-1 / S20B-01: a queued ECharts paint must never touch a released chart after a section switch.

Root cause (Codex, Stage 20b): a progressive canvas paint queues its continuation with requestAnimationFrame;
switching the section disposes the chart (ChartHost.drop) and the queued frame then read the released painter
('layerStack' of null, seen in Firefox under load). The deterministic test reproduces exactly that order —
paint pending -> switch -> dispose -> queued frame runs — in every engine, without timing luck. The fast-switch
series covers 20-350 ms between clicks, 320/360/390 px and DPR 1-3. A missing engine fails the test."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.e2e
ENGINES = ("chromium", "firefox", "webkit")

# Order of Codex o1_painter_review, made deterministic: (1) one canvas paint reports "not finished", so ECharts queues
# its continuation with requestAnimationFrame — the frame is captured instead of scheduled; (2) the section is
# switched, ChartHost.drop disposes the chart; (3) the captured frame is run. Before the fix step (3) painted the
# released painter ('layerStack' of null) in every engine.
CAPTURE_PAINT_FRAMES = """() => {
  const raf = window.requestAnimationFrame.bind(window);
  window.__held = [];
  window.requestAnimationFrame = (cb) => {
    if (window.__holdPaint && String(cb).includes('._paintList(')) { window.__held.push(cb); return 0; }
    return raf(cb);
  };
}"""
QUEUE_ONE_PAINT = """() => {
  window.__o1 = [];
  const chart = echarts.getInstanceByDom(document.querySelector('main [role=img]'));
  const painter = chart.getZr().painter;
  const original = painter._doPaintList;
  let first = true;
  painter._doPaintList = function (...args) {
    if (first) { first = false; window.__o1.push('pending'); return false; }   // "not finished" -> continuation queued
    window.__o1.push(this._i === null ? 'continuation-after-dispose' : 'continuation');
    return original.apply(this, args);
  };
  window.__holdPaint = true;
  painter.refresh();
  window.__holdPaint = false;
  return window.__held.length;
}"""
RUN_HELD = """() => {
  for (const cb of window.__held.splice(0)) {
    try { cb(performance.now()); } catch (e) { window.__o1.push('error: ' + e.message); }
  }
  return window.__o1;
}"""

FAST_SWITCH = """async ([delay, start]) => {
  const seq = start === 'waves' ? ['mortality', 'compare', 'waves', 'mortality'] : ['compare', 'waves', 'mortality'];
  for (const tab of seq) {
    document.querySelector('.qs-tabs a[href="#' + tab + '"]').click();
    await new Promise((r) => setTimeout(r, delay));
  }
  await new Promise((r) => setTimeout(r, 1200));
  const main = document.querySelector('main');
  const plots = [...main.querySelectorAll('[role=img]')].map((x) => echarts.getInstanceByDom(x)).filter(Boolean);
  return { section: main.dataset.section, plots: plots.length, disposed: plots.filter((p) => p.isDisposed()).length };
}"""

# (delay between clicks ms, width px, device pixel ratio, start section)
CASES = [(20, 320, 1, "overview"), (120, 360, 3, "waves"), (250, 390, 3, "waves"), (350, 360, 1, "overview"),
         (350, 390, 2, "overview")]


@pytest.fixture(scope="module", params=ENGINES)
def engine(request, playwright_instance):
    b = getattr(playwright_instance, request.param).launch()
    yield request.param, b
    b.close()


def _page(b, base_url, width, ratio, start, init=None):
    ctx = b.new_context(viewport={"width": width, "height": 800}, device_scale_factor=ratio)
    if init:
        ctx.add_init_script("(" + init + ")();")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base_url}/reports/coronavirus/?lang=ru&theme=light#{start}", wait_until="domcontentloaded")
    page.wait_for_function("() => !!window.__qstat", timeout=45000)
    return ctx, page, errors


def _filter_still_works(page):
    choice = page.get_by_test_id("excess-select")
    options = choice.locator("option").evaluate_all("(x) => x.map((e) => e.value)")
    value = next(v for v in options if v != choice.input_value())
    choice.select_option(value)
    page.wait_for_function("(v) => window.__qstat.state.get('exc') === v", arg=value)
    page.wait_for_function("(v) => new URLSearchParams(location.search).get('exc') === v", arg=value)
    return page.locator("main canvas").count()


def test_o1_queued_paint_after_dispose_is_skipped(engine, base_url):
    name, b = engine
    ctx, page, errors = _page(b, base_url, 360, 1, "overview", init=CAPTURE_PAINT_FRAMES)
    page.wait_for_timeout(800)
    assert page.evaluate(QUEUE_ONE_PAINT) >= 1, name                       # (1) continuation queued and held
    page.locator('.qs-tabs a[href="#mortality"]').click()                  # (2) switch -> dispose
    page.wait_for_function("() => document.querySelector('main').dataset.section === 'mortality'")
    page.wait_for_function("() => document.querySelectorAll('main canvas').length === 3")
    trace = page.evaluate(RUN_HELD)                                        # (3) the queued frame runs now
    assert trace == ["pending"], (name, trace)          # skipped: no paint of the released chart, no exception
    assert errors == [], (name, errors)
    assert page.locator("main canvas").count() == 3, name
    assert _filter_still_works(page) == 3
    assert errors == [], (name, errors)
    ctx.close()


@pytest.mark.parametrize("delay,width,ratio,start", CASES)
def test_o1_fast_section_switches(engine, base_url, delay, width, ratio, start):
    name, b = engine
    ctx, page, errors = _page(b, base_url, width, ratio, start)
    res = page.evaluate(FAST_SWITCH, [delay, start])
    assert res == {"section": "mortality", "plots": 3, "disposed": 0}, (name, res)
    assert _filter_still_works(page) == 3
    assert errors == [], (name, delay, width, ratio, errors)
    ctx.close()
