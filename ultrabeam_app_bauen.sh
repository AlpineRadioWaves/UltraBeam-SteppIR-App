#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 OE4JHW
# Builds the Mac app "Ultrabeam" from ultrabeam.py, with its own window.
# Needs swiftc (Apple Command Line Tools). If missing: xcode-select --install
set -eu
HIER="$(cd "$(dirname "$0")" && pwd)"
PY="$HIER/ultrabeam.py"
[ -f "$PY" ] || { echo "ultrabeam.py must be in the same folder: $HIER"; exit 1; }
grep -q 'LANGS = (' "$PY" || { echo "This ultrabeam.py is too old. Please download the current one."; exit 1; }
PYTHON="$(python3 -c 'import sys; print(sys.executable)')"
xcrun --find swiftc >/dev/null 2>&1 || {
  echo "swiftc is missing. Please run once: xcode-select --install"
  echo "Then start this script again."; exit 1; }
ZIEL="${ZIEL:-/Applications}"
[ -w "$ZIEL" ] || { ZIEL="$HOME/Applications"; mkdir -p "$ZIEL"; }
APP="$ZIEL/Ultrabeam.app"
if pgrep -f "Ultrabeam.app/Contents" >/dev/null; then
  echo "Please quit the running Ultrabeam app first."; exit 1
fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
NEU="$TMP/Ultrabeam.app"; RES="$NEU/Contents/Resources"
mkdir -p "$NEU/Contents/MacOS" "$RES"
cp "$PY" "$RES/ultrabeam.py"
printf '%s' "$PYTHON" > "$RES/python.txt"
cat > "$NEU/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Ultrabeam</string>
<key>CFBundleExecutable</key><string>Ultrabeam</string>
<key>CFBundleIdentifier</key><string>at.oe4jhw.ultrabeam</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.3</string>
<key>CFBundleVersion</key><string>4</string>
<key>CFBundleDevelopmentRegion</key><string>en</string>
<key>CFBundleLocalizations</key><array><string>de</string><string>en</string><string>fr</string><string>es</string><string>pt</string></array>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppSleepDisabled</key><true/>
<key>NSAppTransportSecurity</key><dict>
<key>NSAllowsLocalNetworking</key><true/>
<key>NSExceptionDomains</key><dict><key>127.0.0.1</key><dict>
<key>NSExceptionAllowsInsecureHTTPLoads</key><true/></dict></dict></dict>
</dict></plist>
P
cat > "$TMP/main.swift" <<'S'
import Cocoa
import WebKit

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var web: WKWebView!
    let server = Process()
    var quitting = false
    var lang = 1
    let langs = ["de", "en", "fr", "es", "pt"]
    let texts: [String: [String]] = [
        "quit": ["Ultrabeam beenden", "Quit Ultrabeam", "Quitter Ultrabeam", "Salir de Ultrabeam", "Sair do Ultrabeam"],
        "edit": ["Bearbeiten", "Edit", "Édition", "Edición", "Editar"],
        "cut": ["Ausschneiden", "Cut", "Couper", "Cortar", "Cortar"],
        "copy": ["Kopieren", "Copy", "Copier", "Copiar", "Copiar"],
        "paste": ["Einsetzen", "Paste", "Coller", "Pegar", "Colar"],
        "all": ["Alles auswählen", "Select All", "Tout sélectionner", "Seleccionar todo", "Selecionar tudo"],
        "cancel": ["Abbrechen", "Cancel", "Annuler", "Cancelar", "Cancelar"],
        "ended": ["Ultrabeam wurde beendet", "Ultrabeam has stopped", "Ultrabeam s'est arrêté", "Ultrabeam se ha detenido", "O Ultrabeam parou"],
        "nopython": ["Python startet nicht:", "Python does not start:", "Python ne démarre pas :", "Python no arranca:", "O Python não arranca:"]
    ]
    func text(_ key: String) -> String { return texts[key]?[lang] ?? key }
    let logPath = NSHomeDirectory() + "/Library/Logs/ultrabeam.log"

    func applicationDidFinishLaunching(_ note: Notification) {
        lang = langs.firstIndex(of: String((Locale.preferredLanguages.first ?? "en").prefix(2))) ?? 1
        makeMenu()
        let conf = WKWebViewConfiguration()
        conf.userContentController.add(self, name: "size")
        conf.userContentController.add(self, name: "lang")
        let rect = NSRect(x: 0, y: 0, width: 600, height: 560)
        web = WKWebView(frame: rect, configuration: conf)
        web.navigationDelegate = self
        web.uiDelegate = self
        window = NSWindow(contentRect: rect, styleMask: [.titled, .closable, .miniaturizable],
                          backing: .buffered, defer: false)
        window.title = "Ultrabeam"
        window.isReleasedWhenClosed = false
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = NSColor(red: 0.082, green: 0.09, blue: 0.102, alpha: 1)
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("Ultrabeam")
        window.makeKeyAndOrderFront(nil)
        startServer()
        openPage()
        NSApp.activate(ignoringOtherApps: true)
    }

    func startServer() {
        let res = Bundle.main.resourcePath!
        let python = (try? String(contentsOfFile: res + "/python.txt", encoding: .utf8)) ?? "/usr/bin/python3"
        FileManager.default.createFile(atPath: logPath, contents: nil)
        server.executableURL = URL(fileURLWithPath: python)
        server.arguments = ["-u", res + "/ultrabeam.py", "--no-browser", "--child"]
        server.standardInput = FileHandle.nullDevice
        if let log = FileHandle(forWritingAtPath: logPath) {
            server.standardOutput = log
            server.standardError = log
        }
        server.terminationHandler = { p in
            let code = p.terminationStatus
            DispatchQueue.main.async { self.serverEnded(code) }
        }
        do { try server.run() } catch { fail(text("nopython") + " " + python) }
    }

    func serverEnded(_ code: Int32) {
        if quitting || code == 0 { return }      // 0: laeuft schon, Fenster benutzt den vorhandenen
        let output = (try? String(contentsOfFile: logPath, encoding: .utf8)) ?? ""
        fail(output.split(separator: "\n").suffix(6).joined(separator: "\n"))
    }

    func fail(_ info: String) {
        let a = NSAlert()
        a.messageText = text("ended")
        a.informativeText = info
        a.runModal()
        NSApp.terminate(nil)
    }

    func openPage() {
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:8573/")!,
                            cachePolicy: .reloadIgnoringLocalCacheData))
    }

    // Der Server braucht nach dem Start einen Moment
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { if !self.quitting { self.openPage() } }
    }

    // Die Seite meldet ihre Hoehe
    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "lang" {
            if let i = langs.firstIndex(of: message.body as? String ?? "") {
                lang = i
                makeMenu()
            }
            return
        }
        guard let h = message.body as? NSNumber else { return }
        let top = window.frame.maxY
        let limit = (window.screen ?? NSScreen.main)?.visibleFrame.height ?? 900
        let height = min(CGFloat(h.doubleValue), limit - 40)
        var f = window.frameRect(forContentRect: NSRect(x: 0, y: 0, width: 600, height: height))
        f.origin = NSPoint(x: window.frame.minX, y: top - f.height)
        window.setFrame(f, display: true)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = message
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: text("cancel"))
        completionHandler(a.runModal() == .alertFirstButtonReturn)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { return true }

    func applicationWillTerminate(_ note: Notification) {
        quitting = true
        if server.isRunning { server.terminate() }
    }

    func makeMenu() {
        let bar = NSMenu()
        let appItem = NSMenuItem(), editItem = NSMenuItem()
        bar.addItem(appItem)
        bar.addItem(editItem)
        let m = NSMenu()
        m.addItem(withTitle: text("quit"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = m
        let e = NSMenu(title: text("edit"))
        e.addItem(withTitle: text("cut"), action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        e.addItem(withTitle: text("copy"), action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        e.addItem(withTitle: text("paste"), action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        e.addItem(withTitle: text("all"), action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = e
        NSApp.mainMenu = bar
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
S
echo "Building the app ..."
xcrun swiftc -swift-version 5 -suppress-warnings -O -o "$NEU/Contents/MacOS/Ultrabeam" "$TMP/main.swift" || {
  echo "The build failed. Your existing app was not changed."; exit 1; }
codesign --force --sign - "$NEU"
rm -rf "$APP"; mv "$NEU" "$APP"
echo "Done: $APP"
