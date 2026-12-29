import json
from pathlib import Path

root = Path(__file__).resolve().parent
pictures = json.loads((root / "assets/pictures.json").read_text())
parts = [
    f.read_text().replace("__PICTURES__", json.dumps(pictures))
    for f in sorted((root / "src").glob("*.src.js"))
]
(root / "custom_components/one_stop_routines/one-stop-cards.js").write_text(
    "\n".join(parts)
)
