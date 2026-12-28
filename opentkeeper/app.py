"""The macOS window."""

from pathlib import Path

import AppKit  # comes with pywebview on macOS
import webview
from PyObjCTools import AppHelper

from .api import Api
from .config import Config
from .core.updates import latest

UI = Path(__file__).parent / "ui"
FULL, MINI = (1280, 860), (360, 640)
SMALLEST_FULL, SMALLEST_MINI = (780, 600), (340, 420)  # up to 760, the kit hides the side menu


def create(config=None, **options):
    api = Api(config or Config())
    mini, on_top = api._window_mode()
    width, height = MINI if mini else FULL
    window = webview.create_window(
        "OpenTKeeper", str(UI / "index.html"), js_api=api, width=width, height=height,
        min_size=SMALLEST_MINI if mini else SMALLEST_FULL, **options,
    )

    def pick_folder():
        picked = window.create_file_dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    api._pick_folder = pick_folder
    api._latest = latest
    api._arrange = arrange = _arranger(window, mini)
    window.events.shown += lambda: arrange(mini, on_top)
    return window


def _arranger(window, mini):
    """Function giving the window the size and level of a mode."""
    sizes = {True: MINI, False: FULL}
    shown = mini

    def arrange(mini, on_top):
        def apply():
            nonlocal shown
            native = window.native
            pinned = mini and on_top
            native.setLevel_(
                AppKit.NSFloatingWindowLevel if pinned else AppKit.NSNormalWindowLevel
            )
            if mini == shown:
                return
            if native.styleMask() & AppKit.NSWindowStyleMaskFullScreen:
                native.toggleFullScreen_(None)
                # ponytail: fixed wait for the animation, a delegate if it proves too short
                AppHelper.callLater(1.5, apply)
                return
            frame, screen = native.frame(), native.screen() or AppKit.NSScreen.mainScreen()
            sizes[shown] = (frame.size.width, frame.size.height)
            shown = mini
            native.setMinSize_(AppKit.NSSize(*(SMALLEST_MINI if mini else SMALLEST_FULL)))
            native.setFrame_display_(_placed(frame, sizes[mini], screen.visibleFrame()), True)

        AppHelper.callAfter(apply)

    return arrange


def _placed(frame, size, screen):
    """Keep the top right corner in place, and the window on the screen."""
    width, height = min(size[0], screen.size.width), min(size[1], screen.size.height)
    x = frame.origin.x + frame.size.width - width
    y = frame.origin.y + frame.size.height - height
    x = min(max(x, screen.origin.x), screen.origin.x + screen.size.width - width)
    y = min(max(y, screen.origin.y), screen.origin.y + screen.size.height - height)
    return AppKit.NSMakeRect(x, y, width, height)


def main():
    # Without an application bundle, macOS would call the menu "Python".
    AppKit.NSBundle.mainBundle().infoDictionary()["CFBundleName"] = "OpenTKeeper"
    create()
    webview.start(icon=str(UI / "icon.png"))
