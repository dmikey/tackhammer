import SwiftUI
import WebKit
import Combine

@MainActor
final class SessionBrowsers: ObservableObject {
    private var pages = [UUID:Browser]()
    private var subscriptions = [UUID:AnyCancellable]()
    func page(_ id:UUID) -> Browser {
        if let page = pages[id] { return page }
        let page = Browser()
        pages[id] = page
        subscriptions[id] = page.objectWillChange.sink { [weak self] in self?.objectWillChange.send() }
        return page
    }
    func sounding(_ id:UUID) -> Browser? {
        guard let page = pages[id], page.playing || page.muted else { return nil }
        return page
    }
    func refresh() { for page in pages.values { page.checkPlayback() } }
    func prune(_ ids:Set<UUID>, active:UUID) {
        for id in Array(pages.keys) where id != active && (!ids.contains(id) || pages[id]?.hasPage != true) {
            subscriptions[id] = nil
            pages.removeValue(forKey:id)?.close()
        }
    }
    func closeOthers(_ active:UUID) { prune([],active:active) }
}

@MainActor
class Browser: NSObject, ObservableObject, WKNavigationDelegate {
    @Published var shown = false
    @Published var hasPage = false
    @Published var pageOpen = false
    @Published var expanded = false
    @Published var query = ""
    @Published var matches: [String] = []
    @Published var address = ""
    @Published var status = ""
    @Published var title = "Browser"
    @Published var loading = false
    @Published var activity = ""
    @Published private(set) var playing = false
    @Published private(set) var muted = false
    private var checkingPlayback = false
    func checkPlayback() {
        guard hasPage, !checkingPlayback, !muted, let view = instance else { return }
        checkingPlayback = true
        view.requestMediaPlaybackState { [weak self,weak view] playback in
            guard let self, let view, self.instance === view else { return }
            self.checkingPlayback = false
            let active = playback == .playing
            if active != self.playing { self.playing = active }
        }
    }
    func toggleMute() {
        guard let view = instance else { return }
        muted.toggle()
        // WebKit suspension covers nested players and Web Audio too.
        view.setAllMediaPlaybackSuspended(muted, completionHandler:nil)
    }
    var audioButton: some View {
        Button { self.toggleMute() } label: {
            Image(systemName:muted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                .foregroundStyle(muted ? Color.secondary : Color.accentColor)
                .frame(width:24,height:26).contentShape(Rectangle())
        }.buttonStyle(.plain).help((muted ? "Unmute and resume " : "Mute and pause ") + title)
            .accessibilityLabel((muted ? "Unmute " : "Mute ") + title)
    }
    private var titleObservation: NSKeyValueObservation?
    private var instance: WKWebView?
    private var snapshotURL: URL?
    private var labels = [Int:String]()
    private let world = WKContentWorld.world(name: "TackhammerPage")
    var web: WKWebView {
        if let instance { return instance }
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        let view = WKWebView(frame: .zero, configuration: config)
        view.navigationDelegate = self
        view.allowsBackForwardNavigationGestures = true
        titleObservation = view.observe(\.title, options: [.new]) { [weak self] view, _ in
            Task { @MainActor in
                guard let self, self.instance === view else { return }
                self.title = view.title?.isEmpty == false ? (view.title ?? "Browser") : (view.url?.host ?? "Browser")
            }
        }
        instance = view
        return view
    }
    func close() {
        instance?.pauseAllMediaPlayback(completionHandler:nil)
        playing = false; muted = false; checkingPlayback = false
        instance?.stopLoading()
        instance?.navigationDelegate = nil
        titleObservation = nil
        instance = nil
        shown = false; pageOpen = false; hasPage = false; expanded = false; query = ""; matches = []
        snapshotURL = nil
        labels.removeAll()
        status = ""; address = ""; title = "Browser"; activity = ""; loading = false
    }
    static func allowed(_ url: URL) -> Bool {
        guard let host = url.host, !host.isEmpty, url.user == nil, url.password == nil else { return false }
        return url.scheme == "https" || (url.scheme == "http" && ["localhost","127.0.0.1","[::1]"].contains(host))
    }
    func go() {
        let text = address.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: text.contains("://") ? text : "https://" + text), Self.allowed(url) else {
            status = "Enter an HTTPS or localhost URL."; return
        }
        status = ""
        pageOpen = true
        hasPage = true
        web.load(URLRequest(url: url, timeoutInterval: 20))
    }
    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, Self.allowed(url), !action.shouldPerformDownload else {
            decisionHandler(.cancel); return
        }
        if action.targetFrame == nil {
            decisionHandler(.cancel)
            if action.navigationType == .linkActivated { view.load(action.request) }
        } else { decisionHandler(.allow) }
    }
    func webView(_ view: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        loading = true; snapshotURL = nil; labels.removeAll(); status = ""
    }
    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        loading = false; address = view.url?.absoluteString ?? ""; title = view.title ?? "Browser"
    }
    func webView(_ view: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loading = false; status = error.localizedDescription
    }
    func webView(_ view: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        loading = false; status = error.localizedDescription
    }
    private let scan = #"""
    const clean = s => (s||'').replace(/\s+/g,' ').trim().slice(0,90);
    const label = e => clean(e.getAttribute('aria-label') || e.innerText || e.placeholder || e.title || e.name || e.tagName);
    const visible = e => e.getClientRects().length && getComputedStyle(e).visibility==='visible' && !e.disabled;
    const nodes = Array.from(document.querySelectorAll('a[href],button,[role=button],input,textarea,select')).filter(e =>
      visible(e) && (!e.matches('input') || ['text','search'].includes(e.type)) &&
      !/password|passcode|otp|credit.card|card.number|token|secret|one-time|cc-/i.test([e.autocomplete,e.name,e.id,label(e)].join(' ')));
    const controls = nodes.slice(0,50).map((e,i)=>({id:i+1,label:label(e),role:e.getAttribute('role')||e.tagName.toLowerCase()}));
    globalThis.pageTargets=nodes.slice(0,50).map(e=>({e,label:label(e),href:e.href,type:e.type}));
    globalThis.pageLabel=label;
    return JSON.stringify({title:document.title.slice(0,160),text:(document.body.innerText||'').slice(0,1800),controls});
    """#
    private let act = #"""
    if (op==='scroll') { window.scrollBy(0,innerHeight*0.7*(value==='up'?-1:1)); return true }
    const item=globalThis.pageTargets?.[key-1], e=item?.e;
    if (!e || !e.isConnected || e.disabled || item.href!==e.href || item.type!==e.type || item.label!==globalThis.pageLabel(e)) return false;
    e.scrollIntoView({block:'center',behavior:'instant'});
    const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
    if (!e.contains(document.elementFromPoint(x,y))) return false;
    for (const name of ['mouseover','mousemove']) e.dispatchEvent(new MouseEvent(name,{bubbles:true,clientX:x,clientY:y}));
    e.style.outline='2px solid #19ab8c'; setTimeout(()=>e.style.removeProperty('outline'),800);
    if (op==='click') { if (e.href!==item.href || !e.isConnected) return false; e.click(); }
    if (op==='type') {
      if (!e.matches('textarea,input') || !['text','search','textarea'].includes(e.type) || e.readOnly) return false;
      e.focus(); e.value=value; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));
    }
    return true;
    """#
    func approve(_ detail: String) -> Bool {
        let alert = NSAlert()
        alert.messageText = "Allow this browser action?"
        alert.informativeText = detail
        alert.addButton(withTitle:"Cancel")
        alert.addButton(withTitle:"Allow once")
        return alert.runModal() == .alertSecondButtonReturn
    }
    func invoke(_ name:String, _ args:[String:Any]) async throws -> String {
        func fail(_ message:String) -> NSError { NSError(domain:"Browser",code:1,userInfo:[NSLocalizedDescriptionKey:message]) }
        guard shown else { throw fail("Browser closed.") }
        let value = args["text"] as? String ?? ""
        let key = args["id"] as? Int ?? 0
        activity = name.replacingOccurrences(of: "browser_", with: "").capitalized
        defer { activity = "" }
        let view = web
        if name == "browser_snapshot" {
            guard let url = view.url, Self.allowed(url), !view.isLoading, status.isEmpty else { throw fail("Open a page and wait for it to load.") }
            guard let raw = try await view.callAsyncJavaScript(scan, arguments: [:], in:nil, contentWorld:world) as? String,
                  let data = try JSONSerialization.jsonObject(with: Data(raw.utf8)) as? [String:Any],
                  let items = data["controls"] as? [[String:Any]], url == view.url else { throw fail("Page changed.") }
            snapshotURL = url
            labels.removeAll()
            for entry in items {
                if let i = entry["id"] as? Int, let s = entry["label"] as? String { labels[i] = s }
            }
            return raw
        }
        let receipt:String
        if name == "browser_open" {
            guard let url = URL(string:value), Self.allowed(url), approve("Open " + value) else { throw fail("Navigation cancelled.") }
            address = value; go(); receipt = "Opened " + (url.host ?? value)
        } else {
            let op = String(name.dropFirst(8))
            guard ["click","type","hover","scroll"].contains(op), let url = snapshotURL, url == view.url,
                  !view.isLoading, (op == "scroll" ? ["up","down"].contains(value) : labels[key] != nil),
                  value.count <= 300 else { throw fail("Invalid or stale page control.") }
            let desc = op.capitalized + " " + (labels[key] ?? "") + (value.isEmpty ? "" : " “" + value + "”")
            guard approve(url.absoluteString + "\n\n" + desc), view.url == url, snapshotURL == url,
                  try await view.callAsyncJavaScript(act, arguments:["key":key,"op":op,"value":value],in:nil,contentWorld:world) as? Bool == true else {
                throw fail("Action cancelled or the page changed.")
            }
            receipt = op.capitalized + " · " + (labels[key] ?? value)
        }
        try await Task.sleep(for:.milliseconds(350))
        for _ in 0..<100 where view.isLoading { try await Task.sleep(for:.milliseconds(150)) }
        guard instance === view, !view.isLoading, status.isEmpty else { throw fail("Navigation failed or is still loading.") }
        return receipt
    }

    func rpc(_ data:Data) async -> Data? {
        guard let obj = try? JSONSerialization.jsonObject(with:data) as? [String:Any],
              let id = obj["id"] as? Int else { return nil }
        let params = obj["params"] as? [String:Any] ?? [:]
        let names = ["browser_snapshot","browser_open","browser_click","browser_hover","browser_type","browser_scroll"]
        var reply:[String:Any] = ["id":id,"jsonrpc":"2.0"]
        switch obj["method"] as? String {
        case "initialize":
            reply["result"] = ["protocolVersion":"2025-11-25","capabilities":["tools":[String:String]()],"serverInfo":["name":"Tackhammer WebKit","version":"1"]]
        case "tools/list":
            let tools:[[String:Any]] = names.map { name in
                var fields:[String:Any] = [:]
                if ["browser_click","browser_hover","browser_type"].contains(name) { fields["id"] = ["type":"integer"] }
                if ["browser_open","browser_scroll","browser_type"].contains(name) { fields["text"] = ["type":"string"] }
                return ["name":name,"inputSchema":["type":"object","properties":fields,"required":Array(fields.keys),"additionalProperties":false] as [String:Any]]
            }
            reply["result"] = ["tools":tools]
        case "tools/call":
            do {
                guard let name = params["name"] as? String, names.contains(name) else { throw CocoaError(.coderInvalidValue) }
                let answer = try await invoke(name, params["arguments"] as? [String:Any] ?? [:])
                reply["result"] = ["content":[["type":"text","text":answer]]]
            } catch {
                reply["result"] = ["isError":true,"content":[["type":"text","text":error.localizedDescription]]] as [String:Any]
            }
        default: reply["error"] = ["code":-32601,"message":"Unknown method"] as [String:Any]
        }
        return try? JSONSerialization.data(withJSONObject:reply)
    }
}

struct WebSurface: NSViewRepresentable {
    let browser: Browser
    func makeNSView(context: Context) -> WKWebView { browser.web }
    func updateNSView(_ view: WKWebView, context: Context) {}
}

struct WebPane: View {
    @ObservedObject var browser: Browser
    let busy: Bool
    let ask: () -> Void
    @FocusState private var focusAddress: Bool
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing:12) {
                Button { browser.web.goBack() } label: { Image(systemName:"chevron.left") }.disabled(!browser.web.canGoBack)
                Button { browser.web.goForward() } label: { Image(systemName:"chevron.right") }.disabled(!browser.web.canGoForward)
                Button { if browser.loading { browser.web.stopLoading() } else { browser.web.reload() } } label: { Image(systemName: browser.loading ? "xmark" : "arrow.clockwise") }
                TextField("Website or localhost URL",text:$browser.address).textFieldStyle(.roundedBorder).focused($focusAddress)
                    .onAppear { focusAddress = !browser.hasPage }.onSubmit { browser.go() }
                if browser.playing || browser.muted { browser.audioButton }
                Button(action:ask) { Image(systemName:"sparkles") }.disabled(!browser.hasPage).help("Ask about this page")
            }.disabled(busy).padding(10)
            if browser.loading { ProgressView().progressViewStyle(.linear) }
            if !browser.status.isEmpty { Text(browser.status).foregroundStyle(.red).padding(8) }
            if !browser.activity.isEmpty { Text("MCP · "+browser.activity).font(.caption).padding(5) }
            Divider()
            if browser.hasPage { WebSurface(browser:browser) } else { Color(nsColor:.textBackgroundColor) }
        }.buttonStyle(.borderless)
    }
}
