'use strict';
// State stays in this tab. Switching UI language does not change the document language.
let intake, pollIntake;
function clearIntake(batch=''){
 clearTimeout(pollIntake);
 intake={batch,mode:'file',format:'html',language:ui,topic:'opening',difficulty:'beginner',
         domain:'chess',source_id:'src-'+crypto.randomUUID().slice(0,12),
         concept_id:'lesson.'+crypto.randomUUID().slice(0,12)};
}
function inputFormat(s){
 return s.mode==='web'?s.format:s.file?.name.split('.').pop().toLowerCase();
}
function hasProfile(s){
 const format=inputFormat(s);
 return ['html','pdf','doc','docx','txt','png','jpg','jpeg','tif','tiff'].includes(format)||(format==='md'&&!s.structured);
}
function intakeForm(s){
 const field=(key,name,attrs='required maxlength="300"')=>
  `<label>${t(key)}<input name="${name}" value="${e(s[name])}" ${attrs}></label>`;
 const check=(key,name,required=false)=>`<label class="tick"><input type="checkbox" name="${name}" ${s[name]?'checked':''} ${required?'required':''}>${t(key)}</label>`;
 const select=(key,name,opts)=>`<label>${t(key)}<select name="${name}">${options(opts,s[name])}</select></label>`;
 const codes=keys=>Object.fromEntries(keys.map(k=>[k,t(k)]));
 const id='required pattern="[a-z0-9][a-z0-9._\\-]*"';
 const web=s.mode==='web';
 const format=inputFormat(s);
 const optional=!web&&hasProfile(s)&&['md','html','pdf'].includes(format);
 const modes=[['file',t('localFile'),'file'],['web','URL','db']];
 return `<form id="intakeForm" class="intake-grid">
 <section class="panel import-card">
  <h2>${t('chooseInput')}</h2>
  <div class="modes">${modes.map(([key,title,g])=>`<button type="button" data-act="intake-mode" data-key="${key}" aria-pressed="${key===s.mode}">${icon(g)}${title}</button>`).join('')}</div>
  ${web?`<label>URL<input name="url" type="url" placeholder="https://…" value="${e(s.url)}" required maxlength="300"></label>
   ${select('format','format',{html:'HTML',pdf:'PDF',jsonl:'JSONL'})}
   <p class="${summary.web_import?'':'danger'}">${t(summary.web_import?'webHelp':'webOff')}</p>${check('consent','web_consent',true)}`:
   `<label class="drop">${icon('upload')}<b>${e(s.file?.name||t('chooseFile'))}</b>
    <small>${s.file?(s.file.size/1024).toFixed(1)+' KiB':t('formats')}</small>
    <input id="intakeFile" type="file" accept=".pdf,.md,.json,.html,.jsonl,.doc,.docx,.txt,.xls,.xlsx,.csv,.pgn,.jpeg,.jpg,.png,.tif,.tiff" aria-label="${t('chooseFile')}"></label>
   <small>${t('fileHelp')}</small>
   ${inputFormat(s)==='md'?check('structured','structured'):''}`}
  ${optional?check('normalize','normalize'):''}
  ${hasProfile(s)?`<h2>${t('lessonData')}</h2>
   ${!web&&(!optional||s.normalize)?check('inferMeta','infer_metadata')+(s.infer_metadata?`<small>${t('normalizeHint')}</small>`:''):''}
   ${field('title','title')}
   <div class="import-pair">
   ${select('language','language',codes(['en','vi']))}
   ${select('domain','domain',codes(['chess']))}
   ${select('topic','topic',{opening:t('topicOpening'),...codes(['middlegame','endgame','tactics','strategy','rules'])})}
   ${select('difficulty','difficulty',codes(['beginner','intermediate','advanced']))}</div>
   ${field('conceptId','concept_id',id+' maxlength="125"')}
   <small>${t('conceptHelp')}</small>`:format?`<p>${t(format==='pgn'?'pgnHint':['csv','xlsx','xls'].includes(format)?'sheetHint':'schemaHint')}</p>`:''}
 </section>
 <section class="panel import-card">
  <h2>${t('sourceRights')}</h2>
  ${field('sourceId','source_id',id+' maxlength="128"')}<small>${t('sourceHelp')}</small>
  <div class="import-pair">${field('owner','owner')}${field('attribution','attribution')}</div>
  ${field('permission','evidence',`required maxlength="300" placeholder="${t('rightsHint')}"`)}
  ${field('optionalExpiry','expires','type="datetime-local"')}
  ${check('keep','storage',true)}${check('cite','display')}
  ${format==='pgn'?'':check('allowVector','embedding')}
  <p id="policyHint">${t(s.display?'checkHint':'draftHint')}</p>
  <button class="primary" type="submit" ${web&&!summary.web_import?'disabled':''}>${icon('inspect')}${t('preview')}</button>
 </section></form>`;
}

