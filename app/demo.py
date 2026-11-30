FILES = {
    "services/catalog.py": """import requests


def fetch_catalog(endpoint):
    # Internal catalog integration
    response = requests.get(endpoint, verify=False, timeout=10)
    response.raise_for_status()
    return response.json()
""",
    "web/preview.js": """export function showPreview(panel, description) {
  panel.innerHTML = description;
}
""",
    "services/settings.py": """import os


def read_region():
    return os.environ.get("CATALOG_REGION", "local")
""",
}
