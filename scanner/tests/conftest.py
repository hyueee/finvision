import os

# Scanner tests patch the per-symbol fetchers; skip the bulk Yahoo download/prescreen.
os.environ.setdefault("FINVISION_NO_PRESCREEN", "1")
os.environ.setdefault("FINVISION_OFFLINE", "1")
