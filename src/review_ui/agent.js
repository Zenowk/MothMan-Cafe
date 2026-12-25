/* One composer per thread. Only the server's one-use preview receipt can authorize a send. */
(() => {
  'use strict';
  const panel = el('agent-panel');
  const modal = matchMedia('(max-width: 66em)');
  const apiCall = (action,body) => api('/api/workspace/'+action,body);
  const button = (name,title,kind='') => `<button type="button" class="btn ${kind}" data-agent="${name}">${esc(title)}</button>`;
  const options = (list,id) => list.map(([value,title])=>`<option value="${esc(value)}" ${value===id?'selected':''}>${esc(title)}</option>`).join('');
  const checks = (list,checked) => list.map(x=>`<label class="check-label"><input type="checkbox" name="protected" value="${x}" ${checked.includes(x)?'checked':''}>${x}</label>`).join('');
  const refs = {cue:'C',note:'N',range:'R',pin:'P',image:'F',audio:'A',video:'V',text:'T'};
  const labels = {pitch:'Idea field',card:'Idea card',retake:'Timecoded note',voice:'Voice direction',cue:'Cue'};
  const scopeForStage = () => S.tab==='creator' ? {episode:'',pitch:S.pc.draftPitch?.id||''} :
    {episode:Studio.episode()?.unregistered?'':S.id||'',pitch:''};
  const keyFor = scope => JSON.stringify([scope.episode,scope.pitch]);
  const draftOf = w => w.thread.draft;
  const payload = w => ({...w.scope,thread:w.thread.id,version:w.thread.version});
  let active, generation=0, profileGeneration=0, resizing=false, lastFocus;

  function status(message,failed=false){
    const line=el('agent-status');
    if(!line)return;
    line.textContent=message;
    line.className=failed?'agent-status issue error':'agent-status muted';
  }
  function fail(w,error){
    if(w!==active)return;
    status(error.message,true);
    if(el('agent-status'))el('agent-status').scrollIntoView({block:'nearest'});
  }
  function resize(){
    if(!panel.open||panel.matches(':modal')===modal.matches)return;
    resizing=true;
    const focus=document.activeElement;
    panel.close();
    modal.matches?panel.showModal():panel.show();
    if(panel.contains(focus))focus.focus({preventScroll:true});
    resizing=false;
  }
  function show(){
    if(!panel.open){
      lastFocus=document.activeElement;
      modal.matches?panel.showModal():panel.show();
    }
    el('agent-button').setAttribute('aria-expanded','true');
  }
  panel.onclose=()=>{
    if(resizing||panel.open)return;
    el('agent-button').setAttribute('aria-expanded','false');
    if(active){clearTimeout(active.timer);clearTimeout(active.watch);flush(active).catch(e=>fail(active,e));}
    if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true});
  };
  document.addEventListener('keydown',e=>{
    if(panel.open && !panel.matches(':modal') && !document.querySelector('dialog:modal') && e.key==='Escape')panel.close();
  });
  function stageChanged(){
    if(!panel.open||!active||S.tab==='skills')return;
    if(active.stage!==S.tab||active.stageKey!==keyFor(scopeForStage())) {
      if(active.scope.episode && active.scope.episode===S.id){active.stage=S.tab;return;}
      open();
    }
  }
  function invalidate(w){
    w.preview=null;
    w.sequence++;
    if(w!==active)return;
    if(el('confirm-send'))el('confirm-send').hidden=true;
    for(const id of ['copy-request','run-request','import-reply'])if(el(id))el(id).disabled=true;
    if(el('preview-text'))el('preview-text').value='';
    if(el('preview-meta'))el('preview-meta').textContent='';
    if(el('attachment-links'))el('attachment-links').replaceChildren();
  }
  function changed(w,immediate=false){
    invalidate(w);
    w.dirty=true;
    if(w!==active)return;
    const state=el('thread-state');
    if(state)state.textContent='Saving locally...';
    clearTimeout(w.timer);
    w.timer=setTimeout(()=>preview(w),immediate?0:280);
  }
  async function flush(w){
    while(w.saving||w.dirty){
      if(w.saving){await w.saving;continue;}
      w.dirty=false;
      const draft=draftOf(w);
      w.saving=apiCall('save',{...payload(w),draft}).then(data=>{
        w.thread.version=data.thread.version;
        if(active===w && !w.dirty && el('thread-state'))el('thread-state').textContent='Draft saved locally';
      }).catch(e=>{w.dirty=true;throw e;}).finally(()=>{w.saving=null;});
      await w.saving;
    }
  }
  async function preview(w){
    if(w!==active)return;
    clearTimeout(w.timer);
    const stamp=++w.sequence;
    try{
      await flush(w);
      if(w!==active||w.busy||w.running||stamp!==w.sequence)return;
      if(!draftOf(w).request.trim()){
        status('Describe one change or ask a question. Nothing leaves this machine on preview.');return;
      }
      const plan=await apiCall('preview',payload(w));
      if(w!==active||stamp!==w.sequence)return;
      w.preview=plan;
      Skills.context(plan.values);
      el('preview-text').value=plan.prompt;
      const bytes=plan.manifest.reduce((n,m)=>n+(m.size||0),0);
      const cfg=plan.settings,p=plan.profile;
      const route=p?`${p.name} / ${p.model} · ${p.format} · ${p.destination}`:'Offline · Manual handoff';
      const restrictions=plan.blocked||`Up to ${cfg.calls} call(s), ${Math.floor(cfg.tokens/cfg.calls)} output tokens each.`;
      el('preview-meta').textContent=`${route}\n${plan.prompt.length.toLocaleString()} characters · ${plan.manifest.length} references · ${fmtBytes(bytes)} · tools: ${plan.tools.join(', ')||'none'}\n${restrictions}`;
      el('attachment-links').innerHTML=plan.manifest.map((m,i)=>{
        if(!['image','audio','video'].includes(m.kind))return '';
        const asset=draftOf(w).items[i];
        return `<a download="${esc(m.ref)}" href="${Media.asset(asset)}">Download [${esc(m.ref)}]</a>`;
      }).join('');
      cost(w);
      el('copy-request').disabled=false;
      el('import-reply').disabled=false;
      el('run-request').disabled=!!plan.blocked;
      status('Preview current. Only the text and listed attachments below will be sent.');
    }catch(e){if(active===w && stamp===w.sequence){invalidate(w);status(e.message,true);}}
  }
  function cost(w){
    if(!w.preview)return;
    const rate=el('rate').value, output=el('estimated-cost'), p=w.preview;
    const input=Math.ceil(p.prompt.length/4)*p.settings.calls;
    output.textContent=`Estimated text input: ~${input.toLocaleString()} tokens. `+
      (rate!==''&&Number(rate)>=0?`Estimated text cost: $${((input+p.settings.tokens)*Number(rate)/1e6).toFixed(4)} at your blended rate. `:'Estimated cost unavailable without a rate. ')+
      'Excludes media and provider-specific charges. Reported usage appears on each reply.';
  }
  function available(w){
    const stages=w.scope.episode?['voice','script','dailies']:w.scope.pitch?['pitch']:['brainstorm'];
    return Skills.supported().filter(s=>stages.includes(s.stage));
  }
  function chooseSkill(w,id){
    const d=draftOf(w), s=available(w).find(s=>s.id===id);
    if(!s)throw new Error('Choose an enabled skill for this stage.');
    if(d.skill!==id){d.skill=s.id;d.settings={...s.defaults};}
  }
  async function open(arg={}){
    const token=++generation;
    const scope=arg.scope||scopeForStage();
    const stageKey=keyFor(scopeForStage());
    const initial=arg.skill || (scope.episode?S.tab==='scripts'?'script-review':'targeted-retake':scope.pitch?'pitch-revision':'media-researcher');
    try{
      if(active)await flush(active);
      if(token!==generation)return;
      const [data,profiles]=await Promise.all([apiCall(arg.newThread?'new':'open',{...scope,thread:arg.thread,skill:initial}),Connections.profiles()]);
      if(token!==generation)return;
      const w={...data,scope,profiles:profiles.filter(p=>p.purpose==='agent'),stage:S.tab,stageKey,sequence:0};
      active=w;
      const d=draftOf(w);
      if(arg.skill && (!d.items.length || !d.request || arg.intro))chooseSkill(w,arg.skill);
      if(arg.items)d.items.push(...arg.items);
      for(const name of ['intro','request','context','locks'])if(name in arg)d[name]=arg[name];
      if(!available(w).some(s=>s.id===d.skill) && available(w).length)chooseSkill(w,available(w)[0].id);
      w.dirty=!!(arg.items||arg.intro||arg.skill);
      show();render(w);
      if(w.running)watchRun(w);
      panel.scrollTop=0;
      el('request').focus({preventScroll:true});
    }catch(e){if(token===generation){if(panel.open)status(e.message,true);else toast(e.message,true);}}
  }
  function watchRun(w){
    const thread=w.thread.id;
    const current=()=>w===active && panel.open && w.thread.id===thread && w.running;
    w.watch=setTimeout(async()=>{
      if(!current())return;
      try{
        const result=await apiCall('progress',payload(w));
        if(!current())return;
        if(result.running || w.saving || w.busy)return watchRun(w);
        w.running=false;
        el('progress').hidden=true;
        if(!w.dirty && result.thread.version!==w.thread.version){
          Object.assign(w,result);render(w,true);
        }else{
          await preview(w);
          if(w===active)status('Run ended without a new reply. Review the request before retrying.');
        }
      }catch(e){if(current())fail(w,e);}
    },500);
  }
  async function mutate(w,action,fields={}){
    if(w.busy||w!==active)return;
    w.busy=true;
    clearTimeout(w.timer);
    try{
      await flush(w);
      if(w!==active)return;
      const data=await apiCall(action,{...payload(w),...fields});
      if(w!==active)return;
      Object.assign(w,data);
      w.busy=false;
      if(['apply','undo'].includes(action)){
        if(w.scope.pitch)S.pc.draftPitch=null;
        await load(true);
        if(w.scope.pitch){
          const card=S.pitches.find(c=>c.id===w.scope.pitch);
          if(card)selectPitch(card.id);
        }
      }
      if(active===w){render(w,action==='apply'||action==='reject'||action==='undo'||action==='tool');
        if(action==='restore'||action==='branch')el('request').focus();}
    }catch(e){fail(w,e);}finally{w.busy=false;}
  }
  function providerFields(w){
    const d=draftOf(w);
    const p=w.profiles.find(p=>p.id===d.profile);
    if(!p)d.profile='';
    if(!p?.controls.includes('temperature'))d.temperature=null;
    el('agent-profile').innerHTML=options([['','Offline · Copy only'],...w.profiles.map(p=>[p.id,`${p.name} / ${p.model} (${p.state})`])],d.profile);
    el('sampling').hidden=!p?.controls.includes('temperature');
    el('sampling-value').value=d.temperature??'';
    el('model-state').textContent=p?`${p.format} · ${p.destination} · ${p.media.join(', ')||'text only'}`:'No key needed. Attach files manually when copying.';
  }
  function tray(w){
    const d=draftOf(w);
    Media.tray(el('agent-tray'),w.scope.episode,d.items,items=>{
      if(w!==active || draftOf(w)!==d)return;
      d.items=items;
      tray(w);changed(w);
    });
    const counts={};
    const ids=d.items.map(m=>{
      const k=m.kind;counts[k]=(counts[k]||0)+1;
      return refs[k]+counts[k];
    });
    el('insert-refs').innerHTML=ids.map((r,i)=>`<button type="button" class="chip" title="${esc(d.items[i].label)}" data-ref="${r}">@${r}</button>`).join('');
    const tools=Skills.byId(d.skill)?.tools||[];
    el('local-tools').innerHTML=d.items.map((m,i)=>{
      const permitted=m.track==='upload'?[]:m.kind==='cue'?['check','transcript']:m.kind==='range'?['frame','transcript']:m.kind==='pin'?['frame']:[];
      return permitted.filter(t=>tools.includes(t)).map(t=>`<button type="button" class="btn" data-tool="${t}" data-target="${ids[i]}">${t} · ${ids[i]}</button>`).join('');
    }).join('');
  }
  function changes(t,p,i,readOnly=false){
    const pending=t.status==='proposed'&&!readOnly;
    return `<section class="choice flow" data-option="${i}"><h3>${esc(p.title)}</h3>
      <dl class="facts">${Object.entries(p).filter(([k])=>!['title','changes'].includes(k)).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      ${p.changes.map((c,j)=>`<div class="flow change"><label class="check-label">
        ${pending?`<input type="checkbox" name="apply-change" value="${j}">`:''}
        ${esc(labels[c.type])}: ${esc(c.target)} ${c.type==='retake'?` · ${fmtSec(c.start)} to ${fmtSec(c.end)}`:''}
        ${t.status==='applied'&&t.applied?.option===i&&t.applied.checked.includes(j)?' · Saved':''}</label>
        ${c.before?`<del>${esc(c.before)}</del>`:'<span class="muted">New entry. Source stays unchanged.</span>'}<ins>${esc(c.after)}</ins></div>`).join('')}
      ${readOnly?'':`<div class="actions">${pending?`<button type="button" class="btn primary" data-agent="apply" disabled>Apply checked</button>`:''}
      ${button('focus','Revise this option')}</div>`}</section>`;
  }
  function history(w,reveal){
    const {thread:t}=w;
    const choices=[];
    el('turns').innerHTML=t.turns.map((turn,i)=>{
      const used=turn.usage?.filter(x=>Object.keys(x).length)||[];
      const usage=turn.attempts?` · ${turn.attempts} call(s) · ${used.length?'Reported: '+used.map(x=>JSON.stringify(x)).join(', '):'Usage not reported'}`:'';
      const proposals=turn.proposals||[];
      proposals.forEach((p,k)=>choices.push([`${i}:${k}`,`${i+1}. ${p.title}`]));
      return `<details class="turn" data-turn="${i}" ${i===t.turns.length-1?'open':''}>
        <summary>${i+1}. ${esc(turn.input.request.slice(0,75))} · ${esc(turn.status)}</summary>
        <div class="flow"><div class="muted">${esc(turn.model)} · ${esc(turn.at+usage)}</div>
        ${turn.batch?`<pre>${esc(JSON.stringify({brief:turn.batch.brief,hooks:turn.batch.hooks,sounds:turn.batch.sounds,research:turn.batch.research},null,2))}</pre>`:''}
        ${turn.answer||turn.question?`<p class="review-text">${esc(turn.answer||turn.question)}</p>`:''}
        ${turn.tool?`<p>Requested ${esc(turn.tool)} on ${esc(turn.target)}. Review the selection and run it under Local tools if appropriate.</p>`:''}
        ${proposals.map((p,i)=>changes(turn,p,i)).join('')}
        <div class="actions">${button('follow','Follow up')}${button('restore','Restore request')}${button('branch','Branch here')}
          ${turn.status==='proposed'?button('reject','Reject','ghost-bad'):''}
          ${turn.status==='applied'?button('undo','Undo apply','warn'):''}</div>
        <label class="check-label"><input type="checkbox" data-pin="${i}" ${t.draft.pinned.includes(turn.id)?'checked':''}>Pin this exchange as context</label></div></details>`;
    }).join('');
    el('turn-count').textContent=t.turns.length;
    el('compare-controls').hidden=choices.length<2;
    if(choices.length>=2){
      el('choice-a').innerHTML=options(choices,choices.at(-2)[0]);
      el('choice-b').innerHTML=options(choices,choices.at(-1)[0]);
    }
    el('events').innerHTML=t.events.map((e,i)=>`<div><strong>${esc(e.tool)} · ${esc(e.target)}</strong> ${esc(e.result)} ${button('pin-result-'+i,'Use result')}</div>`).join('');
    if(reveal){
      const target=el('turns').lastElementChild||el('events');
      requestAnimationFrame(()=>target.scrollIntoView({block:'start'}));
    }
  }
  function compare(w){
    const ids=[el('choice-a').value,el('choice-b').value];
    if(ids[0]===ids[1])return status('Choose two different proposals.',true);
    const dialog=document.createElement('dialog');
    dialog.className='comparison-dialog';
    dialog.innerHTML=`<div class="dialog-body flow"><div class="row"><h2>Compare proposals</h2><button class="btn">Close</button></div>
      <div class="comparison">${ids.map(key=>{
        const [i,j]=key.split(':').map(Number),t=w.thread.turns[i];
        const stills=t.input.items.filter(m=>m.kind==='image').map((m,k)=>{
          const caption=`[F${k+1}] ${m.label} · ${m.variant}${m.timestamp!=null?' · '+fmtSec(m.timestamp):''}`;
          return `<figure><img src="${Media.asset(m)}" alt="${esc(caption)}"><figcaption>${esc(caption)}</figcaption></figure>`;
        }).join('');
        return `<div class="flow">${stills}${changes(t,t.proposals[j],j,true)}</div>`;
      }).join('')}</div><p class="muted">Close to check individual changes. No media or approvals will be changed.</p></div>`;
    for(const img of dialog.querySelectorAll('img'))img.onerror=()=>img.replaceWith('Reference unavailable. Check the source cut.');
    document.body.append(dialog);dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.onclose=()=>dialog.remove();dialog.showModal();
  }
  function render(w,reveal=false){
    const d=draftOf(w), skill=Skills.byId(d.skill), t=w.thread;
    const name=w.scope.episode?S.data.episodes.find(e=>e.id===w.scope.episode)?.title:
      w.scope.pitch?S.pitches.find(p=>p.id===w.scope.pitch)?.title:'New brainstorm';
    const focus=d.focus?t.turns.find(x=>x.id===d.focus.turn)?.proposals[d.focus.option]:null;
    panel.innerHTML=`<div class="panel-head"><div><h2 id="agent-heading">Agent</h2><div class="muted">${esc(name||'Workspace')}</div></div>
      <div class="actions">${button('settings','Settings','ghost')}${button('close','Close')}</div></div>
      <div class="agent-content flow">
        <section class="flow">
          <div class="row"><label class="control-label">Thread<select id="thread-picker">${options(w.threads.map(x=>[x.id,x.name]),t.id)}</select></label>${button('new','New thread')}</div>
          <details><summary>Manage thread</summary><div class="flow"><label>Name<input type="text" maxlength="100" id="thread-name" value="${esc(t.name)}"></label>
            <div class="actions">${button('rename','Rename')}${button('delete','Delete thread','ghost-bad')}</div></div></details>
          <div class="form-grid"><label>Skill<select id="agent-skill">${options(available(w).map(s=>[s.id,s.name]),d.skill)}</select></label>
          <label>Mode<select id="agent-mode">${options([['ask','Ask (read only)'],['propose','Propose'],['revise','Revise Selection']],d.mode)}</select></label></div>
          <p class="muted" id="agent-purpose">${esc(skill?.purpose||'Enable a preset in Skills.')}</p>
          ${focus?`<div class="row"><div>Revising: ${esc(focus.title)}</div>${button('clear-focus','Clear')}</div>`:''}
          <label>What should change?<textarea rows="3" id="request" placeholder="Describe the result. Use / for skills and @ for selections.">${esc(d.request)}</textarea></label>
          <div id="slash-choices" class="actions" hidden></div><div id="insert-refs" class="actions"></div>
          <label>What must stay fixed?<textarea rows="2" id="locks" placeholder="Preserve timing, camera or exact words...">${esc(d.locks)}</textarea></label>
          <div class="check-list">${checks(w.scope.pitch?['title','genre','hook','one_sentence_rule','beats','twist','notes']:['dialogue','music','voice','visuals'],d.protected)}</div>
          <details><summary>Direction and budget</summary><div class="flow" id="agent-settings">${Skills.settings(d.settings)}</div></details>
          <details ${d.context||d.pinned.length?'open':''}><summary>Pinned context · ${d.pinned.length} exchanges</summary><div class="flow">
            <label>Decisions to include<textarea id="context" rows="3">${esc(d.context)}</textarea></label>
            <p class="muted">Only these decisions, pinned exchanges and explicitly selected references go into this request.</p></div></details>
        </section>
        <section class="flow"><h3>Attachments</h3><div id="agent-tray"></div>
          <details ${t.events.length?'open':''}><summary>Local tools</summary><div class="flow">
            <p class="muted">Choose a cue, range or pin first. A model request never starts a tool.</p>
            <div class="actions" id="local-tools"></div><div class="flow" id="events"></div></div></details>
        </section>
        <section class="flow">
          <label>Agent profile<select id="agent-profile"></select></label><p class="muted" id="model-state"></p>
          <label id="sampling" hidden>Temperature (model default if blank)<input type="number" min="0" max="2" step="0.1" id="sampling-value"></label>
          <div class="row"><h3>Exact prompt</h3><span class="muted" id="thread-state">Private thread</span></div>
          <div role="status" id="agent-status" aria-atomic="true"></div>
          <div class="muted review-text" id="preview-meta"></div>
          <textarea id="preview-text" class="prompt-out" aria-label="Exact prompt" readonly rows="10"></textarea>
          <div class="actions" id="attachment-links"></div>
          <details><summary>Cost estimate</summary><div class="flow"><label>Estimated $ per million text tokens<input id="rate" type="number" min="0" step="any"></label>
          <div class="muted" id="estimated-cost"></div></div></details>
          <div class="actions"><button class="btn primary" id="copy-request" disabled>Copy with manifest</button>
            <button class="btn" id="run-request" disabled>Review and run</button>${button('retry','Retry preview')}</div>
          <div class="send-confirm flow" id="confirm-send" hidden><div class="review-text" id="confirm-details"></div>
            <label class="check-label"><input type="checkbox" id="consent">I reviewed the text, media and destination. This may incur charges.</label>
            <div class="actions"><button class="btn primary" disabled id="send">Send now</button>${button('cancel','Cancel')}</div></div>
          <div id="progress" class="actions" ${w.running?'':'hidden'}><span>Waiting for model response...</span>${button('stop','Stop','warn')}</div>
          <details id="manual-import"><summary>Review a copied reply offline</summary><div class="flow">
            <label>Response JSON<textarea id="paste-response" rows="6" spellcheck="false"></textarea></label>
            <button class="btn" id="import-reply" disabled>Validate and compare</button>
            <span class="muted">Paste a complete reply matching the schema in the preview. No network request.</span></div></details>
        </section>
        <section class="flow"><h3>History · <span id="turn-count"></span></h3>
          <div class="flow" id="compare-controls" hidden><div class="form-grid"><label>Version A<select id="choice-a"></select></label><label>Version B<select id="choice-b"></select></label></div>
          ${button('compare','Compare versions')}</div>
          <div class="flow" id="turns"></div></section>
      </div>`;
    providerFields(w);tray(w);history(w,reveal);
    el('thread-picker').onchange=e=>open({scope:w.scope,thread:e.target.value});
    el('copy-request').onclick=()=>{if(w.preview)copyText(w.preview.prompt,'Copied exact prompt and attachment manifest');};
    el('run-request').onclick=()=>{
      const p=w.preview;if(!p||p.blocked)return;
      el('consent').checked=false;el('send').disabled=true;
      el('confirm-details').textContent=`${p.profile.model} · ${p.profile.format}\n${p.profile.destination}\n${p.manifest.map(m=>`[${m.ref}] ${m.label}`).join(', ')||'Text only'}\n`+
        (p.settings.calls===2?'Allow one repair with this same request if the first answer is malformed.':'One request only.');
      el('confirm-send').hidden=false;el('consent').focus();
    };
    el('consent').onchange=e=>el('send').disabled=!e.target.checked;
    el('send').onclick=()=>{if(el('consent').checked)submit(w,'run');};
    el('import-reply').onclick=()=>submit(w,'import');
    invalidate(w);preview(w);
  }
  async function submit(w,action){
    if(w!==active||w.busy||!w.preview)return;
    const running=action==='run';
    const data={...payload(w),ticket:w.preview.ticket,...(running?{confirmed:true}:{response:el('paste-response').value})};
    w.busy=true;w.running=running;
    w.preview=null;
    for(const id of ['send','copy-request','run-request','import-reply'])el(id).disabled=true;
    el('confirm-send').hidden=true;
    el('progress').hidden=!running;
    status(running?'Waiting for the selected model...':'Validating reply locally...');
    try{
      const reply=await apiCall(action,data);
      if(w!==active)return;
      if(w.dirty||w.saving||w.thread.version!==data.version){status('The request changed. Reopen the thread to review the earlier reply.');return;}
      Object.assign(w,reply);w.busy=false;render(w,true);
    }catch(e){
      if(w===active){
        w.busy=w.running=false;await preview(w);fail(w,e);
        if(!running)el('manual-import').open=true;
      }
    }finally{
      w.busy=w.running=false;
      if(w===active)el('progress').hidden=true;
    }
  }
  panel.addEventListener('input',e=>{
    const w=active;if(!w)return;
    const d=draftOf(w), input=e.target;
    if(input.id==='request'){
      d.request=input.value;
      const match=input.value.match(/(?:^|\s)\/([\w-]*)$/);
      el('slash-choices').hidden=!match;
      if(match)el('slash-choices').innerHTML=available(w).filter(s=>s.id.startsWith(match[1])).map(s=>`<button type="button" class="btn" data-shortcut="${esc(s.id)}">/${esc(s.id)}</button>`).join('');
    }else if(input.id==='context'||input.id==='locks')d[input.id]=input.value;
    else if(input.name==='protected')d.protected=Array.from(panel.querySelectorAll('input[name=protected]:checked'),n=>n.value);
    else if(input.closest('#agent-settings'))d.settings=Skills.readSettings(el('agent-settings'));
    else if(input.id==='agent-mode')d.mode=input.value;
    else if(input.id==='agent-skill'){
      chooseSkill(w,input.value);el('agent-settings').innerHTML=Skills.settings(d.settings);
      el('agent-purpose').textContent=Skills.byId(d.skill).purpose;tray(w);
    }else if(input.id==='agent-profile'){
      d.profile=input.value;d.temperature=null;providerFields(w);
    }else if(input.id==='sampling-value')d.temperature=input.value===''?null:input.valueAsNumber;
    else if(input.hasAttribute('data-pin')){
      const id=w.thread.turns[Number(input.dataset.pin)].id;
      d.pinned=input.checked?[...new Set([...d.pinned,id])]:d.pinned.filter(x=>x!==id);
      el('context').closest('details').querySelector('summary').textContent=`Pinned context · ${d.pinned.length} exchanges`;
    }else if(input.name==='apply-change'){
      const choice=input.closest('.choice');choice.querySelector('[data-agent=apply]').disabled=!choice.querySelector(':checked');return;
    }else if(input.id==='rate'){cost(w);return;}else return;
    changed(w);
  });
  panel.addEventListener('click',async e=>{
    const w=active;if(!w)return;
    const b=e.target.closest('button');if(!b)return;
    const d=draftOf(w), action=b.dataset.agent, node=b.closest('[data-turn]');
    const turn=node?w.thread.turns[Number(node.dataset.turn)]:null;
    if(b.dataset.ref){
      const input=el('request');
      const pos=input.selectionStart, prefix=input.value.slice(0,pos).endsWith('@')?'':'@';
      input.setRangeText(prefix+b.dataset.ref+' ',pos,input.selectionEnd,'end');input.focus();d.request=input.value;changed(w);return;
    }
    if(b.dataset.shortcut){
      d.request=d.request.replace(/\/[\w-]*$/,'');chooseSkill(w,b.dataset.shortcut);w.dirty=true;render(w);el('request').focus();return;
    }
    if(b.dataset.tool){await mutate(w,'tool',{tool:b.dataset.tool,target:b.dataset.target});return;}
    if(!action)return;
    if(action==='close')return panel.close();
    if(action==='settings')return Studio.showSettings();
    if(action==='stop'){
      try{await apiCall('stop',payload(w));status('Stop requested. Late replies will be discarded.');}
      catch(err){fail(w,err);}return;
    }
    if(action==='new')return open({scope:w.scope,newThread:true,skill:d.skill});
    if(action==='delete'){
      if(confirm('Delete this private thread and its history? Saved changes and media are not deleted.'))await mutate(w,'delete');return;
    }
    if(action==='rename')return mutate(w,'rename',{name:el('thread-name').value});
    if(action==='retry'){invalidate(w);await preview(w);if(w.preview)el('preview-text').focus();return;}
    if(action==='cancel'){el('confirm-send').hidden=true;return;}
    if(action==='compare')return compare(w);
    if(action.startsWith('pin-result-')){
      const item=w.thread.events[Number(action.slice(11))];
      d.context=(d.context+'\n'+item.result).trim();el('context').value=d.context;el('context').closest('details').open=true;changed(w);return;
    }
    if(['apply','undo','restore','branch','reject'].includes(action)){
      const data={turn:turn.id};
      if(action==='apply'){
        const choice=b.closest('[data-option]');data.option=Number(choice.dataset.option);
        data.checked=Array.from(choice.querySelectorAll('input:checked'),n=>Number(n.value));
      }
      await mutate(w,action,data);return;
    }
    if(action==='follow'||action==='focus'||action==='clear-focus'){
      if(action==='focus'){
        d.focus={turn:turn.id,option:Number(b.closest('[data-option]').dataset.option)};
        d.settings.depth='studio';d.request='';
      }else if(action==='follow'){
        d.pinned=[...new Set([...d.pinned,turn.id])];d.request='';d.focus=null;
      }else{d.focus=null;d.settings.depth='quick';}
      w.dirty=true;render(w);el('request').focus();
    }
  });
  document.addEventListener('profileschanged',async()=>{
    const w=active;if(!w)return;
    const id=++profileGeneration;invalidate(w);
    try{
      const profiles=await Connections.profiles();
      if(w!==active||id!==profileGeneration)return;
      w.profiles=profiles.filter(p=>p.purpose==='agent');draftOf(w).temperature=null;providerFields(w);changed(w);
    }catch(e){fail(w,e);}
  });
  document.addEventListener('skillschanged',()=>{if(active&&panel.open)open({scope:active.scope});});
  window.Agent={open,stageChanged,resize};
})();
