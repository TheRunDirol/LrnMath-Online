"""Mirror the existing Website static assets into Vercel's CDN public folder."""
from pathlib import Path
from shutil import copytree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "website" / "static"
DESTINATION = ROOT / "public" / "static"

if not SOURCE.is_dir():
    raise SystemExit(f"Website static directory is missing: {SOURCE}")

copytree(SOURCE, DESTINATION, dirs_exist_ok=True)
print(f"Prepared {sum(1 for path in DESTINATION.rglob('*') if path.is_file())} Website static files for Vercel CDN.")
