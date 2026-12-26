#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 OE4JHW
# Builds the Ultrabeam app from ultrabeam.py.
#   bash build_app.sh            asks for the system
#   bash build_app.sh mac        app in Applications (only on a Mac, needs swiftc)
#   bash build_app.sh linux      dist/Ultrabeam-linux.tar.gz   (on any system)
#   bash build_app.sh windows    dist/Ultrabeam-windows.zip    (on any system)
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/ultrabeam.py"
[ -f "$PY" ] || { echo "ultrabeam.py must be in the same folder: $HERE"; exit 1; }
grep -q 'class WinPort' "$PY" || { echo "This ultrabeam.py is too old. Please download the current one."; exit 1; }
command -v python3 >/dev/null || { echo "python3 is missing. Please install it first."; exit 1; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# Python for the Windows package, so that users need not install anything
WINPY_TAG=20261215
WINPY_VER=3.13.18
WINPY_SHA=8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932

build_linux() {
  local D="$TMP/Ultrabeam"
  mkdir -p "$D" "$HERE/dist"
  cp "$PY" "$D/"
  if [ -f "$HERE/LICENSE" ]; then cp "$HERE/LICENSE" "$D/"; fi
  cat > "$D/install.sh" <<'I'
#!/bin/sh
# Installs Ultrabeam for the current user. Remove with: sh install.sh remove
set -eu
APP="$HOME/.local/share/Ultrabeam"
MENU="$HOME/.local/share/applications/ultrabeam.desktop"
if [ "${1:-}" = remove ]; then
  rm -f "$MENU" "$APP/ultrabeam.py" "$APP/LICENSE"
  rm -rf "$APP/browser"
  rmdir "$APP" 2>/dev/null || true
  echo "Ultrabeam was removed."; exit 0
fi
command -v python3 >/dev/null || { echo "python3 is missing. Please install it first."; exit 1; }
cd "$(dirname "$0")"
mkdir -p "$APP" "$(dirname "$MENU")"
cp ultrabeam.py "$APP/"
if [ -f LICENSE ]; then cp LICENSE "$APP/"; fi
cat > "$MENU" <<M
[Desktop Entry]
Type=Application
Name=Ultrabeam
Comment=Ultrabeam antenna control
Exec=python3 "$APP/ultrabeam.py"
Icon=network-wireless
Categories=HamRadio;Utility;
Terminal=false
M
echo "Done. Start Ultrabeam from the application menu, or with:"
echo "  python3 \"$APP/ultrabeam.py\""
G="$(stat -c %G /dev/ttyUSB0 2>/dev/null || stat -c %G /dev/ttyS0 2>/dev/null || echo dialout)"
if ! id -nG | tr ' ' '\n' | grep -qx "$G"; then
  echo "Your user may not access serial ports yet. Run this once, then log out and in:"
  echo "  sudo usermod -aG $G $(id -un)"
fi
I
  python3 - "$TMP" "$HERE/dist/Ultrabeam-linux.tar.gz" <<'P'
import sys, tarfile
def meta(t):
    t.uid = t.gid = 0
    t.uname = t.gname = "root"
    t.mode = 0o755 if t.isdir() or t.name.endswith(".sh") else 0o644
    return t
with tarfile.open(sys.argv[2], "w:gz") as f:
    f.add(sys.argv[1] + "/Ultrabeam", "Ultrabeam", filter=meta)
P
  echo "Done: $HERE/dist/Ultrabeam-linux.tar.gz"
  echo "On the Linux computer: unpack it and run  sh install.sh"
}

build_windows() {
  local F="cpython-$WINPY_VER%2B$WINPY_TAG-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
  mkdir -p "$HERE/dist"
  echo "Downloading Python for Windows (22 MB) ..."
  curl -fL --progress-bar -o "$TMP/python.tar.gz" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/$WINPY_TAG/$F" || {
    echo "The download failed."; exit 1; }
  python3 - "$TMP/python.tar.gz" "$WINPY_SHA" "$HERE" <<'P'
import hashlib, os, sys, tarfile, zipfile
src, sha, here = sys.argv[1:]
with open(src, "rb") as f:
    if hashlib.sha256(f.read()).hexdigest() != sha:
        sys.exit("The download is damaged (wrong checksum).")
SKIP = ("include/", "libs/", "tcl/", "Scripts/", "Lib/site-packages/", "Lib/test/", "Lib/idlelib/",
        "Lib/tkinter/", "Lib/turtledemo/", "Lib/ensurepip/", "Lib/sqlite3/", "Lib/pydoc_data/",
        "DLLs/_tkinter", "DLLs/tcl", "DLLs/tk", "DLLs/sqlite3", "DLLs/_sqlite3", "DLLs/_test")
CMD = '@echo off\r\nstart "" "%~dp0python\\pythonw.exe" "%~dp0ultrabeam.py"\r\n'
out = os.path.join(here, "dist", "Ultrabeam-windows.zip")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("Ultrabeam/Ultrabeam.cmd", CMD)
    z.write(os.path.join(here, "ultrabeam.py"), "Ultrabeam/ultrabeam.py")
    if os.path.isfile(os.path.join(here, "LICENSE")):
        z.write(os.path.join(here, "LICENSE"), "Ultrabeam/LICENSE.txt")
    with tarfile.open(src) as t:
        for m in t:
            n = m.name[len("python/"):]
            if m.isfile() and not n.startswith(SKIP) and "__pycache__" not in n:
                z.writestr("Ultrabeam/python/" + n, t.extractfile(m).read())
P
  echo "Done: $HERE/dist/Ultrabeam-windows.zip"
  echo "On the Windows computer: unpack it completely and double-click Ultrabeam.cmd"
}

