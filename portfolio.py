"""List public portfolio attachments and enable the résumé link when present."""
import json
from pathlib import Path


site = Path(__file__).resolve().parent / "site"
allowed = {".pdf", ".docx", ".txt", ".csv", ".xlsx", ".png", ".jpg", ".jpeg", ".webp"}
files = site / "case-studies" / "files"
attachments = sorted(
    path.name for path in files.iterdir()
    if path.is_file() and not path.name.startswith(".") and path.suffix.lower() in allowed
)
payload = {"resume": (site / "resume.pdf").is_file(), "attachments": attachments}
(site / "portfolio-files.json").write_text(json.dumps(payload), encoding="utf-8")
