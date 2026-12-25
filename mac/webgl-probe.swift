import Cocoa
import WebKit
import Metal
for d in MTLCopyAllDevices() { print("metal:", d.name, "lowPower", d.isLowPower, "mac2", d.supportsFamily(.mac2), "common3", d.supportsFamily(.common3)) }
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 400, height: 300))
final class Nav: NSObject, WKNavigationDelegate {
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        w.evaluateJavaScript("""
        (()=>{const o=[];for(const t of ['webgl2','webgl'])for(const a of [{},{antialias:true},{powerPreference:'low-power'},{powerPreference:'high-performance'}]){const c=document.createElement('canvas');let m='';c.addEventListener('webglcontextcreationerror',e=>m=e.statusMessage);const g=c.getContext(t,a);o.push(t+JSON.stringify(a)+': '+(g?'ok '+g.getParameter(g.VERSION):'null '+m));}return o.join('\\n')+'\\n'+navigator.userAgent;})()
        """) { r, e in print(r ?? "", e ?? ""); exit(0) }
    }
}
let nav = Nav()
web.navigationDelegate = nav
web.loadHTMLString("<p>x</p>", baseURL: URL(string: "https://localhost/"))
DispatchQueue.main.asyncAfter(deadline: .now() + 20) { print("probe timed out"); exit(1) }
NSApplication.shared.run()
