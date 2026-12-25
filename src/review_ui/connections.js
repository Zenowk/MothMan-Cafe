(() => {
  'use strict';
  const post = (action, body = {}) => api('/api/providers/' + action, body);
  const profiles = async () => (await post('list')).profiles;
  const formats = {auto: 'Auto', responses: 'Responses', chat: 'Chat Completions',
    interactions: 'Interactions', generateContent: 'generateContent', speech: 'Audio Speech', realtime: 'Realtime'};
  const states = {untested: 'Untested', checking: 'Checking', reachable: 'Service reachable, model not verified',
    verified: 'Model verified', failed: 'Failed', disconnected: 'Disconnected'};
  const changed = () => document.dispatchEvent(new Event('profileschanged'));
  const capabilities = ['image', 'audio', 'video', 'temperature', 'instructions', 'speed'];
  const option = (text, value) => new Option(text, value);

  function mount(root) {
    if (root.querySelector('.connections')) return;
    root.innerHTML = `<div class="connections flow">
      <div class="conn-picker">
        <label>Connection profile<select data-c="picker" disabled></select></label>
        <button type="button" class="btn" data-c="new" disabled>New profile</button>
      </div>
      <div role="status" aria-atomic="true" class="row">
        <strong class="conn-state" data-c="state">Loading profiles...</strong>
        <span class="muted" data-c="notice"></span>
      </div>
      <div class="flow" data-c="fields" hidden>
        <div class="form-grid">
          <label>Profile name<input type="text" maxlength="64" autocomplete="off" data-c="name" placeholder="Name this connection"></label>
          <label>Purpose<select data-c="purpose"><option value="agent">Agent</option><option value="speech">Speech</option></select></label>
          <label>Provider<select data-c="provider"><option value="openai">OpenAI</option><option value="google">Google Gemini</option><option value="custom">Custom</option></select></label>
          <label>Model ID<input type="text" data-c="model" maxlength="160" autocomplete="off" spellcheck="false" list="conn-models" placeholder="Enter a model ID"><datalist id="conn-models" data-c="models"></datalist></label>
        </div>
        <div class="flow" data-c="custom" hidden>
          <label>Base URL or full API route<input type="text" data-c="base" autocomplete="off" spellcheck="false" inputmode="url" maxlength="512" placeholder="https://host.example/proxy/v1"></label>
          <div class="muted">Never include a key in a URL. HTTP is only allowed on loopback.</div>
          <div class="check-list">
            <label class="conn-check"><input type="checkbox" data-c="local">Allow a trusted local server</label>
            <label class="conn-check"><input type="checkbox" data-c="anonymous">Server needs no API key</label>
          </div>
          <div class="form-grid">
            <label data-c="serviceField">Compatible service<select data-c="compatibility"><option value="auto">Chat Completions or full route</option><option value="openai">OpenAI Chat and Responses</option><option value="google">Google Gemini</option></select></label>
            <label data-c="voiceField">Voice ID for connection test<input type="text" data-c="probe_voice" maxlength="128" autocomplete="off"></label>
          </div>
          <div class="flow"><strong class="section-h">Supported by this model</strong>
            <div class="check-list" data-c="capabilities">
              ${capabilities.map(k => `<label class="conn-check"><input type="checkbox" data-c="${k}">${k[0].toUpperCase() + k.slice(1)}</label>`).join('')}
            </div>
          </div>
        </div>
        <label data-c="formatField" hidden>Format<select data-c="override"></select></label>
        <div class="conn-route" aria-live="polite" aria-atomic="true">
          <strong data-c="format"></strong><code data-c="destination"></code><div class="muted" data-c="support"></div>
        </div>
        <div data-c="credentials">
          <label>API key<input type="password" data-c="key" autocomplete="new-password" spellcheck="false" maxlength="2048" aria-describedby="conn-key-hint"></label>
          <label class="conn-check"><input type="checkbox" data-c="remember">Remember key in Windows Credential Manager</label>
          <div class="muted" id="conn-key-hint" data-c="keyHint"></div>
        </div>
      </div>
      <div class="issue error" role="alert" data-c="issue" hidden></div>
      <div class="actions">
        <button type="button" class="btn primary" data-c="save" disabled>Save profile</button>
        <button type="button" class="btn ghost" data-c="discard" hidden>Discard edits</button>
        <button type="button" class="btn ghost" data-c="refresh">Reload profiles</button>
      </div>
      <div class="conn-test" data-c="test" hidden>
        <strong class="section-h">Test connection</strong>
        <samp data-c="sample"></samp>
        <label class="conn-check"><input type="checkbox" data-c="consent">I agree to send this test. The provider may charge for it.</label>
        <div class="actions">
          <button type="button" class="btn primary" data-c="connect">Connect</button>
          <button type="button" class="btn" data-c="reach">Check service without key</button>
        </div>
        <div class="muted" data-c="retention"></div>
      </div>
      <div class="actions">
        <button type="button" class="btn warn" data-c="cancel" hidden>Stop check</button>
        <button type="button" class="btn" data-c="disconnect" hidden>Disconnect</button>
        <button type="button" class="btn" data-c="forget" hidden>Forget key</button>
        <button type="button" class="btn ghost-bad" data-c="delete" hidden>Delete profile</button>
      </div>
    </div>`;
    const field = Object.fromEntries([...root.querySelectorAll('[data-c]')].map(node => [node.dataset.c, node]));
    const {purpose, provider, model, picker, consent, key, remember, override} = field;
    let catalog, current, resolved, busy = false, dirty = false, checking = false;
    let resolution = 0, timer, probe = 0;
    const selected = () => ({id: current.id, version: current.version});
    const custom = () => provider.value === 'custom';
    const speech = () => purpose.value === 'speech';
    const issue = (text = '') => {
      field.issue.textContent = text;
      field.issue.hidden = !text;
    };
    function config() {
      const values = {purpose: purpose.value, provider: provider.value, model: model.value, override: override.value};
      if (custom()) {
        Object.assign(values, {base: field.base.value, compatibility: field.compatibility.value,
          local: field.local.checked, anonymous: field.anonymous.checked, probe_voice: field.probe_voice.value});
        const enabled = name => !field[name].parentNode.hidden && field[name].checked;
        values.media = ['image', 'audio', 'video'].filter(enabled);
        values.controls = ['temperature', 'instructions', 'speed'].filter(enabled);
      }
      return values;
    }
    function buttons() {
      const saved = current && !dirty;
      const pending = checking || current?.state === 'checking';
      const available = saved && !busy && !pending;
      field.fields.inert = busy;
      field.new.disabled = picker.disabled = busy || !catalog;
      field.refresh.disabled = busy;
      field.save.disabled = busy || !resolved || !field.name.value.trim() || !!saved || pending;
      field.save.hidden = !!saved;
      field.discard.hidden = !dirty;
      field.discard.disabled = busy;
      field.test.hidden = !available || current.state === 'verified';
      field.connect.disabled = !available || !consent.checked || !(current.has_key || current.anonymous);
      field.reach.hidden = current?.format === 'realtime';
      field.cancel.hidden = !pending;
      field.cancel.disabled = busy;
      field.disconnect.hidden = !available || current.state === 'disconnected';
      field.forget.hidden = !available || !current.has_key;
      field.delete.hidden = !available;
      const state = pending ? 'checking' : current?.state || 'untested';
      field.state.dataset.state = dirty ? 'untested' : state;
      field.state.textContent = dirty ? 'Unsaved changes' : states[state];
    }
    function visibility() {
      field.custom.hidden = !custom();
      field.serviceField.hidden = speech();
      field.voiceField.hidden = !speech();
      const google = ['interactions', 'generateContent'].includes(resolved?.format);
      for (const name of capabilities) {
        const show = speech() ? ['instructions', 'speed'].includes(name) :
          ['image', 'audio', 'temperature'].includes(name) || (name === 'video' && google);
        field[name].parentNode.hidden = !show;
      }
      field.credentials.hidden = custom() && field.anonymous.checked;
      remember.disabled = !catalog.can_remember || !!current?.remembered;
      remember.parentNode.hidden = !catalog.can_remember && !current?.remembered;
      key.placeholder = current?.has_key ? 'Enter a new key to rotate' : 'Paste a key for this destination';
      field.keyHint.textContent = current?.remembered ? 'Remembered. Forget the key before changing destination or purpose.' :
        (current?.has_key ? 'Session key set. Changing the destination or purpose clears it.' : 'Session only by default. Saving does not contact the provider.') +
        (catalog.can_remember ? '' : ' Credential Manager unavailable on this system.');
    }
    function route(value) {
      resolved = value;
      const names = ['auto', ...(value?.choices || [])];
      override.replaceChildren(...names.map(k => option(formats[k], k)));
      override.value = value?.override || 'auto';
      field.formatField.hidden = names.length <= 2;
      field.format.textContent = value ? `Format: ${value.override === 'auto' ? 'Auto (' + formats[value.format] + ')' : formats[value.format]}` : 'Format: Auto';
      field.destination.textContent = value?.destination || 'Enter a model and a valid server address to see the destination.';
      field.support.textContent = value ? (speech() ? 'AI-generated speech. Disclose synthetic voices to listeners.' :
        'Inputs: ' + ['text', ...value.media].join(', ') + '.') : '';
      visibility();
      buttons();
    }
    function resolve() {
      const seq = ++resolution, request = config();
      clearTimeout(timer);
      route(null);
      if (!request.model.trim() || (custom() && !request.base.trim())) return;
      timer = setTimeout(async () => {
        try {
          const result = await post('resolve', request);
          if (seq === resolution) route(result.profile);
        } catch (e) {
          if (seq === resolution) issue(e.message);
        }
      }, 180);
    }
    function modelList() {
      const models = catalog.models[purpose.value][provider.value] || [];
      field.models.replaceChildren(...models.map(m => option(m, m)));
      model.value = models[0] || '';
    }
    function show(value, notice = '') {
      clearTimeout(timer);
      resolution++;
      current = value;
      dirty = checking = false;
      picker.replaceChildren(...catalog.profiles.map(p => option(`${p.name} (${p.purpose})`, p.id)), option('New profile', ''));
      picker.value = value?.id || '';
      field.notice.textContent = notice;
      field.fields.hidden = false;
      consent.checked = false;
      key.value = '';
      remember.checked = !!value?.remembered;
      field.name.value = value?.name || '';
      purpose.value = value?.purpose || 'agent';
      provider.value = value?.provider || 'openai';
      modelList();
      if (value) model.value = value.model;
      field.base.value = value?.base || '';
      field.local.checked = !!value?.local;
      field.anonymous.checked = !!value?.anonymous;
      field.compatibility.value = value?.compatibility || 'auto';
      field.probe_voice.value = value?.probe_voice || 'alloy';
      for (const k of capabilities) field[k].checked = !!value?.media.includes(k) || !!value?.controls.includes(k);
      issue(value?.error);
      route(value);
      if (!value) resolve();
      else {
        field.sample.textContent = speech() ? `Voice: ${value.probe_voice}. Spoken text: "${value.test.text}"` +
          (value.speech_prefix ? '\nInstructions: ' + value.speech_prefix : '') :
          `Prompt: "${value.test.text}" No attachments. Up to ${value.test.max_tokens} output tokens.`;
        field.retention.textContent = (!value.has_key && !value.anonymous ? 'Add a key to connect. ' : '') +
          (value.format !== 'realtime' ? 'Check service sends only an empty HEAD request. It cannot verify inference. ' : '') +
          'No project data is sent in either test. Provider retention rules may still apply.';
      }
    }
    function update(value) {
      const i = catalog.profiles.findIndex(p => p.id === value.id);
      if (i === -1) catalog.profiles.push(value);
      else catalog.profiles[i] = value;
      changed();
    }
    async function reload(id) {
      busy = true;
      buttons();
      try {
        catalog = await post('list');
        show(catalog.profiles.find(x => x.id === id) || catalog.profiles[0]);
      } catch (e) {
        issue(e.message);
      } finally {
        busy = false;
        buttons();
      }
    }
    async function stop() {
      if (!checking && current?.state !== 'checking') return;
      ++probe;
      checking = false;
      const target = current;
      try {
        const {profile} = await post('cancel', selected());
        update(profile);
        if (current === target) {
          current = profile;
          field.notice.textContent = 'Stopped. A sent test may still be billed.';
        }
      } catch (e) {
        if (current === target) issue(e.message);
      } finally {
        buttons();
      }
    }
    async function test(action) {
      if (busy || checking || dirty || (action === 'connect' && !consent.checked)) return;
      const id = ++probe;
      checking = true;
      consent.checked = false;
      issue();
      field.notice.textContent = 'Waiting for the provider. You can stop this check.';
      buttons();
      try {
        const result = await post(action, {...selected(), consent: action === 'connect'});
        if (id !== probe) return;
        update(result.profile);
        show(result.profile);
      } catch (e) {
        if (id !== probe) return;
        await reload(current.id);
        issue(e.message);
        changed();
      } finally {
        if (id === probe) {
          checking = false;
          buttons();
        }
      }
    }
    async function mutate(action) {
      if (busy) return;
      if (action === 'forget' && !confirm('Remove this key from the session and Credential Manager?')) return;
      if (action === 'delete' && !confirm('Delete this profile and remove its key?')) return;
      busy = true;
      buttons();
      issue();
      try {
        const body = current ? selected() : {};
        if (action === 'save') {
          Object.assign(body, config(), {name: field.name.value, key: key.value, remember: remember.checked});
          key.value = '';
        }
        const result = await post(action, body);
        if (action === 'delete') {
          catalog.profiles = catalog.profiles.filter(p => p.id !== current.id);
          show(catalog.profiles[0], 'Profile deleted.');
          changed();
        } else {
          update(result.profile);
          show(result.profile, {save: 'Saved locally. Connect to verify this model.', disconnect: 'Disconnected.', forget: 'Key removed.'}[action]);
        }
      } catch (e) {
        issue(e.message);
      } finally {
        busy = false;
        buttons();
      }
    }
    async function switchTo(id, refresh = false) {
      if (dirty && !confirm('Discard unsaved profile changes?')) {
        picker.value = current?.id || '';
        return;
      }
      if (checking || current?.state === 'checking') await stop();
      if (refresh) return reload(id);
      show(catalog.profiles.find(p => p.id === id));
      if (!id) field.name.focus();
    }
    field.fields.addEventListener('input', event => {
      if (checking || current?.state === 'checking') stop();
      const k = event.target.dataset.c;
      dirty = true;
      consent.checked = false;
      field.notice.textContent = 'Save locally before testing.';
      issue();
      if (['provider', 'purpose', 'base', 'compatibility', 'anonymous', 'override'].includes(k) ||
          (k === 'model' && resolved?.format === 'generateContent')) key.value = '';
      if (['provider', 'purpose', 'base', 'model', 'compatibility'].includes(k)) {
        override.value = 'auto';
        for (const name of capabilities) field[name].checked = false;
      }
      if (['provider', 'purpose'].includes(k)) {
        modelList();
        field.base.value = '';
        field.anonymous.checked = field.local.checked = false;
        remember.checked = !!current?.remembered;
        field.probe_voice.value = 'alloy';
        field.compatibility.value = 'auto';
      }
      if (k === 'base') field.local.checked = false;
      if (k === 'anonymous' && field.anonymous.checked) remember.checked = false;
      if (['provider', 'purpose', 'base', 'model', 'compatibility', 'local', 'override'].includes(k)) resolve();
      else { visibility(); buttons(); }
    });
    picker.addEventListener('change', () => switchTo(picker.value));
    field.new.addEventListener('click', () => switchTo(''));
    field.refresh.addEventListener('click', () => switchTo(current?.id, true));
    field.discard.addEventListener('click', () => show(current));
    field.cancel.addEventListener('click', stop);
    consent.addEventListener('change', buttons);
    for (const k of ['connect', 'reach']) field[k].addEventListener('click', () => test(k));
    for (const k of ['save', 'forget', 'disconnect', 'delete']) field[k].addEventListener('click', () => mutate(k));
    return reload();
  }
  window.Connections = {mount, profiles};
})();
