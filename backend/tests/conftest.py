
import os
import sys
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp())

os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["CHROMA_DB_PATH"] = str(_tmp / "chroma")
os.environ["UPLOAD_DIR"] = str(_tmp / "uploads")
os.environ["GEMINI_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
database.init_db()

from seed import seed_demo
seed_demo()