build_mac() {
[ "$(uname)" = Darwin ] || [ -n "${FORCE_MAC:-}" ] || { echo "The Mac app can only be built on a Mac."; exit 1; }
PYTHON="$(python3 -c 'import sys; print(sys.executable)')"
xcrun --find swiftc >/dev/null 2>&1 || {
  echo "swiftc is missing. Please run once: xcode-select --install"
  echo "Then start this script again."; exit 1; }
TARGET="${TARGET:-/Applications}"
[ -w "$TARGET" ] || { TARGET="$HOME/Applications"; mkdir -p "$TARGET"; }
APP="$TARGET/Ultrabeam.app"
if pgrep -f "Ultrabeam.app/Contents" >/dev/null; then
  echo "Please quit the running Ultrabeam app first."; exit 1
fi
NEW="$TMP/Ultrabeam.app"; RES="$NEW/Contents/Resources"
mkdir -p "$NEW/Contents/MacOS" "$RES"
cp "$PY" "$RES/ultrabeam.py"
printf '%s' "$PYTHON" > "$RES/python.txt"
cat > "$NEW/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Ultrabeam</string>
<key>CFBundleExecutable</key><string>Ultrabeam</string>
<key>CFBundleIdentifier</key><string>at.oe4jhw.ultrabeam</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.4</string>
<key>CFBundleVersion</key><string>5</string>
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
xcrun swiftc -swift-version 5 -suppress-warnings -O -o "$NEW/Contents/MacOS/Ultrabeam" "$TMP/main.swift" || {
  echo "The build failed. Your existing app was not changed."; exit 1; }
codesign --force --sign - "$NEW"
rm -rf "$APP"; mv "$NEW" "$APP"
echo "Done: $APP"
}

CHOICE="${1:-}"
if [ -z "$CHOICE" ]; then
  echo "Build the Ultrabeam app for:"
  echo "  1  Mac"
  echo "  2  Linux"
  echo "  3  Windows"
  read -r -p "Your choice (1-3): " CHOICE
fi
case "$CHOICE" in
  1|mac|Mac|macos|macOS) build_mac ;;
  2|linux|Linux) build_linux ;;
  3|windows|Windows|win) build_windows ;;
  *) echo "Please choose mac, linux or windows."; exit 1 ;;
esac
