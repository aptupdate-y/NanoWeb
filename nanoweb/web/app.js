import { landing, paint } from '/landing.js';
const $=x=>document.getElementById(x), say=t=>$('msg').textContent=t, url=$('url'), v=$('view');
let config={youtube_light:true,transport:'libcurl',shortcuts:[],home_url:''};
const mode={value:'libcurl'},options=$('options');
const choices=Array.from(options.querySelectorAll('[name=transport]'));
let selected='';try{selected=localStorage.getItem('nanoMode')||''}catch{}
function syncClear(){$('clear').hidden=url.value.length===0}
url.addEventListener('input',syncClear);
$('clear').onclick=()=>{url.value='';syncClear();url.focus();say('')};
$('prefs').onclick=()=>{
  const current=choices.find(r=>r.value===mode.value);
  current.checked=true;options.showModal();current.focus();
};
$('done').onclick=()=>options.close();
options.onclick=e=>{if(e.target===options){
 const b=options.getBoundingClientRect();
 if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)options.close()
}};
for(const item of choices)item.onchange=()=>{
 if(!item.checked)return;
 selected=mode.value=item.value;
 try{localStorage.setItem('nanoMode',mode.value)}catch{}
 options.close();
 if(boot){boot=null}
 say('');
 syncClear();
};
document.addEventListener('keydown',e=>{
 if(e.defaultPrevented||options.open||e.isComposing)return;
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){
  e.preventDefault();url.focus();url.select()
 }
});
syncClear();
const nanoShield=setupNanoShield();
let boot=null, frame, last='', timer, engine;
const timerLimit=(job,t=20000)=>Promise.race([job,new Promise((_,fail)=>setTimeout(()=>fail(Error('引擎启动超时，请刷新或切换传输方式。')),t))]);
async function script(src){return new Promise((ok,fail)=>{const s=document.createElement('script');s.src=src;s.onload=ok;s.onerror=()=>fail(Error('组件未加载，请刷新登录。'));document.head.append(s)})}
async function start(){
 if(!navigator.serviceWorker)throw Error('请使用可信 HTTPS 地址，并在 Chrome 或 Edge 中打开。');
 const sw=navigator.serviceWorker;
 const reg=await sw.register('/sw.js',{scope:'/',updateViaCache:'none'});await sw.ready;
 if(!sw.controller)await new Promise(ok=>{sw.addEventListener('controllerchange',ok,{once:true});if(sw.controller)ok()});
 await script('/scramjet/scramjet.js');await script('/controller/controller.api.js');
 const T=(await import('/'+mode.value+'/index.mjs')).default;
 const transport=new T({wisp:'wss://'+location.host+'/wisp/',connections:[32,18,6],wisp_v2:false});
 await transport.init();
 const request=transport.request.bind(transport);
 transport.request=async(remote,method,body,headers,signal)=>{
    const u=new URL(remote);
    if(nanoShield.block(u,headers.find(h=>h[0].toLowerCase()==='sec-fetch-dest')?.[1]||''))
      return {status:204,statusText:'No Content',headers:[],body:new ArrayBuffer(0)};
    if(/(^|\.)(youtube\.com|youtube-nocookie\.com)$/.test(u.hostname) && u.pathname.startsWith('/embed/')){
      headers=headers.filter(h=>h[0].toLowerCase()!=='referer');headers.push(['Referer',location.origin+'/']);
    }
    try{return await request(remote,method,body,headers,signal)}catch(e){
      if(method!=='GET'||body||signal?.aborted||!/(code (7|35|56)|network error|connection reset)/i.test(e.message||''))throw e;
      await new Promise(ok=>setTimeout(ok,450));return request(remote,method,body,headers,signal);
    }
 };
 engine=new window.$scramjetController.Controller({serviceworker:sw.controller,transport});
 await engine.wait();
 setInterval(()=>sw.controller?.postMessage('nano'),18000);
 frame=engine.createFrame();nanoShield.attach(frame);nanoShield.subscribe(request);const f=frame.element;f.title='网页';f.allow='autoplay; fullscreen; picture-in-picture; encrypted-media';f.allowFullscreen=true;
 f.addEventListener('load',()=>{if(f.src){clearTimeout(timer);say('');update()}});
 v.append(f);setInterval(update,900);
}
function update(){if(document.activeElement===url||v.hidden)return;try{const l=frame.element.contentWindow.location;if(l.pathname.startsWith(frame.prefix)){const target=decodeURIComponent(l.pathname.slice(frame.prefix.length));if(/^https?:\/\//.test(target)){nanoShield.select(target);url.value=target;last=target;swapButton()}}}catch{}}
function normalize(value){const s=value.trim();if(!s)throw Error('请输入网址');if(/^[a-z][\w+.-]*:/i.test(s)&&!/^https?:\/\//i.test(s))throw Error('仅支持 HTTP 和 HTTPS 网址');let out;if(/^https?:\/\//i.test(s))out=new URL(s);else if(/^[^\s/]+\.[^\s/]+(?:\/|$)/.test(s))out=new URL('https://'+s);else return 'https://www.google.com/search?q='+encodeURIComponent(s);if(out.username||out.password)throw Error('请使用不含登录凭据的网址');return out.href}

function youtube(s){try{
 const u=new URL(s), h=u.hostname.replace(/^(?:www\.|m\.|music\.)/,'');if(!['youtu.be','youtube.com','youtube-nocookie.com'].includes(h))return null;
 const p=u.pathname.split('/');const id=h==='youtu.be'?p[1]:(p[1]==='watch'?u.searchParams.get('v'):['live','shorts','embed'].includes(p[1])?p[2]:null);
 if(!id||!/^[A-Za-z0-9_-]{11}$/.test(id))return null;
 const t=u.searchParams.get('start')||u.searchParams.get('t')||'';const m=t.match(/^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$/);const start=m?(+(m[1]||0)*3600+ +(m[2]||0)*60+ +(m[3]||0)):0;
 return {light:p[1]==='embed',watch:'https://www.youtube.com/watch?v='+id+(start?'&t='+start:'')+(u.searchParams.get('list')?'&list='+encodeURIComponent(u.searchParams.get('list')):''),player:'https://www.youtube.com/embed/'+id+'?autoplay=1&playsinline=1&rel=0'+(start?'&start='+start:'')};
 }catch{return null}}
function swapButton(){const y=youtube(last), b=$('switcher'); b.hidden=!y;if(!y)return;b.textContent=y.light?'原网页':'播放器';b.title=y.light?'切换至 YouTube 原网页':'切换至轻量播放器'}
$('switcher').onclick=()=>{const y=youtube(last);if(y)browse(y.light?y.watch:y.player,true)};
async function browse(value,exact=false){try{let target=normalize(value);const yt=youtube(target);if(config.youtube_light&&!exact&&yt&&!target.includes('list='))target=yt.player;url.value=target;syncClear();url.blur();say('正在连接…');$('prefs').disabled=true;$('open').disabled=true;boot??=timerLimit(start(),40000);await boot;document.body.classList.add('active');v.hidden=false;last=target;swapButton();clearTimeout(timer);nanoShield.select(target,true);frame.go(target);say('正在加载网页…');timer=setTimeout(()=>say(''),5500)}catch(e){say(e.message||'请刷新后再试')}finally{$('prefs').disabled=false;$('open').disabled=false}}
$('address').onsubmit=e=>{e.preventDefault();browse(url.value)};
landing().then(c=>{
  config=c;paint(c);
  mode.value=selected||c.transport;
  if(!['libcurl','epoxy'].includes(mode.value))mode.value='libcurl';
  for(const item of c.shortcuts){const b=document.createElement('button');b.type='button';b.textContent=item.label;
    const icons=$('icons').content.children;
    const i=['YouTube','播放测试','出口 IP'].indexOf(item.label);
    b.prepend(icons[i<0?2:i].cloneNode(true));
    b.title=item.url;b.onclick=()=>browse(item.url);$('shortcuts').append(b)}
  if(c.home_url&&!url.value)url.value=c.home_url;syncClear();
}).catch(e=>say(e.message));
$('home').onclick=()=>location.reload();$('back').onclick=()=>frame?.back();$('next').onclick=()=>frame?.forward();$('reload').onclick=()=>frame?.reload();
$('full').onclick=async()=>{if(v.hidden)return;try{await v.requestFullscreen()}catch{document.body.classList.add('stretch');if(!$('small')){const b=document.createElement('button');b.id='small';b.className='exitFull';b.textContent='退出全屏';b.onclick=()=>document.body.classList.remove('stretch');document.body.append(b)}}};
$('exit').onclick=async()=>{try{const res=await fetch('/logout',{method:'POST'});if(!res.ok)throw Error();location.replace('/')}catch{say('退出未完成，请检查连接。')}};
url.onfocus=()=>url.select();window.addEventListener('keydown',e=>{if(e.key==='Escape')document.body.classList.remove('stretch')});

// Per-origin preferences live in this browser. Never store a visited URL or cookies here.
function shieldMenu(cloud=false){
  const button=document.createElement('button'), panel=document.createElement('dialog')
  const icon='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="m12 2 8 3v6c0 5-3.7 8.7-8 11-4.3-2.3-8-6-8-11V5Z"/><path class="tick" d="m8.6 11.7 2.3 2.4 4.8-5"/></svg>'
  button.type='button';button.id='shield';button.className='icon';button.hidden=true
  button.title='站点防护';button.setAttribute('aria-label',button.title)
  button.setAttribute('aria-haspopup','dialog');button.innerHTML=icon
  $(cloud?'clear':'full').before(button)
  panel.id='shieldMenu';panel.setAttribute('aria-labelledby','shieldHost')
  panel.innerHTML=`
    <div class="sh-head">${icon}<strong id="shieldHost" dir="ltr"></strong>
      <button type="button" id="shClose" aria-label="关闭站点防护"><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m5 5 14 14M19 5 5 19"/></svg></button></div>
    <div id="shRows"></div>
    <div id="shActions"></div><div id="shDetails"></div>
    <div id="shFoot"><span id="shInfo" role="status"></span><button type="button" id="shReset">恢复默认</button></div>
    <div id="shWarning" role="alert" hidden></div>`
  document.body.append(panel)
  const buttons={}, memory=new Map()
  let host='', prefs={}, changed=()=>{}, opening=()=>{}
  const key=()=> 'nano.shield.1:'+host
  const defaults=()=>({ads:true,pop:true,save:false,dark:false,hide:[],allow:[]})
  function save(){
    const data=JSON.stringify(prefs)
    memory.set(host,data)
    try{
      if(data===JSON.stringify(defaults()))localStorage.removeItem(key())
      else localStorage.setItem(key(),data)
    }catch{
      $('shWarning').textContent='设备存储不足。本次修改仅在当前标签页生效。'
      $('shWarning').hidden=false
    }
    render()
  }
  function render(){
    button.hidden=!host
    button.classList.toggle('sh-off',!prefs.ads)
    $('shieldHost').textContent=host
    for(const [k,node] of Object.entries(buttons))node.setAttribute('aria-checked',String(!!prefs[k]))
  }
  function select(h){
    const next=h.toLowerCase().replace(/\.+$/,'')
    if(host===next)return
    if(panel.open)panel.close()
    host=next;prefs=defaults()
    $('shWarning').hidden=true
    try{
      const data=JSON.parse(memory.get(host)??localStorage.getItem(key())??'{}')
      for(const k of ['ads','pop','save','dark'])if(typeof data[k]==='boolean')prefs[k]=data[k]
      for(const k of ['hide','allow'])if(Array.isArray(data[k]))prefs[k]=data[k].filter(x=>typeof x==='string'&&x.length<=480).slice(-40)
    }catch{}
    render()
  }
  function action(name,text,parent,fn){
    const item=document.createElement('button')
    item.type='button';item.textContent=text
    if(name)item.id=name
    item.onclick=fn;parent.append(item);return item
  }
  for(const [k,label,note] of [
    ['ads','广告与跟踪',''],['pop','阻止弹窗和自动跳转',''],
    ['save','极致省流','不加载图片、音视频和网页字体'],['dark','强制深色','']
  ]){
    const row=action('sh-'+k,'',$('shRows'),()=>{
      prefs[k]=!prefs[k];save();changed(k)
    })
    row.innerHTML='<span>'+label+(note?'<small>'+note+'</small>':'')+'</span><i aria-hidden="true"></i>'
    row.setAttribute('role','switch');buttons[k]=row
  }
  $('shReset').onclick=()=>{prefs=defaults();save();changed('reset')}
  $('shClose').onclick=()=>panel.close()
  panel.onclick=e=>{
    if(e.target!==panel)return
    const b=panel.getBoundingClientRect()
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)panel.close()
  }
  button.onclick=()=>{if(host){opening();panel.showModal()}}
  return {button,panel,select,save,action,get host(){return host},get prefs(){return prefs},
    onChange(fn){changed=fn},onOpen(fn){opening=fn}}
}

// Plain host rules only. Never interpret downloaded regexes, CSS, redirects or scriptlets.
function nanoFilters(){
  const builtin='doubleclick.net googlesyndication.com googleadservices.com adservice.google.com googletagservices.com adsystem.com amazon-adsystem.com adsrvr.org adform.net adnxs.com adroll.com taboola.com outbrain.com pubmatic.com scorecardresearch.com rubiconproject.com criteo.com criteo.net openx.net ads-twitter.com connect.facebook.net ad.doubleclick.net adfox.ru advertising.com quantserve.com media.net google-analytics.com analytics.google.com hotjar.com clarity.ms bat.bing.com static.ads-twitter.com ads.linkedin.com cpro.baidu.com pos.baidu.com hm.baidu.com tanx.com mmstat.com gdt.qq.com'.split(' ')
  const hosts=new Set(builtin), exempt=new Set()
  const key='nano.easy.1', cycle=4*86400000
  let checked=0,retry=0,request,busy=false,notice='',listener=()=>{}
  const clean=h=>h.length<=253&&/^(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}$/.test(h)
  function install(text){
    const all=text.split('\n')
    if(all.length>180000||all.length<100)return false
    const time=Number(all.shift())
    if(!time||time>Date.now()+300000)return false
    hosts.clear();exempt.clear()
    for(const h of builtin)hosts.add(h)
    for(let h of all){
      const except=h.startsWith('@@')
      if(except)h=h.slice(2)
      if(clean(h))(except?exempt:hosts).add(h)
    }
    checked=time;return true
  }
  function active(){try{return localStorage.getItem(key+'.auto')!=='0'}catch{return true}}
  let auto=active()
  if(auto)try{const saved=localStorage.getItem(key);if(saved)install(saved)}catch{}
  async function getList(name){
    const abort=new AbortController(),timeout=setTimeout(()=>abort.abort(),22000)
    try{
      // Reuse the selected outbound transport. Do not forward the page's cookies or referrer.
      const response=await request(new URL('https://easylist.to/easylist/'+name+'.txt'),'GET',null,[['Accept','text/plain']],abort.signal)
      if(response.status!==200)throw Error()
      const reader=new Response(response.body).body.getReader(),decode=new TextDecoder()
      let s='',size=0
      for(;;){
        const {value,done}=await reader.read()
        if(done)break
        if((size+=value.byteLength)>6000000){await reader.cancel();throw Error()}
        s+=decode.decode(value,{stream:true})
      }
      s+=decode.decode()
      if(!/^\[Adblock Plus [\d.]+\]/.test(s)||!s.slice(0,800).toLowerCase().includes('! title: '+name))throw Error()
      const out=[]
      for(const m of s.matchAll(/^(@@)?\|\|([a-z0-9.-]+)\^\r?$/gm)){
        if(clean(m[2]))out.push((m[1]||'')+m[2])
      }
      if(out.length<500||out.length>120000)throw Error()
      return out
    }finally{clearTimeout(timeout)}
  }
  async function refresh(force=false){
    if(busy||!request||!auto||!force&&(Date.now()<retry||Date.now()-checked<cycle))return
    busy=true;notice='正在更新';listener()
    try{
      const rows=await getList('easylist')
      if(!auto)return
      for(const row of await getList('easyprivacy'))rows.push(row)
      if(!auto)return
      const packed=Date.now()+'\n'+rows.join('\n')
      if(packed.length>3200000||!install(packed))throw Error()
      notice=''
      try{localStorage.setItem(key,packed)}catch{notice='本次已更新，设备未保存'}
    }catch{
      retry=Date.now()+3600000
      notice=checked?'更新失败，沿用上次规则':'更新失败，使用内置规则'
    }finally{busy=false;listener()}
  }
  function match(host){
    let block=false
    for(let h=host;h.includes('.');h=h.slice(h.indexOf('.')+1)){
      if(exempt.has(h))return false
      if(hosts.has(h))block=true
    }
    return block
  }
  return {match,refresh,start(fn){request=fn;refresh()},listen(fn){listener=fn},
    get enabled(){return auto},get busy(){return busy},
    toggle(){
      auto=!auto;notice=''
      try{localStorage.setItem(key+'.auto',auto?'1':'0')}catch{}
      if(!auto){
        try{localStorage.removeItem(key)}catch{}
        checked=0;hosts.clear();exempt.clear();for(const h of builtin)hosts.add(h)
      }else refresh(true)
      listener()
    },
    status(){
      if(!auto)return '仅内置规则'
      return notice||(checked?hosts.size.toLocaleString()+' 条域名规则 · '+new Date(checked).toLocaleDateString("zh-CN"):'内置规则')
    }}
}

function setupNanoShield(){
  const ui=shieldMenu(),rules=nanoFilters()
  let doc,css,picker,outline,stopPick,seen=new Map(),requests=0,popups=0,saved=0,needsReload=false,topURL=''
  const folded=(title,id)=>{
    const d=document.createElement('details'),s=document.createElement('summary'),b=document.createElement('div')
    d.id=id;s.textContent=title;d.append(s,b);$('shDetails').append(d);return [s,b]
  }
  const [tally,list]=folded('','shLog'),[,sub]=folded('EasyList 和 EasyPrivacy','shSubs')
  const subRow=document.createElement('div'),date=document.createElement('span')
  subRow.className='sh-pair';subRow.append(date);sub.append(subRow)
  const refresh=ui.action('shRefresh','立即更新',subRow,()=>rules.refresh(true))
  const auto=ui.action('shAuto','',sub,()=>rules.toggle())
  function updateSub(){
    date.textContent=rules.status();auto.textContent=rules.enabled?'关闭自动订阅':'开启自动订阅'
    refresh.hidden=!rules.enabled;refresh.disabled=rules.busy
  }
  rules.listen(updateSub)
  const pick=ui.action('shPick','点选隐藏',$('shActions'),startPicker)
  const undo=ui.action('shUndo','撤销隐藏',$('shActions'),()=>{
    ui.prefs.hide.pop();ui.save();paint();render()
  })
  function render(){
    updateSub()
    undo.hidden=ui.prefs.hide.length===0
    pick.disabled=!doc?.body
    $('shInfo').textContent='仅在此设备生效'
    if(needsReload){
      $('shInfo').textContent=''
      ui.action('shReload','重新加载此页',$('shInfo'),()=>{ui.panel.close();frame.reload()})
    }
    tally.textContent='已拦截 '+requests+' 次'+(popups?' · 弹窗或跳转 '+popups+' 次':'')+(saved?' · 省流 '+saved+' 次':'')
    list.replaceChildren()
    const names=new Set([...ui.prefs.allow,...Array.from(seen.keys()).slice(-12)])
    if(!names.size)list.textContent='本次没有拦截广告域名'
    for(const h of names){
      const allowed=ui.prefs.allow.includes(h),row=document.createElement('div'),name=document.createElement('span')
      row.className='sh-pair';name.textContent=h+(allowed?'':' × '+seen.get(h))
      row.append(name);list.append(row)
      ui.action('',allowed?'取消放行':'放行',row,()=>{
        ui.prefs.allow=allowed?ui.prefs.allow.filter(x=>x!==h):ui.prefs.allow.concat(h).slice(-40)
        needsReload=true;ui.save();render()
      })
    }
  }
  function record(h,type){
    if(type==='ad'){
      requests++
      if(!seen.has(h)&&seen.size>=80)seen.delete(seen.keys().next().value)
      seen.set(h,(seen.get(h)||0)+1)
    }else if(type==='pop')popups++
    else saved++
    if(ui.panel.open)tally.textContent='广告与跟踪 '+requests+' · 弹窗或跳转 '+popups+' · 省流 '+saved
  }
  function select(target,reset=false){
    let parsed
    try{parsed=new URL(target)}catch{return}
    if(!/^https?:$/.test(parsed.protocol))return
    const h=parsed.hostname.toLowerCase().replace(/\.+$/,'')
    if(reset||ui.host!==h){
      stopPick?.();requests=popups=saved=0;needsReload=false;seen.clear()
      $('shLog').open=false;ui.select(h);doc=css=undefined
    }
    topURL=parsed.href
  }
  function reason(u,dest=''){
    if(!ui.host||!/^https?:$/.test(u.protocol))return ''
    const h=u.hostname.toLowerCase().replace(/\.+$/,'')
    if(u.href===topURL||dest==='document')return ''
    if(ui.prefs.save&&(/^(?:image|font|audio|video|track|media|imageset)$/.test(dest)||
      (!dest&&/\.(?:woff2?|ttf|otf|jpg|png|jpeg|gif|webp|avif|mp4|m4s|webm|mp3|m4a)$/i.test(u.pathname))))return 'save'
    if(ui.prefs.ads&&h!==ui.host&&!ui.prefs.allow.includes(h)&&rules.match(h))return 'ad'
    return ''
  }
  function block(u,dest){
    const why=reason(u,dest)
    if(!why)return false
    record(u.hostname,why);return true
  }
  const validSelector=s=>s.length<=480&&/^(?:#[a-zA-Z][\w-]*|body)(?:>[a-z][\w-]*:nth-of-type\([1-9]\d{0,4}\))*$/.test(s)&&s!=='body'
  function paint(){
    if(!doc?.documentElement)return
    if(!css?.isConnected||css.ownerDocument!==doc){
      css=doc.createElement('style')
      ;(doc.head||doc.documentElement).append(css)
    }
    const p=ui.prefs
    css.textContent=(p.ads?
      '.adsbygoogle,ins[data-ad-slot],iframe[src*="doubleclick.net/"],[id^="div-gpt-ad-"],.ad-banner,.ad-slot,.ad-container,[data-ad-unit],ytd-ad-slot-renderer,ytd-in-feed-ad-layout-renderer,ytd-promoted-sparkles-web-renderer{display:none!important}':'')+
      (p.dark?'html{background:#fff!important;filter:invert(1) hue-rotate(180deg)!important}img,video,canvas,picture>img,iframe,svg image,[style*="background-image"]{filter:invert(1) hue-rotate(180deg)!important}':'')+
      p.hide.filter(validSelector).map(x=>x+'{display:none!important}').join('')
  }
  function getSelector(el){
    let path=''
    while(el&&el!==doc.body&&el!==doc.documentElement){
      if(/^[a-zA-Z][\w-]{0,100}$/.test(el.id)&&doc.querySelectorAll('#'+el.id).length===1)return '#'+el.id+path
      let index=1
      for(let sibling=el.previousElementSibling;sibling;sibling=sibling.previousElementSibling)
        if(sibling.localName===el.localName)index++
      path='>'+el.localName+':nth-of-type('+index+')'+path
      el=el.parentElement
    }
    return el===doc.body?'body'+path:''
  }
  function startPicker(){
    if(!doc?.body||!frame?.element)return
    ui.panel.close()
    picker=document.createElement('div');picker.id='shPicker';picker.tabIndex=0
    outline=document.createElement('div');outline.hidden=true;picker.append(outline)
    v.append(picker);picker.focus()
    say('点选要隐藏的元素，再按盾牌取消')
    const cancel=e=>{if(e.key==='Escape')stopPick?.()}
    stopPick=()=>{
      picker.remove();say('');ui.button.onclick=normalClick
      document.removeEventListener('keydown',cancel);stopPick=null
    }
    document.addEventListener('keydown',cancel);ui.button.onclick=stopPick
    function find(e){
      const b=frame.element.getBoundingClientRect()
      const item=doc.elementFromPoint(e.clientX-b.left,e.clientY-b.top)
      if(!item||[doc.body,doc.documentElement].includes(item))return null
      return item
    }
    picker.onpointermove=e=>{
      const item=find(e);outline.hidden=!item
      if(!item)return
      const r=item.getBoundingClientRect()
      Object.assign(outline.style,{left:r.x+'px',top:r.y+'px',width:r.width+'px',height:r.height+'px'})
    }
    picker.onclick=e=>{
      const el=find(e),sel=el?getSelector(el):''
      if(!validSelector(sel)||doc.querySelectorAll(sel).length!==1)return
      ui.prefs.hide=ui.prefs.hide.filter(x=>x!==sel).concat(sel).slice(-40)
      ui.save();paint();stopPick()
    }
  }
  const normalClick=ui.button.onclick,guarded=new WeakSet()
  function protect(win,main){
    try{
      const page=win.document
      if(main){doc=page;paint()}
      if(guarded.has(page))return
      guarded.add(page)
      let clicked=0
      const active=()=>Date.now()-clicked<1200
      for(const name of ['pointerdown','keydown','click','submit'])win.addEventListener(name,e=>{
        if(e.isTrusted&&name!=='submit')clicked=Date.now()
      },true)
      const open=win.open
      win.open=function(...args){
        if(ui.prefs.pop&&!active()){record('','pop');return null}
        return Reflect.apply(open,win,args)
      }
      win.addEventListener('click',e=>{
        const a=e.target?.closest?.('a[target],area[target]')
        if(a&&ui.prefs.pop&&!e.isTrusted&&!active()){
          e.preventDefault();e.stopImmediatePropagation();record('','pop')
        }
      },true)
      if(!main)return
      win.navigation?.addEventListener('navigate',e=>{
        if(!e.cancelable||!ui.prefs.pop||e.userInitiated||e.hashChange||active()||e.navigationType==='traverse')return
        let target=new URL(e.destination.url)
        if(target.origin===location.origin&&target.pathname.startsWith(frame.prefix))
          try{target=new URL(decodeURIComponent(target.pathname.slice(frame.prefix.length)))}catch{return}
        if(/^https?:$/.test(target.protocol)&&target.hostname!==ui.host&&target.origin!==location.origin){
          e.preventDefault();record('','pop')
        }
      })
    }catch{/* A cross-origin or detached document cannot be styled. */}
  }
  function attach(f){
    const api=window.$scramjet
    if(api?.Tap?.tap&&f.hooks?.init){
      api.Tap.tap(f.hooks.init.post,({window:w,isTopLevel})=>{
        if(isTopLevel)try{select(decodeURIComponent(w.location.pathname.slice(f.prefix.length)))}catch{}
        protect(w,isTopLevel)
      })
      api.Tap.tap(f.hooks.fetch.intercept,({parsed,request},out)=>{
        const dest=parsed.destination||request.rawDestination
        if(dest==='document'||(dest==='iframe'&&!parsed.isIframe&&request.mode==='navigate'&&!parsed.clientUrl))return
        const u=new URL(parsed.url.href)
        if(block(u,dest))out.response={status:204,statusText:'No Content',headers:new api.ScramjetHeaders(),body:null}
      })
    }
    f.element.addEventListener('load',()=>{
      try{
        const w=f.element.contentWindow
        if(!w.location.pathname.startsWith(f.prefix))return
        select(decodeURIComponent(w.location.pathname.slice(f.prefix.length)))
        needsReload=false;protect(w,true)
      }catch{}
    })
  }
  ui.onOpen(render)
  ui.onChange(k=>{if(['save','ads','reset'].includes(k))needsReload=true;paint();render()})
  setInterval(()=>rules.refresh(),3600000)
  return {select,attach,block,subscribe:fn=>rules.start(fn)}
}
