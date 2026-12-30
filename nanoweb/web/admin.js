import {paint} from '/landing.js';
const $=id=>document.getElementById(id);
let saved=null,addresses={};
const fields=['brand','region','title','subtitle','login_title','login_subtitle','footer','accent','transport','home_url'];
async function api(path,data){
  const r=await fetch(path,data===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  if(r.status===401){location.replace('/');throw Error('请重新登录')}
  const body=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(body.error||'请求失败');
  return body;
}
function appendRow(item={label:'',url:''}){
  if($('shortcuts').children.length>=12)return;
  const row=document.createElement('div');row.className='shortcut-row';
  const label=document.createElement('input');label.placeholder='名称';label.setAttribute('aria-label','快捷入口名称');label.required=true;label.maxLength=40;label.value=item.label;
  const url=document.createElement('input');url.type='url';url.placeholder='https://…';url.setAttribute('aria-label','快捷入口网址');url.required=true;url.maxLength=2048;url.value=item.url;
  const del=document.createElement('button');del.type='button';del.textContent='删除';del.setAttribute('aria-label','删除快捷入口');del.onclick=()=>{row.remove();$('add').disabled=false};
  row.append(label,url,del);$('shortcuts').append(row);$('add').disabled=$('shortcuts').children.length>=12;
}
function fill(c){
  for(const k of fields)$(k).value=c[k];
  $('session_hours').value=c.session_hours;
  $('youtube_light').checked=c.youtube_light;
  $('shortcuts').replaceChildren();for(const s of c.shortcuts)appendRow(s);
  $('add').disabled=c.shortcuts.length>=12;
  preview();$('admin-brand').textContent=c.brand;paint(c);
}
function values(){
  const c={};for(const k of fields)c[k]=$(k).value;
  c.session_hours=Number($('session_hours').value);c.youtube_light=$('youtube_light').checked;
  c.shortcuts=[...$('shortcuts').children].map(r=>({label:r.children[0].value.trim(),url:r.children[1].value.trim()}));return c;
}
function preview(){
  $('preview-brand').textContent=$('brand').value;
  $('preview-title').textContent=$('title').value;
  $('preview-subtitle').textContent=$('subtitle').value;
  $('preview-mark').style.color=$('preview-button').style.background=$('accent').value;
  $('preview-title').hidden=$('title').value==='想去哪里？';
  $('preview-subtitle').hidden=$('subtitle').value==='输入网址或搜索词，使用你的私人浏览器。';
}
function fmtBytes(v){let n=Number(v)||0,i=0;const units=['B','KiB','MiB','GiB','TiB'];while(n>=1024&&i<4){n/=1024;i++}return n.toFixed(i?1:0)+' '+units[i]}
async function status(){
  try{
    const s=await api('/api/stats');$('status').textContent='服务运行中';$('rss').textContent=s.rss_mib===null?'—':s.rss_mib+' MiB';
    $('clients').textContent=s.clients;$('streams').textContent=s.streams;$('traffic').textContent=fmtBytes(s.upload_bytes+s.download_bytes);
    $('cf').textContent=s.cf||(addresses.cf_enabled?'等待连接':'未启用');$('copycf').disabled=!s.cf;$('copycf').dataset.url=s.cf;
  }catch(e){$('status').textContent=e.message}
}
async function init(){
  try{
    const s=await api('/api/settings');saved=s.landing;addresses=s.addresses;fill(saved);
    $('direct').textContent=addresses.direct;$('version').textContent=s.version;
    $('limits').textContent='并发上限 '+s.limits.max_streams+' TCP · '+s.limits.max_clients+' 客户端';
    await status();setInterval(status,10000);
  }catch(e){$('saved').textContent=e.message}
}
$('settings').addEventListener('input',preview);$('add').onclick=()=>appendRow();$('reset').onclick=()=>saved&&fill(saved);
$('settings').onsubmit=async e=>{
  e.preventDefault();if(!saved)return;$('save').disabled=true;
  try{const val=values();await api('/api/settings',{landing:val});saved=val;fill(val);$('saved').textContent='已保存，刷新浏览器首页即可看到效果'}
  catch(e){$('saved').textContent=e.message}finally{$('save').disabled=false}
};
$('passwords').onsubmit=async e=>{
  e.preventDefault();const data={};for(const role of ['viewer','admin'])if($(role+'-password').value)data[role]=$(role+'-password').value;
  if(!Object.keys(data).length){$('password-msg').textContent='请输入至少一个新密码';return}
  $('change').disabled=true;
  try{const r=await api('/api/passwords',data);$('viewer-password').value='';$('admin-password').value='';$('password-msg').textContent='密码已更新，对应会话已失效';if(r.reauth)location.replace('/')}
  catch(e){$('password-msg').textContent=e.message}finally{$('change').disabled=false}
};
$('copycf').onclick=async()=>{try{await navigator.clipboard.writeText($('copycf').dataset.url);$('copycf').textContent='已复制'}catch{$('copycf').textContent='请手动复制'}};
$('logout').onclick=async()=>{try{await api('/logout',{});location.replace('/')}catch(e){$('status').textContent=e.message}};
init();
