import os

# Tests supply their own databases and never need a hosted connection.
os.environ["BOOKMARK_TEST_SQLITE_URL"] = "sqlite://"
os.environ["VIDEO_TRANSLATION_MODEL"] = ""
