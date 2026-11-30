import json
import re
from datetime import datetime, timedelta, timezone

import feedparser
import requests

from sources import discovery_entries

DAYS_WINDOW = 7


RSS_FEEDS = [
    (
        "TechCrunch Venture",
        "https://techcrunch.com/category/venture/feed/",
    ),
    (
        "TechCrunch Startups",
        "https://techcrunch.com/startups/feed/",
    ),
    (
        "VentureBeat",
        "https://venturebeat.com/feed/",
    ),
    (
        "Crunchbase News",
        "https://news.crunchbase.com/feed/",
    ),
    (
        "Sifted",
        "https://sifted.eu/feed/",
    ),
    (
        "StrictlyVC",
        "https://strictlyvc.com/feed/",
    ),
]


STRONG_KEYWORDS = [
    "funding",
    "raises",
    "raised",
    "raise",
    "seed",
    "pre-seed",
    "series a",
    "series b",
    "series c",
    "series d",
    "venture",
    "investment",
    "backed",
    "million",
    "billion",
    "round",
    "valuation",
    "fund",
    "led by",
]


WEAK_KEYWORDS = [
    "startup",
    "founded",
    "launch",
    "growth",
    "expansion",
    "ai",
    "saas",
    "fintech",
    "healthtech",
    "b2b",
    "platform",
    "software",
]


BLOCKLIST = [
    "career advice",
    "podcast",
    "webinar",
    "obituary",
    "tutorial",
    "how to",
    "layoff",
    "bankruptcy",
    "shutdown",
]


def is_likely_text_model(model_id):
    """
    Tries to exclude obviously unsuitable speech,
    moderation, embedding, and TTS models.
    """

    model_lower = model_id.lower()

    excluded_terms = [
        "whisper",
        "speech",
        "tts",
        "embedding",
        "moderation",
        "guard",
    ]

    return not any(
        term in model_lower
        for term in excluded_terms
    )


def choose_default_model(model_ids):
    """
    Pick a preferred model only if Groq says
    it is actually available to this key.
    """

    if not model_ids:
        return None

    preferred_models = [
        "llama-3.1-8b-instant",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "moonshotai/kimi-k2-instruct",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "meta-llama/llama-4-maverick-17b-128e-instruct",
    ]

    for preferred in preferred_models:

        if preferred in model_ids:
            return preferred

    text_models = [
        model_id
        for model_id in model_ids
        if is_likely_text_model(
            model_id
        )
    ]

    if text_models:
        return text_models[0]

    return model_ids[0]


# =============================================================================
# ARTICLE FETCHING
# =============================================================================

def fetch_article_content(url):
    """
    Optional deep article fetch through Jina Reader.
    """

    if not url:
        return ""

    try:

        jina_url = (
            f"https://r.jina.ai/{url}"
        )

        response = requests.get(
            jina_url,
            headers={
                "Accept": "text/plain",
                "User-Agent":
                    "StartupSignalTracker/1.0",
            },
            timeout=15,
        )

        if response.status_code == 200:

            return response.text[:4000]

    except Exception:
        pass

    return ""


# =============================================================================
# RSS
# =============================================================================

def get_entry_date(entry):

    published = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if not published:
        return None

    try:

        return datetime(
            *published[:6],
            tzinfo=timezone.utc,
        )

    except Exception:

        return None


def fetch_rss_entries(include_discovery=True):

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(days=DAYS_WINDOW)
    )

    results = []

    seen_links = set()
    seen_titles = set()

    for source_name, feed_url in RSS_FEEDS:

        try:

            response = requests.get(feed_url, timeout=20)
            response.raise_for_status()
            feed = feedparser.parse(response.content)

            for entry in feed.entries:

                title = (
                    entry
                    .get("title", "")
                    .strip()
                )

                link = (
                    entry
                    .get("link", "")
                    .strip()
                )

                summary = (
                    entry
                    .get("summary", "")
                    or ""
                )

                if not title:
                    continue

                title_lower = (
                    title.lower()
                )

                if title_lower in seen_titles:
                    continue

                if (
                    link
                    and link in seen_links
                ):
                    continue

                if any(
                    blocked
                    in title_lower
                    for blocked
                    in BLOCKLIST
                ):
                    continue

                article_date = (
                    get_entry_date(entry)
                )

                if (
                    article_date
                    and article_date < cutoff
                ):
                    continue

                searchable_text = (
                    title_lower
                    + " "
                    + summary.lower()
                )

                strong_hit = any(
                    keyword
                    in searchable_text
                    for keyword
                    in STRONG_KEYWORDS
                )

                weak_hits = sum(
                    1
                    for keyword
                    in WEAK_KEYWORDS
                    if keyword
                    in searchable_text
                )

                if (
                    not strong_hit
                    and weak_hits < 2
                ):
                    continue

                seen_titles.add(
                    title_lower
                )

                if link:
                    seen_links.add(
                        link
                    )

                results.append(
                    {
                        "title": title,
                        "summary":
                            summary[:1200],
                        "link": link,
                        "source":
                            source_name,
                        "published":
                            article_date,
                    }
                )

        except Exception as e:

            print(
                f"RSS error for "
                f"{source_name}: {e}"
            )

    if include_discovery:
        results.extend(discovery_entries(DAYS_WINDOW))

    results.sort(
        key=lambda item:
            item["published"]
            or datetime(
                2000,
                1,
                1,
                tzinfo=timezone.utc,
            ),
        reverse=True,
    )

    return results


