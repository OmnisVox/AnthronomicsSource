'use strict';
(function(){
const $=id=>document.getElementById('live-'+id), form=$('setup'), start=$('submit');
const starts=[start,$('submit-settings')].filter(Boolean);
const setDisabled=value=>starts.forEach(button=>button.disabled=value);
const endpoint='/api/public/v1/simulations';
const words={queued:'Waiting for the engine',running:'Simulation running',completed:'Simulation complete',
  failed:'The simulation did not complete', cancelled:'The run was cancelled',
  invalid_configuration:'Check the experiment settings and try again.',
  invalid_population:'Use a population between 10 and 60.',
  invalid_shock_timing:'The shock must fit inside the experiment.',
  queue_full:'The engine is busy. Try again shortly.',
  daily_limit:'The shared preview has reached its daily limit. Try again later.',
  public_runs_paused:'New runs are paused.',
  run_not_found:'This run is no longer available.',
  unavailable:'The live service is unavailable. The recorded laboratory is still open.'};
const labels={all_unmet_pc_day:'Average unmet hours per person per day',
  bottom10_unmet_per_day:'Unmet hours per day for the lowest-income tenth',
  fund_coverage_ratio:'Fund inflow ÷ scheduled obligations',
  money_conservation_max_abs_residual:'Largest accounting discrepancy'};
const regimes={
  community_dynamic:['Community-first','Essentials use needs credits. Business profits help fund shared services, and the fund can pay a base dividend.'],
  pure_market:['Market without a safety net','Essentials are purchased from private businesses, owners keep the profits, and no income-tax-funded benefit is modeled.'],
  market_safety_net:['Market with a safety net','Essentials are purchased in the market; taxes fund payments designed to bring low incomes toward a benefit floor.'],
  hybrid:['Mixed market and public essentials','Food and healthcare use needs credits, while clothing, transport and recreation are bought in markets.']};
let result,features,disposeReplay=()=>{};
function refreshHints(){
  const regime=$('regime').value;
  $('regime-hint').textContent=regimes[regime][1];
  $('invest-control').hidden=regime!=='community_dynamic';
  const on=Number($('automation').value)>0,d=Number($('days').value);
  $('automation-timing').textContent=on&&d>=1?
    'The rollout starts at the beginning and reaches the target by simulated day '+Math.max(1,Math.floor(d/2))+'.':
    '0% turns off this rollout. Community investment is a separate mechanism.';
}
for(const id of ['regime','automation','days'])$(id).addEventListener('input',refreshHints);
function payload(){
  const f=new FormData(form),p={regime:f.get('regime'),population:Number(f.get('population')),
    days:Number(f.get('days')),seed:Number(f.get('seed')),automation:Number(f.get('automation'))/100,
    invest:f.get('regime')==='community_dynamic'&&f.has('invest'),overrides:{}};
  if(p.automation>0){
    p.overrides['transition.start_day']=0;
    p.overrides['transition.end_day']=Math.max(1,Math.floor(p.days/2));
  }
  for(const [name,key] of Object.entries({profit_fund_share:'regime.profit_fund_share',
    primary_availability:'config.primary_availability',resource_start:'config.resource_start',heterogeneity:'config.heterogeneity'})){
    if(f.get(name)!=='')p.overrides[key]=Number(f.get(name))/(name==='resource_start'?1:100);
  }
  if(f.get('shock')!=='none'){
    const day=Math.min(5,p.days-1);
    p.shock={kind:f.get('shock'),start_day:day,duration_days:p.days-day,severity:Number(f.get('severity'))/100};
  }
  return p;
}
async function api(path,body,key){
  const headers={Accept:'application/json'};
  if(body)headers['Content-Type']='application/json';
  if(key)headers['X-Anth-Run-Key']=key;
  const r=await fetch(path,{method:body?'POST':'GET',headers,body:body?JSON.stringify(body):undefined,
    cache:'no-store',signal:AbortSignal.timeout(10000)});
  const data=await r.json();
  if(!r.ok)throw Error(data.error?.code||'unavailable');
  return data;
}
const isNumber=v=>typeof v==='number'&&Number.isFinite(v);
const num=v=>!isNumber(v)?'Not available':v===0?'0':Number(v.toPrecision(4)).toLocaleString();
const pct=v=>!isNumber(v)?'Not available':v>0&&v<.001?'<0.1%':Number((v*100).toFixed(1)).toLocaleString()+'%';
function node(tag,content,cls){
  const x=document.createElement(tag);
  if(content!==undefined)x.textContent=content;
  if(cls)x.className=cls;
  return x;
}
function card(title,value,meaning,meter){
  const x=node('article',undefined,'result-card');
  x.append(node('h3',title),node('strong',value,'value'));
  if(isNumber(meter)&&meter>=0&&meter<=1){
    const m=node('meter');m.min=0;m.max=1;m.value=meter;m.setAttribute('aria-label',title);x.append(m);
  }
  x.append(node('p',meaning));return x;
}
function trend(daily){
  const pts=daily.filter(x=>isNumber(x.employment_hours));
  if(pts.length<2)return null;
  const peak=Math.max(...pts.map(x=>x.employment_hours),1);
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 600 155');svg.classList.add('stage-chart');
  svg.setAttribute('role','img');svg.setAttribute('aria-label','Daily employment hours, from day '+pts[0].day+' to '+pts.at(-1).day+', vertical scale zero to '+num(peak)+' hours.');
  const line=document.createElementNS(svg.namespaceURI,'polyline');
  line.setAttribute('points',pts.map(p=>[14+(p.day-pts[0].day)*572/(pts.at(-1).day-pts[0].day),140-124*p.employment_hours/peak].join(',')).join(' '));
  line.setAttribute('fill','none');line.setAttribute('stroke','#16685d');line.setAttribute('stroke-width','3');svg.append(line);
  const area=node('div');area.append(node('h3','Hours worked over time'),svg,
    node('p','Town total, not number of people with jobs. Day '+pts[0].day+': '+num(pts[0].employment_hours)+' hours. Day '+pts.at(-1).day+': '+num(pts.at(-1).employment_hours)+' hours. Scale: 0–'+num(peak)+' hours.','chart-notes'));
  return area;
}
function show(data){
  const {config:c,metrics:m,human_outcomes:h={},daily=[]}=data;
  const cards=node('div',undefined,'result-cards');
  const share=h.share_with_any_deprivation,fill=m.essential_fill_rate,wealth=m.all_wealth_gini_end;
  const people=isNumber(share)?Math.round(c.population*share):null;
  cards.append(
    card('Essential orders filled',pct(fill),'Share of orders for essentials that were fulfilled. This counts orders, not people.',fill),
    card('People who experienced a shortfall',people===null?'Not available':people+' of '+c.population,
      'People who recorded at least one day with unmet essential needs. '+(isNumber(h.max_consecutive_deprivation_days)?'Longest streak: '+h.max_consecutive_deprivation_days+' '+(h.max_consecutive_deprivation_days===1?'day.':'days.'):'A shortfall can happen even when most orders get filled.'),share),
    card('Cash inequality at the end',num(wealth),'This score is 0 if everyone has the same cash wealth. Closer to 1 means wealth is more concentrated. It is not a measure of income or happiness.'),
    card('Fund obligations covered by new inflow',pct(m.fund_coverage_ratio),
      isNumber(m.fund_coverage_ratio)?'Compares new money entering the fund with obligations due. Less than 100% means new inflow alone fell short; existing reserves can still pay some bills.':'No ratio is shown when the model recorded no positive obligations.'));
  const title=node('h3','Your run at a glance');
  const summary=node('p','New run · '+c.population+' people · '+c.days+' days · seed '+c.seed+'.','run-context');
  const prose=[];
  if(isNumber(fill))prose.push(pct(fill)+' of essential orders were filled.');
  if(people!==null)prose.push(people===0?'Nobody recorded a deprivation day in this run.':people+' of '+c.population+' people recorded at least one deprivation day.');
  const actual=Array.isArray(daily)?daily.filter(x=>isNumber(x.automation_level)).at(-1)?.automation_level:null;
  if(c.automation>0&&isNumber(actual))prose.push('The modeled automation rollout reached '+pct(actual)+' by the last day.');
  const detail=node('details');detail.append(node('summary','More detail and accounting'));
  const dl=node('dl');
  for(const [key,label] of Object.entries(labels))dl.append(node('dt',label),node('dd',num(m[key])));
  detail.append(dl,node('p','The lowest-income group is ranked over the engine’s reporting window. In a run with a completed automation transition, that can be the post-transition period.','hint'));
  const contents=[title,summary,node('p',prose.join(' ')),cards];
  const work=trend(daily);if(work)contents.push(work);
  contents.push(detail,node('p','This is one simulated town under '+regimes[c.regime][0]+' rules. It does not tell us what caused an outcome by itself. To compare, rerun with the same seed, size and duration and change one assumption.','model-note'));
  const out=$('new-results');
  disposeReplay();out.replaceChildren();
  disposeReplay=window.mountVisualEconomy?.(data,out)||window.mountTownReplay?.(data.replay,out)||(()=>{});
  if(document.getElementById('original-visual-frame')){
    const a=node('a','Play this run in the original animation');a.href='#original-animation';
    const link=node('p');link.append(a);out.prepend(link);
    window.dispatchEvent(new CustomEvent('anthronomics-visual-result',{detail:{replay:data.replay,daily:data.daily}}));
  }
  out.append(...contents);
  $('json-export').hidden=false;
}
api(endpoint).then(data=>{
  features=data;
  $('availability').textContent=data.enabled?'Ready · '+data.limits.shared_runs_per_24h+' runs per 24 hours shared across the preview.':words.public_runs_paused;
  if(data.parameters?.days)$('days').max=data.parameters.days.maximum;
  refreshHints();
  if(data.enabled)setDisabled(false);
}).catch(()=>$('availability').textContent=words.unavailable);
form.addEventListener('submit',async e=>{
  e.preventDefault();
  if(start.disabled||!features?.enabled)return;
  setDisabled(true);
  result=null;disposeReplay();
  $('new-results').replaceChildren();
  $('json-export').hidden=true;
  $('progress').value=0;
  const jobStatus=$('job-status');
  jobStatus.textContent='Submitting your experiment…';
  if(e.submitter===start){jobStatus.tabIndex=-1;jobStatus.focus({preventScroll:true});jobStatus.scrollIntoView({block:'nearest'});}
  try{
    const job=await api(endpoint,payload()), url=endpoint+'/'+job.id, deadline=Date.now()+240000;
    while(Date.now()<deadline){
      const state=await api(url,null,job.key);
      const {completed_days:n,total_days:total}=state.progress;
      $('job-status').textContent=(words[state.state]||state.state)+' · '+n+' of '+total+' days';
      $('progress').value=total?Math.round(100*n/total):0;
      if(state.state==='completed'){result=await api(url+'/result',null,job.key);show(result);return;}
      if(state.state==='failed'||state.state==='cancelled')return;
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
    $('job-status').textContent='The preview stopped waiting for this run.';
  }catch(e){$('job-status').textContent=words[e.message]||words.unavailable;}
  finally{setDisabled(false);}
});
$('json-export').onclick=()=>{
  if(!result)return;
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
  a.download='anthronomics-'+result.id+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
})();
