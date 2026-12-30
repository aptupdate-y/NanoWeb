const $=id=>document.getElementById(id),say=text=>$('msg').textContent=text;
function assign(id,value){
  const p=$(id+'-url'),link=$(id+'-go');p.textContent=value||'暂不可用';
  try{const u=new URL(value);if(u.protocol!=='https:')throw Error();link.href=u.href;link.rel='noreferrer';link.hidden=false}catch{link.hidden=true}
}
async function refresh(){
  try{
    const r=await fetch('/api/links',{cache:'no-store'});if(!r.ok)throw Error();
    const data=await r.json();assign('direct',data.direct);assign('cf',data.cf_enabled?data.cf:'未启用');
    $('copy').hidden=$('cf-go').hidden;$('copyDirect').hidden=$('direct-go').hidden;say('');
  }catch{say('获取失败，请稍后重试')}
}
for(const [button,id] of [['copy','cf-url'],['copyDirect','direct-url']])$(button).onclick=async()=>{const text=$(id);try{await navigator.clipboard.writeText(text.textContent);say('已复制')}catch{const sel=getSelection();sel.selectAllChildren(text);say('已选中，可手动复制')}};
refresh();setInterval(refresh,30000);
