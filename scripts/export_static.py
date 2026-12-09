"""Export the website as static files for hosting without a Python server.

Copies the built frontend (web/dist) and stores every API response the pages request as a JSON file:
/api/meta -> api/meta.json and so on. The hosting worker maps /api/<name> to /api/<name>.json.
/api/models is not exported: no page requests it, and it computes models per filter combination.

Run: .venv\\Scripts\\python.exe scripts\\export_static.py [output directory]
Default output: data/static-site (ignored by git, because /data/ is).
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from soccer_api.main import app  # noqa: E402

DIST = ROOT / "web" / "dist"
# Auswertungsseiten sind noch nicht freigegeben und werden nicht veröffentlicht.
HIDDEN_PAGES = ("verknuepft.html", "fragen.html", "zusammenfassung.html")
ENDPOINTS = (
    "/api/meta",
    "/api/status",
    "/api/matches",
    "/api/stadiums",
    "/api/quality",
    "/api/source/understat",
    "/api/source/wikidata",
    "/api/source/open-meteo",
)


def export(target):
    if not (DIST / "index.html").is_file():
        raise SystemExit("Kein Web-Build vorhanden. Zuerst in web/ `npm run build` ausführen.")
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(DIST, target)
    for page in HIDDEN_PAGES:
        (target / page).unlink(missing_ok=True)
    written = []
    with TestClient(app) as client:
        for endpoint in ENDPOINTS:
            response = client.get(endpoint)
            if response.status_code != 200:
                raise SystemExit(f"{endpoint} antwortet mit {response.status_code}; Export abgebrochen.")
            json.loads(response.content)
            path = target / (endpoint.lstrip("/") + ".json")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)
            written.append((endpoint, len(response.content), hashlib.sha256(response.content).hexdigest()))
    return written


def main():
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "data" / "static-site"
    for endpoint, size, digest in export(target):
        print(f"{endpoint:28} {size:>9} Bytes  sha256 {digest[:16]}")
    print(f"Statische Seite: {target}")


if __name__ == "__main__":
    main()
