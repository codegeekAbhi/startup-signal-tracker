"""Build the public news feed independently of Groq scoring."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import requests
from bs4 import BeautifulSoup

from pipeline import RSS_FEEDS, get_entry_date


SITE = Path(__file__).parent / "site"
ARCHIVE = "https://codegeekabhi.github.io/startup-signal-tracker/news.json"
TECHCRUNCH_POSTS = "https://techcrunch.com/wp-json/wp/v2/posts"
NEWS_FEEDS = [*RSS_FEEDS, ("TechCrunch", "https://techcrunch.com/feed/")]
TOPICS = {
    "Funding": r"\b(?:raises?|raised|funding|seed round|series [a-f]|investment round|valuation)\b",
    "Acquisitions": r"\b(?:acquires?|acquired|acquisition|buyout|merger|merges?)\b",
    "Product launches": r"\b(?:launch(?:es|ed)?|unveils?|releases?|rolls out|introduces?|debuts?)\b",
    "AI & tech": r"\b(?:ai|artificial intelligence|chips?|robot(?:s|ics)?|cybersecurity|software|llms?)\b",
}


def https_url(value):
    try:
        url = urlsplit(value or "")
    except ValueError:
        return ""
    return url.geturl() if url.scheme == "https" and url.hostname and not url.username else ""


def canonical_url(link):
    parts = urlsplit(link)
    params = sorted((key, value) for key, value in parse_qsl(parts.query)
                    if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"})
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(params), ""))


def make_story(title, link, date, source, image=""):
    title = " ".join(BeautifulSoup(title or "", "html.parser").get_text(" ", strip=True).split())
    link = https_url(link)
    if not title or not link or not date:
        return None
    topic = next((name for name, pattern in TOPICS.items() if re.search(pattern, title, re.I)), "Tech & startups")
    return {
        "title": title, "url": canonical_url(link), "published": date.isoformat(),
        "source": source, "topic": topic, "image": https_url(image),
    }


def feed_image(entry):
    media = entry.get("media_thumbnail", []) + entry.get("media_content", [])
    media += [item for item in entry.get("links", []) if item.get("type", "").startswith("image/")]
    for item in media:
        media_type = item.get("type", "")
        if (media_type and not media_type.startswith("image/")) or item.get("medium") in ("video", "audio"):
            continue
        image = https_url(item.get("url") or item.get("href"))
        if image:
            return image
    return ""


def fetch_feed(feed):
    source, url = feed
    try:
        response = requests.get(url, timeout=12)
        response.raise_for_status()
        return [
            make_story(item.get("title"), item.get("link"), get_entry_date(item),
                       "TechCrunch" if source.startswith("TechCrunch") else source, feed_image(item))
            for item in feedparser.parse(response.content).entries
        ]
    except requests.RequestException as error:
        print(f"{source} news feed unavailable ({type(error).__name__})")
        return []


def fetch_techcrunch_posts(cutoff):
    stories = []
    for page in range(1, 11):
        try:
            response = requests.get(TECHCRUNCH_POSTS, params={
                "after": cutoff.isoformat(timespec="seconds"),
                "per_page": 100, "page": page,
                "_fields": "title,link,date_gmt,jetpack_featured_media_url",
            }, timeout=20)
            response.raise_for_status()
            posts = response.json()
            for post in posts:
                date = datetime.fromisoformat(post["date_gmt"]).replace(tzinfo=timezone.utc)
                stories.append(make_story(post["title"]["rendered"], post["link"], date, "TechCrunch",
                                          post.get("jetpack_featured_media_url")))
            if page >= int(response.headers.get("X-WP-TotalPages", page)):
                break
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            print(f"TechCrunch backfill stopped at page {page} ({type(error).__name__})")
            break
    return stories


def read_previous():
    try:
        response = requests.get(ARCHIVE, timeout=12)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}
    except (requests.RequestException, ValueError) as error:
        print(f"Previous news snapshot unavailable ({type(error).__name__})")
        return {}


def merge_stories(stories, cutoff, now):
    unique = {}
    titles = {}
    for story in stories:
        if not story or not https_url(story.get("url")):
            continue
        try:
            date = datetime.fromisoformat(story["published"])
        except (KeyError, TypeError, ValueError):
            continue
        if date.tzinfo is None or not cutoff <= date <= now:
            continue
        title = " ".join(re.findall(r"\w+", story.get("title", "").casefold()))
        if not title:
            continue
        url = canonical_url(story["url"])
        key = url if url in unique else titles.get(title, url)
        if key not in unique or (not unique[key].get("image") and story.get("image")):
            unique[key] = {**story, "url": url}
        titles[title] = key
    return sorted(unique.values(), key=lambda story: datetime.fromisoformat(story["published"]), reverse=True)


def refresh_news():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    previous = read_previous()
    old_stories = previous.get("stories", [])
    try:
        previous_update = datetime.fromisoformat(previous.get("updated", ""))
        full_backfill = (
            not previous.get("techcrunch_thumbnails")
            or not old_stories
            or now - previous_update > timedelta(days=2)
        )
    except (TypeError, ValueError):
        full_backfill = True
    with ThreadPoolExecutor(max_workers=5) as executor:
        current = [story for feed in executor.map(fetch_feed, NEWS_FEEDS) for story in feed]
    # The RSS feed often has headlines without artwork. Query the publisher's
    # archive on every refresh so new articles get their featured images.
    image_cutoff = cutoff if full_backfill else now - timedelta(days=3)
    techcrunch_posts = fetch_techcrunch_posts(image_cutoff)
    current.extend(techcrunch_posts)
    stories = merge_stories([*current, *old_stories], cutoff, now)
    if not stories:
        raise SystemExit("No articles found in the news feeds or archive.")
    companies_by_article = {}
    signals = SITE / "signals.json"
    if signals.exists():
        for lead in json.loads(signals.read_text(encoding="utf-8"))["leads"]:
            for signal in lead.get("signals", [lead]):
                link = https_url(signal.get("link"))
                if link:
                    companies_by_article[canonical_url(link)] = lead["company"]
    for story in stories:
        story.pop("company", None)
        if story["url"] in companies_by_article:
            story["company"] = companies_by_article[story["url"]]
    updated = now.isoformat(timespec="seconds") if any(current) else previous["updated"]
    payload = {
        "updated": updated,
        "stories": stories,
        "techcrunch_thumbnails": bool(
            previous.get("techcrunch_thumbnails") or any(
                story and story["image"] for story in techcrunch_posts
            )
        ),
    }
    (SITE / "news.json").write_text(json.dumps(payload), encoding="utf-8")
    print(f"News snapshot contains {len(stories)} articles from the last 30 days.")


if __name__ == "__main__":
    refresh_news()
