// safari.swift URL FOLDER WIDTH HEIGHT: opens the page without showing a window, runs FOLDER/script.js in it and
// prints what it returns. FOLDER/watch.js runs before the page's own scripts. See browser.py.
import AppKit
import WebKit

let a = CommandLine.arguments
func file(_ n: String) -> String { try! String(contentsOfFile: a[2] + "/" + n, encoding: .utf8) }
func spin(_ done: () -> Bool) { while !done() { RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.05)) } }

class Loaded: NSObject, WKNavigationDelegate {
  var done = false
  func webView(_ w: WKWebView, didFinish n: WKNavigation!) { done = true }
}
NSApplication.shared.setActivationPolicy(.prohibited)
let c = WKWebViewConfiguration()
c.websiteDataStore = .nonPersistent()
c.userContentController.addUserScript(WKUserScript(source: file("watch.js"), injectionTime: .atDocumentStart, forMainFrameOnly: true))
// only this computer can be reached from the page
var ready = false
let only = "[{\"trigger\":{\"url-filter\":\"^https\"},\"action\":{\"type\":\"block\"}}]"
WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "cellpipe-tests", encodedContentRuleList: only) { l, _ in
  c.userContentController.add(l!); ready = true }
spin { ready }
let frame = NSRect(x: 0, y: 0, width: Double(a[3])!, height: Double(a[4])!)
let w = WKWebView(frame: frame, configuration: c), loaded = Loaded()
w.navigationDelegate = loaded
let window = NSWindow(contentRect: frame, styleMask: .borderless, backing: .buffered, defer: false)     // never shown
window.contentView = w
w.load(URLRequest(url: URL(string: a[1])!))
spin { loaded.done }
var code: Int32 = -1
w.callAsyncJavaScript("return JSON.stringify(await (async()=>{" + file("script.js") + "\n})())", arguments: [:], in: nil, in: .page) { r in
  switch r {
  case .success(let v): print(v as? String ?? "null"); code = 0
  case .failure(let e): print(e); code = 1
  }
}
spin { code >= 0 }
exit(code)
