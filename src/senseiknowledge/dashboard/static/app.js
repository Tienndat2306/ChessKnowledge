'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const e = escapeHTML;
const glyphs = {
 upload:'M12 16V3m-6 6 6-6 6 6M3 15v6h18v-6',
 book:'M12 6Q7 2 2 5v15q5-3 10 0 5-3 10 0V5Q17 2 12 6v14',
 inspect:'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M7 10h6m-3-3v6',
 db:'M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0M3 6v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0',
 layers:'m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 calendar:'M3 5h18v16H3zM3 10h18M8 3v4m8-4v4M7 14h2m4 0h2m-8 3h2',
 release:'m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M8 5l9 5',
 history:'M3 11a9 9 0 1 1 2 7M3 4v7h6M12 7v5l4 2',
 refresh:'M4 10a8 8 0 0 1 14-4l2 3m0-6v6h-6M20 14a8 8 0 0 1-14 4l-2-3m0 6v-6h6',
 menu:'M3 6h18M3 12h18M3 18h18',out:'M10 4H4v16h6m4-13 5 5-5 5m-6-5h11',
 first:'M6 5v14M18 5l-7 7 7 7',last:'M18 5v14M6 5l7 7-7 7',
 arrow:'m9 5 7 7-7 7',back:'m15 5-7 7 7 7',check:'m4 12 5 5L20 6',close:'m6 6 12 12M6 18 18 6',
 alert:'M12 3 1 21h22zM12 9v5m0 3v.5',clock:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M12 6v6l4 2',
 verified:'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M7 12l3 3 7-7',
 edit:'m4 16 13-13 4 4-13 13-5 1zM14 6l4 4',search:'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
 file:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 4h4',
 board:'M3 3h18v18H3zM9 3v18m6-18v18M3 9h18m-18 6h18',
 send:'m3 10 18-7-7 18-3-8zM11 13 21 3',filter:'M3 7h3m4 0h11M3 17h11m4 0h3M6 4h4v6H6zm8 10h4v6h-4z'
};
function icon(k){return `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="${glyphs[k]}"/></svg>`}
let pages,states,actions,messages;
function localize(){
pages={
 lessons:['book',t('lessons'),t('lessonsHint')],
 inspect:['inspect',t('inspect'),t('inspectHint')],
 intake:['upload',t('intake'),t('intakeHint')],
 feeds:['refresh',t('feeds'),t('feedsHint')],
 sources:['db',t('sources'),t('sourcesHint')],
 batches:['layers',t('batches'),t('batchesHint')],
 schedules:['calendar',t('schedules'),t('schedulesHint')],
 releases:['release',t('releases'),t('releasesHint')],
 history:['history',t('history'),t('historyHint')]
};
states={draft:t('draft'),validated:t('validated'),approved:t('approved'),published:t('published'),
 quarantined:t('quarantined'),withdrawn:t('withdrawn'),collecting:t('collecting'),complete:t('complete'),retired:t('retired')};
actions={translate:t('translate'),publish_pair:t('publishPair'),approve:t('approve'),quarantine:t('quarantine'),withdraw:t('withdraw'),publish:t('publish'),
 edit:t('edit'),validate:t('validate'),grant:t('grant'),rollback:t('rollback'),
 schedule:t('schedule'),collect:t('collect'),import:t('intake'),process:t('process'),resume:t('resume')};
 for(const key of ['engine','similarity','machine_translation','register_feed','assessment'])actions[key]=t(key);
messages={translation_exists:t('translationExists'),login:t('badLogin'),slow_down:t('slowDown'),
 database:t('database'),
 conflict:t('conflict'),
 invalid_fields:t('invalid'),stale_release:t('staleRelease'),
 stale_revision:t('staleRevision'),unchanged:t('unchanged'),
 unavailable:t('unavailable'),missing_reason:t('missingReason'),no_release:t('noRelease'),
 interval_too_short:t('shortInterval'),collection_not_authorized:t('unauthorized')};
}
applyLocale(ui);
localize();
let page='lessons', offset=0, summary, selected, lesson, list=[], statusFilter='', lang='', query='', sequence=0, timer;
let probe={query:'',language:ui,domain:'chess'}, pending=null, ply=0, qualityFilter='';
function date(v){return v ? new Date(v).toLocaleString(ui==='vi'?'vi-VN':'en-US',{dateStyle:'short',timeStyle:'short'}):'—'}
const badge=s=>`<span class="badge ${e(s)}">${e(states[s]||s)}</span>`;
const short=v=>v ? e(v.slice(0,12))+'…':'—';
const ref=r=>r.document_id+'/'+r.revision;
function btn(action,title,glyph='',cls='',key=''){
 return `<button type="button" data-act="${action}" data-key="${e(key)}" class="${cls}">${glyph?icon(glyph):''}${e(title)}</button>`;
}
function tags(arr){return arr.map(v=>`<span class="tag">${e(v)}</span>`).join('')}
function details(pairs){
 return '<dl>'+pairs.map(([k,v])=>`<dt>${e(k)}</dt><dd>${e(v??'—')}</dd>`).join('')+'</dl>';
}
function empty(message){return `<div class="empty">${icon('book')}<p>${e(message)}</p></div>`}
function toast(message){
 clearTimeout(timer); $('toast').textContent=message; $('toast').hidden=false;
 timer=setTimeout(()=>$('toast').hidden=true,4500);
}
function signedOut(){
 resetFeed();
 clearIntake();
 toggleMenu(false);
 sequence++; $('modal').close(); $('workspace').hidden=true; $('login').hidden=false;
 $('view').replaceChildren(); $('modal').replaceChildren(); $('account').replaceChildren();
 summary=null; lesson=null; selected=null; list=[]; probe={query:'',language:ui,domain:'chess'};
 page='lessons'; offset=0; query=statusFilter=qualityFilter='';lang='';
}
async function api(url,body){
 const response=await fetch('/admin/'+url,body===undefined?{cache:'no-store'}:{
  method:'POST',headers:{'Content-Type':body instanceof Blob?'application/octet-stream':'application/json','X-SK-Admin':'1'},
  body:body instanceof Blob?body:JSON.stringify(body)
 });
 const data=await response.json();
 if(!response.ok){
  if(response.status===401 && url!=='login'){signedOut();throw Error(t('expired'))}
  throw Error(messages[data.detail]||(Object.hasOwn(translations,data.detail)?t(data.detail):t('failed')));
 }
 return data;
}
function report(err){
 const msg=err instanceof TypeError?t('connection'):err.message;
 if(!$('login').hidden) $('notice').textContent=msg;
 else if($('modal').open) $('dialogError').textContent=msg;
 else toast(msg);
}
function sidebar(){
 $('nav').innerHTML=Object.entries(pages).map(([key,[g,label]])=>{
  const section={lessons:t('content'),intake:t('data'),releases:t('system')}[key];
  return (section?`<small>${section}</small>`:'')+`<button data-act="nav" data-key="${key}" ${page===key?'aria-current="page"':''}>${icon(g)}${label}</button>`;
 }).join('');
 $('account').innerHTML=`<strong>${e(summary.name.slice(0,1).toUpperCase())}</strong><div><b>${e(summary.name)}</b><small>${t('reviewer')}</small></div><button aria-label="${t('logout')}" title="${t('logout')}" data-act="logout">${icon('out')}</button>`;
 $('crumb').innerHTML=`<span>${t('admin')}</span>${icon('arrow')}<b>${pages[page][1]}</b>`;
 $('live').className=summary.demo?'demo':summary.active?'ready':'';
 $('live').textContent=summary.demo?t('demo'):summary.active?t('activeRelease'):t('unpublished');
}
function heading(){
 return `<div class="heading"><div><h1>${pages[page][1]}</h1><p>${pages[page][2]}</p></div>${page==='lessons'?btn('nav',t('inspect'),'inspect','primary','inspect'):''}</div>`;
}
function pager(hasMore,total){
 if(!offset&&!hasMore) return '';
 const current=1+Math.floor(offset/summary.page_size);
 if(total===undefined){
  return `<div class="pager">${offset?btn('prev',t('prev'),'back'):''}${t('page')} ${current}${hasMore?btn('next',t('next'),'arrow'):''}</div>`;
 }
 const totalPages=Math.max(current,Math.ceil(total/summary.page_size));
 const atFirst=current<=1, atLast=current>=totalPages;
 const nav=(act,label,glyph,disabled,key='')=>
  `<button type="button" data-act="${act}" data-key="${e(key)}" aria-label="${e(label)}" title="${e(label)}" ${disabled?'disabled':''}>${icon(glyph)}</button>`;
 return `<div class="pager pager-lessons">
  <div class="pager-nav">
   ${nav('first',t('firstPage'),'first',atFirst)}
   ${nav('prev',t('prev'),'back',atFirst)}
   <span class="pager-status" aria-label="${e(t('page'))} ${current} / ${totalPages}">${current} / ${totalPages}</span>
   ${nav('next',t('next'),'arrow',atLast)}
   ${nav('last',t('lastPage'),'last',atLast,String(totalPages))}
  </div>
  <form id="pageJump" class="pager-jump" data-max="${totalPages}">
   <label><span>${e(t('goToPage'))}</span><input name="page" type="number" min="1" max="${totalPages}" step="1" required inputmode="numeric" placeholder="${current}"></label>
   <button type="submit">${e(t('go'))}</button>
  </form>
 </div>`;
}
function metrics(){
 const counts=summary.library;
 return '<div class="metrics">'+[
  ['','book',t('total'),counts.total],
  ['editions','layers',t('editions'),counts.editions],
  ['bilingual','verified',t('bilingual'),counts.bilingual],
  ['missing','alert',t('incomplete'),counts.missing]
 ].map(([id,g,title,n])=>{
  const action=id==='editions'?'data-act="editions" aria-haspopup="dialog"':
   `data-act="filter" aria-pressed="${lang===id&&!statusFilter&&!query}"`;
  return `<button ${action} data-key="${id}"><span>${icon(g)}</span><div>${title}<strong>${n}</strong></div></button>`;
 }).join('')+'</div>';
}
function options(items,chosen){return Object.entries(items).map(([k,v])=>`<option value="${e(k)}" ${k===chosen?'selected':''}>${e(v)}</option>`).join('')}
function library(){
 const total=list[0]?.total||0;
 return metrics()+`<div class="split"><section class="panel queue">
 <div class="panel-title"><h2>${t('list')}</h2><span class="total">${total}</span></div>
 <form id="filter"><div class="search">${icon('search')}<input name="q" placeholder="${t('searchHint')}" value="${e(query)}" maxlength="180" aria-label="${t('search')}" type="search"><button>${t('find')}</button></div>
 <div class="tools"><select name="status" aria-label="${t('status')}">${options({'':t('allStates'),...Object.fromEntries(Object.entries(states).slice(0,6))},statusFilter)}</select>
 <select name="language" aria-label="${t('coverage')}">${options({'':t('allLessons'),bilingual:t('bilingual'),missing:t('incomplete'),en:t('hasEnglish'),vi:t('hasVietnamese')},lang)}</select></div>
 <select name="quality" aria-label="${t('qTitle')}">${options({'':t('qTitle')+' · '+t('qAll'),annotated:t('aiNotes'),priority:t('qPriority'),pending:t('qPending'),revise:t('qRevise'),ready:t('qReady'),tracked:t('qTracked')},qualityFilter)}</select></form>
 <div id="items">${items()}</div>${pager(total>offset+summary.page_size,total)}</section>
 <section class="panel reader" id="reader" tabindex="-1">${empty(total?t('opening'):t('selectLesson'))}</section></div>`;
}
function items(){
 if(!list.length)return empty(query||statusFilter||lang?t('noLessons'):t('emptyLibrary'));
 return list.map(r=>{
  const codes=r.has_peer?['en','vi']:[r.language];
  const languages=codes.map(code=>`<span class="language">${code.toUpperCase()}</span>`).join('');
  const info=r.has_peer?r.source_id:t('missing')+' '+otherLanguage(r.language).toUpperCase();
  const status=r.peer_status&&r.peer_status!==r.status?codes.map(code=>{
   const state=code===r.language?r.status:r.peer_status;
   return `<span class="badge ${e(state)}">${code.toUpperCase()} · ${e(states[state])}</span>`;
  }).join(''):badge(r.status);
  return `<button class="item" data-act="select" data-key="${ref(r)}" aria-pressed="${isSelected(r)}">
  <span class="item-copy"><b lang="${r.language}">${e(r.title)}</b>
  <span class="item-meta">${languages}<small>${e(info)}</small></span>
  ${r.outcome?`<small class="q-label">${r.urgent&&r.outcome!=='ready'?t('qPriority')+' · ':''}${qState(r.outcome)}</small>`:''}</span>
  <span class="item-status">${status}</span>${icon('arrow')}</button>`;
 }).join('');
}
function isSelected(row){
 const doc=selected?.split('/')[0];
 return !!doc&&(row.document_id===doc||row.peer_id===doc);
}
const otherLanguage = language => language==='en'?'vi':'en';
const latest = (r,language) => r.versions.find(v=>v.language===language);
function label(value){
 if(value==='opening')return t('topicOpening');
 const key=value==='explanation'?'explain':value==='example'?'sample':value;
 return Object.hasOwn(translations,key)?t(key):value;
}
function counterpart(r){
 const code=otherLanguage(r.language);
 const live=r.versions.some(v=>ref(v)===ref(r)&&v.live);
 return (live&&r.versions.find(v=>v.language===code&&v.live))||latest(r,code);
}
function translationBar(r,canEdit){
 const peer=counterpart(r);
 const links=['en','vi'].map(code=>{
  const v=code===r.language?r:peer;
  const name=code.toUpperCase();
  if(!v)return `<span class="missing">${name} · ${t('missing')}</span>`;
  const live=r.versions.find(item=>ref(v)===ref(item))?.live;
  const description=live?t('live'):states[v.status];
  return `<button data-act="select" data-key="${ref(v)}" aria-pressed="${code===r.language}">${name} · v${v.revision} <small>${description}</small></button>`;
 }).join('');
 const action=peer?btn('compare',t('compare')):canEdit&&r.status!=='withdrawn'?btn('translate',t('translate')):'';
 return `<div class="translationBar" role="group" aria-label="${t('paired')}">${links}${action}</div>`;
}
const qState=state=>t({pending:'qPending',ready:'qReady',revise:'qRevise'}[state]);
const criteria={accuracy:'qAccuracy',reasoning:'qReasoning',transfer:'qTransfer',translation:'qTranslation'};
function teachingPanel(r,current){
 const q=r.teaching;
 if(!q)return '';
 if(!current)return `<p class="note">${t('qOlder')}</p>`;
 const s=q.signals;
 const versions='EN v'+q.en_revision+' · VI v'+q.vi_revision;
 const valid=[q.en_status,q.vi_status].every(v=>['validated','approved','published'].includes(v));
 const ranks=s.en_vi_rank?`<details><summary>${t('qSignals')}</summary>
  ${details([[t('qRank')+' · v2',s.old_en_vi+' / '+s.old_vi_en],[t('qRank')+' · v3',s.en_vi_rank+' / '+s.vi_en_rank]])}
  <p>${t('qRankHint')}</p></details>`:'';
 return `<section class="quality-panel"><div class="line"><b>${t('qTitle')}</b><span>${qState(q.outcome)}</span></div>
  <small>${versions}${q.priority&&q.outcome!=='ready'?' · '+t('qPriority'):''}</small>
  ${q.reason?`<p>${e(q.reviewer)} · ${date(q.assessed_at)}<br>${e(q.reason)}</p>`:''}
  ${!q.same_example?`<p class="warn">${t('example_mismatch')}</p>`:''}
  ${ranks}
  ${advicePanel(q.advice)}
  ${valid?btn('assess',t('assessment'),'verified',q.outcome==='ready'?'':'primary'):`<p>${t('validated_pair_required')}</p>`}
 </section>`;
}
function assessmentForm(q){
 return `<form id="assessment"><p>${t('qExplain')}</p>
  ${advicePanel(q.advice,true)}
  ${Object.entries(criteria).map(([key,label])=>`<label><input type="checkbox" name="${key}" ${q.checks?.[key]?'checked':''}>${t(label)}</label>`).join('')}
  <label class="q-comment">${t('qNote')}<textarea name="reason" maxlength="500" required rows="2"></textarea></label>
  ${q.token?`<label class="q-comment">${t('qAfter')}<select name="approval">
   <option value="">${t('qOnly')}</option><option value="${e(q.token)}" disabled>${t('qBoth')}</option></select></label>
   <small>${t('qBothHint')}</small>`:''}
  <div class="controls">${btn('close',t('cancel'))}<button class="primary" type="submit">${t('qRecord')}</button></div></form>`;
}
function puzzleFacts(p,coached){
 const m=p.meta,f=p.facts;
 const needsReview=p.analysis.some(a=>a.played.move!==a.candidates[0].move)||f.mates.length>1;
 const lines=p.analysis.map(a=>details([
  [t('puzzleSource'),a.played.san+' · '+a.played.score],
  ...a.candidates.map(c=>[t('puzzleDepth')+' '+c.depth,c.score+' · '+c.pv])
 ])).join('');
 return `<div class="tags">${tags(['Lichess '+m.rating,p.engine])}</div>
 ${needsReview?'<p class="warn">'+t('puzzleAlternatives')+'</p>':''}
 <details><summary>${t('puzzleFacts')} · ${e(m.id)}</summary>
 ${details([[t('puzzleStats'),m.rating+' ± '+m.deviation+' · '+m.popularity+' · '+m.plays],
 [t('puzzleTags'),m.themes.join(', ')],[t('puzzleOpening'),m.openings.join(', ')||'—'],
 [t('puzzlePrevious'),m.setup],[t('puzzleMates'),f.mates.join(', ')||'—'],
 [t('puzzleGame'),m.game],[t('puzzlePlan'),coached?t(coached==='position'?'qBy':'qRule'):p.planner],[t('puzzleRaw'),p.parent]])}</details>
 <details><summary>${e(p.engine)} · ${p.analysis.length}</summary>
 <p>${t('puzzleReview')} ${coached?t('qUnits'):''}</p>${lines}</details>`;
}
function lessonBody(r){
 if(!r.payload)return empty(t('unreadable'));
 const [question,...answer]=r.payload.text.split('\n\n');
 const prompt=r.puzzle?`<p class="body" lang="${r.language}">${e(question)}</p>
 <details><summary>${t('puzzleLine')}</summary><p class="body" lang="${r.language}">${e(answer.join('\n\n'))}</p></details>`:
 `<p class="body" lang="${r.language}">${e(r.payload.text)}</p>`;
 return prompt+`<div class="tags">${tags([r.domain,r.topic,...(r.payload.intents||[])].map(label))}</div>`;
}
function renderLesson(r){
 const payload=r.payload, status=r.status;
 const canEdit=payload&&!r.versions.some(v=>v.document_id===r.document_id&&v.revision>r.revision);
 const peer=latest(r,otherLanguage(r.language));
 const assessed=!r.teaching||(canEdit&&r.teaching.outcome==='ready'&&[r.teaching.en_status,r.teaching.vi_status].every(s=>['validated','approved','published'].includes(s)));
 const pairReady=assessed&&canEdit&&status==='approved'&&r.eligible&&peer?.status==='approved'&&peer.eligible;
 const validations=status==='draft'||(status==='quarantined'&&r.reason==='missing_rights');
 const controls=[
  canEdit?btn('edit',actions.edit,'edit'):'',
  validations&&payload?btn('validate',actions.validate,'check','primary'):'',
  status==='validated'?btn('quarantine',t('quarantine'),'','danger'):'',
  assessed&&status==='validated'&&r.eligible?btn('approve',t('approve'),'check','primary'):'',
  assessed&&status==='approved'&&r.eligible?btn('publish',t('publish'),'send',pairReady?'':'primary'):'',
  pairReady?btn('publish_pair',t('publishPair'),'send','primary'):'',
  status==='published'?btn('withdraw',t('withdraw'),'','danger'):''
 ].join('');
 return `<div class="reading">
  <div class="line">${badge(status)}<small>${e(r.language.toUpperCase())} · ${t('revision')} ${r.revision}</small></div>
  <h2 lang="${r.language}">${e(r.title)}</h2><div class="subtitle">${icon('db')}${e(r.source_id)}</div>
  ${translationBar(r,canEdit)}
  ${!r.eligible?`<p class="warn">${t('noRights')}</p>`:''}
  ${r.reason?`<p class="note">${e(r.reviewer||t('check'))} · ${e(r.reviewer?r.reason:label(r.reason))}</p>`:''}
  ${lessonBody(r)}
  ${r.positions?'<div id="replay"></div>':''}
  ${r.puzzle?puzzleFacts(r.puzzle,r.revision===3&&r.teaching?.signals.origin):''}
  ${teachingPanel(r,canEdit)}
  ${reviewTools(r)}
  <details><summary>${t('evidence')}</summary>${details([[t('document'),r.document_id],[t('owner'),r.owner_name],[t('attribution'),r.attribution],[t('location'),r.locator],[t('batch'),r.batch_id],[t('imported'),date(r.acquired_at)],[t('permission'),r.permission_evidence],[t('expiry'),date(r.expires_at)],[t('aliases'),payload?.aliases?.join(', ')],['SHA-256',r.normalized_digest],[t('original'),r.raw_digest],[t('parser'),r.parser_revision],[t('reviewed'),date(r.reviewed_at)],[t('hint'),label(r.hints?.language_hint)],[t('duplicates'),r.hints?.check_for_duplicates.join(', ')]])}</details>
  <details><summary>${t('versions')} (${r.versions.length})</summary>${r.versions.map(v=>btn('select',v.language.toUpperCase()+' · v'+v.revision+' · '+v.title+' · '+states[v.status]+(v.live?' · '+t('live'):''),'file','version',ref(v))).join('')}</details>
 </div>${controls?`<div class="controls">${controls}</div>`:''}`;
}
function replay(){
 if(!$('replay'))return;
 const r=lesson;
 let squares='';
 r.positions[ply].split('/').forEach((line,y)=>{
  let x=0;
  for(const val of line)for(let i=0;i<(Number(val)||1);i++){
   const square='abcdefgh'[x]+(8-y);
   const marked=ply&&r.payload.example.moves_uci[ply-1].slice(0,4).match(/../g).includes(square);
   squares+=`<span class="${(x+y)%2?'dark':''} ${marked?'marked':''}">${Number(val)?'':`<img src="/pieces/${val}.svg" alt="${val} ${square}">`}</span>`;x++;
  }
 });
 const fen=r.payload.example.start_fen.split(' '), first=Number(fen[5]||1), black=fen[1]==='b'?1:0;
 const prefix=i=>(i+black)%2?(i?'':first+'... '):(first+(i+black)/2)+'. ';
 $('replay').innerHTML=`<div class="board" role="img" aria-label="${t('board',ply)}">${squares}</div>
  <div class="moves"><b>${icon('board')} ${t('example')}</b><div class="san">${r.moves_san.map((move,i)=>`<button data-act="move" data-key="${i+1}" aria-pressed="${i+1===ply}">${prefix(i)}${e(move)}</button>`).join('')}</div>
  <div class="line"><button aria-label="${t('backMove')}" data-act="move" data-key="${ply-1}" ${ply===0?'disabled':''}>${icon('back')}</button>
  <small>${ply} / ${r.moves_san.length}</small>
  <button aria-label="${t('nextMove')}" data-act="move" data-key="${ply+1}" ${ply===r.moves_san.length?'disabled':''}>${icon('arrow')}</button></div></div>`;
}
function publicationPanel(plan){
 const choices=plan.items.map(p=>`<label><input type="checkbox" name="${e(p.concept)}" value="${e(p.token)}">
  <span><b>${e(p.vi)}</b> · ${e(p.en)}<br><small>${e(p.source)} · EN v${p.en_revision} · VI v${p.vi_revision}</small></span></label>`).join('');
 return `<section class="panel publication"><h2>${t('publishSet')}</h2>
  <div class="tags">${tags([[t('qPending'),plan.pending],[t('qPriority'),plan.priority],[t('qRevise'),plan.revise],
   [t('awaitApproval'),plan.awaiting_approval],[t('canPublish'),plan.items.length]].map(([s,n])=>s+' · '+n))}</div>
  <p>${t('batchHint')}</p>
  ${plan.blocked.length?`<p class="warn">${t('needsCheck')} · ${e(plan.blocked.join(', '))}</p>`:''}
  ${choices?`<form id="publication" data-active="${e(plan.active||'')}"><fieldset>${choices}</fieldset>
  <button class="primary" disabled>${t('reviewSet')}</button></form>`:btn('nav',t('lessons'),'book','','lessons')}
 </section>`;
}
function catalog(){
 const configs={
  sources:[t('source'),t('owner'),t('display'),t('revision')],
  schedules:[t('source'),t('interval'),t('nextRun'),t('lastResult')],
  batches:[t('batches'),t('source'),t('status'),t('progress')],
  releases:[t('releases'),t('batchName'),t('time'),t('valid')],
  history:[t('action'),t('actor'),t('target'),t('time')]
 };
 if(!list.length)return empty(page==='schedules'?t('register'):t('noData'));
 return `<section class="panel catalog"><div class="row labels">${configs[page].map(k=>`<b>${k}</b>`).join('')}<span></span></div>${list.slice(0,summary.page_size).map((r,i)=>{
 let cells,action='more',name=t('details');
 if(page==='sources')cells=[e(r.source_id),e(r.owner_name),r.revoked_at?t('retired'):r.eligible?badge('approved'):t('noGrant'),r.lessons];
 if(page==='schedules'){
  cells=[e(r.source_id),!r.available?t('notAvailable'):r.enabled?(r.once_only?t('once'):r.every_minutes+' '+t('minutes')):r.every_minutes?t('pause'):t('unset'),r.enabled?date(r.next_at):'—',e(r.kind?feedStatus(r):states[r.last_result]||label(r.last_result)||'—')];
  if(r.available){action='schedule';name=t('schedule')}
 }
 if(page==='batches')cells=[e(r.batch_id),e(r.source_id),badge(r.stage),r.checkpoint.row+' '+t('rows')+' · '+r.counts.rejected+' '+t('errors')];
 if(page==='releases')cells=[short(r.release_id)+(r.active?` <small class="on">${t('active')}</small>`:''),e(r.batch),date(r.published_at),r.eligible+' / '+r.members];
 if(page==='history')cells=[e(actions[r.action]||r.action),e(r.actor),e(r.target),date(r.created_at)];
 return `<div class="row">${cells.map((c,j)=>`<div data-caption="${configs[page][j]}">${c}</div>`).join('')}${btn(action,name,'','',i)}</div>`;
 }).join('')}${pager(list.length>summary.page_size)}</section>`;
}
function inspector(){
 return `<form class="panel inspector" id="probe"><label>${t('query')}<input name="query" required maxlength="600" value="${e(probe.query)}" placeholder="${t('queryHint')}"></label>
 <label>${t('language')}<select name="language">${options({vi:t('vi'),en:t('en')},probe.language)}</select></label>
 <input type="hidden" name="domain" value="chess">
 <label>${t('learnerAddress')}<select name="address" ${probe.language==='en'?'disabled':''}>${options({em:'em',con:'con'},probe.address||'em')}</select></label>
 <button class="primary">${icon('search')}${t('lookup')}</button></form>
 <div id="results" aria-live="polite">${empty(t('lookupHint'))}</div>`;
}
function results(data){
 const p=data.preview,c=p.citation;
 const focused=c&&p.focus&&p.focus!==p.excerpt&&p.excerpt.includes(p.focus);
 const detail=p.status==='ambiguous'?t('ambiguousEvidence'):p.status==='invalid'?t('invalidEvidence'):'';
 const preview=`<section class="panel evidence"><h2>${c?t('citedExcerpt'):t('noEvidence')}</h2>
 <p lang="${e(p.language)}">${e(p.message)}</p>
 ${c?`<blockquote class="body" lang="${e(p.language)}">${e(focused?p.focus:p.excerpt)}</blockquote>
 ${focused?`<details><summary>${t('fullEvidence')}</summary><p lang="${e(p.language)}" class="body">${e(p.excerpt)}</p></details>`:''}
 <small>[1] ${e(c.title)} · ${e(c.attribution)} · ${e(c.source_id)} · ${e(c.chunk_id)}</small>`:e(detail)}</section>`;
 const header=`<div class="resultHead"><b>${data.hits.length} ${t('matches')}</b> · ${e(data.release_id)}
 <p>${t('intent')}: ${e(label(data.intent)||t('general'))} · ${t('keywords')}: ${e(data.terms.join(', '))}</p>
 ${data.squares.length?`<p>${t('matchedSquares')}: ${e(data.squares.join(', '))}</p>`:''}
 <div class="tags">${tags(data.labels)}</div></div>${preview}`;
 if(!data.hits.length)return header+empty(data.allowed?t('noMatch'):t('unsupported'));
 return header+data.hits.map((r,i)=>`<article class="panel hit"><div class="line"><h2>${i+1}. ${e(r.title)}</h2>${btn('open', t('view'),'book','',ref(r))}</div>
 <p class="body" lang="${r.language}">${e(r.text)}</p><div class="tags">${tags([r.language.toUpperCase(),label(r.domain),r.supported?t('intentMatch'):t('noIntent'),r.title_match?t('titleMatch'):r.exact?t('aliasMatch'):t('keywordMatch'),...(r.body_match?[t('bodyMatch')]:[]),t('score')+' '+Number(r.score).toFixed(5)])}</div>
 <details open><summary>${t('why')}</summary>
 <p>${t('explanation',r.revision)}</p>
 ${details([[t('chunk'),r.chunk_id],[t('indexed'),r.keywords.join(', ')],[t('source'),r.source_id],[t('address'),r.locator],[t('attribution'),r.attribution],[t('permission'),r.permission_evidence],[t('expiry'),date(r.expires_at)],[t('approvedBy'),r.reviewer],[t('time'),date(r.reviewed_at)],[t('reason'),r.reason],['SHA-256',r.normalized_digest]])}</details></article>`).join('');
}
function modal(title,html){
 $('modal').innerHTML=`<div class="modalHead"><h2 id="modalTitle">${e(title)}</h2><button data-act="close" aria-label="${t('close')}">${icon('close')}</button></div><div class="modalBody">${html}<div id="dialogError" role="alert"></div></div>`;
 if(!$('modal').open)$('modal').showModal();
 $('modal').scrollTop=0;
}
async function more(i,start=0){
 const r=list[i],current=sequence;
 let content='',title='';
 if(page==='sources'){
  title=r.source_id;
  content=details([[t('owner'),r.owner_name],[t('address'),r.locator],[t('attribution'),r.attribution],[t('storageEvidence'),r.storage_evidence],[t('displayEvidence'),r.permission_evidence],[t('expiresOn'),date(r.expires_at)],[t('retired'),date(r.revoked_at)],[t('rights'),Object.keys(r.permitted_uses).filter(k=>r.permitted_uses[k]).map(label).join(', ')]]);
  if(!r.revoked_at&&!r.permission_evidence&&r.permitted_uses.storage)content+=btn('grant',t('grant'),'check','primary',i);
 }
 if(page==='history'){
  title=actions[r.action]||r.action;
  content=details([[t('actor'),r.actor],[t('time'),date(r.created_at)],[t('target'),r.target],[t('reason'),r.reason],[t('result'),r.result]]);
 }
 if(page==='schedules'){
  title=r.source_id;
  content=details([[t('source'),r.locator],[t('lastRun'),date(r.last_at)],[t('result'),states[r.last_result]||label(r.last_result)],[t('lastBatch'),r.last_batch]]);
 }
 if(page==='batches'){
  const job=await api('batch/'+r.batch_id+'?after='+start);
  title=r.batch_id;
  content=details([[t('status'),states[job.stage]],[t('source'),r.source_id],[t('fileSize'),r.size_bytes],[t('row'),job.checkpoint.row],[t('lessonCount'),job.counts.lessons],[t('games'),job.counts.games],[t('duplicate'),job.counts.duplicates],[t('rejected'),job.counts.rejected],['SHA-256',job.raw_digest],[t('dataset'),job.release_id]])+job.rejects.map(v=>`<p>${t('row')} ${v.row_no} · ${e(label(v.reason))}</p>`).join('');
  if(job.rejects.length===100)content+=btn('detailPage',t('more'),'arrow','',i+':'+job.rejects.at(-1).row_no);
  if(/^(ui|job)-[0-9a-f]{32}$/.test(r.batch_id))content+=btn('intake-track',t('progress'),'layers','primary',r.batch_id);
 }
 if(page==='releases'){
  title=t('releases');
  const docs=await api('release/'+r.release_id+'?offset='+start);
  content=details([[t('id'),r.release_id],[t('time'),date(r.published_at)],[t('eligible'),r.eligible+' / '+r.members]])+
   docs.slice(0,summary.page_size).map(v=>btn('open',v.title+' · v'+v.revision+(v.eligible?'':' · '+t('notAvailable')),'file','version',ref(v))).join('');
  if(start)content+=btn('detailPage',t('prev'),'back','',i+':'+(start-summary.page_size));
  if(docs.length>summary.page_size)content+=btn('detailPage',t('more'),'arrow','',i+':'+(start+summary.page_size));
  if(!r.active&&r.eligible)content+=btn('rollback',t('restore'),'history','primary',i);
 }
 if(sequence===current)modal(title,content);
}
function editor(p){
 const example=p.example;
 return `<label>${t('title')}<input name="title" lang="${p.language}" value="${e(p.title)}" required maxlength="300"></label>
 <label>${t('content')}<textarea name="text" lang="${p.language}" rows="7" required maxlength="50000">${e(p.text)}</textarea></label>
 <label>${t('oneAlias')}<textarea name="aliases" lang="${p.language}">${e(p.aliases.join('\n'))}</textarea></label>
 <fieldset><legend>${t('intent')}</legend>${Object.entries({definition:t('definition'),explanation:t('explain'),example:t('sample'),defense:t('defense'),rules:t('rules'),strategy:t('strategy')}).map(([k,v])=>`<label><input type="checkbox" name="intents" value="${k}" ${p.intents.includes(k)?'checked':''}>${v}</label>`).join('')}</fieldset>
 ${p.domain==='chess'?`<details><summary>${t('example')}</summary>
 <label>${t('fen')}<input name="fen" value="${e(example?.start_fen)}"></label>
 <label>${t('moves')}<input name="moves" value="${e(example?.moves_uci.join(' '))}"></label>
 <label>${t('result')}<select name="claim">${options({legal:t('valid'),check:t('isCheck'),checkmate:t('checkmate'),stalemate:t('stalemate')},example?.claim)}</select></label>
 <p>${t('removeExample')}</p></details>`:''}`;
}
function confirmAction(action,i){
 const r=list[i], operate=['rollback','grant','schedule'].includes(action);
 const target=operate?(r.release_id||r.source_id):lesson.title;
 pending=operate?{target,action,active:summary.active}:{action,document_id:lesson.document_id,revision:lesson.revision,status:lesson.status,active:summary.active};
 const explanations={translate:t('translateHint'),publish_pair:t('pairHint'),rollback:t('restoreHint'),withdraw:t('withdrawHint'),approve:t('approveHint'),publish:t('publishHint'),edit:t('editHint'),grant:t('grantHint'),schedule:t('scheduleHint')};
 explanations.quarantine=t('quarantineHint');
 let fields='';
 if(action==='publish_pair'){
  const peer=latest(lesson,otherLanguage(lesson.language));
  pending.peer_revision=peer.revision;
  fields=details([[peer.language.toUpperCase()+' · v'+peer.revision,peer.title]]);
 }
 if(action==='translate'){
  const targetLanguage=otherLanguage(lesson.language);
  fields=`<details open><summary>${t('sourceText')} · ${lesson.language.toUpperCase()}</summary>
    <p class="body" lang="${lesson.language}">${e(lesson.payload.text)}</p></details>
    <strong>${t(targetLanguage)} · ${targetLanguage.toUpperCase()}</strong>`+translationTools()+
    editor({...lesson.payload,title:'',text:'',aliases:[],language:targetLanguage,intents:lesson.payload.intents||[]});
 }
 if(action==='edit')fields=editor({intents:[],...lesson.payload});
 if(action==='schedule')fields=details([[t('lastRun'),date(r.last_at)],[t('lastBatch'),r.last_batch],[t('result'),states[r.last_result]||label(r.last_result)]])+
 `<label>${t('minutesLabel')}<input type="number" min="1" max="525600" name="minutes" value="${r.every_minutes||1440}" required></label>
 <label>${t('mode')}<select name="mode">${options(r.kind?feedModes(summary.feed_web):{later:t('later'),now:t('now'),pause:t('pauseAction')},r.enabled===false?'pause':r.once_only?'once':'later')}</select></label>`;
 modal(actions[action],`<form id="decision"><b>${e(target)}${operate?'':' · v'+lesson.revision}</b>
 <p>${e(explanations[action])}</p>${fields}
 <label>${action==='grant'?t('permit'):t('reason')}<textarea required name="reason" rows="2" maxlength="500"></textarea></label>
 <div class="controls">${btn('close',t('cancel'))}<button type="submit" class="${['withdraw','quarantine'].includes(action)?'destructive':'primary'}">${['edit','translate'].includes(action)?t('save'):actions[action]}</button></div></form>`);
}
async function submitDecision(form){
 const fd=new FormData(form),v=Object.fromEntries(fd),body={...pending,reason:v.reason};
 if(['edit','translate'].includes(body.action)){
  body.edit={title:v.title,text:v.text,aliases:v.aliases.split('\n').map(s=>s.trim()).filter(Boolean),intents:fd.getAll('intents'),
   example:v.fen||v.moves?{variant:'standard',start_fen:v.fen,moves_uci:v.moves.trim().split(/\s+/),claim:v.claim}:null};
 }
 if(body.action==='schedule')Object.assign(body,{minutes:Number(v.minutes),enabled:v.mode!=='pause',immediate:['now','once'].includes(v.mode),once:v.mode==='once'});
 const {result}=await api(body.target?'operate':'change',body);
 $('modal').close();
 if(body.action==='translate'){selected=result;statusFilter=lang=query='';offset=0}
 if(body.action==='edit'){selected=body.document_id+'/'+result;statusFilter='';query='';offset=0}
 if(body.action==='approve'||body.action==='validate')statusFilter='';
 toast(body.action==='validate'?t('result')+': '+(states[result]||result):t('saved')+' · '+actions[body.action]);
 await load();
}
async function choose(key,focus){
 selected=key;
 const id=++sequence;
 $('items').querySelectorAll('.item').forEach((button,i)=>{
  button.setAttribute('aria-pressed',String(isSelected(list[i])));
 });
 $('reader').innerHTML=empty(t('loading'));
 lesson=null;
 const record=await api('lesson/'+key);
 if(id!==sequence)return;
 lesson=record; ply=0;
 $('reader').innerHTML=renderLesson(record);replay();
 if(focus)$('reader').focus({preventScroll:!matchMedia('(max-width: 1020px)').matches});
}
async function load(){
 const id=++sequence;
 const state=await api('summary');
 if(sequence!==id)return;
 summary=state;
 $('login').hidden=true;$('workspace').hidden=false;
 sidebar();
 const url=page==='lessons'?'lessons?'+new URLSearchParams({status:statusFilter,language:lang,preferred:ui,q:query,offset,quality_filter:qualityFilter}):'catalog/'+page+'?offset='+offset;
 const records=['inspect','intake'].includes(page)?[]:await api(url);
 const plan=page==='releases'?await api('publication'):null;
 if(id!==sequence)return;
 if(page==='lessons'&&offset>0&&!records.length){offset=0;return load();}
 list=records;
 if(page==='lessons'){
  if(!selected && list.length)selected=ref(list[0]);
  $('view').innerHTML=heading()+library();
  if(selected)await choose(selected,false);
 }else if(page==='inspect')$('view').innerHTML=heading()+inspector();
 else if(page==='intake')renderIntake();
 else if(page==='feeds')renderFeeds();
 else $('view').innerHTML=heading()+(plan?publicationPanel(plan):'')+catalog();
}
function toggleMenu(open){
 $('workspace').classList.toggle('expanded',open);$('menu').setAttribute('aria-expanded',open);
 $('veil').hidden=!open;
 if(open)$('nav').querySelector('[aria-current]').focus();
}
async function changeLocale(code){
 if(!isLocale(code)||ui===code)return;
 const current=page==='lessons'&&lesson&&selected===ref(lesson)?lesson:null;
 if(page==='inspect'&&$('probe')){
  probe=Object.fromEntries(new FormData($('probe')));
 }
 probe.language=code;
 applyLocale(code);
 localize();
 $('notice').textContent='';
 $('toast').hidden=true;
 const parent=summary?'header':'#signin';
 document.querySelector(parent+' [data-act=locale][aria-pressed=true]')?.focus({preventScroll:true});
 if(!summary)return;
 if(page==='lessons'){
  if(current&&current.language!==code){
   const peer=counterpart(current);
   if(peer)selected=ref(peer);
   else toast(t('missing')+' · '+code.toUpperCase());
  }
  if($('filter'))query=$('filter').elements.q.value;
 }
 await load();
}
async function clickAction(button){
 const {act,key}=button.dataset;
 if(act.startsWith('intake-'))return intakeAction(act,key);
 if(act.startsWith('feed-'))return feedAction(act);
 if(act==='assist')return requestAssistance(button,key);
 if(act==='useAdvice'){
  const target=$('assessment').elements.reason;
  if(!target.value.trim())target.value=$('assessment').querySelector('.draft-note').textContent;
  target.focus();
  return;
 }
 if(act==='locale'){await changeLocale(key);return}
 if(act==='compare'||act==='assess'){
  const assess=act==='assess',q=lesson.teaching;
  const current=sequence,peer=assess?latest(lesson,otherLanguage(lesson.language)):counterpart(lesson);
  const translation=await api('lesson/'+ref(peer));
  if(current!==sequence)return;
  if(assess&&(!translation.payload||!translation.teaching||translation.teaching.id!==q.id||translation.teaching.token!==q.token||translation.revision!==q[translation.language+'_revision']))throw Error(t('staleRevision'));
  modal(t(assess?'assessment':'compare'),[lesson,translation].map(v=>`<section class="comparison"><div class="line"><b>${v.language.toUpperCase()} · v${v.revision}</b>${badge(v.status)}</div><h3 lang="${v.language}">${e(v.title)}</h3>
   <p class="body" lang="${v.language}">${e(v.payload?.text||t('unreadable'))}</p>
   ${v.payload?details([[t('aliases'),v.payload.aliases.join(', ')],[t('example'),v.moves_san?.join(' ')],
   [t('attribution'),v.attribution],[t('permission'),v.permission_evidence]]):''}</section>`).join('')+(assess?assessmentForm(q):''));
  if(assess)pending={concept:q.concept_id,en:q.en_revision,vi:q.vi_revision,previous:q.id};
  if(assess)approvalOptions();
  return;
 }
 if(act==='logout'){await api('logout',{});signedOut();return}
 if(act==='close'){$('modal').close();return}
 if(act==='nav'||act==='open'){
  $('modal').close();toggleMenu(false);
  page=act==='nav'?key:'lessons';selected=act==='open'?key:null;offset=0;query=statusFilter=qualityFilter='';lang='';
  await load();$('view').focus();window.scrollTo(0,0);return;
 }
 if(act==='editions'){
  const counts=summary.library;
  modal(t('editions'),`<p>${t('editionHint')}</p>`+details([[t('en'),counts.en],[t('vi'),counts.vi]]));
  return;
 }
 if(act==='filter'){lang=key;offset=0;selected=null;query=statusFilter=qualityFilter='';await load();return}
 if(act==='first'||act==='prev'||act==='next'||act==='last'){
  if(button.disabled)return;
  const nextOffset=act==='first'?0:act==='last'?(Math.max(1,Number(key)||1)-1)*summary.page_size:Math.max(0,offset+(act==='prev'?-1:1)*summary.page_size);
  if(nextOffset===offset)return;
  offset=nextOffset;selected=null;await load();$('view').focus();return;
 }
 if(act==='select'){await choose(key,!!button.closest('#items'));return}
 if(act==='move'){
  const label=button.getAttribute('aria-label');
  ply=Number(key);replay();
  const step=label&&$('replay').querySelector(`[aria-label="${label}"]:enabled`);
  (step||$('replay').querySelector('button[aria-pressed=true],.line button:enabled'))?.focus({preventScroll:true});
  return;
 }
 if(act==='more'){await more(Number(key));return}
 if(act==='detailPage'){await more(...key.split(':').map(Number));return}
 if(act==='validate'){
  const res=await api('change',{action:'validate',document_id:lesson.document_id,revision:lesson.revision,status:lesson.status,reason:t('autoCheck')});
  toast(t('result')+': '+(states[res.result]||label(res.result)));statusFilter='';await load();return
 }
 confirmAction(act,Number(key));
}
document.addEventListener('click',ev=>{
 const button=ev.target.closest('[data-act]');if(!button)return;
 ev.preventDefault();
 clickAction(button).catch(report);
});
function approvalOptions(){
 const f=$('assessment'),select=f?.elements.approval;
 if(!select)return;
 const ready=Object.keys(criteria).every(k=>f.elements[k].checked);
 select.options[1].disabled=!ready;
 if(!ready)select.value='';
}
document.addEventListener('change',ev=>{
 if(ev.target.closest('#assessment'))approvalOptions();
 if(ev.target.closest('#publication'))$('publication').querySelector('button').disabled=!$('publication').querySelector(':checked');
 if(ev.target.matches('#probe [name=language]'))$('probe').elements.address.disabled=ev.target.value==='en';
 if(ev.target.closest('#filter'))$('filter').requestSubmit();
});
document.addEventListener('input',ev=>{
 if(ev.target.matches('#assessment textarea')){
  const copy=$('assessment').querySelector('[data-act=useAdvice]');
  if(copy)copy.disabled=!!ev.target.value.trim();
 }
 if(ev.target.closest('#probe'))$('results').innerHTML=empty(t('lookupHint'));
});
document.addEventListener('submit',async ev=>{
 ev.preventDefault();
 const f=ev.target,values=Object.fromEntries(new FormData(f));
 // Filtering is read-only. Let the newest request supersede an earlier one in load().
 const button=f.id==='filter'?null:f.querySelector('button:not([data-act]):not([type=button])');
 if(button?.disabled)return;
 if(button)button.disabled=true;
 try{
  if(f.id==='signin'){
   $('notice').textContent='';
   await api('login',values);f.reset();await load();
  }else if(f.id==='feedForm'){
   await saveFeed(f);
  }else if(f.id==='intakeForm'){
   await previewInput(f);
  }else if(f.id==='filter'){
   query=values.q;lang=values.language;statusFilter=values.status;qualityFilter=values.quality;offset=0;selected=null;await load();
  }else if(f.id==='pageJump'){
   const max=Math.max(1,Number(f.dataset.max)||1);
   const raw=Number.parseInt(values.page,10);
   if(!Number.isFinite(raw))return;
   const target=Math.min(max,Math.max(1,raw));
   const nextOffset=(target-1)*summary.page_size;
   if(nextOffset===offset){f.elements.page.value='';return}
   offset=nextOffset;selected=null;await load();$('view').focus();
  }else if(f.id==='publication'){
   const selected=[...f.querySelectorAll('input:checked')];
   if(!selected.length)return;
   pending={selected:values,active:f.dataset.active||null};
   modal(t('publishSet'),`<form id="confirmSet"><p>${t('confirmSet')} · ${selected.length}</p>
    <ul>${selected.map(x=>'<li>'+e(x.parentElement.textContent)+'</li>').join('')}</ul>
    <label>${t('reason')}<textarea name="reason" required maxlength="500"></textarea></label>
    <div class="controls">${btn('close',t('cancel'))}<button class="primary" type="submit">${t('publishSet')}</button></div></form>`);
  }else if(f.id==='confirmSet'){
   const data=await api('publication',{...pending,reason:values.reason});
   $('modal').close();toast(data.release);offset=0;await load();
  }else if(f.id==='assessment'){
   const checks=Object.fromEntries(Object.keys(criteria).map(k=>[k,values[k]==='on']));
   const {result}=await api('assessment',{...pending,checks,reason:values.reason,approve_pair:values.approval||null});
   $('modal').close();toast(values.approval?t('approved'):qState(result));
   if(qualityFilter&&qualityFilter!=='tracked'){selected=null;offset=0}
   await load();
  }else if(f.id==='probe'){
   probe=values;const data=await api('inspect',probe);
   if(f.isConnected&&Object.entries(values).every(([key,v])=>f.elements[key].value===v)){
    $('results').innerHTML=results(data);
   }
  }else if(f.id==='decision'){await submitDecision(f)}
 }catch(err){report(err)}finally{if(button)button.disabled=false}
});
$('menu').innerHTML=icon('menu');$('refresh').innerHTML=icon('refresh');
$('menu').onclick=()=>toggleMenu(true);$('veil').onclick=()=>toggleMenu(false);
$('refresh').onclick=()=>load().catch(report);
document.addEventListener('keydown',ev=>{
 if(ev.key==='Escape'&&!$('veil').hidden){toggleMenu(false);$('menu').focus()}
});
load().catch(err=>{signedOut();if(err.message!==t('expired'))report(err)});
