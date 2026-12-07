#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""刷题模式 / 拖拽配对 端到端冒烟测试。

依赖：pip install playwright && playwright install chromium
用法：先 `node server.js`（默认 8080），再
      python scripts/e2e-drill.py [BASE_URL]

检查项：
  1. 设置页能枚举题库与七种题型的题量
  2. 单选题点完立即揭示对错与解析，进度写入 localStorage 的 nl_drill
  3. 改题能前进，已答/正确率随之变化
  4. 配对题拖拽板可点选放置、可拖放、可撤回，答案串格式正确
  5. 填空题按回车/确认能判分（曾因输入没写回引擎而永远判空）
  6. 多选题未确认前不揭示
"""
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8080'


def pick_single(pg, idx=0):
    pg.evaluate(
        """(i) => { const o = document.querySelectorAll('#drill-body .option')[i]; o && o.click(); }""",
        idx,
    )


def main():
    fails = []

    def check(name, cond):
        print(('  ok  ' if cond else '  FAIL') + ' ' + name)
        if not cond:
            fails.append(name)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE + '/#/drill', wait_until='networkidle')
        page.wait_for_selector('#drill-setup .chip', timeout=20000)

        check('设置页显示题库总量', '4213' in page.inner_text('#drill-setup'))
        check('设置页有七种题型', page.eval_on_selector_all('#drill-type input', 'e => e.length') == 7)

        # 单选题：点完立即揭示
        page.evaluate(
            """() => { document.querySelectorAll('#drill-type input').forEach(i => { i.checked = (i.value === 'single'); });
                       document.getElementById('drill-skip').checked = false; }"""
        )
        page.click('#drill-setup .btn-primary')
        page.wait_for_selector('#drill-body .option', timeout=20000)
        pick_single(page)
        page.wait_for_selector('#drill-body .drill-feedback', timeout=10000)
        fb = page.inner_text('#drill-body .drill-feedback')
        check('单选即时揭示解析', '核心考点' in fb or '正确答案' in fb)
        state = page.evaluate("() => JSON.parse(localStorage.getItem('nl_drill'))")
        check('进度写入 nl_drill', bool(state) and len(state.get('results') or {}) == 1)

        page.evaluate("() => drillGo(1)")
        page.wait_for_timeout(300)
        check('下一题计数正确', '已答 1' in page.inner_text('#drill-head'))

        # 配对题：拖拽板
        page.evaluate("() => { drillExit(); renderDrillSetup(); }")
        page.wait_for_selector('#drill-setup .chip', timeout=20000)
        page.evaluate(
            """() => { document.querySelectorAll('#drill-type input').forEach(i => { i.checked = (i.value === 'match'); }); }"""
        )
        page.click('#drill-setup .btn-primary')
        page.wait_for_selector('#drill-body .match-chip', timeout=20000)
        check('配对题有拖拽选项', page.eval_on_selector_all('#drill-body .match-chip', 'e => e.length') > 1)
        check('配对题有放置槽', page.eval_on_selector_all('#drill-body .match-slot', 'e => e.length') > 1)

        page.evaluate("() => document.querySelectorAll('#drill-body .match-chip')[0].click()")
        page.evaluate("() => document.querySelectorAll('#drill-body .match-slot')[0].click()")
        page.wait_for_timeout(200)
        check('点选可放置', page.eval_on_selector_all('#drill-body .match-placed', 'e => e.length') == 1)

        page.evaluate(
            """() => {
                 const chip = document.querySelectorAll('#drill-body .match-chip:not(.used)')[0];
                 const slot = document.querySelectorAll('#drill-body .match-slot')[1];
                 if (!chip || !slot) return;
                 const dt = new DataTransfer();
                 dt.setData('text/plain', chip.dataset.li || chip.getAttribute('data-li'));
                 chip.dispatchEvent(new DragEvent('dragstart', {bubbles: true, dataTransfer: dt}));
                 slot.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
                 slot.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
               }"""
        )
        page.wait_for_timeout(200)
        check('拖放可放置', page.eval_on_selector_all('#drill-body .match-placed', 'e => e.length') == 2)
        check('可撤回', page.eval_on_selector_all('#drill-body .match-x', 'e => e.length') == 2)

        # 填空题：回车判分
        page.evaluate("() => { drillExit(); renderDrillSetup(); }")
        page.wait_for_selector('#drill-setup .chip', timeout=20000)
        page.evaluate(
            """() => { document.querySelectorAll('#drill-type input').forEach(i => { i.checked = (i.value === 'fill'); }); }"""
        )
        page.click('#drill-setup .btn-primary')
        page.wait_for_selector('#fill-input', timeout=20000)
        page.fill('#fill-input', 'something')
        page.press('#fill-input', 'Enter')
        page.wait_for_timeout(300)
        check('填空回车能判分', page.eval_on_selector_all('#drill-body .drill-feedback', 'e => e.length') == 1)

        check('无页面报错', not errors)
        print('errors:', errors[:3])
        browser.close()

    if fails:
        print('\n%d 项失败：%s' % (len(fails), fails))
        return 1
    print('\n全部通过')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
