"""Write contracts/openapi.json from the FastAPI app (run from the repo root):

python -m backend.scripts.export_openapi          # write
python -m backend.scripts.export_openapi --check  # fail if the file is out of date (CI)
"""

import json
import sys

from backend.app.config import REPO_ROOT, Settings
from backend.app.main import create_app

TARGET = REPO_ROOT / "contracts" / "openapi.json"


def build() -> str:
    settings = Settings(database_url="sqlite://", frontend_dist=str(REPO_ROOT / "__no_frontend__"))
    return json.dumps(create_app(settings).openapi(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    text = build()
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != text:
            print(
                "contracts/openapi.json is out of date: run python -m backend.scripts.export_openapi", file=sys.stderr
            )
            return 1
        print("contracts/openapi.json is up to date")
        return 0
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
