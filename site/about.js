function renderCaseText(markdown, container) {
  const nodes = [];
  let tile;
  const append = node => tile ? tile.append(node) : nodes.push(node);
  for (const block of markdown.trim().split(/\n\s*\n/)) {
    for (const part of block.split(/\n(?=#{1,4} )/)) {
      const standaloneLink = part.match(/^\[([^\[\]\n]+)\]\((https:\/\/[^\s()]+)\)$/);
      if (standaloneLink) {
        const row = document.createElement("p");
        const link = document.createElement("a");
        link.textContent = standaloneLink[1];
        link.href = standaloneLink[2];
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        row.append(link);
        append(row);
        continue;
      }
      const heading = part.match(/^#{1,4} (.+)$/);
      if (heading) {
        tile = document.createElement("article");
        const title = document.createElement("h3");
        title.textContent = heading[1];
        tile.append(title);
        nodes.push(tile);
        continue;
      }
      const lines = part.split("\n");
      if (lines.every(line => /^[-*] /.test(line))) {
        const list = document.createElement("ul");
        for (const line of lines) {
          const item = document.createElement("li");
          item.textContent = line.slice(2);
          list.append(item);
        }
        append(list);
      } else {
        const item = document.createElement("p");
        item.textContent = part;
        append(item);
      }
    }
  }
  container.classList.add("project-grid");
  container.replaceChildren(...nodes);
}

async function showCaseStudies() {
  const container = document.getElementById("case-content");
  try {
    const response = await fetch("case-studies/index.md");
    if (!response.ok) throw new Error("Case study unavailable");
    renderCaseText(await response.text(), container);
  } catch {
    container.textContent = "Case studies are temporarily unavailable.";
  }
}

async function showFiles() {
  const response = await fetch("portfolio-files.json");
  if (!response.ok) return;
  const { resume, attachments } = await response.json();
  document.getElementById("resume-link").hidden = !resume;
  const list = document.getElementById("case-attachments");
  for (const file of attachments) {
    const row = document.createElement("li");
    const link = document.createElement("a");
    link.href = "case-studies/files/" + encodeURIComponent(file);
    link.download = file;
    link.textContent = file;
    row.append(link);
    list.append(row);
  }
  list.hidden = !attachments.length;
}

if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("about-reveal");
      observer.unobserve(entry.target);
    }
  }, { threshold: 0.12 });
  for (const node of document.querySelectorAll(".project-grid article, #case-studies, #contact")) {
    observer.observe(node);
  }
}
showCaseStudies();
showFiles().catch(() => {});
