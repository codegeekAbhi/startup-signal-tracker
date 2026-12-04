const select = (id) => document.getElementById(id);
const filters = ["search", "date-range", "stage", "signal", "openings"].map(select);

function element(tag, label, className) {
  const node = document.createElement(tag);
  node.textContent = label;
  if (className) node.className = className;
  return node;
}

function link(label, href) {
  const node = element("a", label);
  try {
    const url = new URL(href);
    if (url.protocol === "https:") {
      node.href = url.href;
      node.target = "_blank";
      node.rel = "noopener noreferrer";
      return node;
    }
  } catch {
    // Some sources do not provide a usable link.
  }
  return element("span", label);
}

function date(value) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(value));
}

function fromDate(value, now) {
  const start = new Date(now);
  if (value === "today") {
    start.setHours(0, 0, 0, 0);
  } else if (value === "7") {
    start.setDate(start.getDate() - 7);
  } else {
    const months = { month: 1, "6-months": 6, year: 12 }[value];
    const day = start.getDate();
    start.setDate(1);
    start.setMonth(start.getMonth() - months);
    const lastDay = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate();
    start.setDate(Math.min(day, lastDay));
  }
  return start.getTime();
}

function card(lead, visibleSignals) {
  const node = element("article", "");
  const heading = element("h2", "");
  heading.append(link(lead.company, lead.company_url));
  const fundingSignal = visibleSignals.find(signal => signal.amount && signal.amount !== "Unknown");
  const timing = visibleSignals.some(signal => signal.link === lead.link);
  const stage = fundingSignal?.stage ?? (timing ? lead.stage : "");
  const amount = fundingSignal?.amount ?? (timing ? lead.amount : "");
  node.append(
    heading,
    element("p", `PM fit ${lead.fit_score}/10 · ${lead.action}`, "score"),
    element("p", [stage, amount, lead.sector, lead.hq].filter(x => x && x !== "Unknown").join(" · "), "meta"),
    ...(lead.reason === "Unknown" ? [] : [element("p", lead.reason)]),
    element("h3", "Why now"),
  );
  const signals = element("ul", "");
  for (const signal of visibleSignals) {
    const item = element("li", "");
    item.append(link(signal.title, signal.link), element("span",
      ` · ${signal.source}${signal.published ? " · " + date(signal.published) : ""}`, "meta"));
    signals.append(item);
  }
  node.append(signals, element("h3", "PM openings"));
  if (lead.jobs_checked) {
    const jobs = element("ul", "");
    for (const job of lead.jobs) {
      const item = element("li", "");
      item.append(link(job.title, job.url));
      jobs.append(item);
    }
    if (lead.jobs.length) node.append(jobs);
    node.append(element("p", lead.jobs.length
      ? `Checked ${date(lead.jobs_checked)}`
      : `No matching roles on the checked board · ${date(lead.jobs_checked)}`, "meta"));
  } else {
    node.append(element("p", "Job board not checked", "meta"));
  }
  const jobActions = element("div", "", "job-actions");
  if (lead.careers_url) {
    jobActions.append(link("Visit careers page ↗", lead.careers_url));
  }
  const company = '"' + lead.company + '"';
  const searches = [
    ["Search recent jobs ↗", "https://www.google.com/search?" + new URLSearchParams({
      q: company + " product manager jobs careers", tbs: "qdr:m",
    })],
    ["LinkedIn jobs ↗", "https://www.linkedin.com/jobs/search/?" + new URLSearchParams({
      keywords: lead.company + " Product Manager", f_TPR: "r2592000",
    })],
  ];
  for (const [label, url] of searches) jobActions.append(link(label, url));
  node.append(jobActions, element("h3", "Key people"));
  if (!lead.people.length) node.append(element("p", "No contacts found in the source material", "meta"));
  for (const person of lead.people) {
    const row = element("p", `${person.name} · ${person.role} · `);
    row.append(link(person.linkedin ? "LinkedIn profile" : "Search LinkedIn", person.linkedin || person.search_url));
    node.append(row);
  }
  return node;
}

function setOptions(id, values) {
  for (const value of Array.from(new Set(values)).sort()) {
    select(id).append(new Option(value, value));
  }
}

try {
  const response = await fetch("signals.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Snapshot unavailable");
  const { updated, leads } = await response.json();
  document.body.dataset.snapshotUpdated = updated;
  select("updated").textContent = `Last updated ${new Date(updated).toLocaleString()}`;
  setOptions("stage", leads.map(lead => lead.stage));
  setOptions("signal", leads.flatMap(lead => lead.signals.map(signal => signal.signal_type)));
  select("filters").hidden = false;
  select("export").hidden = false;
  const company = new URLSearchParams(location.search).get("company");
  if (company) select("search").value = company;
  function render() {
    const [search, range, stage, signal, openings] = filters;
    const query = search.value.trim().toLowerCase();
    const now = new Date();
    const cutoff = fromDate(range.value, now);
    let oldest = Infinity;
    const matches = [];
    for (const lead of leads) {
      const datedSignals = lead.signals.filter(item => {
        const time = Date.parse(item.published);
        if (!Number.isFinite(time) || time > now.getTime()) return false;
        oldest = Math.min(oldest, time);
        return time >= cutoff && (!signal.value || item.signal_type === signal.value);
      });
      if (datedSignals.length && (!stage.value || lead.stage === stage.value) &&
          (!openings.checked || lead.jobs?.length) &&
          [lead.company, lead.sector, lead.key_people].join(" ").toLowerCase().includes(query)) {
        matches.push(card(lead, datedSignals));
      }
    }
    const coverage = select("coverage");
    coverage.hidden = !(range.value === "6-months" || range.value === "year");
    if (!coverage.hidden) {
      coverage.textContent = Number.isFinite(oldest)
        ? `Oldest recorded signal: ${date(oldest)}. Historical coverage is partial while the archive grows.`
        : "No dated signals have been recorded yet.";
    }
    select("count").textContent = matches.length
      ? `Showing ${matches.length} of ${leads.length} archived startups`
      : "No startups match these filters.";
    select("results").replaceChildren(...matches);
  }
  filters.forEach(filter => filter.addEventListener("input", render));
  render();
} catch {
  select("updated").textContent = "The latest run is unavailable. Try refreshing the page.";
}
