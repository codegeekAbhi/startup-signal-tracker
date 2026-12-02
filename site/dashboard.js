const select = (id) => document.getElementById(id);
const filters = ["search", "stage", "signal", "openings"].map(select);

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

function card(lead) {
  const node = element("article", "");
  const heading = element("h2", "");
  heading.append(link(lead.company, lead.company_url));
  node.append(
    heading,
    element("p", `PM fit ${lead.fit_score}/10 · ${lead.action}`, "score"),
    element("p", [lead.stage, lead.amount, lead.sector, lead.hq].filter(x => x !== "Unknown").join(" · "), "meta"),
    ...(lead.reason === "Unknown" ? [] : [element("p", lead.reason)]),
    element("h3", "Why now"),
  );
  const signals = element("ul", "");
  for (const signal of lead.signals) {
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
  node.append(element("h3", "Key people"));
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
    const [search, stage, signal, openings] = filters;
    const query = search.value.trim().toLowerCase();
    const visible = leads.filter(lead =>
      (!stage.value || lead.stage === stage.value) &&
      (!signal.value || lead.signals.some(item => item.signal_type === signal.value)) &&
      (!openings.checked || lead.jobs?.length) &&
      [lead.company, lead.sector, lead.key_people].join(" ").toLowerCase().includes(query)
    );
    select("count").textContent = visible.length
      ? `Showing ${visible.length} of ${leads.length} startups`
      : "No startups match these filters.";
    select("results").replaceChildren(...visible.map(card));
  }
  filters.forEach(filter => filter.addEventListener("input", render));
  render();
} catch {
  select("updated").textContent = "The latest run is unavailable. Try refreshing the page.";
}
