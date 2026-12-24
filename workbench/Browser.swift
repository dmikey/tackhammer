import SwiftUI
import WebKit
import Combine
import CryptoKit

@MainActor
enum WebPermissions {
    static let everywhere = "Always Allow Everywhere"
    private static let key = "tackhammer.web.grants.v1"
    private static let store = UserDefaults.standard
    private static func digest(_ scope: [String]) -> String {
        // Length-prefix fields so a URL cannot change the action boundary.
        let value = scope.map { String($0.utf8.count) + ":" + $0 }.joined()
        return Data(SHA256.hash(data: Data(value.utf8))).base64EncodedString()
    }
    static func permits(_ scope: [String]) -> Bool {
        store.stringArray(forKey: key)?.contains(digest(scope)) == true
    }
    static func remember(_ scope: [String]) {
        var grants = Set(store.stringArray(forKey: key) ?? [])
        grants.insert(digest(scope))
        store.set(Array(grants), forKey: key)
    }
    static func reset() { store.removeObject(forKey: key) }
}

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
    @Published var emailPreview: String?
    var livePage: Bool { hasPage && emailPreview == nil }
    @Published var shown = false
    @Published var needsInput = false
    var backgroundRead = false
    var researchOwner:UUID?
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
    @Published private(set) var pointer:CGPoint?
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
                .foregroundStyle(muted ? Color.secondary : Color.blue)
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
        resetApprovals()
        emailPreview = nil
        instance?.pauseAllMediaPlayback(completionHandler:nil)
        playing = false; muted = false; checkingPlayback = false
        instance?.stopLoading()
        instance?.navigationDelegate = nil
        titleObservation = nil
        instance = nil
        needsInput=false; shown = false; pageOpen = false; hasPage = false; expanded = false; query = ""; matches = []
        pointer = nil; settled=nil; snapshotURL = nil
        labels.removeAll()
        status = ""; address = ""; title = "Browser"; activity = ""; loading = false
    }
    nonisolated static func allowed(_ url: URL) -> Bool {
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
        if backgroundRead && (action.targetFrame?.isMainFrame ?? true) &&
            (!Self.publicDestination(url) || action.request.httpMethod != "GET" ||
             action.navigationType == .formSubmitted || action.navigationType == .formResubmitted) {
            decisionHandler(.cancel)
            return
        }
        if action.targetFrame == nil {
            decisionHandler(.cancel)
            if action.navigationType == .linkActivated { view.load(action.request) }
        } else { decisionHandler(.allow) }
    }
    func webView(_ view: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        committed=nil; readable=nil; loading = true; settled=nil; snapshotURL = nil; labels.removeAll(); status = ""
    }
    private var committed:URL?
    private var readable:URL?
    func webView(_ view: WKWebView, didCommit navigation: WKNavigation!) {
        committed=view.url
        readable=nil
    }

    // Slow images and third-party frames can outlive an already readable article.
    // Only relax the wait for observation and returning to the original results.
    private func readyToRead(_ view:WKWebView) async -> Bool {
        if !view.isLoading { return true }
        guard let url=view.url, committed==url, Self.allowed(url), status.isEmpty else {return false}
        if readable==url {return true}
        let check="return document.readyState !== 'loading' && !!document.body && document.body.innerText.trim().length > 80"
        guard (try? await evaluate(check,on:view)) as? Bool == true,
              view.url==url, committed==url, instance===view else {return false}
        readable=url
        return true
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
    // A navigation can finish before a client-rendered page replaces its first
    // controls. Wait only after navigation, and never indefinitely on live feeds.
    // A document can disappear while WebKit is resolving a promise.
    // Never wait for a page-owned timer. A late completion cannot resume twice.
    private var resultOrigin:WKBackForwardListItem?
    private var resultDestination:URL?
    private func evaluate(_ script:String, on view:WKWebView, arguments:[String:Any]=[:]) async throws -> Any? {
        return try await withCheckedThrowingContinuation { (continuation:CheckedContinuation<Any?,Error>) in
            var pending:CheckedContinuation<Any?,Error>? = continuation
            let deadline=Task { @MainActor in
                try? await Task.sleep(for:.seconds(5))
                guard let waiter=pending else {return}
                pending=nil
                waiter.resume(throwing:NSError(domain:"Browser",code:2,userInfo:[NSLocalizedDescriptionKey:"Browser script timed out."]))
            }
            view.callAsyncJavaScript(script, arguments:arguments, in:nil, in:world, completionHandler: { result in
                guard let waiter=pending else {return}
                pending=nil
                deadline.cancel()
                switch result {
                case .success(let value):waiter.resume(returning:value)
                case .failure(let error):waiter.resume(throwing:error)
                }
            })
        }
    }
    private var settled:URL?
    private let scan = #"""
    // Collect a bounded visual viewport, including open component trees. No field values.
    const clean = s => String(s||'').replace(/\s+/g,' ').trim().slice(0,100);
    const label = e => clean(e.getAttribute('aria-label') ||
      (e.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>e.getRootNode().getElementById(id)?.innerText).join(' ').trim() ||
      e.labels?.[0]?.innerText || (e.isContentEditable?'':e.innerText) || e.placeholder || e.title ||
      e.querySelector('img[alt]')?.alt || e.name || e.tagName);
    const role = e => e.getAttribute('role') || (e.isContentEditable?'textbox':e.tagName.toLowerCase());
    const state = e => ['checked','pressed','expanded','selected'].flatMap(k=>{
      const v=e.getAttribute('aria-'+k) ?? (k==='checked' && e.matches('input[type=checkbox],input[type=radio]') ? String(e.checked):null);
      return v===null?[]:[k+'='+v];
    }).join(' ');
    const safe = e => !e.matches(':disabled') && !e.closest('[inert],[aria-disabled=true],[aria-hidden=true]') &&
      (!e.matches('input') || ['text','search','email','checkbox','radio','submit','button'].includes(e.type)) &&
      !/password|passcode|\botp\b|credit.card|card.number|token|secret|one-time|cc-|verification.code|security.code|\bcvv\b/i.test([e.autocomplete,e.name,e.id,label(e)].join(' '));
    const contextOf = e => clean(e.closest('article,li,tr,[role=listitem],[role=row]')?.querySelector('h1,h2,h3,[role=heading],th')?.innerText);
    const fingerprint = e => JSON.stringify([label(e),role(e),state(e),contextOf(e),e.href,e.type,e.form?.action,e.formAction,e.formMethod,e.target,e.download,e.ping]);
    const link = e => e.matches('a[href]') && !e.hasAttribute('download') && !e.hasAttribute('ping') && /^https?:$/.test(e.protocol) ? e.href : '';
    const inside = r => r.width>0 && r.height>0 && r.bottom>0 && r.top<innerHeight && r.right>0 && r.left<innerWidth;
    const visible = e => e.checkVisibility ? e.checkVisibility({opacityProperty:true,visibilityProperty:true,checkOpacity:true,checkVisibilityCSS:true}) :
      e.getClientRects().length && getComputedStyle(e).visibility==='visible';
    const hit = (e,x,y) => {
      let root=document, top=root.elementFromPoint(x,y);
      while(top?.shadowRoot && top!==e && !e.contains(top)) {
        const next=top.shadowRoot.elementFromPoint(x,y);
        if(!next || next===top)break;
        top=next;
      }
      return !!top && e.contains(top);
    };
    const nodes=[], lines=[], headings=[];
    // Extra read-only passages never become control IDs. Bound both layout work and payload.
    const blocks=new Map();
    let chars=0, inspected=0;
    const collect=(e,n)=>{
      if(chars>=10000 || ++inspected>1800 || document.designMode==='on')return;
      const block=e.closest('p,h1,h2,h3,h4,[role=heading],tr,blockquote,figcaption,li,dt,dd') || e.closest('a[href]');
      if(!block || block.closest('nav,footer,aside,[role=navigation],[role=dialog],form') ||
         e.closest('[hidden],[inert],[contenteditable],[role=textbox],[aria-hidden=true],button,label,option') ||
         (!blocks.has(block)&&blocks.size>=96) || !visible(e))return;
      const r=block.getBoundingClientRect();
      if(!r.width || !r.height || r.right<=0 || r.left>=innerWidth || r.bottom+scrollY<0)return;
      const item=blocks.get(block)||{kind:block.tagName,body:''};
      // Keep inline links and punctuation in reading order, separate table cells.
      const cell=e.closest('td,th');
      const gap=(cell && cell!==item.cell && item.body) || e.previousSibling?.nodeName==='BR';
      item.cell=cell;
      const value=((gap?' ':'')+n.data).replace(/\s+/g,' ').slice(0,Math.min(10000-chars,Math.max(0,900-item.body.length)));
      if(!value)return;
      item.body+=value;
      chars+=value.length;
      blocks.set(block,item);
    };
    const visit = root => {
      const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT);
      let n;
      while(++count<=16000 && (n=walker.nextNode())){
        const e=n.nodeType===1?n:n.parentElement;
        if(!e) continue;
        if(n.nodeType===3){
          if(!n.data || e.isContentEditable || e.closest('script,style,noscript,textarea,select,[aria-hidden=true]'))continue;
          collect(e,n);
          if(!n.data.trim() || size>=2800)continue;
          const range=document.createRange(); range.selectNodeContents(n);
          const r=range.getBoundingClientRect();
          if(!inside(r)||!visible(e))continue;
          const x=(Math.max(0,r.left)+Math.min(innerWidth,r.right))/2;
          const y=(Math.max(0,r.top)+Math.min(innerHeight,r.bottom))/2;
          if(!hit(e,x,y))continue;
          const t=n.data.trim().replace(/\s+/g,' ').slice(0,450);
          if(t){lines.push(t);size+=t.length;}
          continue;
        }
        if(e.shadowRoot) visit(e.shadowRoot);
        if(!e.matches('a[href],button,input,textarea,select,summary,[contenteditable=true],[role=button],[role=link],[role=menuitem],[role=option],[role=checkbox],[role=tab],[role=switch],[role=radio],h1,h2,h3,[role=heading]'))continue;
        const r=e.getBoundingClientRect();
        if(!r.height||!r.width||!visible(e)) continue;
        if(e.matches('h1,h2,h3,[role=heading]')){if(inside(r)&&headings.length<8) headings.push(label(e));continue}
        if(!safe(e))continue;
        const on=inside(r);
        const x=(Math.max(0,r.left)+Math.min(innerWidth,r.right))/2,y=(Math.max(0,r.top)+Math.min(innerHeight,r.bottom))/2;
        if(on && !hit(e,x,y))continue;
        nodes.push({e,on,dist:on?0:Math.max(r.top-innerHeight,-r.bottom,0)});
      }
    };
    let count=0,size=0;
    visit(document);
    globalThis.targets = new Map();
    globalThis.controlIDs ??= new WeakMap();
    globalThis.serial ??= 0;
    const controls=nodes.sort((a,b)=>a.dist-b.dist).slice(0,64).map(({e,on})=>{
      if(!controlIDs.has(e))controlIDs.set(e,++globalThis.serial);
      const id=controlIDs.get(e);
      targets.set(id,{e,stamp:fingerprint(e),href:link(e)});
      return {id,label:label(e),role:role(e),on,state:state(e),context:contextOf(e),repeatTarget:link(e)};
    });
    globalThis.checkTarget = item => item.e.isConnected && safe(item.e) && visible(item.e) && fingerprint(item.e)===item.stamp;
    // A client-side render can replace a link between observation and pointer motion.
    // Rebind only a unique, identical destination and accessible description before clicking.
    globalThis.resolveTarget = item => {
      if (!item || checkTarget(item) || !item.href || item.e.isConnected) return item;
      const matches=[];
      for(const e of document.links) {
        if(link(e)===item.href && fingerprint(e)===item.stamp && safe(e) && visible(e))matches.push(e);
        if(matches.length>1)return;
      }
      if(matches.length===1) {item.e=matches[0];return item;}
    };
    globalThis.hitTarget=hit;
    const requiresInput = /^(?:just a moment|verify (?:you are|that you)|sign in to continue|before you continue|security check)/i.test(document.title.trim()) ||
      (!!document.querySelector('input[type=password],iframe[src*="captcha"]') && document.body.innerText.length<1200 && /sign in|log in|verify|captcha/i.test(document.body.innerText)) ||
      /our systems have detected unusual traffic/i.test(document.body.innerText.slice(0,500));
    return JSON.stringify({requiresInput,title:document.title.slice(0,160),host:location.hostname,passages:[...blocks.values()].map(({kind,body})=>({kind,body:body.replace(/\s+/g,' ').trim()})),text:lines.join('\n').slice(0,2800),headings,
      scroll:Math.round(scrollY),more:scrollY+innerHeight<document.documentElement.scrollHeight-1,controls});
    """#
    private let act = #"""
    if (op==='scroll') { window.scrollBy(0,innerHeight*0.7*(value==='up'?-1:1)); return true }
    const item=globalThis.resolveTarget?.(globalThis.targets?.get(key)), e=item?.e;
    if (!e || !checkTarget(item)) return false;
    if(preview) e.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
    const r=e.getBoundingClientRect(),x=(Math.max(0,r.left)+Math.min(innerWidth,r.right))/2,y=(Math.max(0,r.top)+Math.min(innerHeight,r.bottom))/2;
    if (!hitTarget(e,x,y)) return false;
    if (preview) {item.point=[x,y];return [x/innerWidth,y/innerHeight];}
    if(!item.point || Math.hypot(item.point[0]-x,item.point[1]-y)>8) return false;
    for (const name of ['mouseover','mousemove']) e.dispatchEvent(new MouseEvent(name,{bubbles:true,clientX:x,clientY:y}));
    if (!checkTarget(item) || !hitTarget(e,x,y)) return false;
    if (op==='click') { e.click(); }
    if (op==='type') {
      if (e.isContentEditable) {
        if (e.innerText.trim() || e.querySelector('img,video,a')) return false;
        e.focus(); if (!checkTarget(item)) return false; e.textContent=value;
      } else {
        if (!e.matches('textarea,input') || !['text','search','email','textarea'].includes(e.type) || e.readOnly) return false;
        e.focus(); if (!checkTarget(item)) return false;
        const proto=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto,'value').set.call(e,value);
      }
      e.dispatchEvent(new InputEvent('input',{bubbles:true,composed:true,data:value,inputType:'insertText'}));
      e.dispatchEvent(new Event('change',{bubbles:true}));
      await new Promise(resolve=>setTimeout(resolve,80));
      return e.isConnected && (e.isContentEditable ? e.textContent : e.value)===value;
    }
    return true;
    """#
    // Session grants belong to this conversation. Persistent grants use the same scope.
    struct Grant:Hashable {
        let page:URL, operation:String, target:String
        var scope: [String] { ["browser", page.absoluteString, operation, target] }
    }
    nonisolated static func publicDestination(_ url:URL) -> Bool {
        guard allowed(url), url.scheme=="https", url.port==nil || url.port==443,
              let host=url.host?.lowercased(), host.contains("."),
              !host.hasSuffix("."), !host.contains(":"),
              !["local","localhost","internal","lan","home","test","invalid","arpa"].contains(String(host.split(separator:".").last ?? "")),
              host.range(of:#"[a-z]"#,options:.regularExpression) != nil,
              host.range(of:#"^[0-9.]+$"#,options:.regularExpression)==nil else {return false}
        return true
    }
    nonisolated static func searchRead(_ grant:Grant, background:Bool, policy:String?) -> Bool {
        guard policy=="Auto", publicDestination(grant.page),
              let host=grant.page.host?.lowercased(),
              ["www.google.com","google.com","www.bing.com","bing.com","duckduckgo.com","www.duckduckgo.com"].contains(host),
              grant.page.path=="/search" || (host.hasSuffix("duckduckgo.com") && grant.page.path=="/"),
              let fields=URLComponents(url:grant.page,resolvingAgainstBaseURL:false)?.queryItems,
              fields.contains(where:{$0.name=="q" && $0.value?.isEmpty==false}) else { return false }
        if grant.operation=="open" {return fields.count==1 && grant.target.isEmpty}
        guard background, grant.operation=="click", let target=URL(string:grant.target),
              publicDestination(target) else {return false}
        let path=target.path.lowercased()
        if path.range(of:#"/(login|logout|signin|signout|delete|unsubscribe|subscribe|checkout|download|oauth|authorize|account|settings)(/|$)"#,options:.regularExpression) != nil {return false}
        if ["www.google.com","google.com"].contains(target.host?.lowercased() ?? "") && path != "/url" {return false}
        return true
    }
    private var grants=Set<Grant>()
    private var pendingGrant:Grant?
    private var repeatTargets=[Int:String]()
    func resetApprovals() { resultOrigin=nil; resultDestination=nil; grants.removeAll(); pendingGrant=nil }
    private func requestApproval(_ detail:String, _ scope:Grant?) -> Bool {
        if let scope, Self.searchRead(scope,background:backgroundRead,policy:UserDefaults.standard.string(forKey:"approvals")) {return true}
        if let scope, grants.contains(scope) || WebPermissions.permits(scope.scope) { return true }
        pendingGrant=scope
        defer { pendingGrant=nil }
        return approve(detail)
    }
    private static let persistentChoice = NSApplication.ModalResponse(rawValue: 8201)
    @objc private func chooseAccess(_ sender:NSButton) {
        guard sender.window === NSApp.modalWindow else {return}
        NSApp.stopModal(withCode:NSApplication.ModalResponse(rawValue:sender.tag))
    }
    func confirm(_ alert:NSAlert) -> NSApplication.ModalResponse {
        // Use one stack for every choice. Bind the scope to the actual button.
        let panel=NSPanel(contentRect:NSRect(x:0,y:0,width:400,height:320),styleMask:[.titled],backing:.buffered,defer:false)
        panel.title=alert.messageText
        let stack=NSStackView()
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.spacing=8
        let info=NSTextField(wrappingLabelWithString:alert.informativeText)
        info.preferredMaxLayoutWidth=356
        info.isSelectable=true
        let scroll=NSScrollView()
        scroll.hasVerticalScroller=true
        scroll.autohidesScrollers=true
        scroll.drawsBackground=false
        let h=max(50,info.sizeThatFits(NSSize(width:356,height:10000)).height.rounded(.up)+6)
        info.frame=NSRect(x:0,y:0,width:356,height:h)
        scroll.documentView=info
        scroll.widthAnchor.constraint(equalToConstant:360).isActive=true
        scroll.heightAnchor.constraint(equalToConstant:min(220,h)).isActive=true
        stack.addArrangedSubview(scroll)
        stack.setCustomSpacing(16,after:scroll)
        var choices:[(String,NSApplication.ModalResponse)]=[("Allow once",.alertSecondButtonReturn)]
        if pendingGrant != nil {
            choices.append(("Always allow for this session",.alertThirdButtonReturn))
            choices.append((WebPermissions.everywhere,Self.persistentChoice))
        }
        choices.append(("Cancel",.alertFirstButtonReturn))
        var buttons=[NSButton]()
        for (title,choice) in choices {
            let button=NSButton(title:title,target:self,action:#selector(chooseAccess(_:)))
            button.bezelStyle = .rounded
            button.controlSize = .large
            button.tag=choice.rawValue
            button.widthAnchor.constraint(equalToConstant:360).isActive=true
            if choice == .alertFirstButtonReturn {button.keyEquivalent="\u{1b}"}
            stack.addArrangedSubview(button)
            buttons.append(button)
        }
        let size=stack.fittingSize
        panel.setContentSize(NSSize(width:400,height:size.height+40))
        stack.frame=NSRect(origin:NSPoint(x:20,y:20),size:size)
        panel.contentView?.addSubview(stack)
        panel.center()
        defer {panel.orderOut(nil)}
        return NSApp.runModal(for:panel)
    }
    func approve(_ detail:String) -> Bool {
        let alert=NSAlert()
        alert.messageText="Allow this browser action?"
        alert.informativeText=detail
        if pendingGrant != nil {
            alert.informativeText += "\n\nSession access covers this action on this page in this chat. Everywhere remembers the same action on this exact page across chats and restarts. Reset in Permissions."
        }
        let result=confirm(alert)
        if result == Self.persistentChoice, let scope=pendingGrant {
            WebPermissions.remember(scope.scope)
            return true
        }
        if result == .alertThirdButtonReturn, let scope=pendingGrant {
            grants.insert(scope)
            return true
        }
        return result == .alertSecondButtonReturn
    }
    func invoke(_ name:String, _ args:[String:Any], allowed:@MainActor ()->Bool = {true}) async throws -> String {
        func fail(_ message:String) -> NSError { NSError(domain:"Browser",code:1,userInfo:[NSLocalizedDescriptionKey:message]) }
        guard shown, activity.isEmpty, !Task.isCancelled else { throw fail("Browser closed.") }
        if backgroundRead && !["browser_open","browser_snapshot","browser_click","browser_return_results"].contains(name) {
            throw fail("Open the browser to interact with this page.")
        }
        let value = args["text"] as? String ?? ""
        let key = args["id"] as? Int ?? 0
        activity = name.replacingOccurrences(of: "browser_", with: "").capitalized
        defer { activity = ""; pointer=nil }
        let view = web
        if name == "browser_snapshot" {
            guard allowed(), let url = view.url, Self.allowed(url), await readyToRead(view), view.url==url, status.isEmpty else { throw fail("Open a page and wait for it to load.") }
            if settled != url {
                try await Task.sleep(for:.milliseconds(450))
                guard allowed(), view.url==url, (!view.isLoading || readable==url), shown, instance===view else { throw fail("Page changed.") }
                settled=url
            }
            guard let raw = try await evaluate(scan,on:view) as? String,
                  let data = try JSONSerialization.jsonObject(with: Data(raw.utf8)) as? [String:Any],
                  let items = data["controls"] as? [[String:Any]], url == view.url, instance === view, shown, allowed() else { throw fail("Page changed.") }
            snapshotURL = url
            labels.removeAll(); repeatTargets.removeAll()
            for entry in items {
                if let i=entry["id"] as? Int, let href=entry["repeatTarget"] as? String, !href.isEmpty, href.utf8.count < 4096,
                   let destination=URL(string:href), Self.allowed(destination) { repeatTargets[i]=href }
                if let i = entry["id"] as? Int, let s = entry["label"] as? String { labels[i] = s + ((entry["context"] as? String).flatMap { $0.isEmpty ? nil : " · " + $0 } ?? "") }
            }
            if backgroundRead && (data["requiresInput"] as? Bool)==true {
                needsInput=true
                snapshotURL=nil; labels.removeAll()
                throw fail("The website needs your attention. Complete the check in the sidebar, then ask me to continue.")
            }
            // Keep complete destinations and any query parameters inside WebKit's host.
            var snapshot=data
            snapshot["controls"]=items.map { item in item.filter { $0.key != "repeatTarget" } }
            return String(decoding:try JSONSerialization.data(withJSONObject:snapshot),as:UTF8.self)
        }
        let receipt:String
        let source=view.backForwardList.currentItem
        if name == "browser_return_results" {
            guard allowed(), let origin=resultOrigin, resultDestination==view.url,
                  (!view.isLoading || readable==view.url), view.backForwardList.backList.contains(where:{$0 === origin}),
                  Self.allowed(origin.url) else {throw fail("The original results are no longer available.")}
            resultOrigin=nil; resultDestination=nil
            guard view.go(to:origin) != nil else {throw fail("Could not return to the search results.")}
            receipt="Returned to results"
        } else if name == "browser_open" {
            guard allowed(), let url = URL(string:value), Self.allowed(url), requestApproval("Open " + value,Grant(page:url,operation:"open",target:"")) else { throw fail("Navigation cancelled.") }
            guard allowed(), shown, instance === view else { throw fail("Browser session changed.") }
            address = value; go(); receipt = "Opened " + (url.host ?? value)
        } else {
            let op = String(name.dropFirst(8))
            guard ["click","type","hover","scroll"].contains(op), let url = snapshotURL, url == view.url,
                  !view.isLoading, (op == "scroll" ? ["up","down"].contains(value) : labels[key] != nil),
                  value.count <= 300 else { throw fail("Invalid or stale page control.") }
            let desc = op.capitalized + " " + (labels[key] ?? "") + (value.isEmpty ? "" : " “" + value + "”")
            let target=repeatTargets[key]
            if backgroundRead && (op != "click" || target==nil || !["google.com","www.google.com","www.bing.com","duckduckgo.com"].contains(url.host?.lowercased() ?? "")) {
                throw fail("Open the browser to interact with this page.")
            }
            let grant:Grant?
            switch op {
            case "hover","scroll": grant=Grant(page:url,operation:op,target:"")
            case "click": grant=target.map { Grant(page:url,operation:op,target:$0) }
            default: grant=nil // Forms and unclassified buttons stay one-shot.
            }
            let detail=url.absoluteString + "\n\n" + desc + (target.map { "\nDestination · " + $0 } ?? "")
            guard allowed(), requestApproval(detail,grant), view.url == url, snapshotURL == url else { throw fail("Action cancelled or the page changed.") }
            if op != "scroll" {
                guard let point=try await evaluate(act,on:view,arguments:["key":key,"op":op,"value":value,"preview":true]) as? [Double],
                      point.count==2 else { throw fail("Page changed. Inspect it again.") }
                pointer=CGPoint(x:point[0],y:point[1])
                try await Task.sleep(for:.milliseconds(550))
            }
            guard allowed(), !Task.isCancelled, shown, instance === view, view.url==url, snapshotURL==url,
                  try await evaluate(act,on:view,arguments:["key":key,"op":op,"value":value,"preview":false]) as? Bool == true else {
                throw fail("Action cancelled or the page changed.")
            }
            receipt = op.capitalized + " · " + (labels[key] ?? value)
            snapshotURL=nil; labels.removeAll()
        }
        try await Task.sleep(for:.milliseconds(350))
        for tick in 0..<100 {
            guard view.isLoading, shown, instance===view, allowed() else {break}
            if (tick==20 || tick==50), await readyToRead(view) {break}
            try await Task.sleep(for:.milliseconds(150))
        }
        guard shown, instance === view, allowed(), (!view.isLoading || (readable != nil && readable==view.url)), status.isEmpty else { throw fail("Navigation failed or is still loading.") }
        if name=="browser_click", let source, source.url != view.url,
           ["google.com","www.google.com","www.bing.com","duckduckgo.com"].contains(source.url.host?.lowercased() ?? ""),
           URLComponents(url:source.url,resolvingAgainstBaseURL:false)?.queryItems?.contains(where:{$0.name=="q"})==true {
            resultOrigin=source
            resultDestination=view.url
        }
        return receipt
    }

    func rpc(_ data:Data, allowed:@MainActor ()->Bool = {true}) async -> Data? {
        guard let obj = try? JSONSerialization.jsonObject(with:data) as? [String:Any],
              let id = obj["id"] as? Int else { return nil }
        let params = obj["params"] as? [String:Any] ?? [:]
        let names = ["browser_return_results","browser_snapshot","browser_open","browser_click","browser_hover","browser_type","browser_scroll"]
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
                let answer = try await invoke(name, params["arguments"] as? [String:Any] ?? [:],allowed:allowed)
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

// Never load draft HTML into an authenticated browsing context.
struct EmailPreview: NSViewRepresentable {
    let html: String
    final class Guard: NSObject, WKNavigationDelegate {
        var rendered: String?
        func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            decisionHandler(action.request.url?.absoluteString == "about:blank" && action.navigationType == .other ? .allow : .cancel)
        }
    }
    func makeCoordinator() -> Guard { Guard() }
    @MainActor static func makeViewer(_ delegate: Guard) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.defaultWebpagePreferences.allowsContentJavaScript = false
        let view = WKWebView(frame: .zero, configuration: config)
        view.navigationDelegate = delegate
        return view
    }
    func makeNSView(context: Context) -> WKWebView { Self.makeViewer(context.coordinator) }
    @MainActor static func render(_ html: String, in view: WKWebView) {
        let policy = #"<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">"#
        view.loadHTMLString(policy + html, baseURL:nil)
    }
    func updateNSView(_ view: WKWebView, context: Context) {
        guard context.coordinator.rendered != html else { return }
        context.coordinator.rendered = html
        Self.render(html, in:view)
    }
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
                Button(action:ask) { Image(systemName:"sparkles") }.disabled(busy || !browser.hasPage).help("Ask about this page")
            }.padding(10)
            if browser.loading { ProgressView().progressViewStyle(.linear) }
            if !browser.status.isEmpty { Text(browser.status).foregroundStyle(.red).padding(8) }
            if !browser.activity.isEmpty { Text("Browser · "+browser.activity).font(.caption).padding(5) }
            Divider()
            if browser.hasPage {
                WebSurface(browser:browser).overlay {
                    GeometryReader { proxy in
                        if let point=browser.pointer {
                            Circle().fill(Color.blue.opacity(0.24)).overlay(Circle().stroke(Color.blue,lineWidth:1.5)).frame(width:38,height:38)
                                .position(x:point.x*proxy.size.width,y:point.y*proxy.size.height)
                            Image(systemName:"cursorarrow").font(.system(size:23,weight:.bold))
                                .foregroundStyle(.white)
                                .background(Image(systemName:"cursorarrow").font(.system(size:26,weight:.black)).foregroundStyle(.black))
                                .shadow(color:.black.opacity(0.65),radius:2,y:1)
                                .position(x:point.x*proxy.size.width+7,y:point.y*proxy.size.height+10)
                        }
                    }.allowsHitTesting(false).accessibilityHidden(true)
                }
            } else { Color(nsColor:.textBackgroundColor) }
        }.buttonStyle(.borderless)
    }
}

// A read-only search view never navigates or inspects the user's existing tabs.
@MainActor
final class BackgroundSearch: NSObject, WKNavigationDelegate {
    static func url(_ query: String) -> URL? {
        guard !query.isEmpty, query.count <= 500, query.rangeOfCharacter(from:.controlCharacters) == nil else { return nil }
        var parts = URLComponents(string:"https://www.google.com/search")!
        parts.queryItems = [URLQueryItem(name:"q",value:query),
                            URLQueryItem(name:"hl",value:Locale.current.language.languageCode?.identifier ?? "en")]
        parts.percentEncodedQuery = parts.percentEncodedQuery?.replacingOccurrences(of:"+",with:"%2B")
        return parts.url
    }

    static func allowed(_ url: URL?) -> Bool {
        guard let url else { return false }
        return url.scheme == "https" && url.host == "www.google.com" && url.path == "/search"
            && url.user == nil && url.password == nil && url.port == nil
    }

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(Self.allowed(action.request.url) && action.targetFrame?.isMainFrame == true ? .allow : .cancel)
    }

    static func extract(_ view: WKWebView) async throws -> [WebLink] {
        let script = """
        const out=[], seen=new Set();
        for(const h of document.querySelectorAll('main h3, #main h3, #search h3, [role=main] h3')){
          const a=h.closest('a[href]');
          if(!a || !h.getClientRects().length || h.closest('[aria-hidden=true],#tads,[data-text-ad]')) continue;
          const u=new URL(a.href);
          // Some WebKit results use opaque Google redirects. Preserve them for
          // user navigation only. Never follow them in the background.
          const redirect=u.origin==='https://www.google.com' && u.pathname==='/url' && u.searchParams.get('q');
          if(u.protocol!=='https:' || u.username || u.password || seen.has(u.href) || u.href.length>1500) continue;
          if((u.hostname==='google.com' || u.hostname.endsWith('.google.com')) && !redirect) continue;
          const title=h.innerText.trim().slice(0,150);
          if(!title) continue;
          // Search layouts differ across WebKit versions. Stay inside one
          // result, never associating neighboring previews with this title.
          let snippet;
          for(let block=a.parentElement, depth=0;block && depth<8;block=block.parentElement, depth++){
            if(block.querySelectorAll('h3').length!==1) break;
            const specific=block.querySelector('.VwiC3b,[data-sncf],.IsZvec,[data-content-feature="1"]');
            const lines=(specific || block).innerText.split(/\\n+/).map(x=>x.trim())
               .filter(x=>x.length>32 && !x.includes(title) && !x.includes('://') && !x.includes('›'));
            if(lines.length){
              snippet=lines.sort((left,right)=>right.length-left.length)[0].slice(0,320);
              break;
            }
          }
          seen.add(u.href); out.push({title,url:u.href,snippet});
          if(out.length>=20)break;
        }
        // Favor titles covering the user's terms, preserving provider order on ties.
        const words=s=>new Set(s.toLowerCase().split(/[^\\p{L}\\p{N}]+/u).filter(w=>w.length>2).map(w=>w.replace(/s$/,'')));
        const query=words(new URL(location.href).searchParams.get('q') || '');
        const score=row=>[...words(row.title)].filter(w=>query.has(w)).length;
        out.sort((a,b)=>score(b)-score(a));
        return JSON.stringify(out.slice(0,5));
        """
        guard let raw = try await view.callAsyncJavaScript(script,arguments:[:],in:nil,contentWorld:.defaultClient) as? String else { return [] }
        return try JSONDecoder().decode([WebLink].self,from:Data(raw.utf8))
    }

    // Keep page data transient and separate from chat history and tool inputs.
    private(set) var evidence:[[String:String]]=[]
    private static func inspect(_ query:String, links:[WebLink], permitted: () -> Bool) async -> [[String:String]] {
        let root=Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Runtime")
        let process=Process(), input=Pipe(), output=Pipe()
        process.executableURL=root.appendingPathComponent(".venv/bin/python")
        process.arguments=["-E","-B",root.appendingPathComponent("workbench/listing_check.py").path]
        process.standardInput=input
        process.standardOutput=output
        process.standardError=FileHandle.nullDevice
        let rows=links.prefix(5).map { String($0.url.prefix(1501)) }
        guard permitted(), let data=try? JSONEncoder().encode([query]+Array(rows)), data.count<12000 else { return [] }
        do { try process.run() } catch { return [] }
        defer { if process.isRunning { process.terminate() } }
        do { try input.fileHandleForWriting.write(contentsOf:data) } catch { return [] }
        input.fileHandleForWriting.closeFile()
        for _ in 0..<85 {
            guard permitted(), !Task.isCancelled else { return [] }
            if !process.isRunning {
                let bytes=output.fileHandleForReading.readDataToEndOfFile()
                return (try? JSONDecoder().decode([[String:String]].self,from:bytes)) ?? []
            }
            try? await Task.sleep(for:.milliseconds(100))
        }
        return []
    }

    func search(_ query: String, permitted: @escaping () -> Bool) async -> EditResult {
        guard let url=Self.url(query), permitted() else { return EditResult(answer:"Search cancelled.",route:"Google") }
        let config=WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.mediaTypesRequiringUserActionForPlayback = .all
        let page=WKWebView(frame:NSRect(x:0,y:0,width:1050,height:780),configuration:config)
        page.navigationDelegate=self
        defer { withExtendedLifetime(self) { page.stopLoading(); page.navigationDelegate=nil } }
        let open=WebLink(title:"Open Google results in sidebar",url:url.absoluteString)
        page.load(URLRequest(url:url,timeoutInterval:12))
        for attempt in 0..<60 {
            try? await Task.sleep(nanoseconds:250_000_000)
            guard permitted(), !Task.isCancelled else { return EditResult(response_state:"stopped",answer:"Search stopped.",route:"Google") }
            if page.isLoading { continue }
            guard Self.allowed(page.url), let current=page.url,
                  URLComponents(url:current,resolvingAgainstBaseURL:false)?.queryItems?.first(where:{$0.name=="q"})?.value==query else {
                if attempt>5 { break }; continue
            }
            let links=(try? await Self.extract(page)) ?? []
            guard permitted(), page.url==current else { break }
            if !links.isEmpty {
                // Keep search leads distinct from verified availability. Never
                // forward page text as part of another search.
                let inventory=query.range(of:#"(?i)\b(available|for sale|in stock|under|below|listings)\b"#,options:.regularExpression) != nil
                let pages=await Self.inspect(query,links:links,permitted:permitted)
                guard permitted(), !Task.isCancelled else { return EditResult(response_state:"stopped",answer:"Search stopped.",route:"Google") }
                evidence=links.enumerated().map { index,link in
                    var row=pages.first { $0["index"]==String(index) } ?? [:]
                    row["title"]=link.title
                    row["snippet"]=link.snippet
                    return row
                }
                let clean=links.map { WebLink(title:$0.title,url:$0.url) }
                let fallback=inventory ? "I couldn’t verify a matching offer. These are search leads." : "I found these sources but couldn’t finish comparing them."
                var reply=EditResult(response_state:"observed",answer:fallback,route:"Google · Browser",links:clean+[open])
                reply.public_query=query
                return reply
            }
            if attempt>=20 { break }
        }
        return EditResult(response_state:"waiting",answer:"I couldn’t read Google’s results. Open the search in the sidebar to check the page.",route:"Google · Browser",links:[open])
    }
}

// Bot documents are fetched once through the public HTTPS gate. No shared tabs,
// cookies, redirects, subresource loads, page scripts or interactive controls.
@MainActor final class BotPageReader: NSObject, WKNavigationDelegate {
    private var started=false
    func webView(_ webView:WKWebView, decidePolicyFor action:WKNavigationAction,
                 decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        let allow = !started && action.targetFrame?.isMainFrame==true && action.request.url?.absoluteString=="about:blank"
        started=true
        decisionHandler(allow ? .allow : .cancel)
    }
    func read(_ html:String) async -> String {
        _ = NSApplication.shared
        let config=WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.defaultWebpagePreferences.allowsContentJavaScript=false
        let view=WKWebView(frame:CGRect(x:0,y:0,width:1000,height:800),configuration:config)
        view.navigationDelegate=self
        defer { view.stopLoading() }
        let policy = #"<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'unsafe-inline'">"#
        view.loadHTMLString(policy+html,baseURL:nil)
        for _ in 0..<100 {
            try? await Task.sleep(for:.milliseconds(50))
            if Task.isCancelled { return "" }
            if started && !view.isLoading { break }
        }
        guard started, !view.isLoading, view.url?.absoluteString=="about:blank" else { return "" }
        let script = #"""
        const root=document.querySelector('main,[role=main]') || document.body;
        return (root.innerText||'').trim().slice(0,6000);
        """#
        return (try? await view.callAsyncJavaScript(script,arguments:[:],in:nil,contentWorld:.defaultClient) as? String) ?? ""
    }
}
