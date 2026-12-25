(() => {
  const directions = ['emotion', 'emphasis', 'pitch', 'pace', 'pauses', 'cadence'];
  const option = (value, label, selected, disabled = false) =>
    `<option value="${esc(value)}" ${selected ? 'selected' : ''} ${disabled ? 'disabled' : ''}>${esc(label)}</option>`;
  const button = (action, label, kind = '') =>
    `<button type="button" class="btn ${kind}" data-action="${action}">${esc(label)}</button>`;
  const details = req => `<div class="mono-meta">${esc(req.model)} / ${esc(req.voice)}${req.speed != null ? ` / ${esc(req.speed)}x` : ''}</div>
    <div class="muted">${esc(req.format)}: ${esc(req.destination)}</div>
    <div><b>Spoken text</b><div class="speech-text">${esc(req.text)}</div></div>
    ${req.instructions ? `<div><b>Directions only</b><div class="speech-text">${esc(req.instructions)}</div></div>` : ''}`;

  function open(ep, cue) {
    const dialog = document.createElement('dialog');
    dialog.className = 'speech-dialog';
    dialog.setAttribute('aria-labelledby', 'speech-heading');
    dialog.innerHTML = `<div class="dialog-body flow">
      <div class="row"><h2 class="section-h" id="speech-heading">Voice audition · Cue ${cue + 1}</h2>${button('close', 'Close', 'ghost')}</div>
      <div data-panel="message" role="status" tabindex="-1"></div>
      <div data-panel="work" class="flow">
        <section data-panel="source" class="flow"></section>
        <section data-panel="takes" class="flow"></section>
        <form class="flow" data-panel="editor"></form>
        <section data-panel="preview" class="subpanel flow" hidden></section>
      </div></div>`;
    const panel = name => dialog.querySelector(`[data-panel="${name}"]`);
    const editor = panel('editor');
    const work = panel('work');
    const preview = panel('preview');
    const message = panel('message');
    const takes = panel('takes');
    const params = {episode: ep.id, cue};
    const post = (action, data = {}) => api(`/api/speech/${action}`, {...params, version: state?.version, ...data});
    let state, profiles, pending, dirty = false, busy = false, running = null, refresh = false;
    const engine = id => profiles.find(p => p.id === id);
    const current = () => engine(editor.elements.profile.value);
    const clear = () => { pending = null; preview.hidden = true; preview.replaceChildren(); };

    function status(text, error = false) {
      message.className = error ? 'issue error' : 'muted';
      message.textContent = text;
      message.hidden = !text;
      if (error) message.focus();
    }
    async function run(label, fn) {
      if (busy) return;
      busy = true;
      work.inert = true;
      status(label);
      if (running) message.insertAdjacentHTML('beforeend', ` ${button('cancel', 'Stop')}`);
      message.scrollIntoView({block: 'nearest'});
      try {
        const result = await fn();
        if (dialog.open) status(result || '');
      } catch (e) {
        if (dialog.open) status(e.message, true);
      } finally {
        running = null;
        work.inert = busy = false;
      }
    }
    function renderTakes() {
      const {slots, selected, source: src, stale} = state;
      takes.querySelectorAll('audio').forEach(a => a.pause());
      const inSlots = selected && Object.values(slots).some(t => t.key === selected.key && t.gain === selected.gain);
      const currentTake = selected ? `${esc(selected.request.model)} / ${esc(selected.request.voice)}` :
        src.recording ? 'Original recording' : `Kokoro / ${esc(src.speaker)}`;
      takes.innerHTML = `<div class="row"><div>Mix: <b>${currentTake}</b></div>
        ${selected ? button('restore', src.recording ? 'Restore recording' : 'Restore original voice') : ''}</div>
        ${stale ? '<div class="issue error">The source changed. Audition again or restore the original before mixing.</div>' : ''}
        ${selected && !stale && !inSlots ? `<details><summary>Selected take (previous audition level)</summary>
          <div class="flow"><audio aria-label="Current mix selection" controls preload="none" src="/speech/${esc(selected.preview)}"></audio>
          ${details(selected.request)}${button('copy-selected', 'Load selected settings')}</div></details>` : ''}
        ${src.recording ? '<div class="muted">Auditions do not change or send the recording. Selecting a replacement leaves the file intact.</div>' : ''}
        ${src.arranged ? '<div class="muted">Selecting an audition replaces this cue\'s custom timing arrangement.</div>' : ''}
        ${Object.keys(slots).length ? `<div class="row"><h3 class="section-h">Compare AI voices</h3>
          <span class="mono-meta">Matched to ${esc((slots.A || slots.B).matched_lufs)} LUFS</span></div>
          <div class="form-grid">${['A', 'B'].map(slot => {
            const t = slots[slot];
            if (!t) return `<div class="muted">Preview ${slot} below to compare another delivery.</div>`;
            const chosen = !stale && selected?.key === t.key && selected.gain === t.gain;
            return `<section class="flow" data-slot="${slot}">
              <b>${slot} · ${esc(t.request.voice)}${chosen ? ' (selected)' : ''}</b>
              <div class="mono-meta">${t.length.toFixed(3)}s · ${t.peak_db.toFixed(1)} dBFS peak · ${esc(t.gain)} dB mix gain</div>
              <audio aria-label="Listen to ${slot}" controls preload="metadata" src="/speech/${esc(t.preview)}"></audio>
              <div class="speech-caption" aria-label="Captions for ${slot}">${esc(t.captions[0][2])}</div>
              <details><summary>Speech and timing</summary><div class="flow">${details(t.request)}
                <div class="muted">${t.request.provider === 'kokoro' ? 'Kokoro phone timing' : 'Estimated timing, check against playback'}</div>
                <div class="mono-meta">${t.captions.map(([a,b,label]) => `${a.toFixed(3)} to ${b.toFixed(3)}s: ${esc(label)}`).join('<br>')}</div>
                ${button(`copy-${slot}`, 'Load these settings')}</div></details>
              ${chosen ? '' : `<label class="speech-check"><input type="checkbox" name="reviewed">I listened to ${slot}. Every word matches the script and the captions are in sync.</label>
                ${src.recording ? '<label class="speech-check"><input type="checkbox" name="replace">Use this take instead of my recording.</label>' : ''}
                ${button(`accept-${slot}`, `Select ${slot} for mix`, 'ok')}`}
            </section>`;
          }).join('')}</div>
          <div class="muted">Loudness matching is for comparison only. Mix gain applies when you run audio.py. Disclose AI-generated speech to viewers.</div>` : ''}`;
      takes.querySelectorAll('audio').forEach(player => {
        player.addEventListener('play', () => {
          for (const a of takes.querySelectorAll('audio')) if (a !== player) a.pause();
        });
        player.onerror = () => status('Could not play this take. Reopen the cue or preview it again.', true);
      });
      for (const box of takes.querySelectorAll('[data-slot]')) {
        const player = box.querySelector('audio');
        const captions = slots[box.dataset.slot].captions;
        const caption = box.querySelector('.speech-caption');
        const sync = () => {
          caption.textContent = captions.find(([a,b]) => a <= player.currentTime && player.currentTime < b)?.[2] || '';
        };
        player.onplay = () => {
          const paint = () => {
            sync();
            if (dialog.open && !player.paused) requestAnimationFrame(paint);
          };
          paint();
        };
        player.onseeked = sync;
        const accept = box.querySelector('[data-action^="accept-"]');
        if (accept) {
          const update = () => { accept.disabled = !!box.querySelector('input:not(:checked)'); };
          box.onchange = update;
          update();
        }
      }
    }
    function renderEditor(card) {
      clear();
      const p = engine(card.profile);
      const usable = p?.usable;
      const voices = p?.voices || [];
      const voice = voices.length && !voices.includes(card.voice) ? '' : card.voice;
      const local = card.profile === 'kokoro';
      const notes = p?.controls.includes('instructions');
      const speed = p?.controls.includes('speed');
      const src = state.source;
      editor.innerHTML = `<div class="row"><h3 class="section-h">${esc(src.speaker)} voice card</h3>
        <span class="muted">${state.override ? 'Cue override saved' : 'Using speaker defaults'}</span></div>
        <div class="form-grid">
          <label>Speech profile<select name="profile">${!p ? option(card.profile, 'Unavailable profile', true, true) : ''}
            ${profiles.map(q => option(q.id, `${q.name}${q.usable ? '' : ' (connect first)'}`, q.id === card.profile, !q.usable)).join('')}</select></label>
          <label>Voice${voices.length ? `<select name="voice" required>${!voice ? option('', 'Choose a voice', true) : ''}
            ${voices.map(v => option(v, local ? `${v} (${state.playback[v]}% playback)` : v, v === voice)).join('')}</select>` :
            `<input type="text" required maxlength="128" name="voice" value="${esc(voice)}">`}</label>
          ${speed ? `<label>Native speed (x)<input type="number" name="speed" step="any" required min="${local ? .5 : .25}" max="${local ? 2 : 4}" value="${esc(card.speed ?? 1)}"></label>` : ''}
          <label>Local mix gain (dB)<input type="number" name="gain" min="-18" max="12" required step="any" value="${esc(card.gain)}"></label>
        </div>
        ${!usable ? '<div class="issue error">Verify this speech profile in Connections or choose Kokoro.</div>' : ''}
        ${local ? '<div class="muted">Offline Kokoro. Profile playback changes pitch and speed together. Native speed adjusts delivery before playback.</div>' : ''}
        <label>Pronunciation (one word=respelling per line)<textarea rows="2" name="pronunciation" maxlength="2000">${esc(card.pronunciation)}</textarea></label>
        <div class="muted">Local substitutions change the spoken input, not the script or captions.</div>
        ${notes ? `<h3 class="section-h">Descriptive directions</h3><div class="muted">Requests to the model, not exact controls.</div>
          <div class="form-grid">${directions.map(k => `<label>${k[0].toUpperCase() + k.slice(1)}<input type="text" maxlength="240" name="${k}" value="${esc(card[k] || '')}"></label>`).join('')}</div>` :
          '<div class="muted">This voice cannot follow performance notes. No directions will be sent.</div>'}
        ${src.direction ? `<div class="speech-text">Script direction (${notes ? 'included' : 'local only'}): ${esc(src.direction)}</div>` : ''}
        <div class="actions">${button('speaker', 'Save speaker defaults')}${button('cue', 'Save cue override')}
          ${state.override ? button('inherit', 'Use speaker defaults') : ''}</div>
        <div class="muted">Defaults apply to this speaker in this episode. Cue overrides keep their own settings. Saving does not generate or select a take.</div>
        <div class="actions">${button('preview-A', 'Preview A', 'primary')}${button('preview-B', 'Preview B')}</div>`;
      for (const b of editor.querySelectorAll('[data-action]:not([data-action="inherit"])')) b.disabled = !usable;
      editor.elements.profile.onchange = () => {
        const q = current();
        renderEditor({profile: q.id, voice: q.voices[0] || '', gain: editor.elements.gain.value,
          pronunciation: editor.elements.pronunciation.value});
        editor.elements.profile.focus();
      };
    }
    function settings() {
      const data = Object.fromEntries(new FormData(editor));
      data.gain = Number(data.gain);
      if ('speed' in data) data.speed = Number(data.speed);
      return {settings: data, profile_version: current().version};
    }
    function cancel() {
      if (!running) return;
      status('Stopping audition...');
      post('cancel', {token: running}).catch(e => status(e.message, true));
    }
    function close() {
      if (dirty && !confirm('Discard unsaved voice settings?')) return;
      cancel();
      dialog.close();
    }
    dialog.oncancel = e => { e.preventDefault(); close(); };
    dialog.onclose = () => {
      document.removeEventListener('profileschanged', changed);
      for (const a of takes.querySelectorAll('audio')) a.pause();
      dialog.remove();
      if (refresh) load(true);
    };
    const changed = () => { clear(); cancel(); status('Speech profiles changed. Reopen the cue before generating.', true); };
    document.addEventListener('profileschanged', changed);
    editor.onsubmit = e => e.preventDefault();
    editor.oninput = () => { dirty = true; clear(); };
    dialog.onclick = e => {
      const action = e.target.closest('[data-action]')?.dataset.action;
      if (!action) return;
      if (action === 'close') return close();
      if (action === 'cancel') return cancel();
      if (busy) return;
      const [verb, slot] = action.split('-');
      if (verb === 'copy') {
        if (dirty && !confirm('Replace the unsaved settings with this take?')) return;
        renderEditor((slot === 'selected' ? state.selected : state.slots[slot]).settings);
        dirty = true;
        editor.elements.profile.focus();
      } else if (verb === 'accept' || verb === 'restore') {
        const box = e.target.closest('[data-slot]');
        if (!box && !confirm('Remove the selected take and restore the original voice for this cue?')) return;
        clear();
        run('Updating mix selection...', async () => {
          state = await post('accept', {slot: slot || null, confirmed: true,
            reviewed: !!box?.querySelector('[name=reviewed]')?.checked,
            replace_recording: !!box?.querySelector('[name=replace]')?.checked});
          refresh = true;
          if (!dialog.open) { load(true); return; }
          renderTakes();
          return 'Mix selection saved. Run audio.py to rebuild the tracks.';
        });
      } else if (verb === 'generate' && pending) {
        const {body, token, remote} = pending;
        running = token;
        clear();
        run(remote ? 'Waiting for the speech service...' : 'Preparing the local take...', async () => {
          state = await post('generate', {...body, token, confirmed: true});
          if (!dialog.open) return;
          renderTakes();
          return `Take ${body.slot} ready. Listen and check the words and timing.`;
        });
      } else if (verb === 'preview') {
        if (!editor.reportValidity()) return;
        clear();
        const body = {...settings(), slot};
        run('Preparing request preview...', async () => {
          const view = await post('preview', body);
          if (!dialog.open) return;
          pending = {body, token: view.token, remote: view.remote};
          preview.innerHTML = `<h3 class="section-h" tabindex="-1">${view.remote ? 'Send this one line?' : 'Local audition'} · ${slot}</h3>
            ${details(view.request)}<div>Local mix gain: ${esc(view.gain)} dB</div>
            <div class="muted">${view.remote ? 'One speech request, possibly billable. No media or other cues will be sent.' :
              view.cached ? 'Cached audio. No model call.' : 'Offline Kokoro. Nothing leaves this computer.'}
              ${state.slots[slot] ? `This replaces audition ${slot}, not your mix selection.` : ''}</div>
            <div class="actions">${button('generate', view.remote ? `Send and generate ${slot}` : view.cached ? `Use cached take ${slot}` : `Generate ${slot} offline`, 'primary')}
              ${button('dismiss', 'Cancel')}</div>`;
          preview.hidden = false;
          requestAnimationFrame(() => preview.querySelector('h3')?.focus());
        });
      } else if (verb === 'dismiss') {
        clear();
        editor.querySelector('[data-action^="preview-"]').focus();
      } else if (['cue','speaker','inherit'].includes(verb)) {
        if (verb !== 'inherit' && !editor.reportValidity()) return;
        if (verb === 'inherit' && !confirm('Remove this cue override and use the speaker defaults?')) return;
        clear();
        run('Saving voice settings...', async () => {
          state = await post('save', {scope: verb, ...(verb === 'inherit' ? {} : settings())});
          dirty = false;
          renderEditor(state.override || state.card);
          return verb === 'speaker' && state.override ? 'Speaker defaults saved. This cue keeps its override.' : 'Voice settings saved.';
        });
      }
    };
    document.body.append(dialog);
    dialog.showModal();
    run('Loading voice settings...', async () => {
      const [data, list] = await Promise.all([post('state'), Connections.profiles()]);
      if (!dialog.open) return;
      state = data;
      profiles = [{id:'kokoro', name:'Kokoro (offline)', controls:['speed'], voices:data.voices, usable:true, version:'local'},
        ...list.filter(p => p.purpose === 'speech')];
      const src = data.source;
      panel('source').innerHTML = `<div class="mono-meta">${esc(src.speaker)} · ${src.start.toFixed(3)}s · ${src.available.toFixed(3)}s available</div>
        <strong class="speech-text">${esc(src.text)}</strong>${src.opening ? `<div class="muted">Required opening: ${esc(src.opening)}</div>` : ''}`;
      renderTakes();
      renderEditor(state.override || state.card);
    });
  }
  window.Speech = {open};
})();