async function selectFile(s,file){
 if(!file)return;
 if(!/^[^.].*\.(pdf|md|json|jsonl|html|docx?|txt|xlsx?|csv|pgn|jpe?g|png|tiff?)$/i.test(file.name))throw Error(t('invalid_filename'));
 s.file=file;
 s.structured=false;
 s.title=file.name.replace(/\.[^.]+$/,'');
 s.storage=s.display=s.embedding=false;
 const format=inputFormat(s);
 s.normalize=format==='pdf';
 s.infer_metadata=true;
 if(['md','json','jsonl'].includes(format)){
  const text=(await file.slice(0,262144).text()).replaceAll('\r\n','\n');
  if(s!==intake||s.file!==file)return;
  s.structured=format==='md'&&text.startsWith('---\n');
  const data=s.structured?text.slice(4).split('\n---\n')[0]:format==='jsonl'?text.split('\n')[0]:text;
  if(format!=='md'||s.structured){
   try{
    const id=JSON.parse(data)?.source_id;
    if(typeof id==='string')s.source_id=id;
   }catch{} // Server validates the complete input.
  }
 }
 renderIntake();
}
function bindIntake(s){
 const form=$('intakeForm');
 form.oninput=({target:f})=>{
  if(!f.name)return;
  s[f.name]=f.type==='checkbox'?f.checked:f.value;
  if(f.name==='url'){
   for(const key of ['web_consent','storage','display','embedding'])s[key]=form.elements[key].checked=false;
   $('policyHint').textContent=t('draftHint');
  }
  if(f.name==='display')$('policyHint').textContent=t(s.display?'checkHint':'draftHint');
 };
 form.onchange=({target:f})=>{
  if(f.type==='file')selectFile(s,f.files[0]).catch(report);
  if(['format','structured','normalize','infer_metadata'].includes(f.name))renderIntake();
 };
 const drop=form.querySelector('.drop');
 if(drop){
  drop.ondragover=ev=>{ev.preventDefault();drop.classList.add('over')};
  drop.ondragleave=()=>drop.classList.remove('over');
  drop.ondrop=ev=>{ev.preventDefault();drop.classList.remove('over');selectFile(s,ev.dataTransfer.files[0]).catch(report)};
 }
}

