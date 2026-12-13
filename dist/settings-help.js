'use strict';
(() => {
  const rows=[...document.querySelectorAll('.settings-label')].map(row=>{
    const button=row.querySelector('.settings-info');
    return {row,button,panel:document.getElementById(button.getAttribute('aria-controls')),pinned:false};
  });
  function set(entry,show){
    entry.button.setAttribute('aria-expanded',String(show));
    entry.panel.hidden=!show;
    if(!show)entry.pinned=false;
  }
  function open(entry){
    for(const other of rows)if(other!==entry)set(other,false);
    set(entry,true);
  }
  for(const entry of rows){
    const {row,button}=entry;
    button.addEventListener('pointerenter',event=>{if(event.pointerType==='mouse')open(entry);});
    row.addEventListener('pointerleave',()=>{if(!entry.pinned&&!button.matches(':focus-visible'))set(entry,false);});
    button.addEventListener('focus',()=>{if(button.matches(':focus-visible'))open(entry);});
    button.addEventListener('blur',()=>{if(!entry.pinned)set(entry,false);});
    button.addEventListener('click',()=>{
      if(entry.pinned)set(entry,false);
      else {open(entry);entry.pinned=true;}
    });
  }
  document.addEventListener('pointerdown',event=>{for(const entry of rows)if(!entry.row.contains(event.target))set(entry,false);});
  document.addEventListener('keydown',event=>{if(event.key==='Escape')for(const entry of rows)set(entry,false);});
})();
