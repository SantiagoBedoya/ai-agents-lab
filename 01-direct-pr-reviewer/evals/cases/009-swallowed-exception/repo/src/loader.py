import json
from pathlib import Path


def load_config(path: Path) -> dict:
    try:
        text = path.read_text()
        return json.loads(text)
    except Exception:
        return {}