# =============================================================================
# JSON PARSER
# =============================================================================

def parse_json_response(raw_text):
    """
    Handles:
    - pure JSON
    - ```json ... ```
    - extra text surrounding JSON
    """

    if not raw_text:

        raise ValueError(
            "Model returned an empty response."
        )

    text = raw_text.strip()

    text = re.sub(
        r"^```json\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"^```\s*",
        "",
        text,
    )

    text = re.sub(
        r"\s*```$",
        "",
        text,
    )

    text = text.strip()

    # First attempt
    try:

        return json.loads(
            text
        )

    except json.JSONDecodeError:
        pass

    # Find first JSON object
    first_brace = text.find("{")
    last_brace = text.rfind("}")

    if (
        first_brace == -1
        or last_brace == -1
        or last_brace <= first_brace
    ):

        raise ValueError(
            "Could not find a JSON object "
            "in the model response."
        )

    possible_json = text[
        first_brace:
        last_brace + 1
    ]

    return json.loads(
        possible_json
    )


# =============================================================================
# STARTUP ANALYSIS
# =============================================================================

def analyze_startup(
    client,
    model_id,
    entry,
    article_content="",
):

    article_text = f"""
SOURCE:
{entry.get("source", "Unknown")}

HEADLINE:
{entry.get("title", "")}

RSS SUMMARY:
{entry.get("summary", "")}
"""

    article_content = article_content or entry.get("article_content", "")
    if article_content:

        article_text += f"""

ARTICLE CONTENT:
{article_content}
"""

    discovery_rule = ""
    if entry.get("signal_type") == "YC launch":
        discovery_rule = (
            f'This is a YC launch for {entry["company"]}. Use the named company. '
            "Score it as a discovery lead even if no funding is mentioned. "
            "Set funding fields to Unknown unless explicitly documented."
        )

    prompt = f"""
{discovery_rule}
You are analyzing recent startup funding news.

Your job has two parts:

1. Determine whether this article describes a startup or
technology company that recently raised or is actively
raising investment.

2. If it does, evaluate whether the company is a useful
job-search target for the following Product Manager.

CANDIDATE BACKGROUND:

- Around 8 years across product, engineering and consulting
- Product management
- Enterprise technology
- Data platforms
- AI products
- Generative AI
- Technical product management
- SaaS
- B2B
- Business transformation
- MBA
- Interested in growing technology companies

FIT SCORE:

9-10:
Excellent fit. Strong overlap with AI, enterprise software,
data, SaaS, fintech, healthcare technology, infrastructure,
workflow software, supply chain technology or B2B products.

7-8:
Strong potential company for Product Manager outreach.

5-6:
Possible opportunity but moderate relevance.

3-4:
Weak relevance.

1-2:
Poor target.

ACTION RULES:

8-10 = reach out now
5-7 = monitor
1-4 = skip

IMPORTANT:

- A venture capital firm raising a new VC fund is NOT a startup
  funding event.
- An investor announcing a fund is NOT a startup funding event.
- A weekly funding roundup describing many companies should
  normally be marked false because it is not one specific
  startup.
- An article only discussing an industry trend is NOT a
  specific startup funding event.
- An acquisition without a financing round is NOT automatically
  a funding event.
- Do not invent facts. Only include people explicitly named in the supplied material.
- Copy LinkedIn profile URLs only if present in the supplied material. Never infer a URL.
- If information is unavailable, use "Unknown".
- fit_score must be an integer from 1 through 10.
- Return ONLY valid JSON.
- Do not include markdown.
- Do not include explanation outside the JSON.

RETURN THIS EXACT STRUCTURE:

{{
  "is_funding_event": true,
  "company": "Company Name",
  "amount": "$25M",
  "stage": "Series A",
  "sector": "Enterprise AI",
  "key_people": [{{"name": "Full name", "role": "Founder", "linkedin": ""}}],
  "hq": "San Francisco, US",
  "fit_score": 9,
  "action": "reach out now",
  "reason": "Short explanation of why this startup fits the candidate."
}}

ARTICLE:

{article_text}
"""

    try:

        response = (
            client
            .chat
            .completions
            .create(
                model=model_id,
                messages=[
                    {
                        "role":
                            "system",
                        "content":
                            (
                                "You are a startup "
                                "funding data analyst. "
                                "Return valid JSON only."
                            ),
                    },
                    {
                        "role":
                            "user",
                        "content":
                            prompt,
                    },
                ],
                temperature=0.1,
                max_tokens=600,
            )
        )

        raw_text = (
            response
            .choices[0]
            .message
            .content
        )

        result = parse_json_response(
            raw_text
        )

        if not isinstance(
            result,
            dict,
        ):

            raise ValueError(
                "Model output was JSON but "
                "not a JSON object."
            )

        # ---------------------------------------------------------
        # Defaults
        # ---------------------------------------------------------

        result.setdefault(
            "is_funding_event",
            False,
        )

        result.setdefault(
            "company",
            "Unknown",
        )

        result.setdefault(
            "amount",
            "Unknown",
        )

        result.setdefault(
            "stage",
            "Unknown",
        )

        result.setdefault(
            "sector",
            "Unknown",
        )

        result.setdefault(
            "key_people",
            "Unknown",
        )

        result.setdefault(
            "hq",
            "Unknown",
        )

        result.setdefault(
            "fit_score",
            5,
        )

        result.setdefault(
            "action",
            "monitor",
        )

        result.setdefault(
            "reason",
            "",
        )

        # ---------------------------------------------------------
        # Normalize funding flag
        # ---------------------------------------------------------

        funding_value = (
            result.get(
                "is_funding_event",
                False,
            )
        )

        if isinstance(
            funding_value,
            str,
        ):

            funding_value = (
                funding_value
                .strip()
                .lower()
                in [
                    "true",
                    "yes",
                    "1",
                ]
            )

        result[
            "is_funding_event"
        ] = bool(
            funding_value
        )

        # ---------------------------------------------------------
        # Normalize company
        # ---------------------------------------------------------

        company = str(
            entry.get("company") or result.get(
                "company",
                "Unknown",
            )
        ).strip()

        if not company:

            company = "Unknown"

        result[
            "company"
        ] = company

        # ---------------------------------------------------------
        # Normalize score
        # ---------------------------------------------------------

        try:

            score = int(
                result.get(
                    "fit_score",
                    5,
                )
            )

        except Exception:

            score = 5

        score = max(
            1,
            min(
                10,
                score,
            ),
        )

        result[
            "fit_score"
        ] = score

        # ---------------------------------------------------------
        # Force consistent action
        # ---------------------------------------------------------

        if score >= 8:

            result[
                "action"
            ] = "reach out now"

        elif score >= 5:

            result[
                "action"
            ] = "monitor"

        else:

            result[
                "action"
            ] = "skip"

        return result, None

    except Exception as e:

        return None, str(e)


