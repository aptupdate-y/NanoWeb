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
 frame=engine.createFrame();const f=frame.element;f.title='网页';f.allow='autoplay; fullscreen; picture-in-picture; encrypted-media';f.allowFullscreen=true;
 f.addEventListener('load',()=>{if(f.src){clearTimeout(timer);say('');update()}});
 v.append(f);setInterval(update,900);
}
function update(){if(document.activeElement===url||v.hidden)return;try{const l=frame.element.contentWindow.location;if(l.pathname.startsWith(frame.prefix)){const target=decodeURIComponent(l.pathname.slice(frame.prefix.length));if(/^https?:\/\//.test(target)){url.value=target;last=target;swapButton()}}}catch{}}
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
async function browse(value,exact=false){try{let target=normalize(value);const yt=youtube(target);if(config.youtube_light&&!exact&&yt&&!target.includes('list='))target=yt.player;url.value=target;syncClear();url.blur();say('正在连接…');$('prefs').disabled=true;$('open').disabled=true;boot??=timerLimit(start(),40000);await boot;document.body.classList.add('active');v.hidden=false;last=target;swapButton();clearTimeout(timer);frame.go(target);say('正在加载网页…');timer=setTimeout(()=>say(''),5500)}catch(e){say(e.message||'请刷新后再试')}finally{$('prefs').disabled=false;$('open').disabled=false}}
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
