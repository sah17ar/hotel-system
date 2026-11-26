# Paste ALL of this into the WSGI configuration file on PythonAnywhere (Web tab).
# Replace YOURUSERNAME and the password below.
import os
import sys

os.environ["HOTEL_PASSWORD"] = "pick-a-strong-password"   # what staff type to log in
os.environ["HOTEL_TZ"] = "Asia/Baghdad"                   # time zone for "today"

path = "/home/YOURUSERNAME/hotel"
if path not in sys.path:
    sys.path.insert(0, path)

from app import app as application  # noqa: E402
