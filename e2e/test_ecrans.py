"""Un utilisateur parcourt DataVision. Chaque test échoue aussi si la page écrit une erreur dans la console."""
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

URL = os.environ.get("E2E_URL", "http://localhost:5175")
PASSWORD = os.environ["E2E_PASSWORD"]
SAMPLE = Path(__file__).resolve().parent.parent / "backend" / "exemples" / "depenses-atelier.csv"
SCREENS = ["", "stock", "clients", "rapports", "fichiers", "donnees", "compte"]


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("E2E_BROWSER") or None)
        yield browser
        browser.close()


@pytest.fixture
def visit(browser):
    """visit("admin") ouvre une session connectée. Largeur et langue au choix."""
    contexts, problems = [], []

    def open_page(who="admin", width=1360, lang="fr"):
        context = browser.new_context(viewport={"width": width, "height": 900}, locale=f"{lang}-CA")
        context.set_default_timeout(15_000)
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.goto(URL)
        page.fill("input[type=email]", f"{who}@essai.ca")
        page.fill("input[type=password]", PASSWORD)
        page.click("form button.primary")
        expect(page.locator(".chart svg").first).to_be_visible()
        return page
    yield open_page
    for context in contexts:
        context.close()
    assert not problems, problems


def test_changing_group_never_breaks_the_screen(visit):
    """Le plantage de l'étape 10 : les anciennes données s'affichaient un instant avec les nouveaux noms."""
    page = visit()
    for name, expected in (("Taille", "42"), ("Canal", "Boutique"), ("Province", "MB"), ("Jour", "lundi"), ("Catégorie", "Mocassins"), ("Modèle", "Bonanjo")):
        page.get_by_role("button", name=name, exact=True).click()
        expect(page.locator("table.bars tbody th", has_text=expected).first).to_be_visible()


def test_chart_can_be_read_without_a_mouse(visit):
    page = visit()
    page.locator(".chart svg").first.focus()
    page.keyboard.press("End")
    expect(page.locator(".bubble strong")).to_contain_text("$")
    page.click("text=Voir le tableau")
    expect(page.locator(".chart tbody tr")).to_have_count(30)


def test_period_lives_in_the_address(visit):
    page = visit()
    page.goto(f"{URL}/?periode=7")
    page.click("text=Voir le tableau")
    expect(page.locator(".chart tbody tr")).to_have_count(7)
    page.click("nav >> text=Clients")
    expect(page).to_have_url(re.compile("periode=7"))


def test_longer_shipping_means_more_to_watch(visit):
    page = visit()
    page.goto(f"{URL}/stock")

    def count():
        return int(re.search(r"\d+", page.locator("h1").inner_text())[0])
    expect(page.locator("h1")).to_contain_text("risquent")
    before = count()
    page.locator(".settings input").first.fill("60")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("envoi=60"))
    expect(page.locator("h1")).not_to_contain_text(f"{before} tailles")
    assert count() > before


def test_import_a_file_then_delete_it(visit):
    page = visit()
    page.goto(f"{URL}/fichiers")
    page.set_input_files("input[type=file]", str(SAMPLE))
    expect(page.locator(".note")).to_contain_text("code anonyme")
    page.get_by_role("button", name="Retirer Courriel").click()
    expect(page.locator(".preview thead th")).to_have_count(5)
    page.click(".save button")
    expect(page.locator("table.bars tbody tr", has_text="Cuir")).to_contain_text(re.compile(r"13\s111\s100"))
    page.click(".page-head >> text=Supprimer")
    page.click("dialog button.danger")
    expect(page.locator("text=Aucun fichier enregistré.")).to_be_visible()


def test_create_and_download_a_report(visit):
    page = visit()
    page.goto(f"{URL}/rapports")
    page.click("text=Créer un rapport")
    page.click("dialog button.primary")
    with page.expect_download() as download:
        page.click("text=PDF anglais")
    assert download.value.suggested_filename.endswith("-en.pdf")
    assert Path(download.value.path()).read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_phone_and_viewer(visit, lang):
    """Sur téléphone, rien ne dépasse. Un lecteur ne voit aucun bouton pour créer ou importer."""
    page = visit("lecteur", 390, lang)
    if lang == "en":
        page.click("text=Menu")
        page.click("text=English")
    for path in SCREENS:
        page.goto(f"{URL}/{path}")
        expect(page.locator("main h1")).to_be_visible()
        page.wait_for_load_state("networkidle")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{path} dépasse en largeur"
        if path in ("rapports", "fichiers", "donnees"):
            expect(page.locator("main button.primary")).to_have_count(0)
    page.goto(f"{URL}/equipe")
    expect(page).to_have_url(re.compile(r":\d+/$"))  # pas d'accès : retour à l'accueil


def test_wrong_password_is_explained(browser):
    page = browser.new_page()
    page.goto(URL)
    page.fill("input[type=email]", "personne@essai.ca")
    page.fill("input[type=password]", "mauvais-mot")
    page.click("form button.primary")
    expect(page.get_by_role("alert")).to_be_visible()
    page.close()
