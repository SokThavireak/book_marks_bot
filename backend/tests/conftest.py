import os

# Tests supply their own databases and never need a hosted connection.
os.environ["BOOKMARK_TEST_SQLITE_URL"] = "sqlite://"
os.environ["BOOKMARK_DISABLE_TRANSLATE"] = "1"
os.environ["VIDEO_TRANSLATION_MODEL"] = ""
