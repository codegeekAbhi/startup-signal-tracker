import json
import os
import time
import unicodedata
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from groq import Groq
from bs4 import BeautifulSoup

from pipeline import analyze_startup, choose_default_model, fetch_rss_entries, make_lead
from sources import check_pm_jobs
from workbook import build_workbook


def company_key(name):
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if c.isalnum())


SIGNALS_URL = "https://codegeekabhi.github.io/startup-signal-tracker/signals.json"


def signal_date(value):
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return date if date.tzinfo else None
    except (AttributeError, ValueError):
        return None


def previous_signals():
    response = requests.get(SIGNALS_URL, timeout=15)
    if response.status_code == 404:
        return {}
    response.raise_for_status()
    return response.json()


def merge_recent_leads(previous, fresh, now):
    cutoff = now - timedelta(days=366)
    archive = {}
    for lead in previous.get("leads", []):
        seen = lead.get("last_seen") or previous.get("updated")
        recent_signals = []
        for signal in lead.get("signals", [lead]):
            date = signal_date(signal.get("published") or seen)
            if date and cutoff <= date <= now:
                recent_signals.append(signal)
        if recent_signals:
            retained = {**lead, "signals": recent_signals, "last_seen": seen}
            jobs_checked = signal_date(retained.get("jobs_checked"))
            if not jobs_checked or jobs_checked < now - timedelta(hours=24):
                retained.pop("jobs", None)
                retained.pop("jobs_checked", None)
            archive[company_key(lead["company"])] = retained
    for key, lead in fresh.items():
        existing = archive.get(key, {})
        links = {}
        for signal in [*lead["signals"], *existing.get("signals", [])]:
            links.setdefault(signal.get("link") or signal["title"], signal)
        prior_date = signal_date(existing.get("published"))
        fresh_date = signal_date(lead.get("published"))
        primary = existing if prior_date and (not fresh_date or prior_date > fresh_date) else lead
        archive[key] = {
            **primary, "signals": sorted(links.values(), key=lambda item: item.get("published") or "", reverse=True), "last_seen": now.isoformat(timespec="seconds"),
            "people": lead["people"] or existing.get("people", []),
            "key_people": lead["key_people"] or existing.get("key_people", ""),
            "company_url": lead["company_url"] or existing.get("company_url", ""),
            "careers_url": existing.get("careers_url", ""),
        }
    return archive


def months_ago(value, count):
    year, month = divmod(value.year * 12 + value.month - 1 - count, 12)
    month += 1
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def historical_entries(now, completed):
    windows = [(months_ago(now, age), months_ago(now, age - 1))
               for age in (2, 6, 9, 12, 1, 3, 4, 5, 7, 8, 10, 11)]
    entries = []
    attempted = set()
    for start, end in [(start, end) for start, end in windows
                       if start.strftime("%Y-%m") not in completed][:4]:
        key = start.strftime("%Y-%m")
        try:
            response = requests.get("https://techcrunch.com/wp-json/wp/v2/posts", params={
                "search": "raises", "after": start.isoformat(timespec="seconds"),
                "before": end.isoformat(timespec="seconds"), "per_page": 4,
                "_fields": "title,excerpt,link,date_gmt",
            }, timeout=12)
            response.raise_for_status()
            for post in response.json():
                published = signal_date(post["date_gmt"] + "+00:00")
                if published and start <= published < end:
                    entries.append({
                        "title": BeautifulSoup(post["title"]["rendered"], "html.parser").get_text(" ", strip=True),
                        "summary": BeautifulSoup(post["excerpt"]["rendered"], "html.parser").get_text(" ", strip=True),
                        "link": post["link"], "published": published,
                        "source": "TechCrunch", "archive_window": key,
                    })
            attempted.add(key)
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            print(f"Historical window {key} unavailable ({type(error).__name__})")
    return entries, attempted


def refresh():
    client = Groq(timeout=30, max_retries=1)
    model = os.getenv("GROQ_MODEL") or choose_default_model([m.id for m in client.models.list().data])
    if not model:
        raise SystemExit("No Groq model is available")

    now = datetime.now(timezone.utc)
    previous = previous_signals()
    completed = {
        key for key in previous.get("historical_windows", [])
        if key >= months_ago(now, 12).strftime("%Y-%m")
    }
    history, attempted = historical_entries(now, completed)
    entries = fetch_rss_entries()
    # Reserve room for each discovery source before filling from news.
    discovery = [entry for entry in entries if "signal_type" in entry]
    news = [entry for entry in entries if "signal_type" not in entry]
    leads = {}
    for entry in discovery + news[:30] + history:
        analysis, error = analyze_startup(client, model, entry)
        if error:
            attempted.discard(entry.get("archive_window"))
            print(f'Analysis failed for {entry["source"]}')
        elif analysis.get("is_funding_event") or entry.get("signal_type") == "YC launch":
            lead = make_lead(analysis, entry)
            if lead["company"] == "Unknown":
                continue
            key = company_key(lead["company"])
            if not key:
                continue
            if key not in leads:
                leads[key] = lead
                lead["signals"] = []
            company = leads[key]
            company["signals"].append({k: lead[k] for k in ("title", "source", "link", "published", "signal_type", "stage", "amount")})
            if company["signal_type"] == "YC launch" and lead["signal_type"] != "YC launch":
                lead["signals"] = company["signals"]
                lead["people"] = lead["people"] or company["people"]
                lead["key_people"] = lead["key_people"] or company["key_people"]
                lead["company_url"] = lead["company_url"] or company["company_url"]
                leads[key] = lead
        time.sleep(0.4)
    results_by_company = merge_recent_leads(previous, leads, now)
    if not results_by_company:
        raise SystemExit("No recent leads collected. The previous Pages deployment will remain available.")
    print(f"Scored {len(leads)} companies this run; publishing {len(results_by_company)} recent companies.")

    boards = json.loads(os.getenv("PM_JOB_BOARDS") or "{}")
    updated = now.isoformat(timespec="seconds")
    for company in results_by_company.values():
        board = boards.get(company["company"])
        if board:
            try:
                company["jobs"] = check_pm_jobs(board)
                company["jobs_checked"] = updated
                provider, slug = board.split("/", 1)
                host = "job-boards.greenhouse.io" if provider == "greenhouse" else "jobs.lever.co"
                company["careers_url"] = f"https://{host}/{slug}"
            except Exception as error:
                print(f'Job board unavailable ({type(error).__name__})')

    results = sorted(results_by_company.values(), key=lambda item: item["fit_score"], reverse=True)
    site = Path(__file__).parent / "site"
    (site / "signals.json").write_text(json.dumps({"updated": updated, "leads": results, "historical_windows": sorted(completed | attempted)}), encoding="utf-8")
    (site / "startup-signal-tracker.xlsx").write_bytes(build_workbook(results, updated))


if __name__ == "__main__":
    refresh()
