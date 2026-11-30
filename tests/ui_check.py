"""CI UI smoke test: 對啟動中的 expense_app 伺服器做瀏覽器端檢查。

用法（伺服器需先在 127.0.0.1:8000 執行，且 expenses.csv 要有資料）：
    python tests/ui_check.py
本機沒有 Playwright Chromium 時，可借用 Windows 內建 Edge：
    set PW_CHANNEL=msedge  (PowerShell: $env:PW_CHANNEL="msedge")
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)
    return cond


def run(page):
    # 1. 首頁基本內容
    resp = page.goto(BASE, wait_until="networkidle")
    if not check(resp is not None and resp.status == 200,
                 f"首頁載入失敗，狀態碼: {resp.status if resp else '無回應'}"):
        return
    check(page.locator("h1").inner_text() == "Expense Tracker", "首頁標題不正確")
    check(page.locator(".stat").count() == 3, "統計卡片數量不是 3")
    check(page.locator("table tr").count() > 1, "明細表沒有資料列（測試資料沒載入？）")

    # 2. 三種圖表都要真的出現且成功渲染
    for kind in ("pie", "bar", "trend"):
        page.goto(f"{BASE}/?chart={kind}", wait_until="networkidle")
        imgs = page.locator("img")
        if not check(imgs.count() >= 1, f"[{kind}] 頁面上找不到任何圖表"):
            continue
        for i in range(imgs.count()):
            ok = imgs.nth(i).evaluate("el => el.complete && el.naturalWidth > 0")
            check(ok, f"[{kind}] 第 {i + 1} 張圖表破圖或無法顯示")
        page.screenshot(path=f"ui_{kind}.png", full_page=True)

    # 3. 新增一筆支出，確認出現在表格
    page.goto(BASE, wait_until="networkidle")
    page.fill("form[action='/add'] input[name=date]", "2026-11-30")
    page.fill("form[action='/add'] input[name=amount]", "99")
    page.fill("form[action='/add'] input[name=category]", "CI-Test")
    page.fill("form[action='/add'] input[name=notes]", "added by CI")
    page.click("form[action='/add'] button")
    page.wait_for_load_state("networkidle")
    check(page.locator("td", has_text="added by CI").count() == 1, "新增支出後表格沒有出現該筆資料")

    # 4. 錯誤輸入要顯示錯誤訊息（這一步預期會收到 400，不算錯誤）
    errors_before = len(errors)
    page.fill("form[action='/add'] input[name=date]", "2026-11-30")
    page.evaluate("document.querySelector('form[action=\"/add\"] input[name=amount]').removeAttribute('min')")
    page.fill("form[action='/add'] input[name=amount]", "-5")
    page.fill("form[action='/add'] input[name=category]", "X")
    page.click("form[action='/add'] button")
    page.wait_for_load_state("networkidle")
    del errors[errors_before:]
    check(page.locator(".err").count() == 1, "輸入負數金額時沒有顯示錯誤訊息")

    # 5. 匯出 CSV
    page.goto(BASE, wait_until="networkidle")
    with page.expect_download() as dl:
        page.click("text=Export CSV")
    check(dl.value.suggested_filename.endswith(".csv"), "匯出的檔案不是 CSV")


with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)
    page = browser.new_page(viewport={"width": 1280, "height": 900})

    # 收集 JS 錯誤、失敗的請求（伺服器斷線）與 4xx/5xx 回應
    def on_console(m):
        # 「Failed to load resource」由下面的 response / requestfailed 負責，
        # 這裡略過，避免瀏覽器自動要 /favicon.ico 的 404 被誤判
        if m.type == "error" and not m.text.startswith("Failed to load resource"):
            errors.append(f"console 錯誤: {m.text}")

    def on_request_failed(r):
        # 下載檔案時 Chromium 一律把該請求標成 ERR_ABORTED，屬正常行為
        if "/export.csv" in r.url and r.failure == "net::ERR_ABORTED":
            return
        errors.append(f"請求失敗: {r.url} ({r.failure})")

    page.on("pageerror", lambda e: errors.append(f"JS 錯誤: {e}"))
    page.on("console", on_console)
    page.on("requestfailed", on_request_failed)
    page.on("response", lambda r: r.status >= 400 and errors.append(f"HTTP {r.status}: {r.url}"))

    try:
        run(page)
    except Exception as e:  # 例如伺服器整個掛掉導致 goto 失敗
        errors.append(f"執行中斷: {type(e).__name__}: {e}")
    finally:
        browser.close()

if errors:
    print("UI 檢查失敗：")
    for e in dict.fromkeys(errors):  # 去除重複，保留順序
        print("  -", e)
    sys.exit(1)
print("UI 檢查全部通過")
