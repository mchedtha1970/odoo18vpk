"""ถ่ายภาพ Dashboard ติดตามงบประมาณประจำปีทุกแท็บ และเก็บ error จาก console"""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, os.path.dirname(__file__))
from odoo_session import BASE_URL as BASE, launch_browser, submit_login, wait_for_server  # noqa: E402

DB = os.environ.get("ODOO_DB", "VPK-S1")
OUT = os.environ.get("SHOT_DIR", "/tmp/budget_monitor")
USER = os.environ.get("SHOT_USER", "uat.budget")
TABS = [
    ("overview", "ภาพรวมโรงพยาบาล"),
    ("departments", "รายหน่วยงาน"),
    ("types", "รายประเภทงบ"),
    ("items", "รายการคำขอ"),
]


async def chart_point(page, title, dataset=0, index=0):
    """Viewport coordinates of a Chart.js element inside the card whose heading contains ``title``."""
    return await page.evaluate(
        """([title, dataset, index]) => {
            const card = [...document.querySelectorAll('.o_vpk_bmon_card')]
                .find((c) => c.querySelector('h2')?.textContent.includes(title));
            const canvas = card?.querySelector('canvas');
            if (!canvas) return null;
            canvas.scrollIntoView({ block: 'center' });
            const chart = Chart.getChart(canvas);
            const el = chart.getDatasetMeta(dataset).data[index];
            if (!el) return null;
            const pos = el.getCenterPoint ? el.getCenterPoint() : { x: el.x, y: el.y };
            const rect = canvas.getBoundingClientRect();
            return { x: rect.left + pos.x, y: rect.top + pos.y };
        }""",
        [title, dataset, index],
    )


async def click_chart(page, title, dataset=0, index=0, hover_shot=None):
    point = await chart_point(page, title, dataset, index)
    if not point:
        print("  chart not found:", title, flush=True)
        return False
    await page.wait_for_timeout(500)
    point = await chart_point(page, title, dataset, index)
    await page.mouse.move(point["x"], point["y"])
    await page.wait_for_timeout(500)
    if hover_shot:
        await page.screenshot(path=f"{OUT}/{hover_shot}.png")
    await page.mouse.click(point["x"], point["y"])
    await page.wait_for_timeout(1500)
    return True


async def focus_label(page):
    loc = page.locator(".o_vpk_bmon_focus b")
    return await loc.inner_text() if await loc.count() else None


async def goto_tab(page, label):
    await page.click(f".o_vpk_bmon_tabs button:has-text('{label}')")
    await page.wait_for_timeout(1200)


async def interactions(page):
    await goto_tab(page, "ภาพรวมโรงพยาบาล")
    await click_chart(page, "เงินไปค้างที่ขั้นไหน", 0, 1, hover_shot="hover_funnel")
    print("funnel click ->", await focus_label(page), "|", await page.locator(".o_vpk_bmon_focusbar .o_vpk_bmon_hint").inner_text(), flush=True)
    await page.screenshot(path=f"{OUT}/focus_items.png")

    await goto_tab(page, "ภาพรวมโรงพยาบาล")
    await click_chart(page, "S-curve", 0, 1, hover_shot="hover_scurve")
    print("s-curve click ->", await focus_label(page), flush=True)

    await goto_tab(page, "ภาพรวมโรงพยาบาล")
    await click_chart(page, "สัดส่วนตามแหล่งเงิน", 0, 0)
    await page.wait_for_timeout(1500)
    active = page.locator(".o_vpk_bmon_legend li.active")
    print("fund click -> active legend:", await active.inner_text() if await active.count() else None, flush=True)
    await page.screenshot(path=f"{OUT}/fund_filter.png")
    await click_chart(page, "สัดส่วนตามแหล่งเงิน", 0, 0)
    await page.wait_for_timeout(1500)
    print("fund click again -> active:", await page.locator(".o_vpk_bmon_legend li.active").count(), flush=True)

    await goto_tab(page, "รายหน่วยงาน")
    await click_chart(page, "% เบิกจ่ายรายหน่วยงาน", 0, 0, hover_shot="hover_dept")
    await page.wait_for_timeout(1000)
    print("dept bar click -> drill:", await page.locator(".o_vpk_bmon_drill h2").inner_text() if await page.locator(".o_vpk_bmon_drill").count() else None, flush=True)
    await page.evaluate("document.querySelector('.o_vpk_bmon_card h2') && [...document.querySelectorAll('.o_vpk_bmon_card h2')].find(h => h.textContent.includes('แยกตามการใช้'))?.scrollIntoView()")
    await page.wait_for_timeout(600)
    await page.screenshot(path=f"{OUT}/dept_charts.png")
    await page.click(".o_vpk_bmon_drill .btn-link")

    await goto_tab(page, "รายประเภทงบ")
    await click_chart(page, "แยกตามประเภท", 1, 1)
    await page.wait_for_timeout(1500)
    section = await page.evaluate("[...document.querySelectorAll('.o_vpk_bmon_filters select')][3].value")
    print("type click -> section filter:", section, flush=True)
    await page.screenshot(path=f"{OUT}/type_filter.png")
    await click_chart(page, "แยกตามประเภท", 1, 1)
    await page.wait_for_timeout(1500)

    await click_chart(page, "Matrix", 0, 0, hover_shot="hover_matrix")
    print("matrix click ->", await focus_label(page), flush=True)

    await goto_tab(page, "รายประเภทงบ")
    await click_chart(page, "ครุภัณฑ์", 0, 0)
    print("asset kind click ->", await focus_label(page), flush=True)
    await page.click(".o_vpk_bmon_focus .btn")
    await page.wait_for_timeout(500)
    print("cleared focus ->", await focus_label(page), flush=True)


