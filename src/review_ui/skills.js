(() => {
  let catalog, selected, dirty = false, lastValues, timer, testNumber = 0;
  const post = (name, body = {}) => api('/api/skills/' + name, body);
  const option = (value, title, current) => `<option value="${esc(value)}" ${value === current ? 'selected' : ''}>${esc(title)}</option>`;
  const select = (key, title, choices, value) => `<label>${title}<select name="${key}">${choices.map(c => option(c[0], c[1], value)).join('')}</select></label>`;
  const field = (key, title, value, type = 'text', attrs = '') => `<label>${title}<input name="${key}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
  const checks = (name, choices, chosen) => `<div class="check-list">${choices.map(x => `<label class="check-label"><input name="${name}" value="${esc(x)}" type="checkbox" ${chosen.includes(x) ? 'checked' : ''}>${esc(x)}</label>`).join('')}</div>`;
  const lines = (key, title, value, rows = 2) => `<label>${title}<textarea name="${key}" rows="${rows}">${esc(value)}</textarea></label>`;
  const supported = () => catalog.skills.filter(s => s.enabled);
  const byId = id => catalog.skills.find(s => s.id === id);
  const options = items => items.map(x => [x, x[0].toUpperCase() + x.slice(1)]);
  const settings = d => `<div class="form-grid">
    ${select('depth','Detail',[['quick','Quick: one fix'],['directed','Directed: compare'],['studio','Studio: critique and revise']],d.depth)}
    ${select('variation','Variation',options(['focused','balanced','bold']),d.variation)}
    ${field('tone','Tone',d.tone)}${field('pacing','Pacing',d.pacing)}${field('audience','Audience',d.audience)}
    ${field('duration','Target seconds',d.duration,'number','min="0.1" max="7200" step="any"')}
    ${select('aspect','Aspect ratio',options(['9:16','16:9','1:1','4:5']),d.aspect)}
    ${select('calls','Call limit',[[1,'1 call'],[2,'2: allow one repair']],d.calls)}
    ${field('tokens','Total output tokens',d.tokens,'number','min="256" max="32768"')}
    </div>`;
  function readSettings(root) {
    const result = {};
    for (const key of Object.keys(catalog.defaults)) {
      const value = root.querySelector(`[name="${key}"]`).value;
      result[key] = ['tokens','calls'].includes(key) || key === 'duration' && value ? Number(value) : value;
    }
    return result;
  }
  function update(data) {
    catalog = data;
    selected ??= catalog.skills[0];
    el('cnt-skills').textContent = supported().length;
  }
  async function init() { update(await post('list')); }
  async function change(action, body) {
    const data = await post(action, {revision: catalog.revision, ...body});
    update(data);
    if (data.id) selected = byId(data.id);
    dirty = false;
    rail(el('rail'));
    render(el('main'));
    document.dispatchEvent(new Event('skillschanged'));
  }
  function choose(skill) {
    if (dirty && !confirm('Discard the unsaved preset edits?')) return;
    selected = skill;
    dirty = !skill.id;
    el('queue-drawer').close();
    rail(el('rail'));
    render(el('main'));
    el('main').scrollTop = 0;
  }
  function rail(root) {
    root.innerHTML = `<div class="rail-head">Skills <span>${supported().length} enabled</span></div>
      <button type="button" id="create-preset" class="btn primary">New preset</button>` + catalog.skills.map((s,i) => `
      <div class="skill-group"><button class="card-item ${selected.id === s.id ? 'active' : ''}" data-preset="${i}">
        <span class="card-title">${esc(s.name)}</span><span class="muted">${esc(s.stage)} · ${s.enabled ? 'Enabled' : 'Disabled'}</span></button>
        <div class="flow"><button class="btn ghost" data-up="${i}" aria-label="Move ${esc(s.name)} up" ${i ? '' : 'disabled'}>Up</button>
        <button class="btn ghost" data-down="${i}" aria-label="Move ${esc(s.name)} down" ${i === catalog.skills.length-1 ? 'disabled' : ''}>Down</button></div></div>`).join('');
    el('create-preset').onclick = () => choose({...byId('script-review'), id:'', name:'', version:0, bundled:false,
      purpose:'', required:['creator.request'], optional:Object.keys(catalog.fields).filter(k => k !== 'creator.request'),
      prompt:'{{creator.request}}\n{{#if creator.locks}}Preserve: {{creator.locks}}{{/if}}', defaults:catalog.defaults});
    for (const b of root.querySelectorAll('[data-preset]')) b.onclick = () => choose(catalog.skills[b.dataset.preset]);
    for (const b of root.querySelectorAll('[data-up],[data-down]')) b.onclick = async () => {
      if (dirty) return toast('Save the preset before reordering.', true);
      const order = catalog.skills.map(s => s.id);
      const i = Number(b.dataset.up ?? b.dataset.down), j = i + (b.dataset.up ? -1 : 1);
      [order[i], order[j]] = [order[j], order[i]];
      try { await change('order', {order}); } catch (err) { toast(err.message, true); }
    };
  }
  const sample = { 'creator.request':'Improve readability.', 'creator.locks':'Keep timing.', 'episode.title':'Example',
    'selection.start':12.4, 'selection.end':15, frames:'[F1]', region:'[F1] x=.2 y=.3 w=.2 h=.1', audio:'[A1]',
    'cue.text':'Sample cue', 'voice.direction':'Quiet', 'intro.policy':'Free opening at zero.', 'pitch.fields':'Title: Example',
    'attachments':'[F1] Frame, [A1] Audio'};
  function render(root) {
    const s = selected;
    root.innerHTML = `<form class="skill-area flow" id="preset-form">
      <div class="toolbar"><div><h2>${esc(s.name || 'New preset')}</h2><span class="muted">${s.bundled ? 'Bundled Markdown' : 'Private preset'} · ${s.version ? 'Private version ' + s.version : 'Original'}</span></div>
        <div class="actions"><button type="button" class="btn" id="duplicate-skill">Duplicate</button>
        <button type="button" class="btn ghost" id="reset-skill" ${s.id ? '' : 'disabled'}>Reset</button>
        <button class="btn primary" type="submit">Save private version</button></div></div>
      <p class="muted">Edit a private layer. Bundled skills stay intact. Creator locks, scope and approval gates always take priority.</p>
      <div class="form-grid">${field('name','Name',s.name,'text','required maxlength="80"')}
        ${select('stage','Active stage',options(catalog.stages),s.stage)}
        <label class="check-label"><input type="checkbox" name="enabled" ${s.enabled?'checked':''}>Enabled in Agent</label></div>
      ${lines('purpose','What this skill contributes',s.purpose)}
      <div class="row"><h3>Prompt</h3><div class="actions"><select style="width:auto" id="macro" aria-label="Field to insert">${Object.keys(catalog.fields).map(k=>option(k,k,'creator.request')).join('')}</select>
      <button type="button" class="btn" id="insert-field">Insert</button><button type="button" class="btn" id="insert-block">Optional block</button></div></div>
      <textarea name="prompt" aria-label="Prompt template" required spellcheck="false">${esc(s.prompt)}</textarea>
      <details><summary>Inputs, media and tools</summary><div class="flow">
        <fieldset><legend>Required inputs (others are optional)</legend>${checks('required',Object.keys(catalog.fields),s.required)}</fieldset>
        <div class="form-grid"><fieldset><legend>Supported attachments</legend>${checks('media',catalog.media,s.media)}</fieldset>
        <fieldset><legend>Local tools</legend>${checks('tools',catalog.tools,s.tools)}</fieldset></div></div></details>
      <details><summary>Direction and budget defaults</summary><div class="flow">${settings(s.defaults)}</div></details>
      ${field('outputs','Proposal fields (comma separated; evidence, preserve, check and decision always required)',s.outputs.join(', '))}
      <div class="form-grid">${lines('checks','Checks',s.checks)}${lines('stop','Stop condition',s.stop)}</div>
      <details><summary>Version history</summary><div class="flow" id="preset-history"></div></details>
      <div class="row"><h3>Template preview</h3><div class="actions">
        <button type="button" class="btn" id="test-sample">Example values</button>
        <button type="button" class="btn" id="test-context" ${lastValues?'':'disabled'}>Last Agent preview</button>
        <button type="button" class="btn" id="test-skill">Test template</button></div></div>
      <p class="muted" id="test-note">Local template test only. No provider or model evaluation.</p>
      <details><summary>Inspect or edit field values</summary><div class="flow"><div data-live-fields></div></div></details>
      <pre class="test-output" aria-live="polite"></pre></form>`;
    const form = el('preset-form');
    function read() {
      const data = new FormData(form);
      const required = data.getAll('required');
      return {...s, name:data.get('name'),stage:data.get('stage'),purpose:data.get('purpose'), prompt:data.get('prompt'),
        media:data.getAll('media'), tools:data.getAll('tools'), enabled:data.has('enabled'), defaults:readSettings(form), required,
        optional:Object.keys(catalog.fields).filter(k=>!required.includes(k)), outputs:data.get('outputs').split(',').map(k=>k.trim()).filter(Boolean),
        checks:data.get('checks'),stop:data.get('stop')};
    }
    async function test() {
      const call = ++testNumber, values = {};
      for(const input of form.querySelectorAll('[data-key]')) {
        values[input.dataset.key] = input.type === 'number' && input.value !== '' ? input.valueAsNumber : input.value;
      }
      const display = form.querySelector('.test-output');
      try {
        const preview = await post('test',{skill:read(),values});
        if(call!==testNumber)return;
        display.textContent = preview.text;
        display.classList.remove('issue','error');
      } catch (error) {
        if(call!==testNumber)return;
        display.textContent = error.message;
        display.classList.add('issue','error');
      }
    }
    function examples(values) {
      form.querySelector('[data-live-fields]').innerHTML = Object.entries(catalog.fields).map(([k,type])=>
        `<label class="control-label">${esc(k)}${type==='Time'?`<input data-key="${k}" type="number" step=".001" value="${esc(values[k]??'')}">`:
        `<textarea data-key="${k}" rows="2">${esc(values[k]??'')}</textarea>`}</label>`).join('');
      test();
    }
    form.oninput = e => {
      if (!e.target.hasAttribute('data-key') && e.target.id !== 'macro') { selected = read(); dirty = true; }
      clearTimeout(timer);timer=setTimeout(test,200);
    };
    form.onsubmit = async e => {
      e.preventDefault();
      try { await change('save',{id:s.id,skill:read()}); toast('Saved private preset.'); }
      catch(error){toast(error.message,true);}
    };
    el('test-skill').onclick=test;
    el('test-sample').onclick=()=>examples(sample);
    el('test-context').onclick=()=>examples(lastValues);
    for (const key of ['insert-field','insert-block']) el(key).onclick=()=>{
      const k=el('macro').value, prompt=form.elements.prompt;
      const insertion=key==='insert-field'?`{{${k}}}`:`{{#if ${k}}}{{${k}}}{{/if}}`;
      prompt.setRangeText(insertion,prompt.selectionStart,prompt.selectionEnd,'end');prompt.focus();
      prompt.dispatchEvent(new Event('input',{bubbles:true}));
    };
    el('duplicate-skill').onclick=()=>{
      const copy=read();
      choose({...copy,id:'',name:`${copy.name} copy`,bundled:false,version:0});
    };
    el('reset-skill').onclick=async()=>{
      if(!confirm('Restore the original as a new private version?'))return;
      try{await change('reset',{id:s.id});}catch(e){toast(e.message,true);}
    };
    const history = el('preset-history');
    if(s.id)post('history',{id:s.id}).then(({versions,original})=>{
      if(!history.isConnected)return;
      const rows=[original,...versions];
      rows.forEach((item,i)=>{
        if(!item)return;
        const btn=document.createElement('button');btn.type='button';btn.className='btn';
        btn.textContent=i?`Load version ${i}: ${item.name}`:'Load bundled version';
        btn.onclick=()=>{choose({...item,bundled:s.bundled,version:s.version});dirty=true;};history.append(btn);
      });
    }).catch(e=>toast(e.message,true));
    examples(sample);
  }
  window.Skills={init,supported,byId,settings,readSettings,rail,render,context:values=>{lastValues=values;}};
})();
