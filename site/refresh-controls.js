const button = document.getElementById("refresh-content");
const status = document.getElementById("refresh-status");
let checking = false;
let interacting = false;

document.getElementById("filters").addEventListener("input", () => { interacting = true; });
document.getElementById("more")?.addEventListener("click", () => { interacting = true; });

async function checkForUpdate(manual = false) {
  if (checking || (!manual && (document.hidden || !document.body.dataset.snapshotUpdated))) return;
  checking = true;
  if (manual) {
    button.disabled = true;
    status.hidden = false;
    status.textContent = "Checking for a new snapshot…";
  }
  try {
    const response = await fetch(document.body.dataset.snapshot, { cache: "no-store" });
    if (!response.ok) throw new Error("Snapshot unavailable");
    const latest = Date.parse((await response.json()).updated);
    if (!Number.isFinite(latest)) throw new Error("Invalid snapshot timestamp");
    const displayed = Date.parse(document.body.dataset.snapshotUpdated);
    if (!Number.isFinite(displayed) || latest > displayed) {
      if (manual || !interacting) {
        location.reload();
        return;
      }
      status.hidden = false;
      status.textContent = "New content is available. Use Refresh content to load it.";
    } else if (manual) {
      status.textContent = "You’re viewing the latest published snapshot.";
    }
  } catch {
    if (manual) status.textContent = "Couldn’t check for new content. Try again shortly.";
  } finally {
    checking = false;
    button.disabled = false;
  }
}

button.addEventListener("click", () => checkForUpdate(true));
setInterval(checkForUpdate, 5 * 60 * 1000);
document.addEventListener("visibilitychange", () => checkForUpdate());
