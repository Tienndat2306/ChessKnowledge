'use strict';
let feedDraft=null,feedTimer;
function resetFeed(){
 clearTimeout(feedTimer);
 feedDraft=null;
}
const feedKinds=['lichess_daily','lichess_archive','wikipedia','wikibooks','article','jsonl'];
function feedModes(enabled){
 return enabled?{pause:t('pause'),once:t('once'),now:t('now'),later:t('later')}:{pause:t('pause')};
}
function feedStatus(r){
 if(!r.last_result)return r.enabled?t('pendingFeed'):t('unset');
 return r.last_result==='unchanged'?t('feedUnchanged'):label(r.last_result);
}
function feedMonitor(){
 const rows=list.slice(0,summary.page_size);
 return `<section class="panel feed-list">
 <div class="panel-title"><h2>${t('feedMonitor')}</h2>${btn('feed-add',t('feedNew'),'db','primary')}</div>
 <div class="feed-notice"><b>${t(summary.feed_web?'feedReady':'feeds_disabled')}</b> · ${t('feedRefresh')}</div>
 ${rows.map((r,i)=>{
  const timing=!r.available?t('notAvailable'):!r.enabled?t('pause'):r.once_only?t('once'):r.every_minutes+' '+t('minutes');
  const counts=r.counts;
  return `<article class="feed-row">
   <div><div class="line"><strong>${e(r.source_id)}</strong><span class="tag">${t(r.kind)}</span></div>
    <p>${e(r.locator)}</p><small>${t('lastRun')} · ${date(r.last_at)}</small></div>
   <div><b>${timing}</b><p>${t('nextRun')} · ${r.enabled?date(r.next_at):'—'}</p></div>
   <div><b>${e(feedStatus(r))}</b>${counts?`<p>${t('lessonCount')} ${counts.lessons} · ${t('games')} ${counts.games} · ${t('rejected')} ${counts.rejected}</p>`:''}
   ${r.stage==='collecting'?`<progress max="${r.size_bytes}" value="${r.checkpoint.offset}" aria-label="${t('progress')}"></progress>`:''}</div>
   <div class="tools">${r.batch_id?btn('intake-track',t('progress'),'layers','',r.batch_id):''}
   ${r.available?btn('schedule',t('schedule'),'calendar','',i):''}</div>
   </article>`;
 }).join('')||empty(t('feedEmpty'))}
 ${pager(list.length>summary.page_size)}</section>`;
}
function feedForm(d){
 const wiki=['wikipedia','wikibooks'].includes(d.kind);
 const lichess=d.kind.startsWith('lichess_');
 const labels=Object.fromEntries(feedKinds.map(k=>[k,t(k)]));
 const field=(key,name,attrs='maxlength="300" required')=>
  `<label>${t(key)}<input name="${name}" value="${e(d[name])}" ${attrs}></label>`;
 const check=(key,name,required=false)=>
  `<label class="tick"><input type="checkbox" name="${name}" ${d[name]?'checked':''} ${required?'required':''}>${t(key)}</label>`;
 const select=(key,name,opts)=>`<label>${t(key)}<select name="${name}">${options(opts,d[name])}</select></label>`;
 const hints={lichess_daily:'dailyHelp',lichess_archive:'archiveHelp',article:'articleHelp',jsonl:'datasetHelp'};
 const min=d.kind==='lichess_archive'?1440:lichess||d.kind==='jsonl'?60:1;
 return `<form id="feedForm" class="intake-grid">
 <section class="panel import-card">
  <h2>${t('chooseInput')}</h2>
  ${select('feedKind','kind',labels)}
  <p>${t(wiki?'wikiHelp':hints[d.kind])}</p>
  ${wiki||d.kind==='article'?select('language','language',{en:t('en'),vi:t('vi')}):''}
  ${lichess?`<small>${d.kind==='lichess_daily'?'https://lichess.org/api/puzzle/daily':'https://database.lichess.org/lichess_db_puzzle.csv.zst'}</small>`:
   `<label>${t(wiki?'wikiTitles':'feedURLs')}<textarea name="targets" required rows="4" maxlength="7500">${e(d.targets)}</textarea></label>`}
  ${wiki?field('wikiContact','contact','type="email" maxlength="160" required')+`<small>${t('wikiNotice')}</small>`:''}
  ${d.kind==='lichess_archive'?field('feedRows','rows','type="number" min="1" max="10000" required'):''}
  ${d.kind==='jsonl'?field('feedMB','max_mb','type="number" min="1" max="16384" required'):''}
  <h2>${t('schedule')}</h2>
  ${select('mode','mode',feedModes(summary.feed_web))}
  ${['later','now'].includes(d.mode)?field('minutesLabel','minutes',`type="number" min="${min}" max="525600" required`):''}
  <small>${t(summary.feed_web?'scheduleHint':'feeds_disabled')}</small>
 </section>
 <section class="panel import-card">
  <h2>${t('sourceRights')}</h2>
  ${field('sourceId','source_id','maxlength="120" pattern="[a-z0-9][a-z0-9._\\-]*" required')}
  <small>${t('feedPrefix')}</small>
  <div class="import-pair">${field('owner','owner')}${field('attribution','attribution')}</div>
  ${field('permission','evidence',`required maxlength="300" placeholder="${t('rightsHint')}"`)}
  ${field('optionalExpiry','expires','type="datetime-local"')}
  ${check('feedChess','chess',true)}${check('feedRights','fetch',true)}${check('keep','storage',true)}
  ${check('cite','display')}${check('allowVector','embedding')}
  <button class="primary" type="submit">${icon('check')}${t('feedRegister')}</button>
  ${btn('feed-cancel',t('cancel'))}
 </section></form>`;
}
function renderFeeds(){
 clearTimeout(feedTimer);
 $('view').innerHTML=heading()+(feedDraft?feedForm(feedDraft):feedMonitor());
 if(!feedDraft){
  if(list.some(r=>r.enabled)){
   const current=sequence;
   feedTimer=setTimeout(()=>{
    if(page==='feeds'&&current===sequence&&!feedDraft){
     if($('modal').open)renderFeeds();
     else load().catch(report);
    }
   },15000);
  }
  return;
 }
 const d=feedDraft, form=$('feedForm');
 form.oninput=({target:f})=>{
  if(!f.name)return;
  d[f.name]=f.type==='checkbox'?f.checked:f.value;
  if(['kind','targets','language','rows','max_mb'].includes(f.name)){
   for(const key of ['storage','display','embedding','chess','fetch'])d[key]=form.elements[key].checked=false;
  }
 };
 form.onchange=({target:f})=>{
  if(f.name==='kind'){
   d.mode='pause';d.targets='';d.minutes=1440;
   d.owner=d.attribution=d.evidence='';
  }
  if(['kind','mode'].includes(f.name))renderFeeds();
 };
}
function feedAction(act){
 resetFeed();
 if(act==='feed-add')feedDraft={kind:'lichess_daily',language:ui,mode:'pause',rows:100,max_mb:128,
  minutes:1440,source_id:'feed-'+crypto.randomUUID().slice(0,8)};
 renderFeeds();
 window.scrollTo(0,0);
}
async function saveFeed(form){
 const data=Object.fromEntries(new FormData(form));
 for(const name of ['minutes','rows','max_mb'])if(name in data)data[name]=Number(data[name]);
 for(const name of ['storage','display','embedding','chess','fetch'])data[name]=form.elements[name].checked;
 data.targets=(data.targets||'').split(/\r?\n/).map(v=>v.trim()).filter(Boolean);
 data.expires=data.expires?new Date(data.expires).toISOString():null;
 const response=await api('feeds',data);
 resetFeed();offset=0;
 toast(t('feedSaved')+' · '+response.sources.length);
 await load();window.scrollTo(0,0);
}
