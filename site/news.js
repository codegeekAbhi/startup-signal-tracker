const byId = (id) => document.getElementById(id);
const pageSize = 12;
const day = 24 * 60 * 60 * 1000;
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const feed = byId("news-results");
const more = byId("more");
const range = byId("range");
const topic = byId("topic");

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function httpsUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}

function tile(story) {
  const card = element("article", "", "news-tile");
  const fallback = element("span", story.source, "news-thumb news-thumb-fallback");
  const thumbnail = httpsUrl(story.image);
  if (thumbnail) {
    const image = element("img", "", "news-thumb");
    image.alt = "";
    image.loading = "lazy";
    image.referrerPolicy = "no-referrer";
    image.addEventListener("error", () => image.replaceWith(fallback), { once: true });
    image.src = thumbnail;
    card.append(image);
  } else {
    card.append(fallback);
  }
  const copy = element("div");
  const headline = element("h2");
  const url = httpsUrl(story.url);
  if (url) {
    const anchor = element("a", story.title);
    anchor.href = url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    headline.append(anchor);
  } else {
    headline.textContent = story.title;
  }
  const meta = element("p", story.source + " · ", "meta");
  const time = element("time", dateFormat.format(new Date(story.published)));
  time.dateTime = story.published;
  meta.append(time);
  copy.append(element("p", story.topic, "news-topic"), headline, meta);
  if (story.company) {
    const startup = element("a", `View startup · ${story.company}`, "news-company");
    startup.href = "discover.html?" + new URLSearchParams({ company: story.company });
    copy.append(startup);
  }
  card.append(copy);
  return card;
}

try {
  const response = await fetch("news.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("News unavailable");
  const { updated, stories } = await response.json();
  document.body.dataset.snapshotUpdated = updated;
  byId("updated").textContent = `Last refreshed ${dateFormat.format(new Date(updated))}`;
  const items = stories.map(story => ({ ...story, timestamp: Date.parse(story.published) }))
    .filter(story => Number.isFinite(story.timestamp))
    .sort((a, b) => b.timestamp - a.timestamp);
  for (const value of [...new Set(items.map(story => story.topic))].sort()) {
    topic.append(new Option(value, value));
  }
  byId("filters").hidden = false;
  let matches = [];
  let shown = 0;

  function showBatch() {
    const batch = matches.slice(shown, shown + pageSize).map(tile);
    feed.append(...batch);
    shown += batch.length;
    byId("count").textContent = shown
      ? `Showing ${shown} of ${matches.length} stories`
      : "No stories match these filters.";
    more.hidden = shown >= matches.length;
    return batch;
  }

  function applyFilters() {
    const now = new Date();
    const cutoff = range.value === "today"
      ? new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
      : now.getTime() - Number(range.value) * day;
    matches = items.filter(story =>
      story.timestamp >= cutoff && story.timestamp <= now.getTime() &&
      (!topic.value || topic.value === story.topic));
    shown = 0;
    feed.replaceChildren();
    showBatch();
  }

  range.addEventListener("change", applyFilters);
  topic.addEventListener("change", applyFilters);
  more.addEventListener("click", () => {
    const [first] = showBatch();
    first?.querySelector("a")?.focus();
  });
  applyFilters();
} catch {
  byId("updated").textContent = "The news feed is currently unavailable. Try again after the next refresh.";
}