def make_lead(analysis, entry, article_content=""):
    from urllib.parse import quote_plus, urlsplit

    def safe_web_url(value):
        try:
            url = urlsplit(value)
            return value if url.scheme == "https" and url.hostname and not url.username else ""
        except (TypeError, ValueError):
            return ""

    lead = {field: str(analysis.get(field) or "Unknown") for field in (
        "company", "amount", "stage", "sector", "hq", "reason", "action"
    )}
    lead["fit_score"] = analysis.get("fit_score", 5)
    lead["source"] = entry["source"]
    lead["link"] = safe_web_url(entry["link"])
    lead["title"] = entry["title"]
    lead["published"] = entry["published"].isoformat() if entry["published"] else ""
    lead["signal_type"] = entry.get("signal_type", "Funding coverage")
    lead["company_url"] = safe_web_url(entry.get("company_url", ""))
    material = " ".join((entry["title"], entry["summary"], article_content, entry.get("article_content", "")))
    people = analysis.get("key_people")
    lead["people"] = []
    if isinstance(people, list):
        for person in people[:3]:
            if not isinstance(person, dict):
                continue
            name = str(person.get("name") or "").strip()
            if not name or name.casefold() not in material.casefold():
                continue
            linkedin = safe_web_url(str(person.get("linkedin") or ""))
            if not re.fullmatch(r"https://(?:[\w-]+\.)?linkedin\.com/in/[\w%.-]+/?", linkedin) or linkedin not in material:
                linkedin = ""
            lead["people"].append({
                "name": name,
                "role": str(person.get("role") or "Role unavailable"),
                "linkedin": linkedin,
                "search_url": "https://www.linkedin.com/search/results/people/?keywords="
                + quote_plus(name + " " + lead["company"]),
            })
    if lead["signal_type"] == "YC launch":
        lead.update(amount="Unknown", stage="Unknown")
        if lead["action"] == "reach out now":
            lead["action"] = "monitor"
    lead["key_people"] = ", ".join(person["name"] for person in lead["people"])
    return lead
