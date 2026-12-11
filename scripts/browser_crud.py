"""Exercise the real frontend with Chromium and capture the verified UI."""

from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


url, output = sys.argv[1:]
evidence = Path(output)
evidence.mkdir(parents=True, exist_ok=True)

with sync_playwright() as browser_tools:
    browser = browser_tools.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 760})
    page.goto(url)
    expect(page.get_by_role("heading", name="Список завдань")).to_be_visible()
    page.get_by_label("Назва завдання").fill("LR4 browser CRUD")
    page.get_by_role("button", name="Додати").click()
    expect(page.get_by_role("status")).to_have_text("Завдання додано.")
    page.screenshot(path=evidence / "01-frontend-create.png")

    page.get_by_role("button", name="Редагувати LR4 browser CRUD").click()
    page.get_by_label("Назва завдання").fill("LR4 browser CRUD - done")
    page.get_by_label("Виконано").check()
    page.get_by_role("button", name="Зберегти").click()
    expect(page.get_by_role("status")).to_have_text("Зміни збережено.")
    page.reload()
    expect(page.locator("li .complete", has_text="LR4 browser CRUD - done")).to_be_visible()
    page.screenshot(path=evidence / "02-frontend-update.png")

    page.get_by_role("button", name="Видалити LR4 browser CRUD - done").click()
    expect(page.get_by_role("status")).to_have_text("Завдання видалено.")
    expect(page.get_by_text("LR4 browser CRUD - done")).to_have_count(0)
    page.screenshot(path=evidence / "03-frontend-delete.png")
    print("Chromium: create, list, update, reload persistence and delete verified.")
