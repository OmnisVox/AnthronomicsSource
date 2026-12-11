'use strict';
(function(){
  const labels={FOOD:'Food',CLINIC:'Clinic',CLOTHES:'Clothes',FUN:'Recreation',PARK:'Park',MAKER:'Workshop'};
  const names=['Moving / idle','Seeking food','Seeking healthcare','Seeking clothes','Seeking recreation','Heading to the park','Heading to the workshop','Other'];
  const colors=['#365b76','#2e754f','#a83458','#5f49a3','#9d560b','#196a73','#7f4226','#536477'];
  const make=(tag,txt,cls)=>{const el=document.createElement(tag);if(txt!==undefined)el.textContent=txt;if(cls)el.className=cls;return el};
  const svg=(tag,attrs={})=>{const el=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [a,v] of Object.entries(attrs))el.setAttribute(a,v);return el};
  const format=new Intl.NumberFormat(undefined,{maximumFractionDigits:1});
  window.mountTownReplay=function(trace,target){
    if(trace?.format!=='engine-ticks-v1'||!trace.days?.length||!trace.population)return ()=>{};
    const {grid,population,days}=trace;
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    const channel=new AbortController();
    const section=make('section',undefined,'town-replay');
    section.append(make('h3','Replay your town'),make('p','Watch people move around the simulated town. Positions and colors come from sampled engine steps. The numbers show the whole selected day and the totals through that day.','hint'));
    const board=svg('svg',{viewBox:'0 0 420 420',role:'img','aria-label':'Town map with one dot per simulated resident and labeled community locations.'});
    board.classList.add('town-map');
    const coord=i=>23+Number(i)*374/Math.max(1,grid-1);
    for(let i=0;i<grid;i++){
      const u=coord(i);
      board.append(svg('path',{d:'M23 '+u+'H397 M'+u+' 23V397',stroke:'#e2e9e8','stroke-width':1}));
    }
    for(const p of trace.places){
      const x=coord(p.x),y=coord(p.y);
      board.append(svg('rect',{x:x-17,y:y-15,width:34,height:30,rx:5,fill:'#f3e8d1',stroke:'#a68448','stroke-width':1.5}));
    }
    const dots=[];
    for(let i=0;i<population;i++){
      const g=svg('g'),ring=svg('circle',{r:8,fill:'none',stroke:'#9f2645','stroke-width':2.5}),dot=svg('circle',{r:5.3,stroke:'#ffffff','stroke-width':1.3});
      ring.style.display='none';g.classList.add('replay-agent');g.append(ring,dot);board.append(g);dots.push({g,ring,dot});
    }
    for(const p of trace.places){
      const text=svg('text',{x:coord(p.x),y:coord(p.y)-18,'text-anchor':'middle',class:'place-label'});
      text.textContent=labels[p.kind]||p.kind;board.append(text);
    }
    const controls=make('div',undefined,'replay-controls');
    const play=make('button','Play replay'),prev=make('button','‹ Day'),next=make('button','Day ›');
    for(const b of [play,prev,next])b.type='button';
    prev.setAttribute('aria-label','Previous day');next.setAttribute('aria-label','Next day');
    const dayTitle=make('strong','Day 1','replay-day');
    controls.append(play,prev,dayTitle,next);
    const slider=make('input');slider.type='range';slider.min='1';slider.max=String(days.length);slider.value='1';
    slider.setAttribute('aria-label','Replay day');
    const box=make('div',undefined,'replay-metrics');
    const work=make('strong'),orders=make('strong'),short=make('strong'),running=make('p',undefined,'replay-totals');
    for(const [label,value] of [['Work hours',work],['Essential orders filled',orders],['People with a shortfall',short]]){
      const cell=make('div');cell.append(make('span',label),value);box.append(cell);
    }
    const key=make('details');key.append(make('summary','What do the dots mean?'));
    const legend=make('ul',undefined,'replay-legend');
    for(const [i,name] of names.entries()){
      const row=make('li'),swatch=make('span',undefined,'legend-dot');
      swatch.style.backgroundColor=colors[i];swatch.setAttribute('aria-hidden','true');row.append(swatch,document.createTextNode(name));legend.append(row);
    }
    key.append(legend,make('p','A red ring marks a resident who experienced a shortfall that day. Colors show what agents were seeking at each sample, not whether they got it. Filled orders can include orders placed on previous days.','hint'));
    section.append(controls,slider,board,box,running,key);target.append(section);
    let index=0,frame=0,timer=null;
    let cumOrders=0,cumFilled=0,cumWork=0;const ever=new Set();
    const sums=days.map(day=>{
      cumOrders+=day.new_essential_orders??0;cumFilled+=day.fulfilled_essential_orders??0;cumWork+=day.work_hours??0;
      day.shortfall_agents.forEach(i=>ever.add(i));
      return {orders:cumOrders,filled:cumFilled,work:cumWork,short:ever.size};
    });
    const value=v=>Number.isFinite(v)?format.format(v):'Not recorded';
    function render(){
      const day=days[index], totals=sums[index], sample=day.samples[Math.min(frame,day.samples.length-1)];
      const listed=new Set(day.shortfall_agents);
      if(sample)for(const [i,{g,ring,dot}] of dots.entries()){
        const [x,y,code]=sample[1].slice(i*3,i*3+3);
        g.style.transform='translate('+coord(x)+'px,'+coord(y)+'px)';
        g.style.transition=timer&&!reduced.matches?'transform 120ms linear':'none';
        dot.setAttribute('fill',colors[code]||colors[7]);ring.style.display=listed.has(i)?'':'none';
      }
      dayTitle.textContent='Day '+day.day+' of '+days.length;
      slider.value=String(index+1);slider.setAttribute('aria-valuetext',dayTitle.textContent);
      prev.disabled=index===0;next.disabled=index===days.length-1;
      work.textContent=value(day.work_hours);
      orders.textContent=value(day.fulfilled_essential_orders);
      short.textContent=listed.size+' of '+population;
      running.textContent='Through day '+day.day+': '+value(totals.filled)+' essential orders filled, '+value(totals.work)+' work hours, '+totals.short+' people experienced a shortfall.';
    }
    function stop(){
      if(timer)clearInterval(timer);timer=null;play.textContent='Play replay';
    }
    function seek(to){
      stop();index=Math.min(days.length-1,Math.max(0,to));frame=days[index].samples.length-1;render();
    }
    function advance(){
      const last=days[index].samples.length-1;
      if(!reduced.matches&&frame<last){frame++;render();return;}
      if(index===days.length-1){stop();return;}
      index++;frame=reduced.matches?days[index].samples.length-1:0;render();
    }
    const listen=(el,event,cb)=>el.addEventListener(event,cb,{signal:channel.signal});
    listen(play,'click',()=>{
      if(timer){stop();return;}
      if(index===days.length-1&&frame>=days[index].samples.length-1)index=0;
      frame=reduced.matches?days[index].samples.length-1:0;
      timer=setInterval(advance,reduced.matches?900:145);play.textContent='Pause replay';render();
    });
    listen(slider,'input',()=>seek(Number(slider.value)-1));
    listen(prev,'click',()=>seek(index-1));listen(next,'click',()=>seek(index+1));
    listen(document,'visibilitychange',()=>{if(document.hidden)stop();});
    seek(0);
    return ()=>{stop();channel.abort();section.remove();};
  };
})();
