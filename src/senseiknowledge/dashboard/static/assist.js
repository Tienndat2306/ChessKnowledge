'use strict';
function advicePanel(a,canCopy=false){
 if(!a)return '';
 const level={standard:'reviewStandard',watch:'reviewWatch',check:'reviewCheck',blocked:'reviewBlocked'}[a.level];
 const flags=a.flags.map(k=>t(k));
 const facts=[];
 if(a.line)facts.push([t('verifiedLine'),a.line],[t('legalReplies'),a.replies]);
 if(a.mates?.length)facts.push([t('mateOptions'),a.mates.join(', ')]);
 if(a.squares?.length)facts.push([t('differentSquares'),a.squares.join(', ')]);
 if(a.ranks)facts.push(['E5 · EN → VI / VI → EN',a.ranks.join(' / ')]);
 if(a.engine)facts.push([a.engine.name+' · '+t('savedAnalysis'),t('differentMoves',a.engine.differences)+' / '+a.engine.moves]);
 const draft=a.note?.[ui]||(a.line?`${t('verifiedLine')} · ${a.line}. ${flags[0]||t('compareReason')}`:'');
 return `<aside class="screening ${e(a.level)}">
  <div class="line"><b>${t('screening')}</b><strong>${t(level)}</strong></div>
  ${facts.length?details(facts):''}
  ${flags.length?`<ul>${flags.map(f=>'<li>'+e(f)+'</li>').join('')}</ul>`:''}
  ${draft?`<small>${a.note?t('aiDraft'):t('machineDraft')}</small><p class="draft-note">${e(draft)}</p>`:''}
  ${canCopy&&draft&&draft.length<=500?btn('useAdvice',t('insertDraft')):''}
  <small>${t('adviceOnly')}</small></aside>`;
}
function reviewTools(r){
 if(!r.payload||!r.eligible||r.status==='withdrawn')return '';
 const similarity=r.embedding?btn('assist',t('similarity'),'inspect','','similarity'):'';
 const engine=r.moves_san?btn('assist',t('engine'),'board','','engine'):'';
 return similarity||engine?`<div class="tools review-tools">${similarity}${engine}</div>`:'';
}
function translationTools(){
 if(!lesson.eligible)return '';
 return `<div class="translation-help">
  <label class="tick"><input type="checkbox" id="translatePermission">${t('translationConsent')}</label>
  ${btn('assist',t('machine_translation'),'book','','machine_translation')}
  <div id="suggestion" aria-live="polite"></div></div>`;
}
function comparisonResult(result){
 return `<p>${t('similarityHint')}</p>
  ${details([[t('checkedCount'),result.checked],['E5',result.model]])}
  ${result.matches.map(m=>`${m.conflict?`<p class="danger">${icon('alert')} ${t('reviewConflict')}</p>`:''}
    ${btn('open',m.title+' · '+m.score.toFixed(3),'file','version',ref(m))}`).join('')||empty(t('noMatch'))}`;
}
function engineResult(result){
 return `<p>${t('engineHint')}</p>${details([['Stockfish',result.model],
  [t('bestMove'),result.best+' · '+result.best_score],[t('playedMove'),result.played+' · '+result.played_score],
  [t('depth'),result.depth],[t('variation'),result.variation]])}`;
}
async function requestAssistance(button,action){
 const current=lesson, translating=action==='machine_translation';
 const consent=translating&&$('translatePermission').checked;
 if(translating&&!consent)throw Error(t('translation_permission'));
 if(!translating)modal(t(action),'<div id="analysisResult" role="status"></div>');
 const output=$(translating?'suggestion':'analysisResult');
 output.textContent=t('loading');
 button.disabled=true;
 $('dialogError').textContent='';
 try{
  const result=await api('assist',{action,consent,document_id:current.document_id,revision:current.revision});
  if(!output.isConnected||!$('modal').open||current!==lesson)return;
  if(!translating){
   output.innerHTML=action==='engine'?engineResult(result):comparisonResult(result);
   return;
  }
  output.innerHTML=`<p class="warn">${t('translationWarning')}</p><b>${e(result.title)}</b>
    <p class="body">${e(result.text)}</p><button type="button" class="apply-draft">${t('applyTranslation')}</button>`;
  output.querySelector('button').onclick=()=>{
   if(!$('translatePermission').checked)$('dialogError').textContent=t('translation_permission');
   else{
    const form=$('decision').elements;
    form.title.value=result.title;
    form.text.value=result.text;
    form.title.focus();
    output.replaceChildren();
   }
  };
 }catch(err){
  if(output.isConnected){output.replaceChildren();report(err)}
 }finally{button.disabled=false}
}
