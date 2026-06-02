import asyncio
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from scrapers.playwright_scrapers import scrape_all_prices
import os

router = APIRouter(prefix="/api", tags=["search"])

GOOGLE_BOOKS_KEY = os.getenv("GOOGLE_BOOKS_KEY", "")
GOOGLE_BOOKS_BASE = "https://www.googleapis.com/books/v1/volumes"

# Auteurs / œuvres du domaine public connus
DOMAINE_PUBLIC = {
    "voltaire", "molière", "racine", "corneille", "balzac", "flaubert",
    "hugo", "zola", "stendhal", "baudelaire", "rimbaud", "verlaine",
    "rousseau", "montaigne", "descartes", "pascal", "montesquieu", "diderot",
    "candide", "misérables", "germinal", "madame bovary", "rouge et le noir",
}


class SearchRequest(BaseModel):
    titres: list[str]
    postal_code: str = ""


async def fetch_google_book(query: str) -> dict | None:
    params = {"q": query, "langRestrict": "fr", "maxResults": "3", "printType": "books"}
    if GOOGLE_BOOKS_KEY:
        params["key"] = GOOGLE_BOOKS_KEY
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(GOOGLE_BOOKS_BASE, params=params)
            data = resp.json()
        item = data.get("items", [None])[0]
        if not item:
            return None
        info = item["volumeInfo"]
        ids = info.get("industryIdentifiers", [])
        isbn13 = next((i["identifier"] for i in ids if i["type"] == "ISBN_13"), None)
        isbn10 = next((i["identifier"] for i in ids if i["type"] == "ISBN_10"), None)
        cover = info.get("imageLinks", {}).get("thumbnail", "").replace("http://", "https://")
        return {
            "googleId": item["id"],
            "title": info.get("title", query),
            "authors": info.get("authors", []),
            "publisher": info.get("publisher"),
            "isbn13": isbn13,
            "isbn10": isbn10,
            "cover": cover or None,
            "pageCount": info.get("pageCount"),
        }
    except Exception as e:
        print(f"[GoogleBooks] Erreur pour '{query}': {e}")
        return None


def check_free_online(title: str, authors: list[str]) -> dict:
    text = (title + " ".join(authors)).lower()
    if any(k in text for k in DOMAINE_PUBLIC):
        return {
            "available": True,
            "url": f"https://fr.wikisource.org/w/index.php?search={title.replace(' ', '+')}",
            "source": "Wikisource",
        }
    return {"available": False, "url": None, "source": None}


async def scrape_book_prices(isbn: str, title: str) -> list[dict]:
    """Lance les scrapers Playwright en parallèle et retourne les prix réels."""
    return await scrape_all_prices(isbn=isbn, title=title)


@router.post("/search")
async def search_books(req: SearchRequest):
    """
    Reçoit une liste de titres, identifie chaque livre via Google Books,
    scrape les prix sur 4 sites et retourne le rapport complet.
    """
    if not req.titres:
        raise HTTPException(status_code=400, detail="Au moins un titre requis")

    async def process_book(titre: str) -> dict:
        # 1. Identification via Google Books
        book_data = await fetch_google_book(titre)

        # 2. Prépare ISBN et titre pour les scrapers
        isbn = book_data.get("isbn13") or book_data.get("isbn10") or "" if book_data else ""
        search_title = book_data["title"] if book_data else titre

        # 3. Scraping des prix en parallèle (Playwright)
        prices = await scrape_book_prices(isbn=isbn, title=search_title)

        # 4. Disponibilité gratuite en ligne
        free = check_free_online(
            book_data["title"] if book_data else titre,
            book_data.get("authors", []) if book_data else [],
        )

        return {
            "id": book_data["googleId"] if book_data else titre,
            "searchQuery": titre,
            "title": book_data["title"] if book_data else titre,
            "authors": book_data.get("authors", []) if book_data else [],
            "publisher": book_data.get("publisher") if book_data else None,
            "isbn13": book_data.get("isbn13") if book_data else None,
            "cover": book_data.get("cover") if book_data else None,
            "pageCount": book_data.get("pageCount") if book_data else None,
            "foundOnGoogleBooks": bool(book_data),
            "freeOnline": free["available"],
            "freeOnlineUrl": free["url"],
            "freeOnlineSource": free["source"],
            "prices": prices,
            "pricesAreMock": False,  # prix réels (scraping)
        }

    # Traite tous les livres en parallèle
    results = await asyncio.gather(*[process_book(t) for t in req.titres])
    return {"books": list(results), "postalCode": req.postal_code}
