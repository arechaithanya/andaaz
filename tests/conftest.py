import os
import tempfile
from pathlib import Path

os.environ["ANDAAZ_TRANSCRIBER"] = "local"
os.environ["ANDAAZ_AGENT_PROVIDER"] = "local"
os.environ["ANDAAZ_STORAGE"] = "local"

# Isolate all tests from the user's real cookbook before importing the app.
_test_data = tempfile.TemporaryDirectory(prefix="andaaz-test-")
os.environ["ANDAAZ_DATA_DIR"] = _test_data.name
os.environ["ANDAAZ_MAX_UPLOAD_MB"] = "1"
