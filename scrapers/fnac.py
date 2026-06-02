import httpx
from bs4 import BeautifulSoup
from .base import make_client

RETAILER = "Fnac"
BASE_URL = "https://www.fnac.com"
SEARCH_URL = "https://www.fnac.com/SearchResult/ResultList.aspx"


async def search(query: str) -> list[dict]:
    """
    Cherche un livre sur Fnac par ISBN ou titre.
    """
    url = f"{SEARCH_URL}?Search={query}&SearchSource=5"
    try:
        async with make_client() as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as e:
        print(f"[Fnac] Erreur requête: {e}")
        return _fallback(url)

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    # Fnac liste ses articles dans des articles avec classe "Article-item"
    cards = (
        soup.select("article.Article-item")
        or soup.select(".Article")
        or soup.select("[data-id]")
    )

    for card in cards[:2]:
        try:
            # Prix neuf
            price_el = (
                card.select_one(".userPrice")
                or card.select_one(".f-priceBox-price")
                or card.select_one(".price")
            )
            if not price_el:
                continue
            price_text = price_el.get_text(strip=True).replace(",", ".").replace("€", "").replace("\xa0", "").strip()
            price = float("".join(c for c in price_text if c.isdigit() or c == "."))

            # URL produit
            link_el = card.select_one("a.Article-itemDescription[href]") or card.select_one("a[href]")
            product_url = (
                BASE_URL + link_el["href"]
                if link_el and link_el["href"].startswith("/")
                else (link_el["href"] if link_el else url)
            )

            # Frais de port (Fnac offre à partir de 35€)
            shipping = 0 if price >= 35 else 2.99

            results.append({
                "retailer": RETAILER,
                "price": round(price, 2),
                "shipping": shipping,
                "condition": "neuf",
                "url": product_url,
                "delivery": "2 – 4j",
            })
        except Exception:
            continue

    return results if results else _fallback(url)


def _fallback(url: str) -> list[dict]:
    return [{
        "retailer": RETAILER,
        "price": None,
        "shipping": 2.99,
        "condition": "neuf",
        "url": url,
        "delivery": "2 – 4j",
    }]
