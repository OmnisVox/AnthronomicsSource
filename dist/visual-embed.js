'use strict';
(() => {
  const frame=document.getElementById('original-visual-frame');
  if(!frame)return;
  let observer, latest;
  const deliver=()=>{if(latest)frame.contentWindow?.showGardenRun?.(latest);};
  window.addEventListener('anthronomics-visual-result',event=>{latest=event.detail;deliver();});
  function fit(){
    const child=frame.contentDocument;
    if(!child?.documentElement.classList.contains('garden-embed'))return;
    observer?.disconnect();
    const size=()=>{
      const height=child.body.getBoundingClientRect().height;
      if(height>0)frame.style.height=Math.ceil(height)+'px';
    };
    observer=new ResizeObserver(size);
    observer.observe(child.body);
    size();
  }
  frame.addEventListener('load',()=>{fit();deliver();});
  fit();
})();
