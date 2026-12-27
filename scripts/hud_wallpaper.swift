import Cocoa
import WebKit

// Lightweight macOS live desktop wallpaper wrapper for Productivity OS /hud.
// Usage: hud_wallpaper [URL]  (default: http://127.0.0.1:3000/hud)
// Press Cmd+Q in the dock or kill the process to exit cleanly.

let targetURLString = CommandLine.arguments.count > 1
    ? CommandLine.arguments[1]
    : (ProcessInfo.processInfo.environment["HUD_URL"] ?? "http://127.0.0.1:3000/hud")

guard let targetURL = URL(string: targetURLString) else {
    fputs("Invalid HUD URL: \(targetURLString)\n", stderr)
    exit(1)
}

class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    var webView: WKWebView!

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let screen = NSScreen.main else { exit(1) }
        let frame = screen.frame

        window = NSWindow(
            contentRect: frame,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        window.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)))
        window.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        window.isOpaque = true
        window.backgroundColor = NSColor(calibratedRed: 0.008, green: 0.035, blue: 0.02, alpha: 1.0)
        window.hasShadow = false
        window.ignoresMouseEvents = false

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        webView = WKWebView(frame: frame, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.setValue(false, forKey: "drawsBackground")

        window.contentView = webView
        window.orderBack(nil)
        window.makeKeyAndOrderFront(nil)
        window.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)))

        webView.load(URLRequest(url: targetURL))
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
