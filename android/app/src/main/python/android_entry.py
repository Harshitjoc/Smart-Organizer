"""Entry point called from MainActivity (via Chaquopy). Starts the web UI server in the background."""
import os

_state = {}


def _make_media_scanner(context):
    """After files moved, tell Android's media database (Gallery, Music...) so it refreshes. Best effort."""
    def scan(paths):
        try:
            from java import jarray, jclass
            arr = jarray(jclass("java.lang.String"))([str(p) for p in paths])
            jclass("android.media.MediaScannerConnection").scanFile(context, arr, None, None)
        except Exception:
            pass
    return scan


def start(context, data_dir, storage_root):
    """Idempotent: returns the same URL if the server is already running (activity re-created)."""
    if _state.get("url"):
        return _state["url"]
    os.environ["SO_ANDROID_APP"] = "1"
    os.environ["SMART_ORGANIZER_HOME"] = data_dir     # must be set before the engine is imported
    os.environ["SO_STORAGE_ROOT"] = storage_root
    import smart_organizer_ui as ui
    ui.ON_CHANGED = _make_media_scanner(context)
    srv, app, url = ui.start_background()
    _state.update(url=url, srv=srv, app=app)
    return url
