'use strict';
const $=id=>document.getElementById(id), form=$('setup'), start=$('submit');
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
const labels={essential_fill_rate:'Essential fill rate',all_unmet_pc_day:'Unmet hours per person per day',
  bottom10_unmet_per_day:'Bottom 10% unmet hours per day',employment_hours:'Employment hours',
  all_wealth_gini_end:'Final liquid wealth Gini',fund_coverage_ratio:'Fund coverage ratio',
  money_conservation_max_abs_residual:'Maximum money conservation residual'};
let result, features;
function payload(){
  const f=new FormData(form), p={regime:f.get('regime'),population:Number(f.get('population')),
    days:Number(f.get('days')),seed:Number(f.get('seed')),automation:Number(f.get('automation')),
    invest:f.has('invest'),overrides:{}};
  for(const [name,key] of Object.entries({profit_fund_share:'regime.profit_fund_share',
    primary_availability:'config.primary_availability',resource_start:'config.resource_start',heterogeneity:'config.heterogeneity'})){
    if(f.get(name)!=='')p.overrides[key]=Number(f.get(name));
  }
  if(f.get('shock')!=='none'){
    const day=Math.min(5,p.days-1);
    p.shock={kind:f.get('shock'),start_day:day,duration_days:p.days-day,severity:Number(f.get('severity'))};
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
function show(data){
  const dl=document.createElement('dl');
  for(const [key,label] of Object.entries(labels)){
    const dt=document.createElement('dt'),dd=document.createElement('dd'),v=data.metrics[key];
    dt.textContent=label;
    dd.textContent=typeof v==='number'?(key==='essential_fill_rate'?(100*v).toFixed(1)+'%':Number(v.toPrecision(5)).toLocaleString()):'Not available';
    dl.append(dt,dd);
  }
  const p=document.createElement('p');
  p.textContent='New run · '+data.config.population+' people · '+data.config.days+' days · seed '+data.config.seed+'.';
  $('new-results').replaceChildren(p,dl);
  $('json-export').hidden=false;
}
api(endpoint).then(data=>{
  features=data;
  $('availability').textContent=data.enabled?'Ready · '+data.limits.shared_runs_per_24h+' runs per 24 hours shared across the preview.':words.public_runs_paused;
  if(data.enabled)start.disabled=false;
}).catch(()=>$('availability').textContent=words.unavailable);
form.addEventListener('submit',async e=>{
  e.preventDefault();
  if(start.disabled||!features?.enabled)return;
  start.disabled=true;
  result=null;
  $('new-results').replaceChildren();
  $('json-export').hidden=true;
  $('progress').value=0;
  $('job-status').textContent='Submitting your experiment…';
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
  finally{start.disabled=false;}
});
$('json-export').onclick=()=>{
  if(!result)return;
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
  a.download='anthronomics-'+result.id+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
