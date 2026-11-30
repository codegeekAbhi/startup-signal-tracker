# Startup Signal Tracker

Find recent funding announcements and YC launches, rank startups by PM fit, and review source links, people, and configured job boards. The Python pipeline uses Groq directly.

## Live dashboard

[Open Startup Signal Tracker on GitHub Pages](https://codegeekabhi.github.io/startup-signal-tracker/)

Search startups by company, sector, or contact. Filter by funding stage, signal type, or live PM opening. Each company card shows its PM-fit score, source links, and any named contacts. When a source provides a LinkedIn profile link, the card shows it. Otherwise, it offers a LinkedIn people search.

Click **Save run to Excel** to download the full snapshot, including source links, contacts, and checked job listings. The dashboard shows when the latest snapshot was generated.

## Publish on GitHub Pages

1. Open **Settings → Pages** and set **Source** to **GitHub Actions**.
2. Add a repository Actions secret named `GROQ_API_KEY` under **Settings → Secrets and variables → Actions**.
3. Confirm that `.github/workflows/pages.yml`, `requirements-refresh.txt`, and the `site/` folder are on `main`. The workflow runs automatically when changes land on `main`. To run it manually, open [Actions](https://github.com/codegeekAbhi/startup-signal-tracker/actions), select **Refresh and publish tracker**, and click **Run workflow**.
4. Once deployment succeeds, open **Settings → Pages → Visit site** to confirm the dashboard is live.
5. Optional Actions variables:
   - `GROQ_MODEL` sets a specific model. The refresh otherwise chooses an available text model.
   - `PM_JOB_BOARDS` maps displayed company names to known public board slugs, for example `{"Example Company":"greenhouse/example","Another Company":"lever/another"}`. The dashboard distinguishes a board with no matches from a board that was not checked.

The workflow runs daily and can also be triggered manually. If a refresh yields no leads or fails before deployment, the previous site remains available. Scheduled workflows on inactive public repositories can be disabled by GitHub after 60 days.

## Streamlit

[Open the Streamlit app](https://startup-signal-tracker.streamlit.app/) for manual runs once the updated branch is deployed there.

## Run locally

Use Python 3.11. Install with `pip install -r requirements.txt`.

- **Streamlit** — Set `GROQ_API_KEY` in `.streamlit/secrets.toml`, then run `streamlit run main.py`. Click **Run Pipeline** and use **Save run to Excel** when you want a copy.
- **Static dashboard** — Provide `GROQ_API_KEY` in the environment, run `python refresh.py`, then serve the output with `python -m http.server 8000 --directory site`.

Both interfaces download a full run as an Excel workbook on request. The Pages deployment prebuilds that downloadable workbook alongside the JSON snapshot. There is no Google Sheets logging.

## Sources and contacts

The news feeds cover TechCrunch, VentureBeat, Crunchbase News, Sifted and StrictlyVC. Launch YC adds a discovery signal. Dated a16z announcements linked from its portfolio add an investment signal. The Pages refresh reads a bounded subset of recent entries to limit model use.

LinkedIn profile links come from the source material. When a named contact has no attributable URL, the card offers a LinkedIn people search. The published JSON and workbook are public. Revli exports and Dealroom premium data require an account and a permitted integration before they can be included.

Use **Import a private funding export** in Streamlit for Revli or Dealroom. Download a CSV using your provider account and normalize the column names to the headers shown in the uploader. Imports are reviewed in the current Streamlit session, are unscored, and are not used by the public Pages refresh.
