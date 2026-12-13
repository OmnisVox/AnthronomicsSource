'use strict';
(() => {
  const el=(tag,text,cls)=>{
    const n=document.createElement(tag);
    if(text!==undefined)n.textContent=text;
    if(cls)n.className=cls;
    return n;
  };
  const fmt=new Intl.NumberFormat(undefined,{maximumFractionDigits:1});
  const num=v=>Number.isFinite(v)?fmt.format(v):'Not recorded';
  const pct=v=>Number.isFinite(v)?num(v*100)+'%':'Not recorded';
  const phases=[
    ['Moving / idle','#536477'],['Food','#17675a'],['Clinic','#a32f50'],
    ['Clothes','#6442a1'],['Recreation','#935315'],['Park','#356c59'],
    ['Workshop','#574326'],['Other','#536477']
  ];
  const svg=(tag,attrs)=>{
    const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))n.setAttribute(key,value);
    return n;
  };
  window.mountVisualEconomy=(result,target)=>{
    const trace=result.replay;
    const section=el('section',undefined,'visual-economy');
    section.setAttribute('aria-label','Visual Economy');
    section.append(el('h3','Visual Economy'),
      el('p','Explore the results of your actual simulation. This view replays recorded engine data, not a separate demo model.','hint'));
    target.append(section);
    if(trace?.format!=='engine-ticks-v1'||!trace.days?.length||!trace.population){
      section.append(el('p','This run has no recorded town trace. The numerical results below are still available.'));
      return ()=>section.remove();
    }
    const {days,population}=trace;
    const cards=el('div',undefined,'visual-cards'), metrics={};
    for(const [key,label] of Object.entries({orders:'Essential orders filled',shortfall:'People with an essential shortfall',work:'Work hours',automation:'Automation level'})){
      const cell=el('div'); metrics[key]=el('strong');cell.append(el('span',label),metrics[key]);cards.append(cell);
    }
    section.append(cards);
    const controls=el('div',undefined,'visual-controls'), buttons={};
    for(const [key,label] of Object.entries({prev:'Previous day',play:'Play visualization',next:'Next day'})){
      const button=el('button',label);button.type='button';buttons[key]=button;controls.append(button);
    }
    const slider=el('input');slider.type='range';slider.min='1';slider.max=String(days.length);
    slider.setAttribute('aria-label','Visualization day');
    const clock=el('strong',undefined,'visual-clock');
    controls.append(clock,slider);section.append(controls);
    const panels=el('div',undefined,'visual-panels'), flows=el('div',undefined,'visual-panel');
    const activity=svg('svg',{viewBox:'0 0 400 240',role:'img','aria-label':'Recorded resident activity grouped by destination type'});
    activity.classList.add('visual-chart','visual-network');
    const hub={x:200,y:120};
    const network=phases.map(([label,color],i)=>{
      const a=i*Math.PI/4-Math.PI/2,X=hub.x+Math.cos(a)*132,Y=hub.y+Math.sin(a)*88;
      const line=svg('line',{x1:hub.x,y1:hub.y,x2:X,y2:Y,stroke:color});
      const circle=svg('circle',{cx:X,cy:Y,r:14,fill:'#fff',stroke:color});
      const text=svg('text',{x:X,y:Y+4,'text-anchor':'middle',fill:color,'font-size':11,'font-weight':700});
      const title=svg('title',{});title.textContent=label;circle.append(title);
      const name=svg('text',{x:X,y:Y+(Y>hub.y?27:-19),'text-anchor':'middle',fill:'#253a4b','font-size':10});
      name.textContent=label;
      return {line,circle,text,name};
    });
    for(const {line} of network)activity.append(line);
    const center=svg('circle',{cx:hub.x,cy:hub.y,r:30,fill:'#fff',stroke:'#75919e'});
    const label=svg('text',{x:hub.x,y:hub.y+4,'text-anchor':'middle',fill:'#253a4b','font-size':11});
    label.textContent='Residents';
    activity.append(center,label);
    for(const {circle,text,name} of network)activity.append(circle,text,name);
    const stats=el('dl',undefined,'visual-flows');
    const countsDetail=el('details');countsDetail.append(el('summary','Activity counts'),stats);
    flows.append(el('h4','Economy activity'),el('p','Residents by recorded activity at the selected sample. These counts do not represent purchases or deliveries.','hint'),activity,countsDetail);
    const counts=phases.map(([label,col])=>{
      const key=el('dt',label);key.style.borderInlineStartColor=col;const val=el('dd');
      stats.append(key,val);return val;
    });
    const trend=el('div',undefined,'visual-panel');
    trend.append(el('h4','System trajectory'),el('p','Share of residents with an essential shortfall each day, and recorded automation. Both use a 0–100% scale.','hint'));
    const chart=svg('svg',{viewBox:'0 0 400 150',role:'img','aria-label':'Daily essential shortfall and automation percentages'});
    chart.classList.add('visual-chart');
    const x=i=>35+i*352/Math.max(1,days.length-1), y=v=>128-108*v;
    for(const v of [0,.5,1]){
      chart.append(svg('path',{d:'M35 '+y(v)+'H387',stroke:'#dbe2e5'}));
      const label=svg('text',{x:2,y:y(v)+4,fill:'#536477','font-size':10});label.textContent=pct(v);chart.append(label);
    }
    const daily=new Map((result.daily??[]).map(row=>[row.day,row]));
    const series=[
      [days.map(day=>day.shortfall_agents.length/population),'#a32f50'],
      [days.map(day=>daily.get(day.day)?.automation_level),'#187468']
    ];
    for(const [values,color] of series){
      let path='',joined=false;
      values.forEach((v,i)=>{
        if(!Number.isFinite(v)||v<0||v>1){joined=false;return;}
        path+=(joined?'L':'M')+x(i)+' '+y(v)+' ';joined=true;
        if(days.length===1)chart.append(svg('circle',{cx:x(i),cy:y(v),r:3,fill:color}));
      });
      chart.append(svg('path',{d:path,stroke:color,fill:'none','stroke-width':2.5}));
    }
    const cursor=svg('line',{y1:20,y2:128,stroke:'#536477','stroke-dasharray':'3 3'});
    chart.append(cursor);trend.append(chart);
    const legend=el('div',undefined,'visual-legend');
    for(const [label,color] of [['Essential shortfall','#a32f50'],['Automation','#187468']]){
      const item=el('span',label);item.style.borderInlineStartColor=color;legend.append(item);
    }
    trend.append(legend);panels.append(flows,trend);section.append(panels);
    const map=el('details');map.append(el('summary','Open the detailed town map'));section.append(map);
    let disposeMap;
    map.addEventListener('toggle',()=>{
      if(map.open&&!disposeMap)disposeMap=window.mountTownReplay?.(trace,map);
    });
    const media=matchMedia('(prefers-reduced-motion: reduce)');
    let index=0,frame=0,timer;
    const last=()=>days[index].samples.length-1;
    function paint(){
      const day=days[index],sample=day.samples[frame], row=daily.get(day.day);
      clock.textContent='Day '+day.day+' of '+days.length+(sample?' · step '+sample[0]:'');
      slider.value=String(index+1);slider.setAttribute('aria-valuetext','Day '+day.day);
      buttons.prev.disabled=index===0;buttons.next.disabled=index===days.length-1;
      metrics.orders.textContent=num(day.fulfilled_essential_orders);metrics.shortfall.textContent=day.shortfall_agents.length+' of '+population;
      metrics.work.textContent=num(day.work_hours);metrics.automation.textContent=pct(row?.automation_level);
      cursor.setAttribute('x1',x(index));cursor.setAttribute('x2',x(index));
      const values=phases.map(()=>0);
      if(sample)for(let i=2;i<sample[1].length;i+=3){const code=sample[1][i];values[code>=0&&code<values.length?code:7]++;}
      counts.forEach((count,i)=>{
        count.textContent=sample?num(values[i]):'Not recorded';
        network[i].text.textContent=sample?num(values[i]):'–';
        network[i].line.setAttribute('stroke-width',values[i]?1+9*values[i]/population:1);
        network[i].line.setAttribute('opacity',values[i]?0.65:0.15);
      });
    }
    function stop(){clearInterval(timer);timer=undefined;buttons.play.textContent='Play visualization';}
    function seek(to){stop();index=Math.max(0,Math.min(days.length-1,to));frame=last();paint();}
    function next(){
      if(!media.matches&&frame<last())frame++;
      else if(index<days.length-1){index++;frame=media.matches?last():0;}
      else {stop();return;}
      paint();
    }
    buttons.prev.onclick=()=>seek(index-1);buttons.next.onclick=()=>seek(index+1);
    slider.oninput=()=>seek(Number(slider.value)-1);
    buttons.play.onclick=()=>{
      if(timer!==undefined){stop();return;}
      if(index===days.length-1&&frame===last())index=0;
      frame=media.matches?last():0;buttons.play.textContent='Pause visualization';
      timer=setInterval(next,media.matches?900:145);paint();
    };
    const visibility=()=>{if(document.hidden)stop();};
    document.addEventListener('visibilitychange',visibility);
    seek(0);
    return ()=>{stop();document.removeEventListener('visibilitychange',visibility);disposeMap?.();section.remove();};
  };
})();
