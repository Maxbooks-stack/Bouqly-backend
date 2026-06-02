import httpx
from bs4 import BeautifulSoup
from .base import make_client

RETAILER = "Amazon"
BASE_URL = "https://www.amazon.fr"


async def search(query: str) -> list[dict]:
    """
    Cherche un livre sur Amazon France par ISBN ou titre.
    Amazon a un anti-bot agressif — on retourne le lien de recherche
    avec le meilleur prix trouvé ou un fallback propre.
    """
    url = f"{BASE_URL}/s?k={query}&i=stripbooks"

    try:
        async with make_client(timeout=8.0) as client:
            resp = await client.get(url)
            if resp.status_code == 503:
                # Amazon bloque — on retourne le lien direct proprement
                return _fallback(url)
            resp.raise_for_status()
    except Exception as e:
        print(f"[Amazon] Erreur requête: {e}")
        return _fallback(url)

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    # Amazon affiche les produits dans des divs avec data-asin
    cards = soup.select("[data-asin]")
    cards = [c for c in cards if c.get("data-asin")]  # filtre les vides

    for card in cards[:2]:
        try:
            asin = card.get("data-asin")

            # Prix
            price_el = (
                card.select_one(".a-price .a-offscreen")
                or card.select_one(".a-price-whole")
            )
            if not price_el:
                continue
            price_text = price_el.get_text(strip=True).replace(",", ".").replace("€", "").replace("\xa0", "").strip()
            price = float("".join(c for c in price_text if c.isdigit() or c == "."))

            # Frais de port (Amazon offre à partir de 25€)
            shipping = 0 if price >= 25 else 3.99

            results.append({
                "retailer": RETAILER,
                "price": round(price, 2),
                "shipping": shipping,
                "condition": "neuf",
                "url": f"{BASE_URL}/dp/{asin}",
                "delivery": "24h – 48h",
            })
        except Exception:
            continue

    return results if results else _fallback(url)


def _fallback(url: str) -> list[dict]:
    return [{
        "retailer": RETAILER,
        "price": None,
        "shipping": 3.99,
        "condition": "neuf",
        "url": url,
        "delivery": "24h – 48h",
    }]
