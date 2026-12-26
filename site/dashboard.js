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

function card(lead, visibleSignals, showHeading = true) {
  const node = element("article", "");
  const heading = element("h2", "");
  heading.append(element("a", lead.company));
  heading.firstChild.href = profileUrl(lead);
  const fundingSignal = visibleSignals.find(signal => signal.amount && signal.amount !== "Unknown");
  const timing = visibleSignals.some(signal => signal.link === lead.link);
  const stage = fundingSignal?.stage ?? (timing ? lead.stage : "");
  const amount = fundingSignal?.amount ?? (timing ? lead.amount : "");
  node.append(
    ...(showHeading ? [heading] : []),
    evidenceTags(lead, visibleSignals),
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
  if (currentCheck(lead)) {
    const jobs = element("ul", "");
    for (const job of jobMatches(lead)) {
      const item = element("li", "");
      item.append(link(job.title, job.url));
      jobs.append(item);
    }
    if (jobMatches(lead).length) node.append(jobs);
    node.append(element("p", jobMatches(lead).length
      ? `Checked ${date(lead.jobs_checked)}`
      : `No matching roles on the checked board · ${date(lead.jobs_checked)}`, "meta"));
  } else {
    node.append(element("p", lead.jobs_checked ? "Last job check is older than 24 hours" : "Job board not checked", "meta"));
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
  if (!lead.people?.length) node.append(element("p", "No contacts found in the source material", "meta"));
  for (const person of lead.people ?? []) {
    const row = element("p", `${person.name} · ${person.role} · `);
    row.append(link(person.linkedin ? "LinkedIn profile" : "Search LinkedIn", person.linkedin || person.search_url));
    node.append(row);
  }
  const actions = element("div", "", "tools-row");
  actions.append(watchButton(lead));
  node.append(actions);
  return node;
}

function discoveryCard(lead, visibleSignals) {
  const node = element("article", "", "discovery-card");
  const heading = element("h2", "");
  const anchor = element("a", lead.company);
  anchor.href = profileUrl(lead);
  heading.append(anchor);
  const sorted = [...visibleSignals].sort((a,b) => Date.parse(b.published) - Date.parse(a.published));
  const funding = sorted.find(signal => signal.amount && signal.amount !== "Unknown");
  const timing = sorted.some(signal => signal.link === lead.link);
  const identity = [funding?.stage ?? (timing ? lead.stage : ""), funding?.amount ?? (timing ? lead.amount : ""), lead.sector, lead.hq].filter(x => x && x !== "Unknown").join(" · ");
  const top = element("div", "", "card-head");
  const title = element("div", "");
  title.append(heading, element("p", identity || "Company details unavailable", "meta"));
  top.append(title, element("p", `${lead.fit_score ?? "—"}/10`, "fit-badge"));
  node.append(top, evidenceTags(lead, sorted));
  node.append(element("p", `PM fit · ${lead.action ?? "Review evidence"}`, "score"));
  if (lead.reason && lead.reason !== "Unknown") node.append(element("p", lead.reason, "card-rationale"));
  node.append(element("h3", "Why now"));
  const signals = element("ul", "", "card-signals");
  for (const signal of sorted.slice(0,2)) {
    const row = element("li", "");
    row.append(link(signal.title, signal.link), element("span", `${signal.source || "Source unavailable"}${signal.published ? " · " + date(signal.published) : ""}`, "meta"));
    signals.append(row);
  }
  node.append(signals);
  if (sorted.length > 2) node.append(element("p", "+" + (sorted.length - 2) + " more dated signals in profile", "meta"));
  const jobs = jobMatches(lead);
  const status = currentCheck(lead) ? (jobs.length ? jobs.length + (jobs.length===1?" PM role found":" PM roles found") + " · Checked " + date(lead.jobs_checked) : "No matching role on checked board") : "No recent job-board check";
  node.append(element("p", status, jobs.length ? "job-status found" : "job-status"));
  const actions = element("div", "", "card-actions");
  const view = element("a", "View profile ↗", "button");
  view.href = profileUrl(lead);
  actions.append(view, watchButton(lead));
  node.append(actions);
  return node;
}

function setOptions(id, values) {
  for (const value of Array.from(new Set(values)).sort()) {
    select(id).append(new Option(value, value));
  }
}


const storagePrefix = "startup-signal-tracker:";
const queryParams = new URLSearchParams(location.search);
const companyKey = lead => lead.company.normalize("NFKC").trim().toLowerCase();
const profileUrl = lead => "workspace.html?" + new URLSearchParams({ company: companyKey(lead) });
const jobMatches = lead => currentCheck(lead) ? lead.jobs ?? [] : [];
const hasFunding = signals => signals.some(signal =>
  ["Funding coverage", "Imported funding", "Investment announcement"].includes(signal.signal_type) ||
  (signal.amount && signal.amount !== "Unknown"));
const hasLaunch = signals => signals.some(signal => signal.signal_type === "YC launch");
const signalKeys = lead => lead.signals.map(signal =>
  signal.link || JSON.stringify([signal.source, signal.title, signal.published]));

function currentCheck(lead) {
  const age = Date.now() - Date.parse(lead.jobs_checked);
  return age >= 0 && age < 24 * 60 * 60 * 1000;
}

function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(storagePrefix + key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function write(key, value) {
  try {
    localStorage.setItem(storagePrefix + key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

function evidenceTags(lead, signals) {
  const tags = element("div", "", "evidence");
  for (const [present, label] of [
    [hasFunding(signals), "Reported funding"],
    [hasLaunch(signals), "YC launch"],
    [jobMatches(lead).length, "PM role found"],
  ]) {
    if (present) tags.append(element("span", label));
  }
  return tags;
}

function watchButton(lead) {
  const key = companyKey(lead);
  const saved = Object.hasOwn(read("watchlist", {}), key);
  const wrapper = element("div", "", "job-actions");
  const button = element("button", saved ? "Remove from watchlist" : "Add to watchlist", "button");
  const status = element("span", "");
  status.setAttribute("role", "status");
  button.type = "button";
  button.addEventListener("click", () => {
    const watchlist = Object.assign(Object.create(null), read("watchlist", {}));
    if (Object.hasOwn(watchlist, key)) delete watchlist[key];
    else watchlist[key] = { name: lead.company, seen: signalKeys(lead) };
    if (write("watchlist", watchlist)) {
      button.textContent = Object.hasOwn(watchlist, key) ? "Remove from watchlist" : "Add to watchlist";
      status.textContent = Object.hasOwn(watchlist, key) ? "Saved on this browser." : "Removed.";
      document.dispatchEvent(new Event("watchlist-change"));
    } else {
      status.textContent = "Browser storage is unavailable.";
    }
  });
  wrapper.append(button, status);
  return wrapper;
}

function datedSignals(lead, cutoff, now) {
  return lead.signals.filter(signal => {
    const timestamp = Date.parse(signal.published);
    return timestamp >= cutoff && timestamp <= now;
  });
}

function renderOverview(entries) {
  const overview = select("overview");
  const counts = [
    ["Companies with reported funding", entries.filter(([, signals]) => hasFunding(signals)).length],
    ["Companies with YC launches", entries.filter(([, signals]) => hasLaunch(signals)).length],
    ["Companies with PM roles found in the last 24 hours",
      entries.filter(([lead]) => jobMatches(lead).length).length],
  ];
  overview.replaceChildren(...counts.map(([label, count]) => {
    const tile = element("article", "");
    tile.append(element("strong", count), element("span", label));
    return tile;
  }));
  const funded = entries.filter(([, signals]) => hasFunding(signals));
  const sectors = new Map();
  for (const [lead] of funded) {
    const sector = lead.sector || "Unknown";
    sectors.set(sector, (sectors.get(sector) ?? 0) + 1);
  }
  const sorted = [...sectors].sort(([a, first], [b, second]) => second - first || a.localeCompare(b));
  const chart = select("sector-counts");
  chart.replaceChildren(...sorted.slice(0, 5).map(([sector, count]) => {
    const row = element("li", "", "sector-bar");
    const bar = element("meter", "");
    bar.max = sorted[0][1];
    bar.value = count;
    bar.setAttribute("aria-hidden", "true");
    row.append(element("span", sector), bar, element("strong", count));
    return row;
  }));
  if (!sorted.length) chart.append(element("li", "No reported funding in this date range."));

  const opportunities = select("opportunities");
  const latest = signals => Math.max(...signals.map(signal => Date.parse(signal.published)));
  const hiring = entries.filter(([lead]) => jobMatches(lead).length)
    .sort(([, a], [, b]) => latest(b) - latest(a)).slice(0, 3);
  opportunities.replaceChildren(...hiring.map(([lead, signals]) => {
    const row = element("li", "");
    const anchor = element("a", lead.company);
    anchor.href = profileUrl(lead);
    const count = jobMatches(lead).length;
    row.append(anchor, element("span", " · " + count + (count === 1 ? " PM role" : " PM roles") +
      " · Signal reported " + date(latest(signals)), "meta"));
    return row;
  }));
  if (!hiring.length) opportunities.append(element("li", "No recent PM roles found on the checked boards for these companies."));
  select("market-brief").hidden = false;
}

function home(leads) {
  setOptions("stage", leads.map(lead => lead.stage).filter(Boolean));
  setOptions("signal", leads.flatMap(lead => lead.signals.map(signal => signal.signal_type)).filter(Boolean));
  select("filters").hidden = false;
  select("saved-filters").hidden = false;
  select("load-filters").disabled = !read("filters", null);
  const company = queryParams.get("company");
  if (company) select("search").value = company;
  const [search, range, stage, signal, openings] = filters;
  const sort = select("sort");
  const now = Date.now();
  const entries = leads.map(lead => [lead, datedSignals(lead, 0, now)]);
  const oldest = entries.reduce((earliest, [, signals]) => signals.reduce(
    (first, item) => Math.min(first, Date.parse(item.published)), earliest), Infinity);

  function render() {
    const query = search.value.trim().toLowerCase();
    const cutoff = fromDate(range.value, now);
    const inRange = entries.map(([lead, signals]) =>
      [lead, signals.filter(item => Date.parse(item.published) >= cutoff)]).filter(([, signals]) => signals.length);
    renderOverview(inRange);
    const matches = [];
    for (const [lead, signals] of inRange) {
      const selected = signals.filter(item => !signal.value || item.signal_type === signal.value);
      if (selected.length && (!stage.value || lead.stage === stage.value) &&
          (!openings.checked || jobMatches(lead).length) &&
          [lead.company, lead.sector, lead.key_people].join(" ").toLowerCase().includes(query)) {
        matches.push([lead, selected]);
      }
    }
    const coverage = select("coverage");
    coverage.hidden = false;
    coverage.textContent = range.options[range.selectedIndex].text + " · Company counts from tracked sources. Hiring counts use job checks from the past 24 hours." +
      (["6-months", "year"].includes(range.value) && Number.isFinite(oldest)
        ? " Oldest recorded signal " + date(oldest) + ". Historical coverage is partial."
        : "");
    select("count").textContent = matches.length
      ? "Showing " + matches.length + " of " + leads.length + " archived startups"
      : "No startups match these filters.";
    const last = items => Math.max(...items.map(item => Date.parse(item.published)));
    matches.sort(([a, as], [b, bs]) => sort?.value === "name" ? a.company.localeCompare(b.company) : sort?.value === "fit" ? (Number(b.fit_score) || 0) - (Number(a.fit_score) || 0) || last(bs) - last(as) : last(bs) - last(as));
    select("results").replaceChildren(...matches.map(([lead, selected]) => discoveryCard(lead, selected)));
  }
  select("save-filters").addEventListener("click", () => {
    const saved = write("filters", { search: search.value, range: range.value, stage: stage.value,
      signal: signal.value, openings: openings.checked, sort: sort?.value });
    select("filter-status").textContent = saved ? "Filters saved on this browser." : "Browser storage is unavailable.";
    if (saved) select("load-filters").disabled = false;
  });
  select("load-filters").addEventListener("click", () => {
    const saved = read("filters", {});
    search.value = saved.search ?? "";
    for (const [control, value, fallback] of [
      [range, saved.range, "month"], [stage, saved.stage, ""], [signal, saved.signal, ""],
    ]) {
      control.value = Array.from(control.options).some(option => option.value === value) ? value : fallback;
    }
    openings.checked = saved.openings === true;
    if (sort) sort.value = ["recent","fit","name"].includes(saved.sort) ? saved.sort : "recent";
    select("filter-status").textContent = "Saved filters applied.";
    render();
  });
  filters.forEach(filter => filter.addEventListener("input", render));
  sort?.addEventListener("input", render);
  select("reset-filters")?.addEventListener("click", () => {
    search.value = ""; range.value = "month"; stage.value = ""; signal.value = ""; openings.checked = false;
    if (sort) sort.value = "recent";
    select("filter-status").textContent = "Filters reset.";
    render();
  });
  render();
}

function profile(workspace, lead) {
  if (!lead) {
    workspace.append(element("p", "This startup is no longer in the published archive."));
    return;
  }
  const signals = datedSignals(lead, 0, Date.now())
    .sort((a, b) => Date.parse(b.published) - Date.parse(a.published));
  const intro = element("p", "", "job-actions");
  if (lead.company_url) intro.append(link("Company website ↗", lead.company_url));
  if (intro.childElementCount) workspace.append(intro);
  const sources = new Set(signals.map(signal => signal.source?.trim().toLowerCase()).filter(Boolean));
  const unknowns = [];
  if (!signals.some(signal => hasFunding([signal]) && signal.amount && signal.amount !== "Unknown")) {
    unknowns.push("Funding amount unavailable in tracked coverage");
  }
  if (!currentCheck(lead)) unknowns.push("No job board check in the last 24 hours");
  if (!lead.people?.length) unknowns.push("No key people captured from source material");
  const evidence = element("section", "", "profile-evidence");
  evidence.append(
    element("h2", "Evidence and coverage"),
    element("p", signals.length + " dated signals across " + sources.size + " named sources" +
      (signals.length ? " · Most recent report " + date(signals[0].published) : ""), "meta"),
    element("p", "Coverage can include multiple reports of the same event.", "meta"),
  );
  if (unknowns.length) evidence.append(element("p", unknowns.join(" · ")));
  const method = element("a", "How PM fit is calculated");
  method.href = "discover.html#methodology";
  evidence.append(method);
  workspace.append(evidence, card(lead, signals, false));
}

function watchlistView(workspace, leadsByKey) {
  const list = element("div", "");
  const status = element("p", "", "meta");
  status.setAttribute("role", "status");
  workspace.append(element("p", "Saved on this browser. New signals appear here after the next published refresh."), status, list);
  function render() {
    const saved = Object.entries(read("watchlist", {}));
    list.replaceChildren();
    if (!saved.length) {
      const empty = element("article", "", "empty-view");
      empty.append(element("h2", "Your watchlist is empty"), element("p", "Open a startup in Discover to save it and follow new signals."));
      const action = element("a", "Discover startups", "button");
      action.href = "discover.html";
      empty.append(action);
      list.append(empty);
    }
    for (const [key, entry] of saved) {
      const lead = leadsByKey.get(key);
      const tile = element("article", "");
      const heading = element("h2", entry.name);
      tile.append(heading);
      if (lead) {
        const anchor = element("a", lead.company);
        anchor.href = profileUrl(lead);
        heading.replaceChildren(anchor);
        const keys = signalKeys(lead);
        const newItems = lead.signals.filter((_, index) => !entry.seen.includes(keys[index]));
        tile.append(element("p", newItems.length ? newItems.length + " new signals" : "No new signals", "meta"));
        const links = element("ul", "");
        for (const item of newItems) {
          const row = element("li", "");
          row.append(link(item.title, item.link));
          links.append(row);
        }
        if (newItems.length) {
          const mark = element("button", "Mark signals read", "button");
          mark.type = "button";
          mark.addEventListener("click", () => {
            const latest = read("watchlist", {});
            if (!Object.hasOwn(latest, key)) return render();
            latest[key].seen = [...new Set([...latest[key].seen, ...keys])];
            if (write("watchlist", latest)) {
              status.textContent = "Signals marked read.";
              render();
            } else status.textContent = "Browser storage is unavailable.";
          });
          tile.append(links, element("div", "", "job-actions tools-row"));
          tile.lastChild.append(mark);
        }
        tile.append(watchButton(lead));
      } else {
        tile.append(element("p", "Outside the current archive.", "meta"), watchButton({ company: entry.name, signals: [] }));
      }
      list.append(tile);
    }
  }
  document.addEventListener("watchlist-change", render);
  render();
}

function compare(workspace, leadsByKey) {
  const options = [...leadsByKey.entries()].sort(([, a], [, b]) => a.company.localeCompare(b.company));
  const picker = element("div", "", "compare-picker");
  const results = element("div", "", "compare-grid");
  const status = element("p", "", "meta");
  status.setAttribute("role", "status");
  const controls = [1, 2, 3].map(index => {
    const label = element("label", "Startup " + index + (index === 3 ? " (optional)" : ""));
    const control = element("select", "");
    control.append(new Option("Choose a startup", ""), ...options.map(([key, lead]) => new Option(lead.company, key)));
    label.append(control);
    picker.append(label);
    return control;
  });
  function render() {
    const keys = controls.map(control => control.value).filter(Boolean);
    const selected = [...new Set(keys)];
    controls.forEach(control => Array.from(control.options).forEach(option => {
      option.disabled = option.value !== control.value && selected.includes(option.value);
    }));
    status.textContent = selected.length < 2 ? "Choose two or three startups to compare." : "";
    results.replaceChildren(...(selected.length < 2 ? [] : selected.map(key => {
      const lead = leadsByKey.get(key);
      const signals = datedSignals(lead, 0, Date.now())
        .sort((a, b) => Date.parse(b.published) - Date.parse(a.published));
      const tile = card(lead, signals.slice(0, 3));
      const funding = signals.find(item => hasFunding([item]) && item.amount && item.amount !== "Unknown");
      const summary = element("p", funding
        ? "Latest recorded funding with disclosed amount · " + funding.amount + " · " + date(funding.published)
        : "No disclosed funding amount in the archive", "meta");
      tile.insertBefore(summary, tile.querySelector("h3"));
      return tile;
    })));
  }
  controls.forEach(control => control.addEventListener("change", render));
  workspace.append(picker, status, results);
  render();
}

// Set the workspace heading and active tab immediately, even while data loads.
const workspaceRoot = select("workspace");
const workspaceCompany = queryParams.get("company");
const workspaceView = queryParams.get("view") === "compare" ? "compare" : "watchlist";
if (workspaceRoot) {
  const tab = workspaceCompany ? "discovery" : workspaceView;
  document.querySelector('.site-tabs [data-tab="' + tab + '"]')?.setAttribute("aria-current", "page");
  const label = workspaceCompany ? "Startup profile" : workspaceView === "compare" ? "Compare startups" : "Watchlist";
  select("workspace-title").textContent = label;
  select("workspace-kicker").textContent = workspaceCompany ? "Startup intelligence" : "Your research";
  select("workspace-description").textContent = workspaceCompany
    ? "Review company signals, hiring activity, and the evidence behind its PM fit."
    : workspaceView === "compare" ? "Compare up to three startups and evaluate their funding, roles, and fit."
    : "Track saved startups and revisit their latest signals.";
  document.title = label + " · Startup Signal Tracker";
}

try {
  const response = await fetch("signals.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Snapshot unavailable");
  const { updated, leads } = await response.json();
  document.body.dataset.snapshotUpdated = updated;
  select("updated").textContent = "Last updated " + new Date(updated).toLocaleString();
  const workspace = select("workspace");
  if (workspace) {
    const leadsByKey = new Map(leads.map(lead => [companyKey(lead), lead]));
    const company = queryParams.get("company");
    const lead = leadsByKey.get(company);
    const view = queryParams.get("view");
    const title = company ? lead?.company ?? "Startup profile" : view === "compare" ? "Compare startups" : "Watchlist";
    select("workspace-title").textContent = title;
    document.title = title + " · Startup Signal Tracker";
    if (company) profile(workspace, lead);
    else {
      if (view === "compare") compare(workspace, leadsByKey);
      else watchlistView(workspace, leadsByKey);
    }
  } else home(leads);
} catch (error) {
  console.error(error);
  select("updated").textContent = "The latest run is unavailable. Try refreshing the page.";
}

