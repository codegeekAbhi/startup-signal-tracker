from io import BytesIO

import xlsxwriter


def build_workbook(leads, updated):
    buffer = BytesIO()
    fields = {
        "company": "Company", "fit_score": "PM fit", "action": "Action",
        "signal_type": "Signal", "published": "Source date", "amount": "Amount",
        "stage": "Stage", "sector": "Sector", "hq": "HQ", "reason": "Fit rationale",
        "source": "Source", "link": "Source URL", "company_url": "Company URL",
        "key_people": "Key people",
    }
    with xlsxwriter.Workbook(buffer, {
        "in_memory": True, "strings_to_formulas": False, "strings_to_urls": False,
    }) as book:
        header = book.add_format({"bold": True, "bg_color": "#163340", "font_color": "#FFFFFF"})
        signals = book.add_worksheet("Signals")
        signals.write_row(0, 0, list(fields.values()) + ["Run timestamp"], header)
        signals.freeze_panes(1, 1)
        signals.set_column(0, len(fields), 20)
        signals.set_column(9, 9, 42)
        people = book.add_worksheet("People")
        people.write_row(0, 0, ["Company", "Name", "Title", "LinkedIn profile", "LinkedIn search"], header)
        people.freeze_panes(1, 1)
        people.set_column(0, 2, 25)
        people.set_column(3, 4, 50)
        sources = book.add_worksheet("Source links")
        sources.write_row(0, 0, ["Company", "Signal", "Source", "Title", "Published", "URL"], header)
        sources.set_column(0, 5, 25)
        sources.set_column(3, 3, 45)
        sources.set_column(5, 5, 50)
        jobs = book.add_worksheet("PM openings")
        jobs.write_row(0, 0, ["Company", "Title", "Posting URL", "Last checked"], header)
        jobs.set_column(0, 3, 30)
        jobs.set_column(2, 2, 50)
        contact_row = source_row = job_row = 1
        for row, lead in enumerate(leads, 1):
            signals.write_row(row, 0, [lead.get(field, "") for field in fields] + [updated])
            for person in lead["people"]:
                people.write_row(contact_row, 0, [
                    lead["company"], person["name"], person["role"],
                    person["linkedin"], person["search_url"],
                ])
                contact_row += 1
            for signal in lead.get("signals", [lead]):
                sources.write_row(source_row, 0, [lead["company"]] + [
                    signal.get(key, "") for key in ("signal_type", "source", "title", "published", "link")
                ])
                source_row += 1
            for job in lead.get("jobs", []):
                jobs.write_row(job_row, 0, [lead["company"], job["title"], job["url"], lead["jobs_checked"]])
                job_row += 1
        signals.autofilter(0, 0, len(leads), len(fields))
    return buffer.getvalue()
