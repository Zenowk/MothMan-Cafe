/* Calm 4-view Studio Hub: Overview, Pipeline, Viral Radar, and Agents. */
(() => {
  'use strict';
  let state = null;
  let subtab = 'overview';
  let nicheFilter = 'all';
  let perfPlatform = 'all';
  let perfSort = 'recent';
  let promptOut = '';
  let promptMeta = '';
  let scheduleInfo = null;
  const OMP_MODEL_GROUPS = [
    ['Claude (Anthropic)', [
      ['claude-opus-5-6', 'Claude Opus 5.6'],
      ['claude-opus-5-5', 'Claude Opus 5.5'],
      ['claude-sonnet-5-6', 'Claude Sonnet 5.6'],
      ['claude-sonnet-5-5', 'Claude Sonnet 5.5'],
      ['claude-sonnet-4-6', 'Claude Sonnet 4.6'],
      ['opus', 'Latest Opus'],
      ['sonnet', 'Latest Sonnet'],
    ]],
    ['OpenAI / Codex (Astra & Sol)', [
      ['gpt-6.3-astra', 'GPT 6.3 Astra'],
      ['gpt-6.2-astra', 'GPT 6.2 Astra'],
      ['gpt-6-astra', 'GPT 6 Astra'],
      ['gpt-6.2-sol', 'GPT 6.2 Sol'],
      ['gpt-6.1-sol', 'GPT 6.1 Sol'],
      ['gpt-6-sol', 'GPT 6 Sol'],
    ]],
    ['Gemini (Google)', [
      ['gemini-4-neon', 'Gemini Neon'],
      ['gemini-helium-high', 'Gemini Helium'],
      ['gemini-2.5-pro', 'Gemini 2.5 Pro'],
      ['gemini-2.5-flash', 'Gemini 2.5 Flash'],
    ]],
  ];
  const KNOWN_OMP_MODELS = new Set(['auto', ...OMP_MODEL_GROUPS.flatMap(([, items]) => items.map(([id]) => id))]);

  let loading = false;
  let pollTimer = null;
  let ompRunner = 'omp';
  let t3Team = {};
  const refPictures = {};
  const T3_MODELS = [
    ['Claude', 'claudeAgent', ['claude-opus-5-6', 'claude-sonnet-5-6', 'claude-haiku-5-5', 'claude-fable-5-2', 'claude-opus-5-5', 'claude-sonnet-5-5']],
    ['Codex (ChatGPT)', 'codex', ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6.1-terra', 'gpt-6-luna']],
    ['Antigravity (Gemini)', 'antigravity', ['gemini-4-neon', 'gemini-4-carbon', 'gemini-helium', 'gemini-4-hydrogen']],
  ];
  // [primary, backup]. Each backup uses another provider, since a usage limit covers the whole account.
  const T3_RECOMMENDED = {
    lead: ['claudeAgent/claude-sonnet-5-6'],
    research_radar: ['claudeAgent/claude-sonnet-5-6', 'antigravity/gemini-4-carbon'],
    script: ['claudeAgent/claude-opus-5-6', 'codex/gpt-6.3-astra'],
    prose_doctor: ['claudeAgent/claude-opus-5-6', 'codex/gpt-6.3-astra'],
    concept_art: ['codex/gpt-6.3-astra'],
    sculptor: ['claudeAgent/claude-opus-5-6', 'codex/gpt-6.3-astra'],
    model_rig: ['claudeAgent/claude-opus-5-6', 'codex/gpt-6.3-astra'],
    animation_qa: ['claudeAgent/claude-opus-5-6', 'codex/gpt-6.3-astra'],
    render_critic: ['antigravity/gemini-4-neon', 'codex/gpt-6.3-astra'],
  };

  function t3Select(key, label, blank, recommended) {
    const current = t3Team[key] || '';
    const known = T3_MODELS.some(([, provider, ids]) => ids.some(id => `${provider}/${id}` === current));
    const option = (value, text) => `<option value="${esc(value)}"${current === value ? ' selected' : ''}>${esc(text)}${value && value === recommended ? ' (recommended)' : ''}</option>`;
    return `<label>${esc(label)}
      <select class="st-select" style="width:100%;min-width:0" data-t3-stage="${esc(key)}">
        ${option('', blank)}
        ${current && !known ? option(current, current) : ''}
        ${T3_MODELS.map(([group, provider, ids]) => `<optgroup label="${esc(group)}">${ids.map(id => option(`${provider}/${id}`, id)).join('')}</optgroup>`).join('')}
      </select></label>`;
  }

  function t3Panel(installed) {
    const rows = ['lead', ...state.stage_order].map(key => {
      const [primary, backup] = T3_RECOMMENDED[key] || [];
      const label = key === 'lead' ? 'Lead agent' : state.stage_labels[key];
      return t3Select(key, label, key === 'lead' ? 'Project default' : 'Same as lead', primary)
        + (key === 'lead' ? '<span></span>' : t3Select(`backup_${key}`, `${label}: backup`, 'No backup', backup));
    });
    return `<section class="studio-card" aria-label="T3 Code team">
      <div class="studio-card-head"><strong>T3 Code team</strong>
        <span class="studio-bar-group">
          <button class="btn ghost" type="button" id="st-t3-recommended">Fill recommended</button>
          <button class="btn ghost" type="button" id="st-t3-save">Save T3 settings</button></span></div>
      <div class="studio-mono">${installed ? 'Used by Start T3 Code. If a model is out of usage, pick another here before starting. The lead switches a stage to its backup if it hits a limit mid-run. The lead itself has no backup, so change it by hand.' : 'T3 CLI missing. Enable the t3 command in T3 Code and reopen Review.'}</div>
      <div class="studio-grid st-t3-team" style="grid-template-columns:repeat(2,minmax(0,1fr))">${rows.join('')}</div>
    </section>`;
  }
  let ompModel = 'auto';
  let ompThinking = 'medium';
  let ompCustomMode = false;
  let ompExperiment = 50;
  let ompPresets = {
    genre_primary: 'auto',
    genre_blend: 'none',
    genre_ratio: '70/30',
    style: 'auto',
    renderer: 'auto',
    opening_policy: 'free',
    voice_source: 'auto',
    voice: 'auto',
    cast_mode: 'auto',
    voice_fx: 'auto',
    audio_mix: 'clean_tiktok',
    format: 'standalone',
    aspect: '9:16',
    monster_mode: 'auto',
    recurring_cast: 'auto',
    gpu_yield_ms: '60',
    render_fps: '24',
    direction_note: '',
    idea_seed: '',
    world_note: '',
    creature_note: '',
    impact_frames: 'off',
    references: [],
    notes_id: '',
  };
  let host = null;
  // What the creator writes for one video. Each box saves itself and goes to the writer and the director.
  const NOTE_BOXES = [
    ['idea_seed', 'st-idea-seed', 'Your idea', 'The premise, a twist, a character or a joke. Leave it blank and the writer finds six premises in your chosen kind of video.'],
    ['world_note', 'st-world-note', 'World it is based on', 'A game, anime, movie, show or meme, and what matters about it. Example: a ninja village anime, the exam arc, everyone is too serious. Links and file paths work too.'],
    ['creature_note', 'st-creature-note', 'Creatures, monsters and villains', 'Who he is up against and who helps. Example: a three metre demon king with a red cape who is scared of geese, and a tiny blue slime with a crown.'],
  ];
  const genreBlendLabel = p => {
    const pri = p.genre_primary || 'auto';
    const bld = p.genre_blend || 'none';
    const rat = p.genre_ratio || '70/30';
    if (pri === 'auto' && bld === 'none') return '';
    const lead = pri === 'auto' ? 'auto' : pri;
    return (bld !== 'none' && bld !== pri) ? `${lead}+${bld} (${rat})` : lead;
  };
  const DEFAULT_ELEVENLABS_VOICES = [
    { id: '21m00Tcm4TlvDq8ikWAM', label: 'Rachel' },
    { id: 'EXAVITQu4vr4xnSDxMaL', label: 'Sarah' },
    { id: 'ErXwobaYiN019PkySvjV', label: 'Antoni' },
    { id: 'pNInz6obpgDQGcFmaJgB', label: 'Adam' },
    { id: 'TxGEqnHWrfWFTfGW9XjX', label: 'Josh' },
    { id: 'VR6AewLTigWG4xSOukaG', label: 'Arnold' },
  ];
  const KOKORO_VOICES = [
    ['auto', 'Auto (vary per variant)'],
    ['classic', 'classic (1.3x)'],
    ['adam', 'adam (1.0x)'],
    ['deep', 'deep (0.84x)'],
    ['gruff', 'gruff (1.12x)'],
    ['soft', 'soft (1.04x)'],
    ['mom', 'mom (1.12x)'],
    ['girl', 'girl (1.5x)'],
  ];
  let customVoiceMode = false;
  let presetsDrawerOpen = false;
  const elevenVoices = () => {
    const list = state?.speech_voices?.elevenlabs;
    return Array.isArray(list) && list.length ? list : DEFAULT_ELEVENLABS_VOICES;
  };
  const voiceLabel = p => {
    const v = String(p.voice || 'auto');
    if (p.voice_source === 'none') return 'no voice';
    if (p.voice_source === 'elevenlabs') {
      if (!v || v === 'auto') return 'auto EL';
      const match = elevenVoices().find(item => item.id === v);
      return match ? match.label : v.slice(0, 10);
    }
    return v || 'auto';
  };
  const voiceControlHtml = p => {
    const src = p.voice_source || 'auto';
    const cur = String(p.voice || 'auto');
    if (src === 'none') {
      return `<label>Voice Profile<select name="voice" id="st-voice-select" disabled><option value="auto" selected>None (diegetic SFX only)</option></select></label>`;
    }
    if (src === 'elevenlabs') {
      const list = elevenVoices();
      const known = cur === 'auto' || list.some(item => item.id === cur);
      const useCustom = customVoiceMode || (!known && cur !== 'auto');
      return `<label>ElevenLabs Voice<select name="voice" id="st-voice-select">
        <option value="auto"${!useCustom && cur === 'auto' ? ' selected' : ''}>Auto (best ElevenLabs voice)</option>
        ${list.map(item => `<option value="${esc(item.id)}"${!useCustom && cur === item.id ? ' selected' : ''}>${esc(item.label)} (${esc(item.id.slice(0, 8))})</option>`).join('')}
        <option value="__custom__"${useCustom ? ' selected' : ''}>Custom Voice ID...</option>
      </select></label>${useCustom ? `<label>Custom ElevenLabs ID<input id="st-voice-custom" name="voice_custom" value="${esc(cur === 'auto' ? '' : cur)}" maxlength="64" placeholder="Paste Voice ID (e.g. 21m00Tcm4TlvDq8ikWAM)"></label>` : ''}`;
    }
    if (src === 'provider_speech') {
      return `<label>Provider Voice ID<input id="st-voice-custom" name="voice" value="${esc(cur || 'auto')}" maxlength="128" placeholder="auto or provider voice ID..."></label>`;
    }
    return `<label>Kokoro Voice<select name="voice" id="st-voice-select">
      ${KOKORO_VOICES.map(([val, lbl]) => `<option value="${esc(val)}"${cur === val ? ' selected' : ''}>${esc(lbl)}</option>`).join('')}
    </select></label>`;
  };
  const presetSummary = p => {
    const g = genreBlendLabel(p);
    return `${g ? g + ' · ' : ''}${p.voice_source} · ${voiceLabel(p)} voice · ${p.style} · ${p.renderer || 'auto'} · ${p.audio_mix} · ${p.aspect}`;
  };

  const activeSliderNiche = (presets = ompPresets) => {
    const base = (nicheFilter && nicheFilter !== 'all')
      ? nicheFilter
      : ([...new Set((state?.channels || []).map(c => String(c.niche || '').trim().toLowerCase()).filter(Boolean))].sort().join(', ') || 'your niche');
    const pri = presets?.genre_primary || 'auto';
    const bld = presets?.genre_blend || 'none';
    const rat = presets?.genre_ratio || '70/30';
    if (pri === 'auto' && bld === 'none') return base;
    const lead = pri === 'auto' ? base : pri;
    return (bld !== 'none' && bld !== pri) ? `${lead}+${bld} (${rat})` : lead;
  };
  const expInfo = (raw, niche) => {
    const val = Math.max(0, Math.min(100, Math.round(Number(raw ?? 50))));
    const label = (niche || '').trim() || 'your niche';
    if (val <= 25) return { level: val, band: 'Safe / Proven', hint: `Stay close to what worked in ${label}` };
    if (val <= 60) return { level: val, band: 'Balanced', hint: `One new thing for this channel, in ${label}` };
    if (val <= 85) return { level: val, band: 'Bold', hint: `A premise nobody expects from ${label}` };
    return { level: val, band: 'Wild Lab', hint: `Swing for something nobody has seen in ${label}` };
  };

  // A video that starts takes its notes with it. Empty those boxes here too, and keep anything newer being typed.
  const adoptNotes = sched => {
    const saved = sched?.presets;
    if (!saved || (saved.notes_id || '') === (ompPresets.notes_id || '')) return false;
    const tidy = s => String(s || '').split('\n').map(l => l.trim().split(/\s+/).join(' ')).join('\n').trim();
    NOTE_BOXES.forEach(([key]) => {
      const mine = tidy(ompPresets[key]);
      if (!mine || (sched.used_notes || []).some(u => u[key] === mine)) ompPresets[key] = saved[key] || '';
    });
    ompPresets.references = saved.references || [];
    ompPresets.notes_id = saved.notes_id || '';
    return true;
  };
  const call = async (action, body = {}) => {
    const res = await api('/api/studio/' + action, body);
    if (adoptNotes((res?.state || res)?.schedule)) setTimeout(() => {      // after the caller has stored the new state
      const at = document.activeElement?.id;
      if (!host?.isConnected || !state) return;
      repaintWhileTyping(host);
      if (at && document.activeElement?.id !== at) document.getElementById(at)?.focus();
    });
    return res;
  };
  const activeNiche = () => (nicheFilter === 'all' ? 'horror' : nicheFilter);
  const matchNiche = item => nicheFilter === 'all' || (item.niche || 'horror') === nicheFilter;
  const err = e => toast(e.message || String(e), true);
  const safeHref = raw => {
    try { const u = new URL(raw); return u.protocol === 'https:' ? u.href : ''; }
    catch { return ''; }
  };
  const copy = async (txt, msg = 'Copied prompt') => {
    try { await navigator.clipboard.writeText(txt); toast(msg); }
    catch { toast('Copy failed; select text in the box below.', true); }
  };
  const verdictCls = v => v === 'VIRAL_CANDIDATE' ? 'st-done' : (v === 'REVISE' ? 'st-waiting' : (v === 'SWIPE_PAST' ? 'st-blocked' : ''));
  const fmtStamp = iso => iso ? String(iso).slice(0, 16).replace('T', ' ') + 'Z' : 'Never';

  async function refresh(container) {
    if (loading) return;
    loading = true;
    try {
      state = await call('state');
      if (state.schedule && !scheduleInfo) {
        scheduleInfo = state.schedule;
        t3Team = { ...state.role_defaults, ...state.schedule.t3_team };
        if (state.schedule.omp_runner) ompRunner = state.schedule.omp_runner;
        if (state.schedule.omp_model) ompModel = state.schedule.omp_model;
        if (state.schedule.omp_thinking) ompThinking = state.schedule.omp_thinking;
        if (state.schedule.experiment_level != null) ompExperiment = Number(state.schedule.experiment_level);
        if (state.schedule.presets && typeof state.schedule.presets === 'object') {
          ompPresets = { ...ompPresets, ...state.schedule.presets };
        }
      }
      repaintWhileTyping(container);
    } catch (e) { err(e); }
    finally { loading = false; }
  }

  function renderPromptBox() {
    if (!promptOut) return '';
    return `<div class="studio-section">
      <h3><span class="studio-mono">${esc(promptMeta)}</span><button class="btn ghost" id="st-copy-out" type="button">Copy Again</button></h3>
      <textarea class="studio-prompt" id="st-prompt-box" readonly>${esc(promptOut)}</textarea>
    </div>`;
  }

  function viewOverview(ctx) {
    const { channels, radarChannels, radarIdeas, metrics, dailyOverview, brief, lastSync, sched, omp } = ctx;
    const plats = Object.entries(metrics.platforms || {});
    const streaks = plats.filter(([, info]) => info.streak_signal);
    const schedOn = Boolean(sched.enabled);
    const autoChainOn = Boolean(sched.auto_next_on_approve);
    const ompRunning = Boolean(omp && omp.running);
    const overviewCards = Object.entries(dailyOverview || {}).map(([p, ov]) => `<div class="studio-card">
      <div class="studio-card-head"><span class="studio-mono">${esc(p.toUpperCase())} ${esc(ov.days || 0)}D OVERVIEW</span><span class="st-pill st-done">${esc(ov.active_days || 0)} active days</span></div>
      <div class="studio-kpi">${esc(Number(ov.total_views || 0).toLocaleString())}</div>
      <div class="studio-mono">views · ${esc(ov.like_rate_pct || 0)}% likes · ${esc(Number(ov.total_comments || 0).toLocaleString())} comments · ${esc(Number(ov.total_shares || 0).toLocaleString())} shares</div>
    </div>`).join('');
    const kpis = plats.length
      ? plats.map(([p, info]) => `<div class="studio-card">
          <div class="studio-card-head"><span class="studio-mono">${esc(p.toUpperCase())}</span>${info.streak_signal ? '<span class="st-pill st-done">Streak</span>' : '<span class="st-pill st-watch">Experiment</span>'}</div>
          <div class="studio-kpi">${esc(Math.round(info.median_views || 0).toLocaleString())}</div>
          <div class="studio-mono">median views · ${esc(info.total_posts)} posts · ${esc(info.hit_count_window || 0)} hits (3x+)</div>
        </div>`).join('')
      : `<div class="studio-empty">No channel stats pulled yet. Add your channel below and click <strong>Run Automation Now</strong>.</div>`;

    const statusBadge = c => {
      const st = c.last_status || 'pending';
      const cls = st === 'ok' ? 'st-done' : (st === 'gated' || st === 'error' ? 'st-blocked' : 'st-watch');
      const txt = st === 'ok' ? `pulled ${c.last_count || 0}` : st;
      return `<span class="st-pill ${cls}" title="${esc(c.last_message || '')}">${esc(txt)}</span>`;
    };

    const isCustomModel = ompCustomMode || !KNOWN_OMP_MODELS.has(ompModel);
    const modelOptionsHtml = `<option value="auto"${!isCustomModel && ompModel === 'auto' ? ' selected' : ''}>Auto (harness default)</option>` + OMP_MODEL_GROUPS.map(([group, items]) =>
      `<optgroup label="${esc(group)}">${items.map(([id, label]) =>
        `<option value="${esc(id)}"${!isCustomModel && ompModel === id ? ' selected' : ''}>${esc(label)}</option>`
      ).join('')}</optgroup>`
    ).join('') + `<option value="__custom__"${isCustomModel ? ' selected' : ''}>Custom model ID...</option>`;

    const runners = (state && Array.isArray(state.installed_runners) && state.installed_runners.length)
      ? state.installed_runners
      : [
          { id: 'omp', label: 'OMP (CLI)', installed: true },
          { id: 'codex', label: 'Codex CLI (Astra/Sol)', installed: false },
          { id: 'freehand', label: 'Freehand Desktop (Astra)', installed: false },
        ];
    const runnerOptionsHtml = runners.map(r =>
      `<option value="${esc(r.id)}"${ompRunner === r.id ? ' selected' : ''}>${esc(r.label)}${r.installed ? '' : ' (not found)'}</option>`
    ).join('');
    const isT3 = ompRunner === 't3';
    const t3Installed = runners.some(r => r.id === 't3' && r.installed);
    const currentRunner = ompRunning ? omp.runner : ompRunner;
    const activeRunnerLabel = currentRunner === 't3' ? 'T3 Code' : currentRunner.toUpperCase();
    const startBtnLabel = isT3 ? 'Start T3 Code' : ompRunner === 'freehand'
      ? 'Open Freehand + Copy Prompt'
      : (ompRunner === 'codex' ? 'Start Codex' : 'Start OMP');

    return `
      <section class="auto-hero" aria-label="Automated daily pipeline">
        <div class="auto-hero-top">
          <div>
            <h2>
              <span>Automated Pipeline (${esc(activeRunnerLabel)})</span>
              <span class="st-pill ${ompRunning ? 'st-running' : (schedOn ? 'st-done' : '')}">${ompRunning ? `Running · PID ${esc(omp.pid || '?')}` : (schedOn ? `Daily ON · ${esc(sched.time || '08:00')}` : 'Idle (manual start)')}</span>
            </h2>
            <div class="studio-mono" style="margin-top:4px">
              Last sync: ${esc(fmtStamp(lastSync?.timestamp))} · Last run: ${esc(fmtStamp(sched.last_run_at))} · Stops strictly at review/&lt;slug&gt;/
            </div>
          </div>
          <div class="studio-bar-group">
            ${ompRunning
              ? omp.runner === 't3' ? '<span class="studio-mono">Follow progress, answer questions or stop the thread in T3 Code.</span>'
                : `<button class="btn ghost-bad" id="st-omp-stop" type="button">Stop ${esc((omp.runner || ompRunner).toUpperCase())}</button>`
              : `<select id="st-omp-runner" class="st-select" aria-label="Automation harness">
                  ${runnerOptionsHtml}
                </select>
                ${isT3 ? '' : `<select id="st-omp-model" class="st-select" aria-label="OMP model">
                  ${modelOptionsHtml}
                </select>
                ${isCustomModel ? `<input id="st-omp-model-custom" class="st-input-mono" type="text" aria-label="Custom OMP model ID" value="${esc(ompModel)}" placeholder="e.g. openai/gpt-6.3-astra">` : ''}
                ${ompRunner === 'freehand' ? '' : `<select id="st-omp-thinking" class="st-select" aria-label="OMP thinking effort">
                  <option value="low"${ompThinking === 'low' ? ' selected' : ''}>Low</option>
                  <option value="medium"${ompThinking === 'medium' ? ' selected' : ''}>Medium</option>
                  <option value="high"${ompThinking === 'high' ? ' selected' : ''}>High</option>
                  <option value="xhigh"${ompThinking === 'xhigh' ? ' selected' : ''}>XHigh</option>
                  <option value="max"${ompThinking === 'max' ? ' selected' : ''}>Max</option>
                </select>`}`}
                <button class="btn primary" id="st-omp-start" type="button"${isT3 && !t3Installed ? ' disabled' : ''}>${esc(startBtnLabel)}</button>`}
            <button class="btn ${autoChainOn ? 'ok' : 'ghost'}" id="st-auto-chain" type="button" title="When ON, approving a video automatically launches the next run in the selected harness">Auto-next on approve: ${autoChainOn ? 'ON' : 'OFF'}</button>
            <button class="btn ghost" id="st-run-now" type="button">Prepare Brief Only</button>
            <button class="btn ghost" id="st-pull" type="button">Pull Stats Only</button>
          </div>
        </div>
        ${isT3 && !ompRunning ? t3Panel(t3Installed) : ''}
        ${ompRunning && omp.mode === 'console' ? `<div class="studio-card" style="gap:4px">
          <div class="studio-card-head">
            <span class="studio-mono"><strong>OMP Terminal Active</strong> · ${esc(omp.model || ompModel)} · ${esc(omp.thinking || ompThinking)} · PID ${esc(omp.pid || '?')}</span>
          </div>
          <div class="studio-mono">OMP is open in a separate terminal window (PID ${esc(omp.pid || '?')}, ${esc(omp.model || ompModel)} · ${esc(omp.thinking || ompThinking)}). Watch or interact in that window, or click Stop OMP to close it.</div>
        </div>` : ''}
        ${((ompRunning && omp.mode !== 'console') || omp?.log_tail || (omp?.runner === 't3' && omp.exit_code != null)) ? `<div class="studio-card" style="gap:6px">
          <div class="studio-card-head">
            <span class="studio-mono"><strong>${omp.runner === 't3' ? (omp.exit_code === 2 ? 'Answer in T3 Code' : omp.exit_code ? 'T3 Code run failed' : 'T3 Code result') : 'Live OMP Log'}</strong>${omp.exit_code != null && !ompRunning ? ` · exited (${esc(omp.exit_code)})` : ''}</span>
            <button class="btn ghost" id="st-omp-refresh" type="button" style="padding:2px 8px;font-size:.74rem">Refresh Log</button>
          </div>
          <textarea class="studio-prompt" id="st-omp-log" readonly style="min-height:130px">${esc(omp.log_tail || (omp.runner === 't3' ? (ompRunning ? 'Waiting for the T3 Code thread to finish...' : 'Open T3 Code to review this run.') : 'Starting OMP...'))}</textarea>
        </div>` : ''}
        ${(() => {
          const sNiche = activeSliderNiche();
          const exp = expInfo(ompExperiment, sNiche);
          return `<div class="studio-card" style="gap:6px;padding:10px 12px">
            <div class="studio-card-head">
              <span class="studio-mono"><strong id="st-exp-label">Experimentation: ${exp.level}% (${esc(exp.band)}) · ${esc(sNiche)}</strong></span>
              <span class="studio-mono" id="st-exp-hint">${esc(exp.hint)}</span>
            </div>
            <div class="m3-slider-row">
              <span class="studio-mono">Safe 0%</span>
              <input id="st-exp-slider" class="m3-slider" type="range" min="0" max="100" step="5" value="${exp.level}" aria-label="Experimentation level">
              <span class="studio-mono">Wild 100%</span>
            </div>
          </div>`;
        })()}
        <div class="studio-card" style="gap:8px;padding:10px 12px">
          <div class="studio-card-head"><span class="studio-mono"><strong>Kind of video</strong></span></div>
          <div class="preset-strip" role="group" aria-label="Kind of video">
            ${[['auto', { name: 'Auto', engine: 'Takes turns between the kinds that fit your genre.' }], ...Object.entries(state.lanes || {})].map(([k, v]) => `<button type="button" class="btn ${(ompPresets.lane || 'auto') === k ? 'primary' : 'ghost'}" data-lane="${esc(k)}" aria-pressed="${(ompPresets.lane || 'auto') === k}">${esc(v.name)}</button>`).join('')}
          </div>
          <div style="font-size:.84rem">${esc((state.lanes || {})[ompPresets.lane]?.engine || 'Takes turns between the kinds that fit your genre.')}</div>
        </div>
        <div class="studio-card" style="gap:12px;padding:10px 12px">
          <div class="studio-card-head">
            <span class="studio-mono"><strong>Notes for the next video (all optional)</strong></span>
            ${NOTE_BOXES.some(([key]) => ompPresets[key]) || (ompPresets.references || []).length ? '<button class="btn ghost" id="st-notes-clear" type="button" style="padding:2px 8px;font-size:.74rem">Clear all</button>' : '<span class="studio-mono">Saved as you leave each box</span>'}
          </div>
          ${NOTE_BOXES.map(([key, id, label, hint]) => `<label style="display:grid;gap:4px;font-size:.84rem"><strong>${label}</strong>
            <textarea id="${id}" class="studio-prompt" style="min-height:64px" maxlength="1200" placeholder="${esc(hint)}">${esc(ompPresets[key] || '')}</textarea></label>`).join('')}
          <div style="display:grid;gap:6px;font-size:.84rem" id="st-ref-drop">
            <strong>Visual references</strong>
            <span class="studio-mono">Pictures of characters, worlds or a style you like. Drop them here, paste them, or choose files. Astra draws from them and the models are checked against them.</span>
            <div style="display:flex;flex-wrap:wrap;gap:10px">
              ${(ompPresets.references || []).map((r, i) => `<div style="display:grid;gap:4px;width:150px">
                <img data-ref-img="${esc(r.file)}" alt="${esc(r.note || r.kind + ' reference')}" style="width:150px;height:110px;object-fit:cover;border-radius:10px;background:#0002">
                <select data-ref-kind="${i}" aria-label="What this picture shows">${[['character', 'Character'], ['world', 'World'], ['style', 'Style']].map(([k, n]) => `<option value="${k}"${r.kind === k ? ' selected' : ''}>${n}</option>`).join('')}</select>
                <input data-ref-note="${i}" maxlength="200" value="${esc(r.note || '')}" placeholder="What to copy from it" aria-label="What to copy from this picture">
                <button class="btn ghost" data-ref-drop="${i}" type="button" style="padding:2px 8px;font-size:.74rem">Remove</button></div>`).join('')}
              <label class="btn ghost" style="width:150px;height:110px;display:grid;place-items:center;border-style:dashed">Add pictures<input id="st-ref-file" type="file" accept="image/png,image/jpeg,image/webp" multiple style="position:absolute;opacity:0;width:1px;height:1px"></label>
            </div>
          </div>
          <div style="display:grid;gap:6px;font-size:.84rem">
            <strong>Impact frames in fights</strong>
            <div class="preset-strip" role="group" aria-label="Impact frames in fights">
              ${[['off', 'Off'], ['big', 'Biggest hits'], ['all', 'Every hit']].map(([k, n]) => `<button type="button" class="btn ${(ompPresets.impact_frames || 'off') === k ? 'primary' : 'ghost'}" data-impact="${k}" aria-pressed="${(ompPresets.impact_frames || 'off') === k}">${n}</button>`).join('')}
            </div>
            <span class="studio-mono">The picture stops for a third of a second on bold black, white and colour drawings, like an anime punch.</span>
          </div>
        </div>
        <details class="st-drawer" id="st-presets-drawer"${presetsDrawerOpen ? ' open' : ''}>
          <summary>Automation Presets <span class="studio-mono" id="st-presets-summary" style="margin-left:8px;opacity:.8">${esc(presetSummary(ompPresets))}</span></summary>
          <form class="studio-form" id="st-presets-form" style="margin-top:8px">
            <label>Primary Genre<select name="genre_primary">
              <option value="auto"${(ompPresets.genre_primary || 'auto') === 'auto' ? ' selected' : ''}>Auto (from channel)</option>
              <option value="action"${ompPresets.genre_primary === 'action' ? ' selected' : ''}>Action</option>
              <option value="horror"${ompPresets.genre_primary === 'horror' ? ' selected' : ''}>Horror</option>
              <option value="comedy"${ompPresets.genre_primary === 'comedy' ? ' selected' : ''}>Comedy</option>
              <option value="sci-fi"${ompPresets.genre_primary === 'sci-fi' ? ' selected' : ''}>Sci-Fi</option>
              <option value="mystery"${ompPresets.genre_primary === 'mystery' ? ' selected' : ''}>Mystery</option>
              <option value="thriller"${ompPresets.genre_primary === 'thriller' ? ' selected' : ''}>Thriller</option>
              <option value="anime"${ompPresets.genre_primary === 'anime' ? ' selected' : ''}>Anime</option>
              <option value="litrpg"${ompPresets.genre_primary === 'litrpg' ? ' selected' : ''}>LitRPG</option>
              <option value="wuxia"${ompPresets.genre_primary === 'wuxia' ? ' selected' : ''}>Wuxia</option>
              <option value="true-story"${ompPresets.genre_primary === 'true-story' ? ' selected' : ''}>True Story</option>
            </select></label>
            <label>Blend Genre<select name="genre_blend">
              <option value="none"${(ompPresets.genre_blend || 'none') === 'none' ? ' selected' : ''}>None (pure primary)</option>
              <option value="action"${ompPresets.genre_blend === 'action' ? ' selected' : ''}>Action</option>
              <option value="comedy"${ompPresets.genre_blend === 'comedy' ? ' selected' : ''}>Comedy</option>
              <option value="horror"${ompPresets.genre_blend === 'horror' ? ' selected' : ''}>Horror</option>
              <option value="deadpan"${ompPresets.genre_blend === 'deadpan' ? ' selected' : ''}>Deadpan</option>
              <option value="absurd"${ompPresets.genre_blend === 'absurd' ? ' selected' : ''}>Absurd</option>
              <option value="sci-fi"${ompPresets.genre_blend === 'sci-fi' ? ' selected' : ''}>Sci-Fi</option>
              <option value="mystery"${ompPresets.genre_blend === 'mystery' ? ' selected' : ''}>Mystery</option>
              <option value="thriller"${ompPresets.genre_blend === 'thriller' ? ' selected' : ''}>Thriller</option>
              <option value="cosmic"${ompPresets.genre_blend === 'cosmic' ? ' selected' : ''}>Cosmic</option>
              <option value="anime"${ompPresets.genre_blend === 'anime' ? ' selected' : ''}>Anime</option>
              <option value="wuxia"${ompPresets.genre_blend === 'wuxia' ? ' selected' : ''}>Wuxia</option>
            </select></label>
            <label>Blend Ratio<select name="genre_ratio">
              <option value="70/30"${(ompPresets.genre_ratio || '70/30') === '70/30' ? ' selected' : ''}>70/30 (primary lead)</option>
              <option value="80/20"${ompPresets.genre_ratio === '80/20' ? ' selected' : ''}>80/20 (subtle blend)</option>
              <option value="50/50"${ompPresets.genre_ratio === '50/50' ? ' selected' : ''}>50/50 (even hybrid)</option>
              <option value="30/70"${ompPresets.genre_ratio === '30/70' ? ' selected' : ''}>30/70 (blend lead)</option>
            </select></label>
            <label>Visual Style<select name="style">
              <option value="auto"${ompPresets.style === 'auto' ? ' selected' : ''}>Auto (pick best fit)</option>
              <option value="roblox"${ompPresets.style === 'roblox' ? ' selected' : ''}>Roblox 3D (EEVEE)</option>
              <option value="analog"${ompPresets.style === 'analog' ? ' selected' : ''}>Analog VHS / CRT</option>
              <option value="lowpoly"${ompPresets.style === 'lowpoly' ? ' selected' : ''}>PS1 Low-Poly</option>
            </select></label>
            <label>Renderer<select name="renderer">
              <option value="auto"${ompPresets.renderer === 'auto' ? ' selected' : ''}>Auto (EEVEE vs Three.js)</option>
              <option value="eevee"${ompPresets.renderer === 'eevee' ? ' selected' : ''}>Blender EEVEE</option>
              <option value="three"${ompPresets.renderer === 'three' ? ' selected' : ''}>Three.js</option>
            </select></label>
            <label>Voice Engine<select name="voice_source" id="st-voice-source">
              <option value="auto"${ompPresets.voice_source === 'auto' ? ' selected' : ''}>Auto (best available)</option>
              <option value="kokoro"${ompPresets.voice_source === 'kokoro' ? ' selected' : ''}>Kokoro offline</option>
              <option value="elevenlabs"${ompPresets.voice_source === 'elevenlabs' ? ' selected' : ''}>ElevenLabs</option>
              <option value="provider_speech"${ompPresets.voice_source === 'provider_speech' ? ' selected' : ''}>Speech provider</option>
              <option value="none"${ompPresets.voice_source === 'none' ? ' selected' : ''}>None / Diegetic SFX</option>
            </select></label>
            ${voiceControlHtml(ompPresets)}
            <label>Cast Style<select name="cast_mode">
              <option value="auto"${ompPresets.cast_mode === 'auto' ? ' selected' : ''}>Auto (match script)</option>
              <option value="solo"${ompPresets.cast_mode === 'solo' ? ' selected' : ''}>Solo narrator</option>
              <option value="dialogue"${ompPresets.cast_mode === 'dialogue' ? ' selected' : ''}>Multi-character cast</option>
              <option value="diegetic_only"${ompPresets.cast_mode === 'diegetic_only' ? ' selected' : ''}>Sparse diegetic / radio</option>
            </select></label>
            <label>Acoustic / voice_fx<select name="voice_fx">
              <option value="auto"${ompPresets.voice_fx === 'auto' ? ' selected' : ''}>Auto (match scene)</option>
              <option value="clean"${ompPresets.voice_fx === 'clean' ? ' selected' : ''}>Clean / dry</option>
              <option value="radio"${ompPresets.voice_fx === 'radio' ? ' selected' : ''}>Radio</option>
              <option value="phone"${ompPresets.voice_fx === 'phone' ? ' selected' : ''}>Phone / voicemail</option>
              <option value="vhs_mic"${ompPresets.voice_fx === 'vhs_mic' ? ' selected' : ''}>VHS camcorder mic</option>
              <option value="room"${ompPresets.voice_fx === 'room' ? ' selected' : ''}>Echoey room</option>
              <option value="intercom"${ompPresets.voice_fx === 'intercom' ? ' selected' : ''}>Intercom / PA</option>
            </select></label>
            <label>Audio Mix<select name="audio_mix">
              <option value="clean_tiktok"${ompPresets.audio_mix === 'clean_tiktok' ? ' selected' : ''}>TikTok clean (for in-app sound)</option>
              <option value="scored_tiktok"${ompPresets.audio_mix === 'scored_tiktok' ? ' selected' : ''}>Bake score in TikTok</option>
              <option value="no_score"${ompPresets.audio_mix === 'no_score' ? ' selected' : ''}>No score (SFX only)</option>
            </select></label>
            <label>Format<select name="format">
              <option value="standalone"${ompPresets.format === 'standalone' ? ' selected' : ''}>Standalone (61-85s)</option>
              <option value="series"${ompPresets.format === 'series' ? ' selected' : ''}>Series (61-89s each)</option>
            </select></label>
            <label>Aspect<select name="aspect">
              <option value="9:16"${ompPresets.aspect === '9:16' ? ' selected' : ''}>9:16 vertical</option>
              <option value="both"${ompPresets.aspect === 'both' ? ' selected' : ''}>Both 9:16 + 16:9</option>
            </select></label>
            <label>Assets / Monsters<select name="monster_mode">
              <option value="auto"${ompPresets.monster_mode === 'auto' ? ' selected' : ''}>Auto (fit story; fresh if needed)</option>
              <option value="reuse_vault"${ompPresets.monster_mode === 'reuse_vault' ? ' selected' : ''}>Reuse Monster Vault</option>
              <option value="new_rigged"${ompPresets.monster_mode === 'new_rigged' ? ' selected' : ''}>New rigged creature</option>
              <option value="human_cast"${ompPresets.monster_mode === 'human_cast' ? ' selected' : ''}>Human cast</option>
            </select></label>
            <label>Recurring R6 Cast<select name="recurring_cast">
              <option value="auto"${(ompPresets.recurring_cast || 'auto') === 'auto' ? ' selected' : ''}>Auto (reuse fitting characters after story selection)</option>
              <option value="on"${ompPresets.recurring_cast === 'on' ? ' selected' : ''}>On (always use R6 cast + NPCs)</option>
              <option value="off"${ompPresets.recurring_cast === 'off' ? ' selected' : ''}>Off (fresh characters per video)</option>
            </select></label>
            <label>PC Smoothness (GPU Yield)<select name="gpu_yield_ms">
              <option value="60"${(ompPresets.gpu_yield_ms || '60') === '60' ? ' selected' : ''}>Balanced smooth (60ms - recommended)</option>
              <option value="120"${ompPresets.gpu_yield_ms === '120' ? ' selected' : ''}>Extra smooth (120ms)</option>
              <option value="200"${ompPresets.gpu_yield_ms === '200' ? ' selected' : ''}>Background gentle (200ms)</option>
              <option value="0"${ompPresets.gpu_yield_ms === '0' ? ' selected' : ''}>Max speed (0ms - may stutter)</option>
            </select></label>
            <label>Frame Rate (FPS)<select name="render_fps">
              <option value="24"${(ompPresets.render_fps || '24') === '24' ? ' selected' : ''}>24 fps (20% faster, cinematic)</option>
              <option value="30"${ompPresets.render_fps === '30' ? ' selected' : ''}>30 fps (standard)</option>
            </select></label>
            <label style="grid-column:1/-1">Direction note (optional)<input name="direction_note" value="${esc(ompPresets.direction_note || '')}" maxlength="240" placeholder="e.g. crisp lighting, tight pacing, dry delivery..."></label>
            <button class="btn ok" type="submit">Save Presets</button>
          </form>
        </details>
        <div class="pipeline-flow" aria-label="Automated flow">
          ${[['Premise', '10 min, 7 rungs'], ['Script', '25 min, 2 cold readers'], ['Drawings', '15 min, by Astra'], ['Models', '45 min, matched to drawings'], ['Voices', '10 min, timed to takes'], ['Every shot', '40 min, measured proof'], ['Ten seconds', '20 min, critic with sound'], ['Render', '45 min'], ['Package', autoChainOn ? 'Approve starts the next' : 'You approve']].map(([a, b], i) => `<div class="pf-step"><strong>${i + 1}. ${a}</strong><span>${b}</span></div>`).join('')}
        </div>
      </section>

      <div class="studio-section">
        <h3><span>Where It Pulls From</span><span class="studio-mono">Private sources stored in work/ (git-ignored)</span></h3>
        <div class="studio-grid-2">
          <div class="studio-card" style="gap:10px">
            <div class="studio-card-head"><strong>Your Channels (work/channels.json)</strong><span class="studio-mono">${esc(channels.length)} active</span></div>
            <div class="studio-list">
              ${channels.map(c => `<div class="studio-item">
                <div class="studio-item-meta">
                  <strong><span class="source-tag">${esc(c.platform)}</span> ${esc(c.handle)}</strong>
                  <span class="studio-mono">${esc(c.niche || 'general')} · ${esc(c.series_format || 'default')}</span>
                </div>
                <div class="studio-bar-group">
                  ${statusBadge(c)}
                  <button class="btn ghost-bad" data-rm-ch="${esc(c.platform)}" data-rm-url="${esc(c.url)}">Remove</button>
                </div>
              </div>`).join('') || '<div class="studio-empty">No channels configured yet. Add YouTube, TikTok, or Instagram below.</div>'}
            </div>
            <details class="st-drawer" ${channels.length ? '' : 'open'}>
              <summary>Add a private channel</summary>
              <form class="studio-form" id="st-ch-form">
                <label>Platform<select name="platform"><option value="youtube">YouTube</option><option value="tiktok">TikTok</option><option value="instagram">Instagram</option></select></label>
                <label>Handle or URL<input name="url" placeholder="@yourchannel or https://..." required></label>
                <label>Niche<input name="niche" list="st-niches-dl" value="${esc(activeNiche())}"></label>
                <label>Format lane<input name="series_format" value="default" placeholder="e.g. skit, series"></label>
                <button class="btn primary" type="submit">Save Channel</button>
              </form>
            </details>
            ${channels.some(c => c.last_status === 'gated') ? '<div class="studio-mono">TikTok &amp; Instagram require login for automated web pulls (no bypass attempted). Paste exported counts below.</div>' : ''}
            <details class="st-drawer">
              <summary>Quick log / upload export (TikTok / Instagram)</summary>
              <form class="studio-form" id="st-upload-form">
                <label>Platform<select name="platform"><option value="tiktok">TikTok</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option></select></label>
                <label>Format lane<input name="series_format" value="default"></label>
                <label style="grid-column:1/-1">Upload Studio CSV / ZIP export<input type="file" name="file" accept=".csv,.zip,.json" required></label>
                <button class="btn primary" type="submit">Upload Export</button>
              </form>
              <form class="studio-form" id="st-log-form" style="border-top:1px solid var(--line);margin-top:10px">
                <label>Platform<select name="platform"><option value="tiktok">TikTok</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option></select></label>
                <label>Format lane<input name="series_format" value="default"></label>
                <label style="grid-column:1/-1">Or paste one post per line: <code>Title, views, seconds</code><textarea name="bulk_text" rows="3" placeholder="My Short Title, 12400, 68&#10;Part 2, 42.5K, 65" class="st-textarea-mono"></textarea></label>
                <button class="btn ok" type="submit">Log Stats</button>
              </form>
            </details>
          </div>

          <div class="studio-card" style="gap:10px">
            <div class="studio-card-head"><strong>Viral Inspiration Sources (work/viral-radar.json)</strong><button class="btn ghost" type="button" data-st-tab="radar">Open Radar</button></div>
            <div class="studio-list">
              ${radarChannels.slice(0, 4).map(rc => `<div class="studio-item">
                <div class="studio-item-meta">
                  <strong><span class="source-tag">${esc(rc.platform)}</span> ${esc(rc.handle)}${rc.followers ? ` <span class="st-pill">${esc(rc.followers)}</span>` : ''}</strong>
                  <span class="studio-mono">${esc(rc.niche)}${rc.why_viral ? ' · ' + esc(rc.why_viral) : ''}</span>
                </div>
              </div>`).join('') || '<div class="studio-empty">No viral competitor channels tracked yet. Click <strong>Open Radar</strong> to add sources to pull ideas from.</div>'}
              ${radarIdeas.slice(0, 3).map(idea => `<div class="studio-item">
                <div class="studio-item-meta">
                  <strong>${esc(idea.title)}</strong>
                  <span class="studio-mono">idea · ${esc(idea.platform)} · ${esc(idea.views_note || idea.status)}</span>
                </div>
              </div>`).join('')}
            </div>
          </div>
        </div>
        <details class="st-drawer">
          <summary>Optional daily schedule (${schedOn ? 'ON · ' : 'OFF · '}${esc(sched.time || '08:00')})</summary>
          <div class="studio-form">
            <label>Daily time (24h HH:MM)<input id="st-sched-time" value="${esc(sched.time || '08:00')}"></label>
            <label>Optional headless agent CLI<input id="st-sched-cmd" value="${esc(sched.agent_cmd || '')}" placeholder="omp --prewalk @work/daily-loop/agent-prompt.md"></label>
            <button class="btn ghost" id="st-sched-preview" type="button">Preview</button>
            <button class="btn ${schedOn ? 'ghost-bad' : 'ok'}" id="st-sched-toggle" type="button">${schedOn ? 'Pause Daily Loop' : 'Activate Daily Loop'}</button>
          </div>
          ${sched.slash_schedule_prompt ? `<div class="studio-mono" style="margin-top:8px"><strong>/schedule:</strong> ${esc(sched.slash_schedule_prompt)}</div>` : ''}
        </details>
      </div>

      ${streaks.map(([p, info]) => `<div class="studio-item"><span><strong>${esc(p.toUpperCase())} HIT STREAK:</strong> ${esc(info.streak_signal)}</span></div>`).join('')}
      ${(() => {
        const folMap = metrics.followers || {};
        const folEntries = Object.entries(folMap);
        const fmtNet = n => {
          const v = Number(n || 0);
          if (v > 0) return `<span class="st-pill st-done">+${v.toLocaleString()}</span>`;
          if (v < 0) return `<span class="st-pill st-blocked">${v.toLocaleString()}</span>`;
          return '<span class="st-pill">0</span>';
        };
        if (!folEntries.length) return '';
        return `<div class="studio-grid">${folEntries.map(([p, f]) => `<div class="studio-card">
          <div class="studio-card-head"><span class="studio-mono">${esc(p.toUpperCase())} FOLLOWERS</span>${fmtNet(f.net_daily)}</div>
          <div class="studio-kpi">${esc(Number(f.current || 0).toLocaleString())}</div>
          <div class="studio-mono">7d net: ${f.net_7d > 0 ? '+' : ''}${esc(Number(f.net_7d || 0).toLocaleString())} · 30d net: ${f.net_30d > 0 ? '+' : ''}${esc(Number(f.net_30d || 0).toLocaleString())}${f.likes_total ? ' · ' + Number(f.likes_total).toLocaleString() + ' likes' : ''}</div>
          ${(f.history || []).length > 1 ? `<div class="studio-bar-group" style="margin-top:4px">${(f.history || []).slice(0, 5).map(h => `<span class="studio-mono">${esc(h.date.slice(5))}: ${h.net > 0 ? '+' : ''}${esc(h.net)}</span>`).join('')}</div>` : `<div class="studio-mono">${esc(f.days_tracked || 1)} day tracked (net daily updates tomorrow)</div>`}
        </div>`).join('')}</div>`;
      })()}
      <div class="studio-grid">${overviewCards}${kpis}</div>
      ${(() => {
        const allVideos = plats.flatMap(([p, info]) => (info.recent || []).map(v => ({ ...v, platform: v.platform || p })));
        if (!allVideos.length) return '';
        const availPlats = plats.filter(([, info]) => (info.recent || []).length).map(([p]) => p);
        const filtered = allVideos.filter(v => perfPlatform === 'all' || v.platform === perfPlatform);
        const sorted = [...filtered].sort((a, b) => {
          if (perfSort === 'views') return (Number(b.views) || 0) - (Number(a.views) || 0);
          if (perfSort === 'ratio') return (Number(b.ratio) || 0) - (Number(a.ratio) || 0);
          return String(b.date || '').localeCompare(String(a.date || '')) || (Number(b.views) || 0) - (Number(a.views) || 0);
        });
        const topHit = [...filtered].filter(v => ['HIT', 'BREAKOUT'].includes(v.tier)).sort((a, b) => (Number(b.ratio) || 0) - (Number(a.ratio) || 0))[0];
        const lowPost = [...filtered].filter(v => v.tier === 'LOW' && Number(v.views) > 0).sort((a, b) => (Number(a.ratio) || 0) - (Number(b.ratio) || 0))[0];
        const tierCls = t => (t === 'BREAKOUT' || t === 'HIT') ? 'st-done' : (t === 'LOW' ? 'st-blocked' : '');
        const highlights = (topHit || lowPost)
          ? `<div class="studio-grid-2">
              ${topHit ? `<div class="studio-card"><div class="studio-card-head"><span class="studio-mono">TOP HIT · ${esc(topHit.platform.toUpperCase())}</span><span class="st-pill st-done">${esc(Number(topHit.ratio || 0).toFixed(2))}x · ${esc(topHit.tier)}</span></div><div class="perf-title" title="${esc(topHit.title || '')}">${esc(topHit.title || '')}</div><div class="studio-mono">${esc(Number(topHit.views || 0).toLocaleString())} views${topHit.duration ? ' · ' + Math.round(topHit.duration) + 's' : ''}${topHit.date ? ' · ' + esc(topHit.date) : ''}</div></div>` : ''}
              ${lowPost ? `<div class="studio-card"><div class="studio-card-head"><span class="studio-mono">LOWEST RECENT · ${esc(lowPost.platform.toUpperCase())}</span><span class="st-pill st-blocked">${esc(Number(lowPost.ratio || 0).toFixed(2))}x · LOW</span></div><div class="perf-title" title="${esc(lowPost.title || '')}">${esc(lowPost.title || '')}</div><div class="studio-mono">${esc(Number(lowPost.views || 0).toLocaleString())} views${lowPost.duration ? ' · ' + Math.round(lowPost.duration) + 's' : ''}${lowPost.date ? ' · ' + esc(lowPost.date) : ''}</div></div>` : ''}
            </div>`
          : '';
        return `<div class="studio-section">
          <h3>
            <span>Recent Videos Performance</span>
            <span class="studio-bar-group">
              <span class="chips" style="margin:0">
                <button type="button" class="chip ${perfPlatform === 'all' ? 'on' : ''}" data-perf-plat="all">All (${allVideos.length})</button>
                ${availPlats.map(p => `<button type="button" class="chip ${perfPlatform === p ? 'on' : ''}" data-perf-plat="${esc(p)}">${esc(p.charAt(0).toUpperCase() + p.slice(1))}</button>`).join('')}
              </span>
              <select id="st-perf-sort" class="st-select" aria-label="Sort recent videos">
                <option value="recent"${perfSort === 'recent' ? ' selected' : ''}>Most Recent</option>
                <option value="views"${perfSort === 'views' ? ' selected' : ''}>Top Views</option>
                <option value="ratio"${perfSort === 'ratio' ? ' selected' : ''}>Best vs Median</option>
              </select>
              <button type="button" class="btn ghost" id="st-postmortem">Analyze Hits vs Flops</button>
            </span>
          </h3>
          <div class="studio-mono">Live outcomes auto-sync into <code>scroll-judge-playbook.md</code> on every Pull Stats so the Script Writer and Brain Rotter learn from real views.</div>
          ${highlights}
          <div style="overflow:auto">
            <table class="studio-table">
              <thead><tr><th>Platform</th><th>Title</th><th>Views</th><th>vs Median</th><th>Length</th><th>Date</th></tr></thead>
              <tbody>
                ${sorted.slice(0, 20).map(v => `<tr>
                  <td><span class="source-tag">${esc(v.platform)}</span></td>
                  <td class="perf-title-cell" title="${esc(v.title || '')}">${esc(v.title || '')}</td>
                  <td class="studio-mono"><strong>${esc(Number(v.views || 0).toLocaleString())}</strong></td>
                  <td><span class="st-pill ${tierCls(v.tier)}">${esc(Number(v.ratio || 0).toFixed(2))}x · ${esc(v.tier || 'NORMAL')}</span></td>
                  <td class="studio-mono">${v.duration ? Math.round(Number(v.duration)) + 's' : '-'}</td>
                  <td class="studio-mono">${esc(v.date || '-')}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </div>`;
      })()}
      ${brief ? `<div class="studio-section">
        <h3><span>Latest Brief · ${esc(brief.date)}</span><span class="st-pill st-running">${esc(brief.directive?.mode || '')}</span></h3>
        <div class="muted" style="font-size:.9rem">${esc(brief.directive?.summary || '')}</div>
      </div>` : ''}`;
  }

  function viewPipeline(ctx) {
    const { pipelineRuns } = ctx;
    const pill = { done: 'st-done', working: 'st-running', ready: 'st-waiting', stuck: 'st-blocked', finished: 'st-done', later: '' };
    const word = { done: 'done', working: 'working', ready: 'next', stuck: 'stuck', finished: 'done', later: '' };
    return `
      <div class="studio-section">
        <h3><span>Videos in production</span><span class="studio-mono">Nine stages. Each has a time budget and a test it must pass.</span></h3>
        <div class="studio-list">
          ${pipelineRuns.map(run => `<div class="studio-card" style="gap:10px">
            <div class="studio-card-head">
              <div class="studio-bar-group">
                <strong>${esc(run.title)}</strong>
                <span class="st-pill ${pill[run.state] || ''}">${esc(run.state)}</span>
                <span class="studio-mono">${esc(run.lane)} · ${esc(run.minutes)} of ${esc(run.budget)} min used</span>
              </div>
              <div class="studio-bar-group">
                ${run.state === 'finished' ? '' : `<button class="btn primary" type="button" data-pipe-prompt="${esc(run.slug)}">Copy this stage's brief</button>`}
                <button class="btn ghost" type="button" data-pipe-park="${esc(run.slug)}">Drop it</button>
                ${run.state === 'stuck' ? `<button class="btn ghost" type="button" data-pipe-reopen="${esc(run.slug)}">Try this stage again</button>` : ''}
              </div>
            </div>
            ${run.why ? `<div style="font-size:.84rem">${esc(run.why)}</div>` : ''}
            <div class="pipeline-flow">
              ${run.stages.map((st, i) => `<div class="pf-step"${st.state === 'later' ? ' style="opacity:.55"' : ''}>
                <strong>${i + 1}. ${esc(st.label)}</strong>
                <span>${word[st.state] ? `${word[st.state]} · ` : ''}${st.minutes == null ? `${esc(st.budget)} min` : `${esc(st.minutes)} of ${esc(st.budget)} min`}${st.tries ? ` · ${esc(st.tries)} failed` : ''}</span>
              </div>`).join('')}
            </div>
            ${run.stages.filter(st => st.state !== 'done').flatMap(st => st.problems).slice(0, 5).map(x => `<div class="studio-mono">Fix: ${esc(x)}</div>`).join('')}
          </div>`).join('') || '<div class="studio-empty">Nothing in production. Start a video below, or press Start on the Overview.</div>'}
        </div>
        <details class="st-drawer" ${pipelineRuns.length ? '' : 'open'}>
          <summary>Start a video</summary>
          <form class="studio-form" id="st-pipe-form">
            <label>Title<input name="title" placeholder="Two To Four Words" required></label>
            <label>Kind of video<select name="lane"><option value="auto">Auto</option>${Object.entries(state.lanes || {}).map(([k, v]) => `<option value="${esc(k)}">${esc(v.name)}</option>`).join('')}</select></label>
            <label style="grid-column:1/-1">Your idea (optional)<input name="idea" maxlength="1200" placeholder="Leave empty and the writer finds six"></label>
            <button class="btn primary" type="submit">Create</button>
          </form>
        </details>
      </div>`;
  }

  function viewRadar(ctx) {
    const { radarChannels, radarIdeas } = ctx;
    return `
      <div class="studio-section">
        <h3><span>Viral Niche Radar (${esc(nicheFilter === 'all' ? 'All niches' : nicheFilter)})</span><button class="btn primary" id="st-radar-prompt" type="button">Copy Research Prompt</button></h3>
        <div class="studio-grid-2">
          <div class="studio-card" style="gap:10px">
            <strong>Reference Channels</strong>
            <div class="studio-list">
              ${radarChannels.map(rc => {
                const href = safeHref(rc.url);
                return `<div class="studio-item">
                  <div class="studio-item-meta">
                    <strong>[${esc(rc.platform)}] ${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(rc.handle)}</a>` : esc(rc.handle)}${rc.followers ? ` <span class="st-pill">${esc(rc.followers)}</span>` : ''}</strong>
                    <span class="studio-mono">${esc(rc.niche)}${rc.why_viral ? ' · ' + esc(rc.why_viral) : ''}</span>
                  </div>
                  <button class="btn ghost-bad" data-rm-rc="${esc(rc.id)}">Remove</button>
                </div>`;
              }).join('') || '<div class="studio-empty">No reference channels saved yet.</div>'}
            </div>
            <details class="st-drawer">
              <summary>Track viral channel</summary>
              <form class="studio-form" id="st-rc-form">
                <label>Platform<select name="platform"><option value="tiktok">TikTok</option><option value="youtube">YouTube</option><option value="instagram">Instagram</option></select></label>
                <label>Handle<input name="handle" placeholder="@reference" required></label>
                <label>Followers<input name="followers" placeholder="e.g. 45K (10k+)"></label>
                <label>Niche<input name="niche" list="st-niches-dl" value="${esc(activeNiche())}"></label>
                <label>URL (optional)<input name="url" placeholder="https://..."></label>
                <label style="grid-column:1/-1">Why it works<input name="why_viral" placeholder="Hook speed, lighting, pacing..."></label>
                <button class="btn primary" type="submit">Add Channel</button>
              </form>
            </details>
          </div>
          <div class="studio-card" style="gap:10px">
            <strong>Viral Ideas &amp; Hooks</strong>
            <div class="studio-list">
              ${radarIdeas.map(idea => `<div class="studio-item">
                <div class="studio-item-meta">
                  <strong>${esc(idea.title)} <span class="st-pill st-${esc(idea.status)}">${esc(idea.status)}</span></strong>
                  <span class="studio-mono">[${esc(idea.platform)}] ${esc(idea.niche)}${idea.views_note ? ' · ' + esc(idea.views_note) : ''}${idea.hook_pattern ? ' · ' + esc(idea.hook_pattern) : ''}${idea.sound ? ' · sound: ' + esc(idea.sound) : ''}</span>
                  ${(idea.story_engine || idea.comment_bait) ? `<span class="studio-mono">${idea.story_engine ? 'engine: ' + esc(idea.story_engine) : ''}${idea.story_engine && idea.comment_bait ? ' · ' : ''}${idea.comment_bait ? 'comments: ' + esc(idea.comment_bait) : ''}</span>` : ''}
                </div>
                <div class="studio-bar-group">
                  <select class="st-select" data-idea-status="${esc(idea.id)}" aria-label="Idea status">
                    ${['watch', 'queued', 'tested'].map(s => `<option value="${s}" ${idea.status === s ? 'selected' : ''}>${s}</option>`).join('')}
                  </select>
                  <button class="btn ghost" data-idea-prompt="${esc(idea.id)}" data-idea-niche="${esc(idea.niche)}">Prompt</button>
                  <button class="btn ghost-bad" data-rm-ri="${esc(idea.id)}">Remove</button>
                </div>
              </div>`).join('') || '<div class="studio-empty">No viral ideas saved yet.</div>'}
            </div>
            <details class="st-drawer">
              <summary>Add viral idea</summary>
              <form class="studio-form" id="st-ri-form">
                <label>Platform<select name="platform"><option value="tiktok">TikTok</option><option value="youtube">YouTube</option><option value="instagram">Instagram</option></select></label>
                <label>Niche<input name="niche" list="st-niches-dl" value="${esc(activeNiche())}"></label>
                <label style="grid-column:1/-1">Idea title<input name="title" placeholder="Concise concept or twist" required></label>
                <label>Hook pattern<input name="hook_pattern" placeholder="First 3s visual + line"></label>
                <label>Views note<input name="views_note" placeholder="e.g. 2.1M in 4d"></label>
                <label style="grid-column:1/-1">TikTok sound<input name="sound" placeholder="Track + artist / search term"></label>
                <label>Story engine<input name="story_engine" placeholder="e.g. taboo moral question, loophole"></label>
                <label>Comment bait<input name="comment_bait" placeholder="e.g. debate prompt, Part 2 clue"></label>
                <button class="btn primary" type="submit">Add Idea</button>
              </form>
            </details>
          </div>
        </div>
      </div>`;
  }

  function viewAgents(ctx) {
    const { harnesses, routing, stageOrder, knownHarnesses, scorecard } = ctx;
    const scoreRows = (scorecard || []).length
      ? `<div style="overflow:auto"><table class="studio-table">
          <thead><tr><th>Model</th><th>Effort</th><th>Runs</th><th>Pass Rate</th><th>Avg Retakes</th><th>Circuit Breakers</th></tr></thead>
          <tbody>
            ${scorecard.map(r => `<tr>
              <td><strong>${esc(r.model)}</strong></td>
              <td class="studio-mono">${esc(r.thinking)}</td>
              <td class="studio-mono">${esc(r.runs)}</td>
              <td><span class="st-pill ${r.pass_rate_pct >= 80 ? 'st-done' : (r.pass_rate_pct >= 50 ? 'st-waiting' : 'st-blocked')}">${esc(r.pass_rate_pct)}%</span></td>
              <td class="studio-mono">${esc(r.avg_retakes)}</td>
              <td class="studio-mono">${esc(r.circuit_breakers)}</td>
            </tr>`).join('')}
          </tbody>
        </table></div>`
      : '<div class="studio-empty">No QA gate metrics logged yet. Runs populate this automatically via <code>daily_loop.py gate</code>.</div>';
    return `
      <div class="studio-section">
        <h3><span>Model &amp; Harness Scorecard</span><span class="studio-mono">Auto-logged from run-metrics.jsonl</span></h3>
        ${scoreRows}
      </div>
      <div class="studio-section">
        <h3><span>Live Harnesses</span><span class="studio-mono">Updates via review_studio.py heartbeat</span></h3>
        <div class="studio-grid">
          ${harnesses.map(h => `<div class="studio-card">
            <div class="studio-card-head"><strong>${esc(h.harness)}</strong><span class="st-pill st-${esc(h.status)}">${esc(h.status)}</span></div>
            <div class="studio-mono">${esc(h.stage)}${h.episode ? ' · ' + esc(h.episode) : ''}${h.tier ? ' · ' + esc(h.tier) : ''}</div>
            ${h.note ? `<div class="muted" style="font-size:.82rem">${esc(h.note)}</div>` : ''}
            <div class="studio-card-head">
              <span class="studio-mono">${h.updated_at ? esc(fmtStamp(h.updated_at)) : 'Idle'}</span>
              ${h.status !== 'idle' ? `<button class="btn ghost" data-clear-h="${esc(h.harness)}" style="padding:2px 8px;font-size:.74rem">Reset</button>` : ''}
            </div>
          </div>`).join('')}
        </div>
        <details class="st-drawer">
          <summary>Update harness status manually</summary>
          <form class="studio-form" id="st-hb-form">
            <label>Harness<input name="harness" list="st-harness-dl" value="Claude" required></label>
            <label>Stage<input name="stage" value="model_rig"></label>
            <label>Status<select name="status"><option value="running">running</option><option value="waiting">waiting</option><option value="blocked">blocked</option><option value="done">done</option><option value="idle">idle</option></select></label>
            <label>Episode<input name="episode" placeholder="optional id"></label>
            <label>Tier<select name="tier"><option value="lightweight">lightweight</option><option value="balanced">balanced</option><option value="heavy">heavy</option></select></label>
            <label>Note<input name="note" placeholder="short note"></label>
            <button class="btn ghost" type="submit">Update</button>
          </form>
        </details>
      </div>
      <div class="studio-section">
        <h3>
          <span>Stage Delegation</span>
          <span class="studio-bar-group">
            <input id="st-prompt-ep" class="st-select" placeholder="episode ID (optional)">
            <button class="btn ok" id="st-save-routing" type="button">Save Routing</button>
          </span>
        </h3>
        <div style="overflow:auto">
          <table class="studio-table">
            <caption class="studio-mono">These assignments control copied prompts. Models for T3 Code runs are set in the team panel below.</caption>
            <thead><tr><th>Stage</th><th>Harness</th><th>Tier</th><th>Action</th></tr></thead>
            <tbody>
              ${stageOrder.map(st => {
                const r = routing[st] || {};
                return `<tr data-route-row="${esc(st)}">
                  <td><strong>${esc(r.label || st)}</strong><div class="muted" style="font-size:.78rem">${esc(r.goal || '')}</div></td>
                  <td><select data-route="harness">${knownHarnesses.map(h => `<option value="${esc(h)}" ${r.harness === h ? 'selected' : ''}>${esc(h)}</option>`).join('')}</select></td>
                  <td><select data-route="tier">${['lightweight', 'balanced', 'heavy'].map(t => `<option value="${t}" ${r.tier === t ? 'selected' : ''}>${t}</option>`).join('')}</select></td>
                  <td><button class="btn primary" type="button" data-gen-stage="${esc(st)}">Copy Prompt</button></td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
      <div class="studio-section">${t3Panel((state.installed_runners || []).some(r => r.id === 't3' && r.installed))}</div>`;
  }

  function paint(container) {
    if (!state) {
      container.innerHTML = '<div class="studio-wrap"><div class="studio-section">Loading Studio Hub...</div></div>';
      return;
    }
    const niches = state.niches || ['horror', 'comedy'];
    const ctx = {
      channels: (state.channels || []).filter(matchNiche),
      radarChannels: ((state.radar && state.radar.channels) || []).filter(matchNiche),
      radarIdeas: ((state.radar && state.radar.ideas) || []).filter(matchNiche),
      pipelineRuns: (state.pipeline_runs || []),
      metrics: state.metrics || { total_logged: 0, platforms: {} },
      dailyOverview: state.daily_overview || {},
      brief: state.latest_brief,
      harnesses: state.harnesses || [],
      routing: state.routing || {},
      scorecard: state.scorecard || [],
      stageOrder: state.stage_order || [],
      knownHarnesses: state.known_harnesses || ['Antigravity', 'Claude', 'OMP', 'Freehand'],
      lastSync: (state.sync_history || [])[0],
      sched: scheduleInfo || state.schedule || {},
      omp: state.omp || { running: false, log_tail: '' },
    };
    const runningCount = ctx.harnesses.filter(h => h.status === 'running').length;
    const tabs = [
      ['overview', 'Sources & Loop', ctx.channels.length],
      ['testlab', 'Pipeline', ctx.pipelineRuns.length],
      ['radar', 'Viral Radar', ctx.radarChannels.length + ctx.radarIdeas.length],
      ['agents', 'Agents', runningCount],
    ];
    const body = subtab === 'testlab' ? viewPipeline(ctx)
      : subtab === 'radar' ? viewRadar(ctx)
      : subtab === 'agents' ? viewAgents(ctx)
      : viewOverview(ctx);

    container.innerHTML = `<div class="studio-wrap">
      <div class="studio-hero">
        <div class="st-tabs" role="tablist" aria-label="Studio Hub views">
          ${tabs.map(([id, label, count]) => `<button type="button" role="tab" aria-selected="${subtab === id}" class="st-tab ${subtab === id ? 'active' : ''}" data-st-tab="${id}">${label}<span class="st-count">${count}</span></button>`).join('')}
        </div>
        <div class="studio-bar-group">
          <select id="st-niche" aria-label="Filter by niche">
            <option value="all" ${nicheFilter === 'all' ? 'selected' : ''}>All niches</option>
            ${niches.map(n => `<option value="${esc(n)}" ${nicheFilter === n ? 'selected' : ''}>${esc(n)}</option>`).join('')}
          </select>
          <button class="btn primary" id="st-pull">Pull Stats</button>
          <button class="btn ok" id="st-prepare">Daily Brief</button>
        </div>
      </div>
      ${body}
      ${renderPromptBox()}
      <datalist id="st-niches-dl">${niches.map(n => `<option value="${esc(n)}">`).join('')}</datalist>
      <datalist id="st-harness-dl">${ctx.knownHarnesses.map(h => `<option value="${esc(h)}">`).join('')}</datalist>
    </div>`;
    bind(container);
  }

  // A repaint replaces the box being typed in. Put the cursor back, and still save the text when the creator leaves the box.
  function repaintWhileTyping(container) {
    const old = document.activeElement;
    if (!container.contains(old) || !old.matches('textarea[id], [data-ref-note]')) return paint(container);
    const { selectionStart, selectionEnd, scrollTop } = old;
    const unsaved = old.dataset.unsaved || old.value !== old.defaultValue;
    const key = old.id ? `#${old.id}` : `[data-ref-note="${old.dataset.refNote}"]`;
    old.onchange = old.onblur = null;
    paint(container);
    const box = container.querySelector(key);
    if (!box) return;
    box.focus({ preventScroll: true });
    box.setSelectionRange(selectionStart, selectionEnd);
    box.scrollTop = scrollTop;
    if (!unsaved || !box.onchange) return;
    box.dataset.unsaved = '1';
    box.onblur = e => box.onchange(e);
    box.addEventListener('change', () => { box.onblur = null; delete box.dataset.unsaved; });
  }

  function bind(container) {
    container.querySelectorAll('[data-st-tab]').forEach(b => b.onclick = () => { subtab = b.dataset.stTab; paint(container); });
    const q = sel => container.querySelector(sel);
    const on = (sel, evt, fn) => { const n = q(sel); if (n) n[evt] = fn; };

    on('#st-niche', 'onchange', e => { nicheFilter = e.target.value; paint(container); });
    container.querySelectorAll('[data-perf-plat]').forEach(b => b.onclick = () => { perfPlatform = b.dataset.perfPlat; paint(container); });
    on('#st-perf-sort', 'onchange', e => { perfSort = e.target.value; paint(container); });
    on('#st-postmortem', 'onclick', async () => {
      try {
        const res = await call('postmortem_prompt', {});
        promptOut = res.text || '';
        promptMeta = `Hits vs Flops Post-Mortem (${res.hits || 0} hits / ${res.flops || 0} flops -> ${res.tier || 'lightweight'})`;
        if (promptOut) await copy(promptOut, 'Copied Hits vs Flops analyst prompt');
        paint(container);
      } catch (ex) { err(ex); }
    });
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (state?.omp?.running && container.isConnected && S.tab === 'studio') {
      pollTimer = setTimeout(async () => {
        if (!container.isConnected || S.tab !== 'studio') return;
        try {
          const res = await call('omp_log', {});
          if (state) {
            state.omp = res.omp;
            state.harnesses = res.harnesses;
          }
          repaintWhileTyping(container);
        } catch {}
      }, 3000);
    }
    container.querySelectorAll('[data-t3-stage]').forEach(input => {
      input.onchange = () => { t3Team[input.dataset.t3Stage] = input.value; };
    });
    on('#st-t3-recommended', 'onclick', () => {
      Object.entries(T3_RECOMMENDED).forEach(([key, [primary, backup]]) => {
        t3Team[key] = primary;
        if (backup) t3Team[`backup_${key}`] = backup;
      });
      paint(container);
    });
    on('#st-t3-save', 'onclick', async () => {
      try {
        state = await call('t3_save', { t3_team: t3Team });
        scheduleInfo = state.schedule;
        toast('T3 Code runner and team saved');
        paint(container);
      } catch (ex) { err(ex); }
    });
    on('#st-omp-runner', 'onchange', e => {
      ompRunner = e.target.value;
      if ((ompRunner === 'codex' || ompRunner === 'freehand') && !ompCustomMode && !ompModel.startsWith('gpt-')) {
        ompModel = 'gpt-6.3-astra';
      }
      paint(container);
    });
    on('#st-omp-model', 'onchange', e => {
      if (e.target.value === '__custom__') {
        ompCustomMode = true;
        paint(container);
        q('#st-omp-model-custom')?.focus();
      } else {
        ompCustomMode = false;
        ompModel = e.target.value;
        paint(container);
      }
    });
    on('#st-omp-model-custom', 'oninput', e => { ompModel = e.target.value.trim(); });
    on('#st-omp-thinking', 'onchange', e => { ompThinking = e.target.value; });
    on('#st-exp-slider', 'oninput', e => {
      const sNiche = activeSliderNiche();
      const info = expInfo(e.target.value, sNiche);
      ompExperiment = info.level;
      const lbl = q('#st-exp-label');
      const hint = q('#st-exp-hint');
      if (lbl) lbl.textContent = `Experimentation: ${info.level}% (${info.band}) · ${sNiche}`;
      if (hint) hint.textContent = info.hint;
    });
    on('#st-exp-slider', 'onchange', async e => {
      const sNiche = activeSliderNiche();
      const info = expInfo(e.target.value, sNiche);
      ompExperiment = info.level;
      try {
        const res = await call('experiment_level', { level: info.level, niche: nicheFilter === 'all' ? '' : nicheFilter });
        state = res.state;
        scheduleInfo = state.schedule;
        toast(`Experimentation set to ${info.level}% (${info.band}) for ${res.experiment?.niche || sNiche}`);
      } catch (ex) { err(ex); }
    });
    const saveNotes = async done => {
      try {
        const res = await call('auto_presets', { presets: ompPresets });
        state = res.state;      // keep what is being typed in the other boxes
        scheduleInfo = state.schedule;
        toast(done);
      } catch (ex) { err(ex); }
    };
    NOTE_BOXES.forEach(([key, id, label]) => {
      on(`#${id}`, 'oninput', e => { ompPresets[key] = e.target.value; });
      // No repaint here: the next box may already have the cursor.
      on(`#${id}`, 'onchange', e => {
        ompPresets[key] = e.target.value.trim();
        saveNotes(`${label}: ${ompPresets[key] ? 'saved' : 'cleared'}`);
      });
    });
    on('#st-notes-clear', 'onclick', async () => {
      NOTE_BOXES.forEach(([key]) => { ompPresets[key] = ''; });
      ompPresets.references = [];
      await saveNotes('Notes cleared');
      paint(container);
    });
    // A phone photo is far bigger than an artist needs, so it is shrunk here before it is saved.
    const shrink = async file => {
      const pic = await createImageBitmap(file), k = Math.min(1, 1400 / Math.max(pic.width, pic.height));
      const c = document.createElement('canvas');
      c.width = Math.round(pic.width * k); c.height = Math.round(pic.height * k);
      const g = c.getContext('2d');
      g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
      g.drawImage(pic, 0, 0, c.width, c.height);
      return c.toDataURL('image/jpeg', .88);
    };
    const addPictures = async files => {
      const pics = [...files].filter(f => f.type.startsWith('image/'));
      if (!pics.length) return;
      try {
        for (const f of pics) {
          const res = await call('reference_add', { data: await shrink(f) });
          ompPresets.references = res.presets.references;
          state = res.state;
        }
        toast(pics.length === 1 ? 'Picture added' : `${pics.length} pictures added`);
      } catch (ex) { err(ex); }
      paint(container);
    };
    on('#st-ref-file', 'onchange', e => addPictures(e.target.files));
    const dropZone = q('#st-ref-drop');
    if (dropZone) {
      dropZone.ondragover = e => e.preventDefault();
      dropZone.ondrop = e => { e.preventDefault(); addPictures(e.dataTransfer.files); };
      const card = dropZone.parentElement;
      card.onpaste = e => { if (e.clipboardData?.files?.length) { e.preventDefault(); addPictures(e.clipboardData.files); } };
    }
    container.querySelectorAll('[data-ref-img]').forEach(async img => {
      try { img.src = refPictures[img.dataset.refImg] ||= (await call('reference_view', { file: img.dataset.refImg })).data; } catch { img.alt = 'This picture is missing'; }
    });
    container.querySelectorAll('[data-ref-kind]').forEach(s => s.onchange = () => { ompPresets.references[s.dataset.refKind].kind = s.value; saveNotes('Reference saved'); });
    container.querySelectorAll('[data-ref-note]').forEach(s => {
      s.oninput = () => { ompPresets.references[s.dataset.refNote].note = s.value; };
      s.onchange = () => { ompPresets.references[s.dataset.refNote].note = s.value.trim(); saveNotes('Reference saved'); };
    });
    container.querySelectorAll('[data-ref-drop]').forEach(b => b.onclick = async () => { ompPresets.references.splice(+b.dataset.refDrop, 1); await saveNotes('Picture removed'); paint(container); });
    container.querySelectorAll('[data-impact]').forEach(b => b.onclick = async () => {
      ompPresets.impact_frames = b.dataset.impact;
      await saveNotes({ off: 'Impact frames off', big: 'Impact frames on the biggest hits', all: 'Impact frames on every hit' }[b.dataset.impact]);
      paint(container);
    });
    const collectPresetsFromForm = form => {
      const next = { ...ompPresets, ...Object.fromEntries(new FormData(form)) };
      const customEl = q('#st-voice-custom');
      const selEl = q('#st-voice-select');
      if (next.voice_source === 'none') {
        next.voice = 'auto';
      } else if (customEl && (!selEl || selEl.value === '__custom__')) {
        next.voice = customEl.value.trim() || 'auto';
      } else if (next.voice === '__custom__') {
        next.voice = customEl?.value.trim() || 'auto';
      }
      delete next.voice_custom;
      NOTE_BOXES.forEach(([key, id]) => { next[key] = q(`#${id}`)?.value ?? ompPresets[key] ?? ''; });
      return next;
    };
    const presetsDrawer = q('#st-presets-drawer');
    if (presetsDrawer) presetsDrawer.ontoggle = () => { presetsDrawerOpen = presetsDrawer.open; };
    on('#st-voice-source', 'onchange', e => {
      const prevSrc = ompPresets.voice_source;
      const form = q('#st-presets-form');
      if (form) ompPresets = { ...ompPresets, ...Object.fromEntries(new FormData(form)) };
      ompPresets.voice_source = e.target.value;
      if (prevSrc !== ompPresets.voice_source) {
        const bothKokoro = ['auto', 'kokoro'].includes(prevSrc) && ['auto', 'kokoro'].includes(ompPresets.voice_source);
        if (!bothKokoro) {
          ompPresets.voice = 'auto';
          customVoiceMode = false;
        }
      }
      presetsDrawerOpen = true;
      paint(container);
    });
    on('#st-voice-select', 'onchange', e => {
      if (e.target.value === '__custom__') {
        customVoiceMode = true;
        presetsDrawerOpen = true;
        paint(container);
        q('#st-voice-custom')?.focus();
      } else {
        customVoiceMode = false;
        ompPresets.voice = e.target.value;
        presetsDrawerOpen = true;
        paint(container);
      }
    });
    const syncExpDisplay = (presets = ompPresets) => {
      const sNiche = activeSliderNiche(presets);
      const info = expInfo(ompExperiment, sNiche);
      const lbl = q('#st-exp-label');
      const hint = q('#st-exp-hint');
      const sum = q('#st-presets-summary');
      if (lbl) lbl.textContent = `Experimentation: ${info.level}% (${info.band}) · ${sNiche}`;
      if (hint) hint.textContent = info.hint;
      if (sum) sum.textContent = presetSummary(presets);
    };
    on('#st-voice-custom', 'oninput', e => { ompPresets.voice = e.target.value.trim(); });
    container.querySelectorAll('[data-lane]').forEach(b => b.onclick = async () => {
      const k = b.dataset.lane, lane = (state.lanes || {})[k];
      const next = { ...ompPresets, lane: k, ...(lane ? { genre_primary: lane.genre, genre_blend: lane.blend } : {}) };
      try {
        const res = await call('auto_presets', { presets: next });
        state = res.state; ompPresets = { ...next, ...(res.presets || {}) }; scheduleInfo = state.schedule;
        paint(container);
      } catch (ex) { err(ex); }
    });
    on('#st-presets-form', 'onchange', e => {
      const t = e.target;
      if (t && (t.id === 'st-voice-source' || t.id === 'st-voice-select')) return;
      const form = q('#st-presets-form');
      if (!form) return;
      ompPresets = collectPresetsFromForm(form);
      syncExpDisplay(ompPresets);
    });
    on('#st-presets-form', 'onsubmit', async e => {
      e.preventDefault();
      const next = collectPresetsFromForm(e.target);
      try {
        const res = await call('auto_presets', { presets: next });
        state = res.state;
        ompPresets = { ...ompPresets, ...(res.presets || next) };
        scheduleInfo = state.schedule;
        syncExpDisplay(ompPresets);
        toast('Automation presets saved');
      } catch (ex) { err(ex); }
    });
    on('#st-omp-start', 'onclick', async event => {
      const button = event.currentTarget;
      button.disabled = true;
      const selectedModel = (q('#st-omp-model-custom')?.value ?? ompModel).trim() || 'auto';
      ompModel = selectedModel;
      const form = q('#st-presets-form');
      if (form) ompPresets = collectPresetsFromForm(form);
      NOTE_BOXES.forEach(([key, id]) => { const el = q(`#${id}`); if (el) ompPresets[key] = el.value.trim(); });
      try {
        const res = await call('omp_start', { runner: ompRunner, model: selectedModel, thinking: ompThinking, experiment_level: ompExperiment, presets: ompPresets, idea_seed: ompPresets.idea_seed, niche: nicheFilter === 'all' ? '' : nicheFilter, prewalk: true, new_console: true, t3_team: t3Team, auto_next_on_approve: ompRunner === 't3' ? Boolean(state.schedule.auto_next_on_approve) : ompRunner !== 'freehand' });
        state = res.state;
        scheduleInfo = state.schedule;
        if (ompRunner === 't3') {
          toast(res.omp?.running ? 'Submitted to T3 Code. Follow the thread there.' : 'Check the T3 Code result below.');
        } else if (ompRunner === 'freehand') {
          promptOut = res.prompt || '';
          promptMeta = 'Freehand Desktop prompt (copied - press Ctrl+V in Freehand)';
          if (promptOut) await copy(promptOut, 'Opened Freehand Desktop & copied prompt (Ctrl+V in Freehand to run)');
          else toast('Opened Freehand Desktop');
        } else {
          toast(`Opened ${ompRunner.toUpperCase()} terminal (${selectedModel} · ${ompThinking}, PID ${res.omp?.pid || '?'})`);
        }
        paint(container);
      } catch (e) { err(e); }
      finally { button.disabled = false; }
    });
    on('#st-auto-chain', 'onclick', async () => {
      const nextVal = !Boolean(state?.schedule?.auto_next_on_approve);
      const selectedModel = (q('#st-omp-model-custom')?.value ?? ompModel).trim() || 'auto';
      ompModel = selectedModel;
      try {
        const res = await call('auto_chain', { enabled: nextVal, runner: ompRunner, model: selectedModel, thinking: ompThinking, t3_team: t3Team });
        state = res.state;
        scheduleInfo = state.schedule;
        toast(`Auto-next on approve: ${nextVal ? 'ON' : 'OFF'}`);
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-omp-stop', 'onclick', async () => {
      try {
        const res = await call('omp_stop', {});
        state = res.state;
        toast('Stopped OMP');
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-omp-refresh', 'onclick', async () => {
      try {
        const res = await call('omp_log', {});
        if (state) state.omp = res.omp;
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-run-now', 'onclick', async () => {
      NOTE_BOXES.forEach(([key, id]) => { const el = q(`#${id}`); if (el) ompPresets[key] = el.value.trim(); });
      try {
        const res = await call('loop_run_now', { skip_pull: false, presets: ompPresets });
        state = res.state;
        promptOut = res.prompt || '';
        promptMeta = `Autonomous run ready (${res.brief?.date || 'today'})`;
        if (promptOut) await copy(promptOut, 'Automation brief ready & prompt copied');
        else toast(`Prepared brief for ${res.brief?.date || 'today'}`);
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-sched-toggle', 'onclick', async () => {
      const currentlyOn = Boolean((scheduleInfo || state?.schedule || {}).enabled);
      const time = q('#st-sched-time')?.value.trim() || (scheduleInfo || state?.schedule || {}).time || '08:00';
      const agent_cmd = q('#st-sched-cmd')?.value.trim() || (scheduleInfo || state?.schedule || {}).agent_cmd || '';
      try {
        const res = await call('loop_schedule', { time, agent_cmd, apply: !currentlyOn, disable: currentlyOn });
        state = res.state;
        scheduleInfo = res.schedule;
        toast(currentlyOn ? 'Daily automation paused' : `Daily automation ON at ${res.schedule.time}`);
        paint(container);
      } catch (ex) { err(ex); }
    });
    on('#st-pull', 'onclick', async () => {
      try {
        const res = await call('channel_pull', {});
        state = res.state;
        const p = res.pull || {};
        toast(p.needs_setup ? p.warnings[0] : `Synced ${p.updated || 0} post(s)${p.warnings?.length ? ` (${p.warnings.length} warning)` : ''}`);
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-prepare', 'onclick', async () => {
      try {
        const res = await call('loop_prepare', { skip_pull: false });
        state = res.state;
        toast(`Prepared brief for ${res.brief?.date || 'today'}`);
        paint(container);
      } catch (e) { err(e); }
    });
    on('#st-ch-form', 'onsubmit', async e => {
      e.preventDefault();
      try { state = await call('channel_add', Object.fromEntries(new FormData(e.target))); toast('Channel saved privately'); paint(container); }
      catch (ex) { err(ex); }
    });
    on('#st-upload-form', 'onsubmit', async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const file = fd.get('file');
      if (!file || !file.size) return toast('Choose a CSV, ZIP, or JSON export file.', true);
      try {
        const bytes = new Uint8Array(await file.arrayBuffer());
        let bin = '';
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        const res = await call('channel_import_file', {
          platform: fd.get('platform'),
          series_format: fd.get('series_format'),
          filename: file.name,
          data_b64: btoa(bin),
        });
        state = res.state;
        const imp = res.imported || {};
        toast(imp.kind === 'overview'
          ? `Imported ${imp.days} days (${Number(imp.total_views || 0).toLocaleString()} views)`
          : `Imported ${imp.count || 0} post(s)`);
        paint(container);
      } catch (ex) { err(ex); }
    });
    on('#st-log-form', 'onsubmit', async e => {
      e.preventDefault();
      try {
        const res = await call('channel_log_post', Object.fromEntries(new FormData(e.target)));
        state = res.state;
        toast(`Logged ${res.logged || 0} post(s)`);
        paint(container);
      } catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-rm-ch]').forEach(b => b.onclick = async () => {
      try { state = await call('channel_remove', { platform: b.dataset.rmCh, url: b.dataset.rmUrl }); toast('Channel removed'); paint(container); }
      catch (ex) { err(ex); }
    });
    const runSched = async apply => {
      const time = q('#st-sched-time')?.value.trim() || '08:00';
      const agent_cmd = q('#st-sched-cmd')?.value.trim() || '';
      try {
        const res = await call('loop_schedule', { time, agent_cmd, apply, disable: false });
        scheduleInfo = res.schedule;
        if (res.state) state = res.state;
        toast(apply ? 'Windows daily task registered' : 'Schedule preview updated');
        paint(container);
      } catch (ex) { err(ex); }
    };
    on('#st-sched-preview', 'onclick', () => runSched(false));
    on('#st-sched-apply', 'onclick', () => runSched(true));

    on('#st-pipe-form', 'onsubmit', async e => {
      e.preventDefault();
      try { state = await call('pipeline_start', Object.fromEntries(new FormData(e.target))); toast('Video created. Copy its brief to begin.'); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-pipe-prompt]').forEach(b => b.onclick = async () => {
      try {
        const res = await call('pipeline_prompt', { slug: b.dataset.pipePrompt });
        promptOut = res.text; promptMeta = `${b.dataset.pipePrompt}: ${res.stage}`;
        await copy(promptOut, `Copied the ${res.stage} brief`); paint(container);
      } catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-pipe-park]').forEach(b => b.onclick = async () => {
      if (!confirm('Drop this video? Agents will stop working on it. Its files stay on disk.')) return;
      try { state = await call('pipeline_park', { slug: b.dataset.pipePark }); toast('Dropped'); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-pipe-reopen]').forEach(b => b.onclick = async () => {
      try { state = await call('pipeline_reopen', { slug: b.dataset.pipeReopen }); toast('Ready to try again'); paint(container); }
      catch (ex) { err(ex); }
    });

    on('#st-rc-form', 'onsubmit', async e => {
      e.preventDefault();
      try { state = await call('radar_add_channel', Object.fromEntries(new FormData(e.target))); toast('Radar channel saved'); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-rm-rc]').forEach(b => b.onclick = async () => {
      try { state = await call('radar_remove_channel', { id: b.dataset.rmRc }); paint(container); }
      catch (ex) { err(ex); }
    });
    on('#st-ri-form', 'onsubmit', async e => {
      e.preventDefault();
      try { state = await call('radar_add_idea', Object.fromEntries(new FormData(e.target))); toast('Viral idea added'); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-idea-status]').forEach(sel => sel.onchange = async () => {
      try { state = await call('radar_update_idea', { id: sel.dataset.ideaStatus, status: sel.value }); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-rm-ri]').forEach(b => b.onclick = async () => {
      try { state = await call('radar_remove_idea', { id: b.dataset.rmRi }); paint(container); }
      catch (ex) { err(ex); }
    });

    const gen = async (stage, extra = {}) => {
      const episode_id = q('#st-prompt-ep')?.value.trim() || '';
      try {
        const res = await call('stage_prompt', { stage, niche: extra.niche || activeNiche(), episode_id, idea_id: extra.idea_id || '' });
        promptOut = res.text; promptMeta = `${res.stage} -> ${res.harness} (${res.tier})`;
        await copy(promptOut, `Copied ${res.stage} prompt for ${res.harness}`); paint(container);
      } catch (ex) { err(ex); }
    };
    on('#st-radar-prompt', 'onclick', () => gen('radar_research'));
    container.querySelectorAll('[data-idea-prompt]').forEach(b => b.onclick = () => gen('script', { idea_id: b.dataset.ideaPrompt, niche: b.dataset.ideaNiche }));
    container.querySelectorAll('[data-gen-stage]').forEach(b => b.onclick = () => gen(b.dataset.genStage));
    on('#st-copy-out', 'onclick', () => copy(promptOut));

    on('#st-hb-form', 'onsubmit', async e => {
      e.preventDefault();
      try { state = await call('harness_update', Object.fromEntries(new FormData(e.target))); toast('Harness updated'); paint(container); }
      catch (ex) { err(ex); }
    });
    container.querySelectorAll('[data-clear-h]').forEach(b => b.onclick = async () => {
      try { state = await call('harness_clear', { harness: b.dataset.clearH }); paint(container); }
      catch (ex) { err(ex); }
    });
    on('#st-save-routing', 'onclick', async () => {
      const routing = {};
      container.querySelectorAll('[data-route-row]').forEach(row => {
        routing[row.dataset.routeRow] = {
          harness: row.querySelector('[data-route=harness]').value,
          tier: row.querySelector('[data-route=tier]').value,
        };
      });
      try { state = await call('routing_save', { routing }); toast('Routing saved'); paint(container); }
      catch (ex) { err(ex); }
    });
  }

  window.StudioHub = {
    render(container) {
      host = container;
      repaintWhileTyping(container);
      refresh(container);
    },
  };
})();
