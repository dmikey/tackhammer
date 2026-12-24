import AppKit
import WebKit

// No file URL, persistent store, host bridge, navigation, or external resources.
final class Boundary: NSObject, WKNavigationDelegate {
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url?.absoluteString ?? ""
        decisionHandler(["about:blank","about:srcdoc"].contains(url) ? .allow : .cancel)
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let input = String(decoding: FileHandle.standardInput.readDataToEndOfFile(), as: UTF8.self)
let parts = CommandLine.arguments.contains("--scenario") ? input.split(separator:"\n",maxSplits:1) : []
let encoded = Data((parts.count==2 ? String(parts[0]) : "null").utf8).base64EncodedString()
let source = parts.count==2 ? String(parts[1]) : input
let policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; frame-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'"
let inner = ("<!doctype html><meta http-equiv='Content-Security-Policy' content=\""+policy+"\">"+source)
    .replacingOccurrences(of:"&",with:"&amp;").replacingOccurrences(of:"<",with:"&lt;")
    .replacingOccurrences(of:"\"",with:"&quot;")
let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
let probe = """
if(window!==top){(()=>{
 let error=false;
 const fail=()=>{error=true};
 addEventListener('error',fail);
 addEventListener('unhandledrejection',fail);
 const report=parent.postMessage.bind(parent);
 addEventListener('load',()=>setTimeout(async()=>{
   const test=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob("\(encoded)"),c=>c.charCodeAt(0))));
   if(test?.visual){
     try {
       const norm=s=>s.replace(/\\s+/g,' ').trim();
       const visible=e=>{
         let r=e.getBoundingClientRect();
         if(r.width<1||r.height<1||r.left< -1||r.right>innerWidth+1||r.bottom<0)return false;
         for(let a=e;a;a=a.parentElement){
           let s=getComputedStyle(a);
           if(s.display==='none'||s.visibility!=='visible'||+s.opacity<.05)return false;
           if(a!==e && ['hidden','clip'].includes(s.overflowY)){
             let b=a.getBoundingClientRect();
             if(r.top<b.top-1||r.bottom>b.bottom+1)return false;
           }
         }
         return true;
       };
       const nodes=Array.from(document.querySelectorAll('body *')).filter(e=>!e.closest('script,style,template,title,defs,desc')&&visible(e));
       const words=nodes.filter(e=>{
         const s=getComputedStyle(e);
         if(parseFloat(s.fontSize)<9||s.color==='rgba(0, 0, 0, 0)')return false;
         for(let a=e;a;a=a.parentElement){
           let bg=getComputedStyle(a).backgroundColor;
           if(bg!=='rgba(0, 0, 0, 0)')return bg!==s.color;
         }
         return true;
       }).map(e=>Array.from(e.childNodes).filter(n=>n.nodeType===3).map(n=>n.data).join(' '));
       const content=norm(words.join(' '));
       const missing=test.copy.some(t=>!content.includes(norm(t)));
       const area=e=>{let r=e.getBoundingClientRect();return r.width*r.height};
       const covers=e=>{
         const r=e.getBoundingClientRect();
         if(r.top>=innerHeight)return false;
         const hit=document.elementFromPoint(r.left+r.width/2,(r.top+Math.min(r.bottom,innerHeight))/2);
         return hit && (e.contains(hit)||hit.contains(e));
       };
       const art=nodes.some(e=>{
         if(area(e)<Math.min(innerWidth*innerHeight*.015,8000)||!covers(e))return false;
         if(e.matches('img'))return e.complete&&e.naturalWidth>8;
         if(e.matches('svg'))return nodes.some(p=>e.contains(p)&&p.matches('path,circle,rect,ellipse,polygon,polyline')&&area(p)>64&&
             (getComputedStyle(p).fill!=='none'||getComputedStyle(p).stroke!=='none'));
         const s=getComputedStyle(e);
         return !e.textContent.trim()&&(s.backgroundImage!=='none'||s.backgroundColor!=='rgba(0, 0, 0, 0)'||s.clipPath!=='none');
       });
       const mismatch=missing||(test.art&&!art);
       report({error,blank:!content&&!art,mismatch,overflow:document.documentElement.scrollWidth>innerWidth+2},'*');
     } catch(e){report({error:true},'*')}
     return;
   }
   if(test){
     const shown=e=>e.isConnected&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
     const values=()=>Array.from(document.querySelectorAll('body *')).filter(e=>shown(e)&&
       !e.closest('button,summary,input,textarea,select,[role=button],[role=tab]')&&
       (!e.childElementCount||e.matches('output,[aria-live]'))).map(e=>String(e.value??e.innerText??'').trim());
     const before=values();
     let skipped=false;
     try {
       for(const [tag,id,label,value] of test.actions){
         const matches=Array.from(document.getElementsByTagName(tag)).filter(e=>shown(e)&&
           (id?e.id===id:[e.innerText,e.getAttribute('aria-label'),e.placeholder,e.value].some(v=>v?.trim()===label)));
         if(matches.length!==1||matches[0].disabled){skipped=true;break}
         const e=matches[0];
         if(test.probe==='theme' && value===null && tag==='button'){
           // Observe computed page colors independently of caption text.
           const palette=()=>[document.documentElement,document.body,...document.querySelectorAll('main,header,h1,section,p')].slice(0,32).map(node=>{
             const style=getComputedStyle(node);
             return [style.color,style.backgroundColor,style.backgroundImage].join('|')
           }).join(';');
           const settle=async()=>{await new Promise(resolve=>setTimeout(resolve,350))};
           const initial=palette();
           e.click();await settle();
           const changed=palette();
           const controls=Array.from(document.querySelectorAll('button')).filter(shown);
           if(test.actions.length===2 && controls.length===2){
             // A -> B -> A must change the rendered page and restore the chosen palette.
             const [,otherId,otherLabel]=test.actions[1];
             const other=controls.find(node=>node!==e && (otherId?node.id===otherId:
               [node.innerText,node.getAttribute('aria-label')].some(v=>v?.trim()===otherLabel)));
             if(!other || other.disabled || !e.isConnected){report({error,skipped:true},'*');return}
             other.click();await settle();
             const alternate=palette();
             e.click();await settle();
             report({error,mismatch:changed===alternate||palette()!==changed},'*');return
           }
           if(controls.length!==1){report({error,skipped:true},'*');return}
           controls[0].click();await settle();
           report({error,mismatch:initial===changed||palette()!==initial},'*');
           return;
         }
         if(value===null)e.click();
         else{
           if(['file','password','hidden'].includes(e.type)){skipped=true;break}
           e.value=value;
           for(const event of ['input','change'])e.dispatchEvent(new Event(event,{bubbles:true}));
         }
         await Promise.resolve();
       }
     }catch(e){fail()}
     await new Promise(resolve=>setTimeout(resolve,200));
     const hits=a=>a.filter(v=>v===test.expect).length;
     const n=hits(before);
     report({error,skipped:skipped||n>0,mismatch:!skipped&&!n&&!hits(values())},'*');
     return;
   }
   let blank=!document.body?.innerText.trim()&&!document.querySelector('canvas,svg,img,input,textarea,video,button');
   let overflow=document.documentElement.scrollWidth>innerWidth+2;
   let inert=false,state=false,invalid=false;
   try {
     const all=s=>Array.from(document.querySelectorAll(s));
     const visible=b=>b.isConnected&&b.getClientRects().length&&getComputedStyle(b).visibility!=='hidden';
     const snapshot=()=>document.body.innerText.slice(0,16000)+'|'+
       all('input,textarea,select,output,progress,meter').slice(0,80).map(e=>[e.value,e.checked,e.disabled]).join('|')+
       all('[aria-pressed],[aria-expanded],[aria-selected],details,dialog').slice(0,80).map(e=>[e.ariaPressed,e.ariaExpanded,e.ariaSelected,e.open]).join('|');
     const bad=()=>all('output,[role=status],[aria-live],input').some(e=>visible(e)&&/^(NaN|undefined|Infinity)$/.test((e.value??e.innerText).trim()));
     const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
     const initial=snapshot(), priorBad=bad();
     let effects=0,count=0;
     for(const field of all('input,textarea,select').filter(e=>visible(e)&&!e.disabled&&!e.readOnly).slice(0,6)){
       if(field.type==='select-one'&&field.options.length>1)field.selectedIndex=1;
       else if(!field.value&&['text','search','email','number','textarea'].includes(field.type))
         field.value=field.type==='email'?'demo@example.org':field.type==='number'?(field.min||'2'):'Sample';
       else continue;
       field.dispatchEvent(new Event('input',{bubbles:true}));
       field.dispatchEvent(new Event('change',{bubbles:true}));
     }
     const controls=all('button,[role=button],summary,[role=tab],input[type=button],input[type=submit]');
     for(const el of controls.filter(visible).slice(0,40)){
       if(!visible(el)||el.disabled||el.getAttribute('aria-disabled')==='true')continue;
       const before=snapshot(), expanded=el.getAttribute('aria-expanded');
       const tab=el.getAttribute('role')==='tab'&&el.hasAttribute('aria-selected');
       const panel=document.getElementById(el.getAttribute('aria-controls')||'');
       const action=el.type==='button'||el.tagName==='BUTTON'||el.getAttribute('role')==='button';
       if(action&&!el.form)count++;
       el.click();
       if(tab||expanded!==null)await Promise.resolve();
       if(before!==snapshot())effects++;
       if(!priorBad&&bad())invalid=true;
       if(visible(el)){
         if(tab&&(el.getAttribute('aria-selected')!=='true'||(panel&&!visible(panel))))state=true;
         if(expanded!==null&&panel&&(expanded===el.getAttribute('aria-expanded')||
           visible(panel)!==(el.getAttribute('aria-expanded')==='true')))state=true;
       }
       overflow ||= document.documentElement.scrollWidth>innerWidth+2;
     }
     await pause(180);
     inert=count>0&&!effects&&initial===snapshot()&&!document.querySelector('canvas,svg,video,audio,a[download],input,textarea,select,form,[contenteditable]')&&
       !all('script').some(s=>/clipboard|print[(]|download|requestFullscreen|classList|[.]style[.]|scrollIntoView|focus[(]|alert[(]/.test(s.textContent));
   }catch(e){fail()}
   report({error,blank,overflow,inert,state,invalid},'*')
 },100),{once:true})
})()}
"""
config.userContentController.addUserScript(WKUserScript(source:probe,injectionTime:.atDocumentStart,forMainFrameOnly:false))
let page = WKWebView(frame:NSRect(x:0,y:0,width:1360,height:820),configuration:config)
let boundary = Boundary()
page.navigationDelegate = boundary
let outer = """
<!doctype html><style>*{margin:0;border:0}iframe{height:780px}</style>
<script>const seen=new Map(); addEventListener('message',e=>{
 if(![...document.querySelectorAll('iframe')].some(f=>f.contentWindow===e.source)||!e.data||typeof e.data.error!=='boolean')return;
 seen.set(e.source,e.data);
 if(seen.size===2)window.checked=['error','blank','overflow','inert','state','invalid','skipped','mismatch'].filter(k=>[...seen.values()].some(x=>x[k]===true)).join(',')||'ok'
})</script>
<iframe sandbox='allow-scripts' width='360' srcdoc="\(inner)"></iframe><iframe sandbox='allow-scripts' width='960' srcdoc="\(inner)"></iframe>
"""
page.loadHTMLString(outer,baseURL:nil)
func poll() {
    page.evaluateJavaScript("window.checked") { result,_ in
        if let value=result as? String { print(value);exit(0) }
        DispatchQueue.main.asyncAfter(deadline:.now()+0.1){poll()}
    }
}
DispatchQueue.main.asyncAfter(deadline:.now()+0.4){poll()}
DispatchQueue.main.asyncAfter(deadline:.now()+7){exit(2)}
app.run()
