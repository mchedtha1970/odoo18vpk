#!/usr/bin/env python3
"""จับภาพ UI ปัจจุบันสำหรับคู่มือ 10 — HIS Interface setup."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_session import BASE_URL, launch_browser, login_as  # noqa: E402

OUT_HIS = Path("docs/manual_assets/figures/his_setup")
OUT_FIG = Path("docs/manual_assets/figures")
USER = "uat.gfmis"
DB = "VPK-S1"
SETTINGS_ACTION = 85
ACTION_STOCK = 943
ACTION_REQ = 954
STOCK_BATCH_FORM = 306


async def shot(page, path: Path, *, full_page: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    await page.wait_for_timeout(600)
    await page.screenshot(path=str(path), full_page=full_page)
    print("SHOT", path)


async def open_settings_account(page):
    await page.goto(f"{BASE_URL}/odoo/settings", wait_until="domcontentloaded")
    await page.wait_for_timeout(2500)
    account = page.locator(".tab[data-key='account']")
    if await account.count():
        await account.first.click()
    else:
        inv = page.get_by_text("ออกใบแจ้งหนี้", exact=True)
        if await inv.count():
            await inv.first.click()
    await page.wait_for_timeout(1200)
    his = page.get_by_text("HIS Interface API", exact=True)
    await his.first.wait_for(state="visible", timeout=30000)
    await his.first.scroll_into_view_if_needed()


async def clip_his_post_schedule(page, path: Path):
    await open_settings_account(page)
    enable = page.locator("[name='vpk_his_api_enabled'] input")
    if await enable.count():
        await enable.check()
    mode = page.locator("[name='vpk_his_post_mode'] select")
    if await mode.count():
        try:
            await mode.select_option(label="ทำรายการอัตโนมัติตามตารางเวลา", timeout=3000)
        except Exception:
            await mode.evaluate(
                """el => {
                    const opt = [...el.options].find(o => o.textContent.includes('อัตโนมัติ'));
                    if (opt) { el.value = opt.value; el.dispatchEvent(new Event('change', {bubbles: true})); }
                }"""
            )
        await page.wait_for_timeout(600)
    for name in ("vpk_his_auto_post_pos", "vpk_his_auto_post_queue"):
        cb = page.locator(f"[name='{name}'] input")
        if await cb.count():
            await cb.check()
    title = page.get_by_text("HIS Interface API", exact=True).first
    foot = page.get_by_text("เบิกเติมจะได้ใบโอน", exact=False).first
    if not await foot.count():
        foot = page.locator(
            ".app_settings_block[data-key='account']"
        ).get_by_text("ตารางเวลายืนยันอัตโนมัติ", exact=False).first
    box1 = await title.bounding_box()
    box2 = await foot.bounding_box()
    if not box1 or not box2:
        await shot(page, path, full_page=False)
        return
    y2 = box2["y"] + box2["height"]
    for label in ("เบิกเติม", "Queue", "นาที"):
        extra = page.get_by_text(label, exact=False).first
        if await extra.count():
            b = await extra.bounding_box()
            if b:
                y2 = max(y2, b["y"] + b["height"])
    clip = {
        "x": max(box1["x"] - 24, 0),
        "y": max(box1["y"] - 28, 0),
        "width": min(980, 1440),
        "height": y2 - box1["y"] + 48,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(path), clip=clip)
    print("SHOT", path, "clip")


async def dismiss_banners(page):
    for sel in (
        ".o_notification_close",
        "button.btn-close",
        ".toast .btn-close",
    ):
        loc = page.locator(sel)
        if await loc.count():
            try:
                await loc.first.click(timeout=1500)
            except Exception:
                pass


async def main():
    OUT_HIS.mkdir(parents=True, exist_ok=True)
    login_url = f"{BASE_URL}/web/login?db={DB}"
    async with async_playwright() as pw:
        browser = await launch_browser(pw, headless=True)
        page = await browser.new_page(viewport={"width": 1440, "height": 1100})
        page.set_default_timeout(60000)
        try:
            await page.goto(login_url, wait_until="domcontentloaded")
            await page.locator("#login").wait_for(state="visible")
            await login_as(page, USER)
            await dismiss_banners(page)

            await open_settings_account(page)
            await shot(page, OUT_HIS / "01_home_account.png")
            block = page.locator(".o_setting_box").filter(has_text="HIS Interface API")
            if await block.count():
                await block.first.screenshot(path=str(OUT_HIS / "07_settings_his.png"))
                print("SHOT", OUT_HIS / "07_settings_his.png", "block")
            else:
                await shot(page, OUT_HIS / "07_settings_his.png")
            await clip_his_post_schedule(page, OUT_HIS / "09_post_schedule.png")

            await page.goto(f"{BASE_URL}/odoo/accounting", wait_until="domcontentloaded")
            await page.wait_for_timeout(2000)
            await dismiss_banners(page)
            receivables = page.get_by_text("ลูกหนี้", exact=False).first
            if await receivables.count():
                await receivables.click()
                await page.wait_for_timeout(500)
            await shot(page, OUT_HIS / "02_accounting.png")

            await page.goto(f"{BASE_URL}/odoo/action-{ACTION_STOCK}", wait_until="domcontentloaded")
            await page.locator(".o_list_view, .o_list_table").first.wait_for(
                state="visible", timeout=30000
            )
            await page.wait_for_timeout(800)
            await shot(page, OUT_FIG / "Screenshot_inv_his_issue.png")

            await page.goto(f"{BASE_URL}/odoo/action-{ACTION_REQ}", wait_until="domcontentloaded")
            await page.locator(".o_list_view, .o_list_table").first.wait_for(
                state="visible", timeout=30000
            )
            await page.wait_for_timeout(800)
            await shot(page, OUT_FIG / "Screenshot_inv_his_req.png")

            await page.goto(
                f"{BASE_URL}/odoo/vpk.his.batch/{STOCK_BATCH_FORM}",
                wait_until="domcontentloaded",
            )
            await page.locator(".o_form_view").first.wait_for(state="visible", timeout=30000)
            await page.wait_for_timeout(1000)
            lot_tab = page.get_by_text("รายการสินค้า", exact=False).first
            if await lot_tab.count():
                await lot_tab.click()
                await page.wait_for_timeout(500)
            await shot(page, OUT_FIG / "Screenshot_inv_hisout_lot.png")

            for url in (f"{BASE_URL}/odoo/inventory", f"{BASE_URL}/odoo/stock"):
                await page.goto(url, wait_until="domcontentloaded")
                await page.wait_for_timeout(1500)
                if "ไม่ได้รับอนุญาต" not in await page.locator("body").inner_text():
                    break
            ops = page.get_by_text("การปฏิบัติการ", exact=False).first
            if await ops.count():
                await ops.click()
                await page.wait_for_timeout(400)
            await shot(page, OUT_HIS / "08_inventory.png")
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())