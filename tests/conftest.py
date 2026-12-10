import os
import tempfile

# one isolated demo school for the whole test run
os.environ.setdefault("ALSHAMS_DATA", tempfile.mkdtemp())
os.environ["ALSHAMS_DEMO"] = "1"
