"""Read .env (KEY=VALUE lines) into the environment. Used by config.py, app.py and serve.py.

Which setting goes where: what depends on the MACHINE (addresses, ports) is an environment variable, so two people can
use the same commit; what changes the RESULTS (chunk size, model, prompt) is in config.yaml, so it is versioned.
Variables that are already set win over .env, so `API_PORT=9000 python api.py` and docker-compose.yml keep working."""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"


def load(path=ENV_FILE):
    if not Path(path).exists():
        return
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():  # -sig: Notepad may add a BOM
        key, sep, value = line.partition("=")
        key = key.strip()
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key, value.strip().strip("\"'"))