async function previewInput(form){
 const s=intake, web=s.mode==='web';
 if(!web&&!s.file){$('intakeFile').focus();throw Error(t('chooseFile'))}
 const data=Object.fromEntries(['source_id','owner','attribution','evidence'].map(k=>[k,form.elements[k].value.trim()]));
 Object.assign(data,{storage:!!s.storage,display:!!s.display,format:inputFormat(s),
   normalize:!web&&hasProfile(s)&&!!s.normalize,embedding:!!s.embedding,
   infer_metadata:s.infer_metadata!==false,
   expires:s.expires?new Date(s.expires).toISOString():null},web?{url:s.url,web_consent:!!s.web_consent}:{filename:s.file.name});
 if(hasProfile(s))data.profile=Object.fromEntries(['language','title','domain','concept_id','topic','difficulty'].map(k=>[k,form.elements[k].value.trim()]));
 await busyIntake(s,async()=>{
  const prepared=await api('intake/prepare',data);
  if(!web&&s.file.size>prepared.max_bytes){
   await api('intake/'+prepared.ticket+'/discard',{});
   throw Error(t('file_too_large'));
  }
  s.preview=web?prepared:await api('intake/'+prepared.ticket+'/upload',s.file);
 });
}
function previewCard(s){
 const p=s.preview;
 return `<div class="intake-grid"><section class="panel import-card">
  <h2>${t('preview')}</h2><p>${t('previewHint')}</p>
  ${p.total?`<strong>${t('recordCount')} · ${p.total}</strong>`:''}
  ${p.samples.map(v=>{
    const row=v.row?`<small>${t('row')} ${v.row}</small>`:'';
    if(v.kind==='reject')return row+`<b class="danger">${e(label(v.reason))}</b>`;
    if(v.kind==='game')return row+`<b>${e(v.moves)} · ${e(v.result)}</b>`;
    return row+`<article lang="${v.language}"><small>${v.language.toUpperCase()} · ${e(label(v.topic))} · v${v.revision}</small>
     <h2>${e(v.title)}</h2>${v.identical?`<b class="danger">${t('sameText')}</b>`:''}
     <p class="body">${e(v.text)}${v.length>v.text.length?'…':''}</p>
     <div class="tags">${tags([label(v.difficulty),...v.intents.map(label),...v.aliases])}</div></article>`;
  }).join('')}
 </section><section class="panel import-card">
  <h2>${t('sourceRights')}</h2>
  ${details([[t('sourceId'),p.source_id],[t('location'),p.locator],[t('fileSize'),p.size],
    [t('owner'),s.owner],[t('attribution'),s.attribution],[t('permission'),s.evidence],[t('expiry'),date(s.expires)],['SHA-256',p.sha]])}
  <p>${t(p.display?'checkHint':'draftHint')}</p>${p.embedding?`<small>${t('allowVector')}</small>`:''}
  ${p.duplicate?`<b class="danger">${t('duplicate_input')}</b>`:btn('intake-confirm',t('confirmImport'),'check','primary')}
  ${btn('intake-back',t('backInput'),'back')}
  ${btn('intake-new',t('cancel'))}
 </section></div>`;
}
function progressCard(job){
 const done=!job.running&&job.outcome==='complete', retired=job.stage==='retired';
 const {counts:c,checkpoint:cp}=job;
 const status=retired?'retired':job.running?'process':done?'complete':job.outcome||'interrupted';
 return `<div class="intake-grid"><section class="panel import-card" id="importProgress">
  <h2 role="status">${t(status)}</h2>
  <progress aria-label="${t('progress')}" max="${job.size_bytes}" value="${cp.offset}"></progress>
  ${details([[t('batch'),job.batch_id],[t('source'),job.source_id],[t('rows'),cp.row],[t('lessonCount'),c.lessons],
   [t('games'),c.games],[t('duplicate'),c.duplicates],[t('rejected'),c.rejected]])}
  ${job.rejects.slice(0,10).map(v=>`<p class="danger">${t('row')} ${v.row_no} · ${e(label(v.reason))}</p>`).join('')}
  ${job.scheduled?btn('nav',t('feeds'),'calendar','','feeds'):!job.running&&!retired&&!done?btn('intake-resume',t('resume'),'refresh','primary'):''}
  ${btn('nav',t('batches'),'layers','','batches')}
  ${btn('intake-new',t('newInput'),'upload',done?'primary':'')}
 </section>
 <section class="panel import-card" id="importLessons">
  <h2>${t('lessons')}</h2><p>${t(job.lessons.length?'reviewNext':job.running?'process':'noLessons')}</p>
  ${job.lessons.map(v=>btn('open',v.title+' · '+states[v.status],'file','version',ref(v))).join('')}
 </section></div>`;
}
async function pollProgress(s,id){
 const job=await api('intake/progress/'+s.batch);
 if(s!==intake||id!==sequence||page!=='intake')return;
 $('importArea').innerHTML=progressCard(job);
 if(job.running)pollIntake=setTimeout(()=>pollProgress(s,id).catch(report),1000);
}
function renderIntake(){
 if(page!=='intake'||!summary)return;
 if(!intake)clearIntake();
 const s=intake, step=s.batch?2:s.preview?1:0;
 clearTimeout(pollIntake);
 $('view').innerHTML=heading()+`<ol class="import-steps">${['source','preview','progress'].map((key,i)=>
  `<li ${i===step?'aria-current="step"':''}><b>${i+1}</b>${t(key)}</li>`).join('')}</ol>
  <div id="importArea">${s.busy||s.batch?`<p role="status">${t(s.busy?'autoPreview':'loading')}</p>`:s.preview?previewCard(s):intakeForm(s)}</div>`;
 if(s.busy)return;
 if(s.batch)pollProgress(s,sequence).catch(report);
 else if(!s.preview)bindIntake(s);
}
async function busyIntake(s,work){
 if(s.busy)return;
 s.busy=true;
 renderIntake();
 try{await work()}
 finally{
  s.busy=false;
  if(s===intake&&page==='intake'){renderIntake();window.scrollTo(0,0)}
 }
}
async function intakeAction(act,key){
 if(act==='intake-track'){
  $('modal').close();clearIntake(key);page='intake';offset=0;
  await load();window.scrollTo(0,0);return;
 }
 const s=intake;
 if(act==='intake-mode'){
  if(s.mode===key)return;
  s.mode=key;s.web_consent=s.storage=s.display=s.embedding=false;
  s.title=s.mode==='file'&&s.file?s.file.name.replace(/\.[^.]+$/,''):'';
  renderIntake();return;
 }
 if(act==='intake-new'&&!s.preview){clearIntake();renderIntake();window.scrollTo(0,0);return}
 await busyIntake(s,async()=>{
  if(act==='intake-resume'){await api('intake/'+s.batch+'/resume',{});return}
  const ticket=s.preview.ticket;
  s.preview=null;
  if(act==='intake-confirm'){
   const result=await api('intake/'+ticket+'/commit',{});
   s.batch=result.batch_id;s.file=null;
  }else{
   if(act==='intake-new'){clearIntake();renderIntake()}
   await api('intake/'+ticket+'/discard',{});
  }
 });
}
