"""News headlines via free sources. No API key needed.

Sources:
- Google News RSS (free, no limit, headlines only)
- GDELT (free, no key, global news with tone analysis)
"""

import xml.etree.ElementTree as ET
from datetime import datetime
from core.http_client import get_client


async def fetch_google_news(query: str = None, topic: str = None, limit: int = 10) -> dict:
    """Fetch news from Google News RSS. Free, no API key.

    topic options: WORLD, NATION, BUSINESS, TECHNOLOGY, SCIENCE, HEALTH, SPORTS, ENTERTAINMENT
    If query is provided, searches for that term instead.
    """
    # Google News uses internal topic IDs
    TOPIC_IDS = {
        "WORLD": "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx1YlY4U0FtVnVHZ0pWVXlnQVAB",
        "NATION": "CAAqIggKIhxDQkFTRHdvSkwyMHZNRGxqTjJjU0FtVnVLQUFQAQ",
        "BUSINESS": "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB",
        "TECHNOLOGY": "CAAqJggKIiBDQkFTRWdvSUwyMHZNRGRqTVhZU0FtVnVHZ0pWVXlnQVAB",
        "SCIENCE": "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp0Y1RjU0FtVnVHZ0pWVXlnQVAB",
        "HEALTH": "CAAqIQgKIhtDQkFTRGdvSUwyMHZNR3QwTlRFU0FtVnVLQUFQAQ",
        "SPORTS": "CAAqJggKIiBDQkFTRWdvSUwyMHZNRFp1ZEdvU0FtVnVHZ0pWVXlnQVAB",
        "ENTERTAINMENT": "CAAqJggKIiBDQkFTRWdvSUwyMHZNREpxYW5RU0FtVnVHZ0pWVXlnQVAB",
    }

    client = await get_client()

    if query:
        url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    elif topic and topic.upper() in TOPIC_IDS:
        tid = TOPIC_IDS[topic.upper()]
        url = f"https://news.google.com/rss/topics/{tid}?hl=en-US&gl=US&ceid=US:en"
    else:
        url = "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"

    resp = await client.get(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; FleetBot/1.0)",
        "Accept": "application/rss+xml, application/xml, text/xml",
    })
    resp.raise_for_status()

    # Parse RSS XML
    root = ET.fromstring(resp.text)
    channel = root.find("channel")
    items = channel.findall("item") if channel is not None else []

    articles = []
    for item in items[:limit]:
        title = item.findtext("title", "")
        link = item.findtext("link", "")
        pub_date = item.findtext("pubDate", "")
        source = item.findtext("source", "")

        # Google News titles often end with " - Source Name"
        source_from_title = ""
        if " - " in title:
            parts = title.rsplit(" - ", 1)
            title = parts[0]
            source_from_title = parts[1]

        articles.append({
            "title": title,
            "url": link,
            "source": source or source_from_title,
            "published": pub_date,
        })

    return {
        "query": query,
        "topic": topic,
        "count": len(articles),
        "articles": articles,
    }


async def fetch_gdelt_trending(limit: int = 10) -> dict:
    """Fetch trending news from GDELT GEO 2.0 API. Free, no key.

    Returns the most discussed events globally in the last 24 hours.
    """
    client = await get_client()

    resp = await client.get(
        "https://api.gdeltproject.org/api/v2/doc/doc",
        params={
            "query": "",
            "mode": "artlist",
            "maxrecords": limit,
            "format": "json",
            "sort": "hybridrel",
            "timespan": "24h",
        },
    )
    resp.raise_for_status()
    data = resp.json()

    articles = []
    for item in data.get("articles", [])[:limit]:
        articles.append({
            "title": item.get("title"),
            "url": item.get("url"),
            "source": item.get("domain"),
            "language": item.get("language"),
            "seendate": item.get("seendate"),
            "tone": item.get("tone"),
        })

    return {
        "source": "gdelt",
        "timespan": "24h",
        "count": len(articles),
        "articles": articles,
    }
