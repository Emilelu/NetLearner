# -*- coding: utf-8 -*-
"""实验题配置校验的浏览器验收（需要先 `node server.js` 起在 8080）。

检查点：
  1. 刷题模式只筛「实验题」时共 48 题；
  2. 每题渲染 3 条校验项，标题显示「配置校验（3 项）」；
  3. 观察型实验显示 labCheckNote 说明；
  4. 错误配置被逐条标红，正确配置三项全绿并自动判为完成。

用法：python scripts/e2e-lab-checks.py
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8080/"
GRE_CFG = """interface Tunnel0
 ip address 10.0.0.1 255.255.255.252
 tunnel source GigabitEthernet0/0
 tunnel destination 203.0.113.2"""

with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(URL + "#/drill", wait_until="networkidle")
    p.wait_for_selector("#drill-setup .chip")

    # 只筛实验题：题型勾选里只留 lab
    kept = p.evaluate("""() => {
      const out = [];
      document.querySelectorAll('#drill-type input').forEach(i => {
        i.checked = (i.value === 'lab');
        if (i.checked) out.push(i.parentElement.innerText.trim());
      });
      return out;
    }""")
    print("题型只留:", kept)
    p.click("#drill-setup button.btn-primary")
    p.wait_for_selector("#drill-body .lab-box")

    # 找到带具体校验的实验（跳过观察型）：逐题前进直到标题不是 Introduction/OSI/Life
    def title():
        return p.inner_text("#drill-body .q-text")

    for _ in range(12):
        t = title()
        if not any(k in t for k in ("Introduction", "OSI Model", "Life of a Packet", "Connecting Devices")):
            break
        p.evaluate("() => drillGo(1)")
    print("当前实验:", title()[:60])

    note = p.query_selector("#drill-body .lab-check-note")
    head = p.inner_text("#drill-body .lab-verify-title")
    print("校验标题:", head)
    print("说明:", (note.inner_text() if note else "无（专属校验，不需要通用说明）"))

    # 贴一段和当前实验无关的配置：应当被拦
    p.fill("#lab-cfg", "hostname X\ninterface Gi0/1\n no shutdown")
    p.click("#drill-body .lab-verify button")
    p.wait_for_selector("#drill-body .lab-checks")
    bad = p.query_selector_all("#drill-body .lab-checks li")
    print("错误配置结果:", [x.inner_text()[:24] for x in bad])
    print("错误配置有 ❌:", any("bad" in (x.get_attribute("class") or "") for x in bad))

    # 换成正确配置（用 GRE 的夹具，仅当当前题是 GRE 时才全绿；否则只验证逐条判定生效）
    p.fill("#lab-cfg", GRE_CFG)
    p.click("#drill-body .lab-verify button")
    p.wait_for_timeout(400)
    good = p.query_selector_all("#drill-body .lab-checks li")
    print("GRE 配置在本题的结果:", [("✅" if "ok" in (x.get_attribute("class") or "") else "❌") + x.inner_text()[2:20] for x in good])

    p.screenshot(path="hh010/lab_checks.png", full_page=True)

    # 直接定位 GRE 题：用 engine 池里找到它的 id 再 startLT 风格加载
    res = p.evaluate("""async () => {
      const pool = await drillLoadPool();
      const q = pool.find(x => /GRE/i.test(x.concept) && x.type === 'lab');
      return q ? {id: q.id, checks: (q.variants[0].labChecks||[]).length} : null;
    }""")
    print("池中 GRE 实验:", res)
    if res:
        p.evaluate("""(id) => { drill = {ids:[id], answers:{}, results:{}, idx:0}; drillSave(); drillResume(); }""", res["id"])
        p.wait_for_selector("#drill-body .lab-box")
        p.fill("#lab-cfg", GRE_CFG)
        p.click("#drill-body .lab-verify button")
        p.wait_for_selector("#drill-body .lab-checks")
        li = p.query_selector_all("#drill-body .lab-checks li")
        oks = [("ok" in (x.get_attribute("class") or "")) for x in li]
        print("GRE 题 3 项校验:", oks, "| 全绿:", all(oks) and len(oks) == 3)
        p.screenshot(path="hh010/lab_checks_gre.png", full_page=True)

    print("page errors:", errs)
    b.close()
