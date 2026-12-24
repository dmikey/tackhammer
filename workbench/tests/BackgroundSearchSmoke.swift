import AppKit
import WebKit
struct WebLink: Codable { var title: String; var url: String; var snippet: String? = nil }
struct EditResult {
    var public_query: String? = nil
    var response_state: String? = nil
    var answer: String?
    var route: String?
    var links: [WebLink]? = nil
}
@main
struct WebCheck {
 @MainActor static func main() {
    let app=NSApplication.shared
    Task { @MainActor in
      let q="c++ and coffee & tea"
      let u=BackgroundSearch.url(q)!
      precondition(BackgroundSearch.allowed(u))
      precondition(URLComponents(url:u,resolvingAgainstBaseURL:false)!.queryItems!.first!.value==q)
      precondition(!BackgroundSearch.allowed(URL(string:"https://www.google.com.example.org/search")))
      let page=WKWebView(frame:NSRect(x:0,y:0,width:1050,height:780))
      page.loadHTMLString("""
      <div id="main"><a href="https://example.org/1"><h3>Right title</h3></a>
      <a href="https://example.org/1"><h3>Duplicate</h3></a>
      <a href="file:///tmp/denied"><h3>Wrong scheme</h3></a>
      <div id="tads"><a href="https://example.org/2"><h3>Advert</h3></a></div>
      <a href="https://www.google.com/url?q=opaque"><h3>Wrapped result</h3></a>
      <a href="https://www.google.com/preferences"><h3>Settings</h3></a></div>
      """,baseURL:nil)
      for _ in 0..<50 {
        try? await Task.sleep(nanoseconds:100_000_000)
        if !page.isLoading,let links=try? await BackgroundSearch.extract(page), !links.isEmpty {
          precondition(links.map { $0.title } == ["Right title","Wrapped result"])
          print("WebKit fixture passed");exit(0)
        }
      }
      print("No results");exit(1)
    }
    app.run()
 }
}
