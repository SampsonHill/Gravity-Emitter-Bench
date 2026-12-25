import Cocoa
import WebKit
NSApplication.shared.setActivationPolicy(.regular)
let win = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1000, height: 640), styleMask: [.titled], backing: .buffered, defer: false)
let web = WKWebView(frame: .zero); win.contentView = web; win.center(); win.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
func shot(_ n: String) { let p = Process(); p.launchPath = "/usr/sbin/screencapture"; p.arguments = ["-x", "\(NSTemporaryDirectory())\(n).png"]; try? p.run(); p.waitUntilExit()
  let q = Process(); q.launchPath = "/bin/bash"; q.arguments = ["-c", "cd \(NSTemporaryDirectory()); sips -Z 800 -s format jpeg -s formatOptions 40 \(n).png --out \(n).jpg >/dev/null; echo IMG-BEGIN \(n); base64 -b 200 -i \(n).jpg; echo IMG-END"]; try? q.run(); q.waitUntilExit() }
let info = """
(()=>{const g=renderer.getContext();renderer.render(scene,camera);const w=cv.width,h=cv.height,b=new Uint8Array(w*h*4);g.readPixels(0,0,w,h,g.RGBA,g.UNSIGNED_BYTE,b);let n=0;for(let i=0;i<b.length;i+=4)if(b[i]>40||b[i+1]>40||b[i+2]>40)n++;
return JSON.stringify({vis:document.visibilityState,raf:window.__n,w,h,css:[cv.clientWidth,cv.clientHeight],lit:n,err:g.getError(),lost:g.isContextLost(),children:scene.children.length,tri:renderer.info.render,pend,dpr:devicePixelRatio})})()
"""
func js(_ s: String, _ tag: String) { web.evaluateJavaScript(s) { r, e in print(tag, r ?? "nil", e.map { "\($0)" } ?? "") ; fflush(stdout) } }
func at(_ t: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + t, execute: f) }
web.loadFileURL(root.appendingPathComponent("index.html"), allowingReadAccessTo: root)
at(5) { js("window.__n=0;(function f(){window.__n++;requestAnimationFrame(f)})();1", "start") }
at(9) { shot("a-initial"); js(info, "info1") }
at(12) { js("document.getElementById('vTop').click();1", "top") }
at(15) { shot("b-after-click"); js("(()=>{const i=new Image();i.src=(renderer.render(scene,camera),cv.toDataURL());i.style.cssText='position:fixed;left:0;top:0;width:500px;z-index:99;border:4px solid red';document.body.appendChild(i);return i.src.length})()", "dataurl") }
at(18) { shot("c-dataurl"); web.loadHTMLString("<body style='background:#333'><canvas id=c width=400 height=300></canvas><script>const g=c.getContext('webgl2');g.clearColor(1,0,0,1);g.clear(g.COLOR_BUFFER_BIT)</script>", baseURL: nil) }
at(21) { shot("d-minimal"); exit(0) }
NSApp.run()
