"""Native macOS live desktop wallpaper launcher for Productivity OS /hud (PyObjC + WKWebView).

Zero App Store and zero Xcode CLT needed.
Usage:
    .venv/bin/python scripts/hud_wallpaper.py [URL]
Stop anytime:
    pkill -f hud_wallpaper.py
"""
import os
import sys

from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSBackingStoreBuffered,
    NSColor,
    NSScreen,
    NSWindow,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSWindowCollectionBehaviorStationary,
    NSWindowStyleMaskBorderless,
)
from Foundation import NSObject, NSURL, NSURLRequest
from Quartz import CGWindowLevelForKey, kCGDesktopWindowLevelKey
from WebKit import WKWebView, WKWebViewConfiguration


class WallpaperApp(NSObject):
    def applicationDidFinishLaunching_(self, _notification):
        url_str = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HUD_URL", "http://127.0.0.1:3000/hud?mode=wallpaper")
        screen = NSScreen.mainScreen()
        frame = screen.frame()

        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame,
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        desktop_level = int(CGWindowLevelForKey(kCGDesktopWindowLevelKey))
        self.window.setLevel_(desktop_level)
        self.window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle
        )
        self.window.setOpaque_(True)
        self.window.setBackgroundColor_(NSColor.colorWithCalibratedRed_green_blue_alpha_(0.008, 0.035, 0.02, 1.0))
        self.window.setHasShadow_(False)
        self.window.setIgnoresMouseEvents_(False)

        config = WKWebViewConfiguration.alloc().init()
        self.webview = WKWebView.alloc().initWithFrame_configuration_(frame, config)
        self.webview.setValue_forKey_(False, "drawsBackground")
        self.window.setContentView_(self.webview)

        self.window.orderFrontRegardless()
        self.window.setLevel_(desktop_level)
        self.webview.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(url_str)))


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = WallpaperApp.alloc().init()
    app.setDelegate_(delegate)
    app.run()


if __name__ == "__main__":
    main()
