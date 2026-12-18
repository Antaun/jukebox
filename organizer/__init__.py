import sys

# Here so it runs before any module that older Python cannot import.
if sys.version_info < (3, 11):
    sys.exit("Playlist Organizer needs Python 3.11 or newer.")
