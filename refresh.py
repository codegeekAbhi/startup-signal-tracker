import json
import os
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from groq import Groq

from pipeline import analyze_startup, choose_default_model, fetch_rss_entries, make_lead
from sources import check_pm_jobs
from workbook import build_workbook


def company_key(name):
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if c.isalnum())


def refresh():
    client = Groq(timeout=30, max_retries=1)
    model = os.getenv("GROQ_MODEL") or choose_default_model([m.id for m in client.models.list().data])
    if not model:
        raise SystemExit("No Groq model is available")

    entries = fetch_rss_entries()
    # Reserve room for each discovery source before filling from news.
    discovery = [entry for entry in entries if "signal_type" in entry]
    news = [entry for entry in entries if "signal_type" not in entry]
    leads = {}
    for entry in discovery + news[:30]:
        analysis, error = analyze_startup(client, model, entry)
        if error:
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
            company["signals"].append({k: lead[k] for k in ("title", "source", "link", "published", "signal_type")})
            if company["signal_type"] == "YC launch" and lead["signal_type"] != "YC launch":
                lead["signals"] = company["signals"]
                lead["people"] = lead["people"] or company["people"]
                lead["key_people"] = lead["key_people"] or company["key_people"]
                lead["company_url"] = lead["company_url"] or company["company_url"]
                leads[key] = lead
        time.sleep(0.4)
    if not leads:
        raise SystemExit("No leads collected. The previous Pages deployment will remain available.")

    boards = json.loads(os.getenv("PM_JOB_BOARDS") or "{}")
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for company in leads.values():
        board = boards.get(company["company"])
        if board:
            try:
                company["jobs"] = check_pm_jobs(board)
                company["jobs_checked"] = updated
            except Exception as error:
                print(f'Job board unavailable ({type(error).__name__})')

    results = sorted(leads.values(), key=lambda item: item["fit_score"], reverse=True)
    site = Path(__file__).parent / "site"
    (site / "signals.json").write_text(json.dumps({"updated": updated, "leads": results}), encoding="utf-8")
    (site / "startup-signal-tracker.xlsx").write_bytes(build_workbook(results, updated))


if __name__ == "__main__":
    refresh()
