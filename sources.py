import csv
import json
from io import StringIO

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup


def recent_date(value, cutoff):
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if date.tzinfo and cutoff <= date <= datetime.now(timezone.utc):
            return date
    except (AttributeError, ValueError):
        pass
    return None


def yc_launches(cutoff):
    response = requests.get("https://www.ycombinator.com/launches",
                            headers={"Accept": "application/json"}, timeout=20)
    response.raise_for_status()
    entries = []
    for item in response.json()["hits"]:
        date = recent_date(item["created_at"], cutoff)
        company = item.get("company") or {}
        if date and company.get("name"):
            entries.append({
                "source": "Y Combinator", "title": item["title"], "summary": item.get("tagline") or "",
                "link": item["search_path"], "published": date, "signal_type": "YC launch",
                "company": company["name"], "company_url": company.get("url") or "",
            })
    return entries


def a16z_investments(cutoff):
    response = requests.get("https://a16z.com/portfolio/", timeout=20)
    response.raise_for_status()
    portfolio = BeautifulSoup(response.content, "html.parser")
    links = dict.fromkeys(
        link["href"] for link in portfolio.select('a[href^="https://a16z.com/announcement/investing-in-"]')
    )
    entries = []
    for link in list(links)[:20]:
        try:
            page = requests.get(link, timeout=15)
            page.raise_for_status()
        except requests.RequestException:
            continue
        article = BeautifulSoup(page.content, "html.parser")
        published = article.select_one('meta[property="article:published_time"]')
        if published:
            date = recent_date(published.get("content"), cutoff)
        else:
            date = None
            for script in article.select('script[type="application/ld+json"]'):
                try:
                    data = json.loads(script.get_text())
                except ValueError:
                    continue
                for node in data.get("@graph", [data]) if isinstance(data, dict) else []:
                    date = recent_date(node.get("datePublished"), cutoff)
                    if date:
                        break
                if date:
                    break
        title = article.select_one('meta[property="og:title"]')
        summary = article.select_one('meta[property="og:description"]')
        if date and title:
            body = article.select_one("article") or article
            profile_links = [link["href"] for link in body.select('a[href*="linkedin.com/in/"]')]
            article_content = body.get_text(" ", strip=True)[:7500]
            entries.append({
                "source": "a16z", "title": title["content"].split(" | ")[0],
                "summary": summary["content"] if summary else "",
                "link": link, "published": date, "signal_type": "Investment announcement",
                "article_content": article_content + " " + " ".join(profile_links[:5]),
            })
    return entries


EXTRA_SOURCES = {"Y Combinator": yc_launches, "a16z": a16z_investments}


def discovery_entries(days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    for name, fetch in EXTRA_SOURCES.items():
        try:
            yield from sorted(fetch(cutoff), key=lambda entry: entry["published"], reverse=True)[:6]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            print(f"{name} unavailable ({type(error).__name__})")


def check_pm_jobs(board):
    provider, slug = board.split("/", 1)
    if provider == "greenhouse":
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    elif provider == "lever":
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    else:
        raise ValueError("Unsupported job board")
    if not slug.isascii() or not slug.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid job board slug")
    response = requests.get(url, timeout=12)
    response.raise_for_status()
    data = response.json()
    jobs = data["jobs"] if provider == "greenhouse" else data
    results = []
    for job in jobs:
        title = job.get("title") or job.get("text") or ""
        url = job.get("absolute_url") or job.get("hostedUrl") or ""
        lower = title.lower()
        if any(term in lower for term in ("product manager", "head of product", "director of product", "vp of product")):
            if urlsplit(url).scheme == "https":
                results.append({"title": title, "url": url})
    return results[:5]


def read_funding_export(content, provider, make_lead):
    """Normalize a private CSV with at least a company header."""
    reader = csv.DictReader(StringIO(content.decode("utf-8-sig")))
    if "company" not in (reader.fieldnames or []):
        raise ValueError("Rename the company name column to company before importing.")
    leads = []
    for row in reader:
        company = (row.get("company") or "").strip()
        if not company:
            continue
        contact = {
            "name": row.get("contact_name") or "",
            "role": row.get("contact_title") or "",
            "linkedin": row.get("linkedin_url") or "",
        }
        analysis = {
            field: row.get(field) for field in ("amount", "stage", "sector", "hq")
        }
        analysis.update(company=company, fit_score=None, action="monitor",
                        reason="Imported for review", key_people=[contact])
        entry = {
            "title": company, "summary": contact["name"] + " " + contact["linkedin"],
            "source": provider, "link": row.get("source_url") or "",
            "company_url": row.get("company_url") or "", "published": None,
            "signal_type": "Imported funding",
        }
        lead = make_lead(analysis, entry)
        lead["published"] = row.get("date") or ""
        leads.append(lead)
    return leads
