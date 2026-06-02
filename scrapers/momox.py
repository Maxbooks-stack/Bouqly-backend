import httpx
from bs4 import BeautifulSoup
from .base import make_client

RETAILER = "Momox"
BASE_URL = "https://www.momox-shop.fr"


async def search(query: str) -> list[dict]:
    """
    Cherche un livre sur Momox par ISBN ou titre.
    Retourne une liste d'offres (condition, prix, url).
    """
    url = f"{BASE_URL}/search/?q={query}"
    try:
        async with make_client() as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as e:
        print(f"[Momox] Erreur requête: {e}")
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    # Momox affiche les produits dans des cards avec classe "product-card" ou similaire
    cards = (
        soup.select("article.product-card")
        or soup.select("[data-testid='product-card']")
        or soup.select(".product-item")
        or soup.select("li.product")
    )

    for card in cards[:3]:  # On prend les 3 premiers résultats
        try:
            # Prix
            price_el = (
                card.select_one(".price__amount")
                or card.select_one("[data-testid='price']")
                or card.select_one(".price")
            )
            if not price_el:
                continue
            price_text = price_el.get_text(strip=True).replace(",", ".").replace("€", "").strip()
            price = float("".join(c for c in price_text if c.isdigit() or c == "."))

            # Condition
            condition_el = (
                card.select_one(".product-card__condition")
                or card.select_one("[data-testid='condition']")
                or card.select_one(".condition")
            )
            condition = condition_el.get_text(strip=True) if condition_el else "occasion"

            # URL produit
            link_el = card.select_one("a[href]")
            product_url = BASE_URL + link_el["href"] if link_el and link_el["href"].startswith("/") else (link_el["href"] if link_el else url)

            results.append({
                "retailer": RETAILER,
                "price": round(price, 2),
                "shipping": 3.49,
                "condition": condition.lower() or "occasion",
                "url": product_url,
                "delivery": "3 – 6j",
            })
        except Exception:
            continue

    # Fallback : lien de recherche direct si aucun résultat parsé
    if not results:
        results.append({
            "retailer": RETAILER,
            "price": None,  # None = prix non trouvé
            "shipping": 3.49,
            "condition": "occasion",
            "url": url,
            "delivery": "3 – 6j",
        })

    return results
