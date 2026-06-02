import httpx
from bs4 import BeautifulSoup
from .base import make_client

RETAILER = "Gibert"
BASE_URL = "https://www.gibert.com"


async def search(query: str) -> list[dict]:
    """
    Cherche un livre sur Gibert.com par ISBN ou titre.
    """
    url = f"{BASE_URL}/recherche?q={query}"
    try:
        async with make_client() as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as e:
        print(f"[Gibert] Erreur requête: {e}")
        return _fallback(url)

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    cards = (
        soup.select(".product-card")
        or soup.select("article")
        or soup.select(".book-item")
    )

    for card in cards[:2]:
        try:
            price_el = card.select_one(".price") or card.select_one("[class*='price']")
            if not price_el:
                continue
            price_text = price_el.get_text(strip=True).replace(",", ".").replace("€", "").strip()
            price = float("".join(c for c in price_text if c.isdigit() or c == "."))

            link_el = card.select_one("a[href]")
            product_url = (
                BASE_URL + link_el["href"]
                if link_el and link_el["href"].startswith("/")
                else (link_el["href"] if link_el else url)
            )

            results.append({
                "retailer": RETAILER,
                "price": round(price, 2),
                "shipping": 3.90,
                "condition": "occasion",
                "url": product_url,
                "delivery": "5 – 8j",
            })
        except Exception:
            continue

    return results if results else _fallback(url)


def _fallback(url: str) -> list[dict]:
    return [{
        "retailer": RETAILER,
        "price": None,
        "shipping": 3.90,
        "condition": "occasion",
        "url": url,
        "delivery": "5 – 8j",
    }]
