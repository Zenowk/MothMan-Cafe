/* The queue, player and agent retain their own state. Navigation changes only the shell. */
(() => {
  'use strict';
  const groups = {
    Automated:{studio:'Automated Hub'},
    Create:{creator:'Prompt Creator',skills:'Skills'}, Review:{scripts:'Script Review',review:'Dailies Review'},
    Library:{ready:'Ready to Publish',published:'Published',scrapped:'Scrapped'}
  };
  const titles = Object.assign({}, ...Object.values(groups));
  const narrow = matchMedia('(max-width: 66em)');
  const nav = el('destinations'), navDock = el('nav-dock'), shell = document.querySelector('.shell');
  const rail = el('rail'), main = el('main'), settings = el('settings');
  const drawers = [el('nav-drawer'),el('queue-drawer')];
  const episode = () => S.data.episodes.find(ep => ep.id === S.id);
  const workspace = (action,fields={}) => api('/api/workspace/'+action,fields);
  const option = (value,label,current) => `<option value="${esc(value)}" ${value===current?'selected':''}>${esc(label)}</option>`;
  const error = e => toast(e.message,true);
  const stageEpisode = {};
  let collapsed = false, creatorId = 0, creatorTimer;

  function view() {
    const key = JSON.stringify([S.tab,S.id]);
    return S.views[key] ??= {fields:{},sec:0,cue:null,scroll:0};
  }
  function remember() {
    const saved = view(), video = el('vid');
    saved.scroll = main.scrollTop;
    saved.cue = S.cue;
    if(video?.readyState) saved.sec = video.currentTime;
    const timeline=el('timeline');
    if(timeline?.dataset.revision) saved.timeline={revision:timeline.dataset.revision,
      start:timeline.querySelector('[name=In]').value,end:timeline.querySelector('[name=Out]').value,
      kinds:Array.from(timeline.querySelectorAll('input:checked'),n=>n.name)};
    for(const id of ['script-note','video-note','retake-sec','pub-url','cut-sel','copy-mode','pub-clean-review']) {
      const node = el(id);
      if(node) saved.fields[id] = node.type==='checkbox'?node.checked:node.value;
    }
    if (S.id) stageEpisode[S.tab] = S.id;
  }
  function go(tab) {
    drawers.forEach(d=>d.close());
    if (S.tab === tab) return;
    remember();
    const prior = S.id;
    S.tab = tab;
    const list = listForTab();
    S.id = [stageEpisode[tab],prior].find(id=>list.some(ep=>ep.id===id)) || list[0]?.id || null;
    S.cue = view().cue;
    S.sec = view().sec;
    render();
    main.focus({preventScroll:true});
  }
  function seek(time) {
    const v=el('vid');
    if (!v) return toast('Open the cut in Dailies Review first.',true);
    v.currentTime = time;
    S.sec=time;
    updateTc();
  }
  function mounted(ep) {
    document.body.dataset.tab = S.tab;
    const isAuto = S.tab === 'studio';
    const bAuto = el('mode-automated'), bMan = el('mode-manual');
    if (bAuto && bMan) {
      bAuto.classList.toggle('active', isAuto); bAuto.setAttribute('aria-pressed', String(isAuto));
      bMan.classList.toggle('active', !isAuto); bMan.setAttribute('aria-pressed', String(!isAuto));
    }
    for (const b of nav.querySelectorAll('.tab')) {
      const active=b.dataset.tab===S.tab;
      b.classList.toggle('active',active);
      if(active) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');
    }
    el('stage-title').textContent=titles[S.tab];
    const saved=view();
    for(const [key,value] of Object.entries(saved.fields)) {
      const node=el(key);
      if (node && node.type==='checkbox')node.checked=value;else if(node)node.value=value;
    }
    const v=el('vid');
    if (v && saved.sec>0) {
      const restore=()=>{if(v.isConnected)seek(Math.min(saved.sec,v.duration));};
      if(v.readyState)restore();else v.addEventListener('loadedmetadata',restore,{once:true});
    }
    if(el('timeline'))Media.timeline(el('timeline'),ep,items=>{
      if(ep.id===S.id)Agent.open({items,skill:items.some(i=>i.kind==='range')?'targeted-retake':'video-critic'});
    },saved.timeline);
    if(S.tab==='scripts' && ep && !ep.unregistered) bindEpisode(ep);
    if(S.tab==='ready' && ep && !ep.unregistered && el('social-upload-panel')) Social.mountUpload(el('social-upload-panel'), ep);
    main.scrollTop=saved.scroll;
    Agent.stageChanged();
  }
  function drawer(dialog,content,label) {
    dialog.innerHTML=`<div class="drawer-head"><h2>${label}</h2><button class="btn">Close</button></div>`;
    dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.append(content);
    dialog.onclick=e=>{if(e.target===dialog&&e.clientX>dialog.getBoundingClientRect().right)dialog.close();};
    dialog.showModal();
  }
  function size() {
    document.body.toggleAttribute('data-narrow',narrow.matches);
    if (!narrow.matches && drawers[0].open) drawers[0].close();
    const hidden = !narrow.matches && document.body.dataset.layout==='tree' && collapsed;
    navDock.hidden=hidden;
    el('nav-button').setAttribute('aria-expanded',String(narrow.matches?drawers[0].open:!hidden));
    const compact = shell.clientWidth < (el('agent-panel').open ? 1080 : 820);
    document.body.toggleAttribute('data-compact',compact);
    if(!compact && drawers[1].open)drawers[1].close();
    Agent.resize();
  }
  function layout(value) {
    document.body.dataset.layout=value;
    el('nav-choice').value=value;
    collapsed=false;
    size();
  }
  function buildNav() {
    nav.innerHTML=Object.entries(groups).map(([group,items])=>`<div class="nav-group">
      <button class="nav-toggle" aria-expanded="true" aria-controls="group-${group}">${group}</button>
      <div id="group-${group}">${Object.entries(items).map(([key,title])=>`<button class="tab" data-tab="${key}">${title} <span class="badge" id="cnt-${key}">0</span></button>`).join('')}</div></div>`).join('');
    nav.onclick=e=>{
      const b=e.target.closest('button');
      if(b?.dataset.tab)go(b.dataset.tab);
      if(b?.classList.contains('nav-toggle')) b.setAttribute('aria-expanded',String(b.getAttribute('aria-expanded')!=='true'));
    };
    drawers[0].onclose=()=>{navDock.append(nav);size();};
    drawers[1].onclose=()=>shell.prepend(rail);
    el('nav-button').onclick=()=>{
      if(narrow.matches)drawer(drawers[0],nav,'Navigation');else collapsed=!collapsed;
      size();
    };
    el('queue-button').onclick=()=>drawer(drawers[1],rail,S.tab==='skills'?'Skills':'Queue');
    el('settings-button').onclick=showSettings;
    const choice=el('nav-choice');
    choice.onchange=async()=>{
      const prior=document.body.dataset.layout, next=choice.value;
      choice.disabled=true;
      try{await workspace('appearance',{layout:next});layout(next);el('appearance-status').textContent='Saved on this computer.';}
      catch(e){choice.value=prior;el('appearance-status').textContent=e.message;}
      finally{choice.disabled=false;if(settings.open)choice.focus({preventScroll:true});}
    };
    el('agent-button').onclick=()=>el('agent-panel').open?el('agent-panel').close():Agent.open();
    narrow.addEventListener('change',size);
    new ResizeObserver(size).observe(shell);
  }
  function showSettings(){
    settings.showModal();
    Connections.mount(el('connections'));
    if(window.Social && el('social-accounts')) Social.mountAccounts(el('social-accounts'));
  }

  const seedStarter=()=>S.pc.starter==='Custom...'?S.pc.customStarter.trim():'';
  function opener(source,id) {
    const policy=source.opening_policy==='exact'?'exact':'free', prefix=source.opening_prefix || '';
    return `<fieldset class="opening-panel flow" data-opening="${id}"><legend>Spoken opening</legend>
      <div class="form-grid"><label>Policy<select data-open="opening_policy">${[['free','Free opening'],['exact','Exact prefix']].map(([v,t])=>option(v,t,policy)).join('')}</select></label>
      ${id==='episode'?`<label>Creative seed<input type="text" data-open="intro_seed" value="${esc(source.intro_seed||'')}"></label>`:
      `<label>Visual style<select data-open="style">${[['roblox','Roblox'],['lowpoly','Low-poly'],['analog','Analog']].map(([v,t])=>option(v,t,source.style||'roblox')).join('')}</select></label>`}</div>
      <div class="flow" data-exact ${policy==='exact'?'':'hidden'}><label>Prefix source<select data-prefix-source>
        <option value="custom">Custom</option>
        <option value="seed">Use seed starter</option></select></label>
        <label>Exact words<input type="text" maxlength="256" data-open="opening_prefix" value="${esc(prefix)}"></label>
      </div><span class="muted">All policies start at zero and keep the story checks.</span></fieldset>`;
  }
  function bindOpener(root,source,onEdit) {
    root.oninput=e=>{
      const control=e.target;
      const exact=root.querySelector('[data-exact]'), input=root.querySelector('[data-open=opening_prefix]');
      const picker=root.querySelector('[data-prefix-source]');
      if(control===picker){
        if(picker.value==='seed')input.value=root.dataset.opening==='episode'?source.intro_seed:seedStarter();
        else input.value='';
        source.opening_prefix=input.value;
      }else{
        source[control.dataset.open]=control.value;
        exact.hidden=source.opening_policy!=='exact';
        if(control===input)picker.value='custom';
      }
      onEdit();
    };
  }
  async function creatorPreview(immediate=false) {
    if(S.tab!=='creator')return;
    const request=++creatorId;
    clearTimeout(creatorTimer);
    for(const node of main.querySelectorAll('[data-opening]')) {
      const isCard=node.dataset.opening==='card';
      bindOpener(node,isCard?S.pc.draftPitch:S.pc,creatorPreview);
    }
    const draft=S.pc.draftPitch;
    const saved=draft?.id && S.pitches.find(p=>p.id===draft.id);
    const current=saved && JSON.stringify(saved)===JSON.stringify(draft);
    if(draft && !current && draft.revision===S.selectedPitch)S.selectedPitch=null;
    const selection=current && S.selectedPitch===draft.revision ? draft.revision : null;
    if(el('select-script')){
      el('select-script').disabled=!current || !!selection;
      el('select-script').textContent=selection?'Selected for scripting':'Select for scripting';
    }
    if(el('final-prompt-box')){
      el('final-prompt-box').value='';
      el('script-gate').hidden=!!selection;
      el('copy-script').disabled=true;
      if(el('copy-intake'))el('copy-intake').disabled=true;
    }
    if(!immediate){creatorTimer=setTimeout(()=>creatorPreview(true),120);return;}
    try{
      const result=await api('/api/prompts/creator',{pc:S.pc,selection});
      if(request!==creatorId||S.tab!=='creator')return;
      el('seed-line').textContent='First line: '+(result.line||'Enter a premise.');
      el('research-prompt-box').value=result.research;
      if(el('card-line')){
        el('card-line').textContent=result.error||'First line: '+S.pc.draftPitch.hook;
        el('card-line').classList.toggle('issue',!!result.error);
        el('final-prompt-box').value=result.final||'';
        el('copy-script').disabled=!result.final;
        if(el('copy-intake'))el('copy-intake').disabled=!result.intake;
      }
      return result;
    } catch(e){
      if(request===creatorId&&S.tab==='creator'){
        el('seed-line').textContent=e.message;
        el('research-prompt-box').value='';
        if(el('final-prompt-box'))el('final-prompt-box').value='';
      }
    }
  }
  async function creatorText(key) {
    const result=await creatorPreview(true);
    if(key!=='research' && !result?.[key])return toast(result?.error||'Select a saved card for scripting first.',true);
    if(!result?.[key])return toast(result?.error||'Resolve the opening first.',true);
    copyText(result[key],'Prompt copied');
  }
  async function brainstorm(){
    const result=await creatorPreview(true);
    if(!result)return;
    Agent.open({scope:{episode:'',pitch:''},skill:'media-researcher',newThread:true,
      intro:{...result.spec,source_mode:result.source_mode,media_refs:result.media_refs},
      request:result.request,context:result.context,locks:result.locks});
  }
  function shortlist(){
    if(S.shortlist.includes(S.pitchId)) S.shortlist=S.shortlist.filter(id=>id!==S.pitchId);
    else S.shortlist.push(S.pitchId);
    render();
  }
  function choose(){S.selectedPitch=S.pc.draftPitch.revision;creatorPreview(true);}
  async function reviewCopy(kind,id){
    try{
      const data=await api('/api/prompts/'+kind,{episode:id,cue:S.cue});
      if(id===S.id)await copyText(data.text,'Copied review prompt');
    } catch(e){error(e);}
  }
  function episodeEditor(ep){
    if(ep.unregistered)return '';
    if(ep.detached)return `<div class="issue error flow">The private draft predates catalog changes. It has not been applied.
      <details><summary>Inspect detached draft</summary><pre class="review-text">${esc(JSON.stringify(ep.detached.draft,null,2))}</pre></details>
      <div><button class="btn" id="detach">Keep a private backup and use catalog</button></div></div>`;
    return `<details class="box"><summary>Opening and draft · ${esc(ep.opening_policy)}${ep.draft_version?' · Private version '+esc(ep.draft_version.slice(0,8)):''}</summary>
      <div class="flow">${opener(ep,'episode')}
        <label>First line at zero<textarea id="opening-text" rows="2">${esc(ep.cues[0]?.text||'')}</textarea></label>
        <div class="actions"><button class="btn primary" id="save-opening">Save opening draft</button>
        ${ep.draft_version?'<button class="btn" id="undo-opening">Undo draft edit</button>':''}</div>
        <span class="muted">Saving a script change invalidates approval. The catalog and rendered media stay intact.</span>
      </div></details>`;
  }
  async function edit(ep,action,fields){
    try{
      await workspace(action,{episode:ep.id,source:ep.source,...fields});
      await load(true);toast('Private draft updated. No approval granted.');return true;
    }catch(e){error(e);return false;}
  }
  function bindEpisode(ep){
    if(ep.detached){el('detach').onclick=()=>edit(ep,'detach',{detached:ep.detached.revision});return;}
    const draft={opening_policy:ep.opening_policy,opening_prefix:ep.opening_prefix,intro_seed:ep.intro_seed};
    bindOpener(main.querySelector('[data-opening=episode]'),draft,()=>{
      const field=el('opening-text');
      field.setCustomValidity(draft.opening_policy==='exact'&&!field.value.startsWith(draft.opening_prefix)?'Start with the exact prefix.':'');
    });
    el('save-opening').onclick=()=>edit(ep,'opening',{...draft,text:el('opening-text').value});
    if(el('undo-opening'))el('undo-opening').onclick=()=>edit(ep,'undo-draft',{version:ep.draft_version});
  }
  function editCue(index){
    const ep=episode(), cue=ep.cues[index];
    const dialog=document.createElement('dialog');
    dialog.innerHTML=`<form class="dialog-body flow"><h2>Edit cue ${index+1}</h2>
      <label>Spoken words at ${fmtSec(cue.start)}<textarea rows="4" required>${esc(cue.text)}</textarea></label>
      <div class="muted">Only this draft changes. Script approval must be renewed.</div>
      <div class="actions"><button class="btn primary">Save draft</button><button class="btn" type="button">Cancel</button></div></form>`;
    document.body.append(dialog);dialog.showModal();
    dialog.querySelector('form').onsubmit=async e=>{
      e.preventDefault();
      if(await edit(ep,'cue',{index,text:dialog.querySelector('textarea').value}))dialog.close();
    };
    dialog.querySelector('button[type=button]').onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();
  }
  function gates(ep){
    if(!ep.gates)return '<p class="muted">Register the episode before using approval controls.</p>';
    const g=ep.gates;
    return `<div class="gate-strip">${pill(g.script?'approved':'wfa',g.script?'Script approved':'Script review required')}
    ${g.storyboard?pill('approved','Storyboard approved'):`<button class="btn" onclick="Studio.decide('storyboard')" ${g.script&&ep.review_files.storyboard?'':'disabled'}>Approve storyboard</button>`}
    ${g.motion?pill('approved','Motion approved'):`<button class="btn" onclick="Studio.decide('motion')" ${g.storyboard?'':'disabled'}>Approve motion</button>`}</div>`;
  }
  async function decide(stage){
    const ep=episode();
    const question=stage==='storyboard'?'Have you reviewed the current storyboard, including the 0s and 1s frames muted?':'Have you reviewed the motion previews and QA results separately?';
    if(!confirm(`${question} Approve ${stage} only?`))return;
    try{await api('/api/gates/decide',{episode:ep.id,source:ep.source,stage,confirmed:true});await load(true);}
    catch(e){error(e);}
  }
  function cue(index){
    const ep=episode(), c=ep.cues[index];
    return Agent.open({skill:'script-review',items:[{kind:'cue',index,revision:ep.source,label:`Cue ${index+1}: ${c.text}`.slice(0,100),
      start:c.start,end:ep.cues[index+1]?.start??ep.duration}]});
  }
  function note(id){
    const n=episode().notes.find(x=>x.id===id);
    return Agent.open({items:[{kind:'note',note_id:id,revision:n.revision,label:`${n.anchor}: ${n.text}`.slice(0,100),start:n.seconds}]});
  }
  async function init(){
    buildNav();
    const [pref]=await Promise.all([workspace('appearance'),Skills.init()]);
    layout(pref.layout);
    await load(false);
  }
  window.Studio={view,remember,mounted,seek,go,episode,opener,creatorPreview,creatorText,reviewCopy,brainstorm,
    episodeEditor,editCue,shortlist,choose,gates,decide,cue,note,speech:index=>Speech.open(episode(),index),showSettings};
  init().catch(error);
})();