async def main():
    os.makedirs(OUT, exist_ok=True)
    wait_for_server()
    async with async_playwright() as p:
        browser = await launch_browser(p, headless=True)
        page = await browser.new_page(viewport={"width": 1600, "height": 1000})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(f"{BASE}/web/login?db={DB}")
        await page.locator("#login").wait_for(state="visible")
        await submit_login(page, USER)
        await page.goto(f"{BASE}/odoo/action-vpk_budget.action_vpk_budget_monitor_dashboard")
        await page.wait_for_selector(".o_vpk_bmon_kpis", timeout=60000)
        await page.wait_for_timeout(1500)
        for key, label in TABS:
            await page.click(f".o_vpk_bmon_tabs button:has-text('{label}')")
            await page.wait_for_timeout(1500)
            height = await page.evaluate("document.querySelector('.o_vpk_bmon').scrollHeight")
            view = await page.evaluate("document.querySelector('.o_vpk_bmon').clientHeight")
            part, top = 1, 0
            while True:
                await page.evaluate(f"document.querySelector('.o_vpk_bmon').scrollTop = {top}")
                await page.wait_for_timeout(600)
                await page.screenshot(path=f"{OUT}/{key}_{part}.png")
                if top + view >= height or part >= 4:
                    break
                top += view - 80
                part += 1
            print("shot", key, part, flush=True)
        await page.click(".o_vpk_bmon_tabs button:has-text('รายหน่วยงาน')")
        await page.wait_for_timeout(800)
        await page.click(".o_vpk_bmon_rank tbody tr:has-text('UAT-DEPT')")
        await page.wait_for_selector(".o_vpk_bmon_drill", timeout=20000)
        await page.wait_for_timeout(1500)
        await page.evaluate("document.querySelector('.o_vpk_bmon_drill').scrollIntoView()")
        await page.wait_for_timeout(600)
        await page.screenshot(path=f"{OUT}/drill.png")
        print("shot drill", flush=True)
        await page.click(".o_vpk_bmon_drill .btn-link")
        await interactions(page)
        await page.click(".o_vpk_bmon_tabs button:has-text('ภาพรวมโรงพยาบาล')")
        await page.wait_for_timeout(800)
        await page.click(".o_vpk_bmon_stage_disbursed")
        await page.wait_for_timeout(2500)
        stage_kpi = await page.locator(".o_vpk_bmon_kpi strong").first.inner_text()
        print("stage filter requested:", stage_kpi, flush=True)
        await page.click(".o_vpk_bmon_tabs button:has-text('รายการคำขอ')")
        await page.wait_for_timeout(800)
        await page.locator(".o_vpk_bmon_doc").first.click()
        try:
            await page.wait_for_selector(".o_form_view, .o_list_view", timeout=20000)
            print("doc opened:", await page.locator(".o_breadcrumb").inner_text(), flush=True)
        except Exception as error:  # noqa: BLE001
            await page.screenshot(path=f"{OUT}/doc_fail.png")
            print("doc open failed:", error.__class__.__name__, flush=True)
        print("ERRORS", errors, flush=True)
        await browser.close()


asyncio.run(main())
