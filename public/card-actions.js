'use strict';
// Same card layout and platform menu DOM in Forge Windows and the PWA.
// Availability actions are supplied only by their scoped trust adapters.
(() => {
  const platforms=['Windows','macOS','Linux'];
  const el=(tag,cls,text)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;};
  function actions(name,web,openWeb,openInstaller){
    const row=el('div','card-actions forge-card-actions');
    const w=el('button','primary forge-card-web','WEB');w.type='button';w.disabled=!web.available;w.title=web.message||'Ouvrir la version web officielle';w.setAttribute('aria-label','WEB : '+name);w.addEventListener('click',()=>{if(web.available)openWeb()});
    const install=el('button','secondary forge-card-install');install.type='button';install.append(el('span','','Installer'));const caret=el('span','installer-caret','▾');caret.setAttribute('aria-hidden','true');install.append(caret);install.setAttribute('aria-label','Installer : '+name);install.setAttribute('aria-haspopup','menu');install.setAttribute('aria-controls','menu');install.setAttribute('aria-expanded','false');install.addEventListener('click',()=>openInstaller(install));
    install.addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();openInstaller(install)}});
    row.append(w,install);return row;
  }
  function options(rows,activate){
    const index=new Map(rows.map(x=>[x.platform,x]));
    return platforms.map(platform=>{
      const option=index.get(platform)||{platform,enabled:false,version:'',action:'Indisponible'};
      const b=el('button','forge-platform-option');b.type='button';b.setAttribute('role','menuitem');b.disabled=!option.enabled;b.setAttribute('aria-disabled',String(!option.enabled));b.dataset.platform=platform;b.title=option.reason||option.action;
      const label=el('span','forge-platform-name',platform),meta=el('span','forge-platform-detail',(option.version?'V'+String(option.version).replace(/^v/i,'')+' · ':'')+option.action);
      b.append(label,meta);b.addEventListener('click',()=>{if(option.enabled)activate(option)});return b;
    });
  }
  function focusMenu(menu,fromEnd=false){
    const enabled=[...menu.querySelectorAll('[role=menuitem]')].filter(e=>!e.disabled&&e.getAttribute('aria-disabled')!=='true');
    menu.tabIndex=-1;
    const target=fromEnd?enabled.at(-1):enabled[0];
    (target||menu).focus({preventScroll:true});
  }
  function navigateMenu(event,menu,onClose){
    if(event.key==='Escape'||event.key==='Tab'){event.preventDefault();onClose();return true}
    if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return false;
    event.preventDefault();
    const enabled=[...menu.querySelectorAll('[role=menuitem]')].filter(e=>!e.disabled&&e.getAttribute('aria-disabled')!=='true');if(!enabled.length){menu.focus();return true}
    const at=enabled.indexOf(document.activeElement);
    const i=event.key==='Home'?0:event.key==='End'?enabled.length-1:event.key==='ArrowUp'?(at<0?enabled.length-1:(at+enabled.length-1)%enabled.length):(at+1)%enabled.length;
    enabled[i].focus({preventScroll:true});enabled[i].scrollIntoView({block:'nearest'});return true;
  }
  window.ForgeCards=Object.freeze({actions,options,focusMenu,navigateMenu});
})();
