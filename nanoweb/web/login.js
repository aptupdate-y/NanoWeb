import { landing, paint } from '/landing.js';
const $=id=>document.getElementById(id), pw=$('pw'), enc=new TextEncoder();
const hex=x=>Array.from(new Uint8Array(x),v=>v.toString(16).padStart(2,'0')).join('');
landing().then(paint).catch(()=>{});
$('show').onclick=()=>{pw.type=pw.type==='password'?'text':'password';$('show').setAttribute('aria-label',pw.type==='password'?'显示密码':'隐藏密码')};
$('unlock').onsubmit=async e=>{
  e.preventDefault();if($('enter').disabled)return;
  $('enter').disabled=true;$('msg').textContent='正在验证…';
  try{
    if(!window.isSecureContext||!crypto.subtle)throw Error('请使用浏览器信任的 HTTPS 证书。');
    const c=await fetch('/challenge',{cache:'no-store'});
    if(!c.ok)throw Error('连接失败，请稍后再试');
    const {n,s,iterations}=await c.json();
    const S=crypto.subtle;
    const k=await S.importKey('raw',enc.encode(pw.value),'PBKDF2',false,['deriveKey']);
    const h=await S.deriveKey({name:'PBKDF2',hash:'SHA-256',iterations,salt:Uint8Array.from(s.match(/../g),z=>parseInt(z,16))},k,{name:'HMAC',hash:'SHA-256',length:256},false,['sign']);
    const p=hex(await S.sign('HMAC',h,enc.encode(n)));
    const r=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({n,p})});
    if(!r.ok)throw Error(r.status===429?'尝试次数过多，请 3 分钟后再试':r.status===401?'密码错误，请重新输入':'连接失败，请刷新后重试');
    pw.value='';location.replace('/');
  }catch(err){$('enter').disabled=false;$('msg').textContent=err.message;pw.select()}
};
