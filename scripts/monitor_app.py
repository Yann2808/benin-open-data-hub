"""Contrôle de l'app en ligne, comme un vrai visiteur (lancé par .github/workflows/monitor.yml).

Pourquoi un navigateur : le serveur Streamlit répond « ok » et la page renvoie 200 même
quand le script Python plante (incident du 2026-11-23, exports vides : l'app est restée
cassée une semaine sans qu'aucun signal ne passe au rouge). Seule la page rendue le montre.

Vérifie que :
- l'app n'est pas en veille (sinon clique sur le bouton de réveil de Streamlit Cloud) ;
- la page d'accueil affiche bien la phrase d'introduction, construite à partir des données ;
- aucune erreur Python ni le message « données momentanément indisponibles » n'apparaît.

Code de sortie 0 si tout va bien, 1 sinon ; le diagnostic est écrit sur la sortie standard
(et dans le fichier donné par --report, repris dans l'issue GitHub).

Usage : python scripts/monitor_app.py [--url URL] [--report rapport.md] [--screenshot capture.png]
"""

from __future__ import annotations

import argparse
import sys
import time

from playwright.sync_api import Frame, Page, sync_playwright

DEFAULT_URL = "https://bj-odh.streamlit.app/"
# Phrase de l'accueil construite avec le nom du pays focus : absente si les données manquent
EXPECTED_TEXT = "Les grands indicateurs du Bénin"
UNAVAILABLE_TEXT = "momentanément indisponibles"
WAKE_BUTTON = "Yes, get this app back up"
TIMEOUT_S = 180  # un réveil après veille peut prendre une à deux minutes


def app_frame(page: Page) -> Frame | Page:
    """Sur Streamlit Cloud, l'app tourne dans une iframe servie sous /~/+/ ;
    en local (URL directe du serveur Streamlit), c'est la page elle-même."""
    for frame in page.frames:
        if "/~/+/" in frame.url:
            return frame
    return page


def check(url: str, screenshot: str | None) -> tuple[bool, str]:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)

        woke = False
        deadline = time.monotonic() + TIMEOUT_S
        ok, message = False, f"Phrase attendue « {EXPECTED_TEXT} » absente après {TIMEOUT_S} s."
        while time.monotonic() < deadline:
            wake = page.get_by_role("button", name=WAKE_BUTTON)
            if not woke and wake.count() and wake.first.is_visible():
                wake.first.click()
                woke = True
            frame = app_frame(page)
            if frame.locator('[data-testid="stException"]').count():
                text = frame.locator('[data-testid="stException"]').first.inner_text()
                ok, message = False, "Erreur Python affichée dans l'app :\n\n```\n" + text[:1500] + "\n```"
                break
            if frame.get_by_text(UNAVAILABLE_TEXT).count():
                ok, message = False, "L'app affiche « données momentanément indisponibles » : exports vides ?"
                break
            if frame.get_by_text(EXPECTED_TEXT).count():
                ok, message = True, "Accueil affiché normalement."
                break
            page.wait_for_timeout(3_000)

        if woke:
            message += " (l'app était en veille : réveillée par le contrôle)"
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
        browser.close()
        return ok, message


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--report", help="fichier Markdown où écrire le diagnostic")
    parser.add_argument("--screenshot", help="capture d'écran de la page (artefact du workflow)")
    args = parser.parse_args()

    try:
        ok, message = check(args.url, args.screenshot)
    except Exception as exc:  # page injoignable, navigateur qui plante…
        ok, message = False, f"Contrôle impossible : {type(exc).__name__}: {exc}"

    line = f"{'OK' if ok else 'KO'} — {args.url} — {message}"
    print(line)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(line + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
