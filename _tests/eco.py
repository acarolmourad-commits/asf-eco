"""Run with Python 3 and Playwright Chromium. No live requests.
Optionally set ASF_HUB to the asf-app checkout to test shared CSS and JS.
"""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HUB = Path(os.environ["ASF_HUB"]) if os.getenv("ASF_HUB") else None
URL = "https://eco.asf.surf/"
KEY = "asfeco"
LEGACY = {"tipo": "Mutirão", "praia": "<b>Praia de teste</b>", "peso": 1.2,
          "data": "2026-01-01", "legado": "preservar"}


def offline(route):
    url = route.request.url
    if url == URL:
        return route.fulfill(path=ROOT / "index.html", content_type="text/html; charset=utf-8")
    for name, content_type in (("asf-standard.js", "text/javascript"), ("asf-standard.css", "text/css")):
        if HUB and url.startswith("https://asf.surf/" + name):
            return route.fulfill(path=HUB / name, content_type=content_type)
    return route.abort()


def read(page):
    return page.evaluate("key => localStorage.getItem(key)", KEY)


def seed(page, data):
    page.evaluate("data => localStorage.setItem('asfeco', data)", data)


def exercise(page):
    page.goto(URL)
    assert read(page) is None
    assert page.locator(".asf-sat-nav a").count() == 21
    assert page.locator("#asf-network-bar a").count() == 9
    if HUB:
        page.locator(".asf-standard-menu summary").press("Enter")
        assert page.locator(".asf-sat-nav").is_visible()
        page.keyboard.press("Escape")
        assert not page.locator(".asf-sat-nav").is_visible()
    else:
        assert page.locator(".asf-sat-nav").is_visible()
    assert page.locator(".card details").count() == 4
    assert page.locator("#eco-t").text_content() != "…"
    schema = json.loads(page.locator('script[type="application/ld+json"]').last.text_content())
    for i, pair in enumerate(schema["mainEntity"]):
        section = page.locator(".card details").nth(i)
        assert section.locator("summary").text_content() == pair["name"]
        assert section.locator("p").text_content() == pair["acceptedAnswer"]["text"]
    original = json.dumps([LEGACY])
    seed(page, original)
    page.reload()
    assert read(page) == original
    assert page.locator("#lista b").count() == 0
    assert LEGACY["praia"] in page.locator("#lista").text_content()
    assert page.locator("#pontos").text_content() == "17"

    site = "<i>Praia fictícia</i>" + "a" * 120
    page.fill("#praia", site)
    page.fill("#peso", "-1")
    page.click(".salvar")
    assert read(page) == original
    page.fill("#peso", "3.2")
    page.press("#peso", "Enter")
    assert json.loads(read(page))[1] == LEGACY
    page.reload()
    assert page.locator("#lista i").count() == 0
    assert page.locator("#lista .reg").count() == 2
    assert site in page.locator("#lista").text_content()
    assert page.locator("#kg").text_content() == "4.4"
    assert page.locator("#pontos").text_content() == "54"
    assert "Eco-Surfista" in page.locator("#badge").text_content()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.locator(".del").first.click()
    assert len(json.loads(read(page))) == 2
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".del").first.click()
    page.reload()
    assert json.loads(read(page)) == [LEGACY]

    page.select_option("#tipo", label="Educação ambiental")
    page.click(".salvar")
    assert json.loads(read(page))[0]["peso"] == 0
    seed(page, original)
    page.click(".salvar")
    assert read(page) == original and "outra aba" in page.locator("#aviso").text_content()
    page.evaluate("() => {Storage.prototype.setItem = () => { throw new Error('quota'); };}")
    page.fill("#praia", "Teste")
    page.click(".salvar")
    assert page.input_value("#praia") == "Teste"
    assert read(page) == original and page.locator("#acoes").text_content() == "1"
    assert "Não foi possível" in page.locator("#aviso").text_content()
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".del").first.click()
    assert read(page) == original and page.locator("#lista .reg").count() == 1
    page.reload()
    for broken in ("[", "", "null", "{}", "[null]", '[{"peso":2}]'):
        seed(page, broken)
        page.reload()
        assert page.locator(".salvar").is_disabled()
        assert page.locator("#kg").text_content() == "—"
        assert read(page) == broken
    seed(page, original)
    page.add_init_script("Object.defineProperty(window, 'localStorage', {get(){throw new Error('blocked')}})")
    page.reload()
    assert page.locator(".salvar").is_disabled()
    assert "indisponível" in page.locator("#aviso").text_content()
    assert page.locator("#eco-t").text_content() != "…"


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (320, 390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 800}, service_workers="block")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.route("**/*", offline)
            page.set_default_timeout(4000)
            exercise(page)
            assert errors == [], errors
            page.close()
            print("OK", width)
        browser.close()
