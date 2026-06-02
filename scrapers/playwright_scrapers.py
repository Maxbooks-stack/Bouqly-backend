"""
Scrapers Playwright — extraient les prix réels depuis chaque site.
Chaque fonction reçoit une page Playwright déjà ouverte + les infos du livre.
"""
import re
import asyncio
from playwright.async_api import Browser, Page


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
HEADERS = {"Accept-Language": "fr-FR,fr;q=0.9", "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def _parse_price(text: str) -> float | None:
    text = text.replace("\xa0", "").replace(" ", "").replace(",", ".").replace("€", "").strip()
    m = re.search(r"\d+\.\d{2}", text)
    return float(m.group()) if m else None


async def _new_page(browser: Browser) -> Page:
    ctx = await browser.new_context(user_agent=UA, locale="fr-FR", extra_http_headers=HEADERS)
    return await ctx.new_page()


# ── Amazon ────────────────────────────────────────────────────────────────────

async def _amazon_search(page: Page, query: str) -> dict | None:
    """Cherche sur Amazon et retourne le premier résultat avec prix > 0."""
    url = f"https://www.amazon.fr/s?k={query}&i=stripbooks"
    await page.goto(url, wait_until="domcontentloaded", timeout=12000)
    await page.wait_for_timeout(2000)

    return await page.evaluate("""
        () => {
            const cards = document.querySelectorAll('[data-component-type="s-search-result"]');
            const items = [];
            cards.forEach(card => {
                const asin = card.getAttribute('data-asin');
                if (!asin) return;
                // Utilise .a-offscreen qui contient le prix complet proprement formaté
                const offscreen = card.querySelector('.a-price .a-offscreen');
                if (!offscreen) return;
                const priceText = offscreen.innerText || offscreen.textContent || '';
                const url = card.querySelector('a[href*="/dp/"]')?.href
                         || ('https://www.amazon.fr/dp/' + asin);
                const title = card.querySelector('h2')?.innerText?.trim() || '';
                items.push({ asin, priceText, url, title });
            });
            // Prend le premier avec un prix > 0
            for (const item of items) {
                const clean = item.priceText.replace(/[^0-9,]/g, '').replace(',', '.');
                const price = parseFloat(clean);
                if (price > 0.5) return item;
            }
            return null;
        }
    """)


async def scrape_amazon(browser: Browser, isbn: str, title: str) -> dict:
    """Cherche par ISBN puis par titre si besoin, prend le premier résultat valide."""
    fallback_url = f"https://www.amazon.fr/s?k={isbn or title}&i=stripbooks"
    result = {
        "retailer": "Amazon",
        "price": None,
        "shipping": 2.99,
        "condition": "neuf",
        "url": fallback_url,
        "delivery": "24h – 48h",
        "total": None,
        "isBest": False,
    }
    page = await _new_page(browser)
    try:
        # 1. Cherche par ISBN
        data = None
        if isbn:
            data = await _amazon_search(page, isbn)

        # 2. Si pas de résultat ou prix 0, cherche par titre
        if not data and title:
            title_query = title.replace(" ", "+")
            data = await _amazon_search(page, title_query)

        if data and data.get("priceText"):
            price = _parse_price(data["priceText"])
            if price and price > 0.5:
                shipping = 0 if price >= 25 else 2.99
                result.update({
                    "price": round(price, 2),
                    "shipping": shipping,
                    "url": data["url"],
                    "total": round(price + shipping, 2),
                })
    except Exception as e:
        print(f"[Amazon] {e}")
    finally:
        await page.close()
    return result


# ── Momox ─────────────────────────────────────────────────────────────────────

async def scrape_momox(browser: Browser, isbn: str, title: str) -> dict:
    """Cherche par titre (l'ISBN déclenche Cloudflare), prend le moins cher."""
    query = title.replace(" ", "+")
    search_url = f"https://www.momox-shop.fr/livres-C08/?fcIsSearch=1&searchparam={query}"
    fallback_url = f"https://www.momox-shop.fr/livres-C08/?fcIsSearch=1&searchparam={query}"
    result = {
        "retailer": "Momox",
        "price": None,
        "shipping": 3.49,
        "condition": "occasion",
        "url": fallback_url,
        "delivery": "3 – 6j",
        "total": None,
        "isBest": False,
    }
    page = await _new_page(browser)
    try:
        await page.goto(search_url, wait_until="domcontentloaded", timeout=12000)
        await page.wait_for_timeout(2500)

        data = await page.evaluate("""
            () => {
                const priceEls = document.querySelectorAll('[class*="ProductSearch_price"]');
                const items = [];
                priceEls.forEach(el => {
                    const priceText = el.innerText?.trim();
                    // Remonte pour trouver le lien produit direct (momox-shop.fr/xxx.html)
                    let node = el;
                    let link = null;
                    let titleText = null;
                    for (let i = 0; i < 15; i++) {
                        node = node.parentElement;
                        if (!node) break;
                        if (!link) {
                            // Cherche un lien direct momox-shop.fr (pas go.link)
                            const anchors = node.querySelectorAll('a[href]');
                            for (const a of anchors) {
                                if (a.href.includes('momox-shop.fr') && !a.href.includes('go.link') && a.href.endsWith('.html')) {
                                    link = a.href;
                                    break;
                                }
                            }
                        }
                        if (!titleText) {
                            const t = node.querySelector('[class*="title"], [class*="Title"], h2, h3');
                            if (t) titleText = t.innerText?.trim();
                        }
                        if (link && titleText) break;
                    }
                    if (priceText) {
                        // Si pas de lien direct, utilise l'URL de recherche comme fallback
                        items.push({ priceText, link: link || null, title: titleText });
                    }
                });
                // Dédoublonne par lien
                const seen = new Set();
                return items.filter(i => {
                    const key = i.link || i.title;
                    if (seen.has(key)) return false;
                    seen.add(key);
                    return true;
                }).slice(0, 5);
            }
        """)

        if data:
            best = None
            for item in data:
                price = _parse_price(item["priceText"])
                if price and price > 0.1:
                    total = price + result["shipping"]
                    item_url = item.get("link") or fallback_url
                    if best is None or total < best["total"]:
                        best = {"price": round(price, 2), "total": round(total, 2), "url": item_url}

            if best:
                result.update(best)
    except Exception as e:
        print(f"[Momox] {e}")
    finally:
        await page.close()
    return result


# ── Fnac ──────────────────────────────────────────────────────────────────────

async def scrape_fnac(browser: Browser, isbn: str, title: str) -> dict:
    """Fnac bloque Playwright — retourne le lien de recherche direct."""
    # Fnac a une URL de recherche par ISBN qui fonctionne comme lien direct
    url = f"https://www.fnac.com/SearchResult/ResultList.aspx?Search={isbn}&SearchSource=5"
    return {
        "retailer": "Fnac",
        "price": None,
        "shipping": 2.99,
        "condition": "neuf",
        "url": url,
        "delivery": "2 – 4j",
        "total": None,
        "isBest": False,
    }


# ── Gibert ────────────────────────────────────────────────────────────────────

async def scrape_gibert(browser: Browser, isbn: str, title: str) -> dict:
    """Gibert — lien de recherche direct (page de recherche non scrappable)."""
    query = f"{title}".replace(" ", "+")
    url = f"https://www.gibert.com/gibert/livres/resultats?q={query}"
    return {
        "retailer": "Gibert",
        "price": None,
        "shipping": 3.90,
        "condition": "occasion",
        "url": url,
        "delivery": "5 – 8j",
        "total": None,
        "isBest": False,
    }


# ── Orchestrateur ─────────────────────────────────────────────────────────────

async def scrape_all_prices(isbn: str, title: str) -> list[dict]:
    """Lance tous les scrapers en parallèle avec un navigateur partagé."""
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            results = await asyncio.gather(
                scrape_amazon(browser, isbn, title),
                scrape_momox(browser, isbn, title),
                scrape_fnac(browser, isbn, title),
                scrape_gibert(browser, isbn, title),
                return_exceptions=True,
            )
        finally:
            await browser.close()

    prices = []
    for r in results:
        if isinstance(r, Exception):
            print(f"[scrape_all] Exception: {r}")
            continue
        prices.append(r)

    # Marque le meilleur prix total
    priced = [p for p in prices if p.get("price") is not None]
    if priced:
        best_total = min(p["total"] for p in priced)
        for p in prices:
            p["isBest"] = p.get("total") is not None and round(p["total"], 2) == round(best_total, 2)

    return prices
