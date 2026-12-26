let pending;
export async function landing(){
  if(!pending) pending=fetch('/api/landing',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('设置读取失败');return r.json()});
  return pending;
}
export function paint(cfg){
  for(const node of document.querySelectorAll('[data-field]')){
    const value=cfg[node.dataset.field];
    if(typeof value==='string')node.textContent=value;
  }
  if(/^#[0-9a-f]{6}$/i.test(cfg.accent||'')){
    document.documentElement.style.setProperty('--accent',cfg.accent);
    const n=parseInt(cfg.accent.slice(1),16), c=[n>>16,(n>>8)&255,n&255];
    const lum=c.map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4});
    document.documentElement.style.setProperty('--accent-ink',.2126*lum[0]+.7152*lum[1]+.0722*lum[2]>.179?'#09151d':'#ffffff');
  }
  if(cfg.brand)document.title=cfg.brand+' · '+(document.body.dataset.page==='admin'?'管理后台':document.body.dataset.page==='login'?'登录':'私人浏览器');
}
