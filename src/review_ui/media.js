/* A tray holds descriptors only. Bytes, source revisions and overlays live in the private workspace. */
(() => {
  'use strict';
  const post = (action, body) => api('/api/media/' + action, body);
  const asset = (item, variant = item.variant) => {
    if (!/^[0-9a-f]{32}$/.test(item.id) || !['original','annotated','mask'].includes(variant)) {
      throw Error('Invalid media reference. Replace this item.');
    }
    return `/asset/${item.id}/${variant}`;
  };
  const clamp = (n, min = 0, max = 1) => Math.min(max, Math.max(min, n));
  const seconds = n => n.toFixed(3);
  const btn = (name, text, style = '') => `<button type="button" class="btn ${style}" data-action="${name}">${text}</button>`;
  const action = (root, name) => root.querySelector(`[data-action="${name}"]`);
  const field = (root, name) => root.querySelector(`[name="${name}"]`);
  const times = `<div class="media-times">${['In','Out'].map(name => `<label class="control-label">${name} (seconds)
    <input type="number" name="${name}" inputmode="decimal" min="0" step="any"></label>`).join('')}</div>`;
  const status = '<div class="media-status muted" role="status"></div>';
  function message(root, text, error = false) {
    const output = root.querySelector('.media-status');
    output.textContent = text;
    output.classList.toggle('media-error', error);
  }
  async function busy(root, text, work) {
    if (root.ariaBusy === 'true') return;
    root.ariaBusy = 'true';
    const controls = root.querySelector('.media-controls');
    controls.inert = true;
    message(root, text);
    try {
      await work();
      message(root, '');
    } catch (error) {
      message(root, error.message, true);
    } finally {
      root.ariaBusy = 'false';
      controls.inert = false;
    }
  }
  function modal(title, html) {
    const dialog = document.createElement('dialog');
    dialog.className = 'media-dialog';
    dialog.setAttribute('aria-label', title);
    dialog.innerHTML = `<div class="dialog-body flow"><div class="row"><h2></h2>${btn('close','Close','ghost')}</div>
      <div class="media-controls flow">${html}</div>${status}</div>`;
    dialog.querySelector('h2').textContent = title;
    const cancel = () => {
      if (dialog.ariaBusy === 'true') return;
      if (!dialog.dirty || confirm('Discard unsaved changes?')) dialog.close();
    };
    action(dialog, 'close').onclick = cancel;
    dialog.oncancel = ev => { ev.preventDefault(); cancel(); };
    dialog.onclose = () => {
      dialog.querySelectorAll('video,audio').forEach(player => player.pause());
      dialog.remove();
    };
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
  }
  function range(root, low, high) {
    const start = field(root, 'In').valueAsNumber;
    const end = field(root, 'Out').valueAsNumber;
    if (!(start >= low && end <= high && end > start)) throw Error('Set In before Out, inside the source.');
    return {start, end};
  }
  function readData(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = () => reject(Error('Could not read the selected file.'));
      reader.readAsDataURL(file);
    });
  }
  async function upload(episode, file) {
    if (file.size > 32 * 1024 * 1024) throw Error('Choose a file up to 32 MiB.');
    const kind = file.type.startsWith('text/') || /\.(txt|md)$/i.test(file.name) ? 'text' : undefined;
    const data = await readData(file);
    return (await post('upload', {episode, data, kind, label:file.name.slice(0,100)})).item;
  }

  function timeline(host, ep, add, saved) {
    const player = el('vid');
    const track = ep.review_files.tiktok ? 'tiktok' : 'scored';
    const scope = {episode: ep.id, track};
    const root = document.createElement('div');
    host.replaceChildren(root);
    root.className = 'media-timeline flow';
    root.innerHTML = `<div class="row"><h3 class="section-h">Prompt selection</h3><span class="mono-meta">${track === 'tiktok' ? 'TikTok' : 'Scored'}</span></div>
      ${status}<div class="media-controls flow" hidden>
        <canvas class="media-wave" width="1600" height="160" role="img" aria-label="Timeline waveform. Drag to select or type In and Out below."></canvas>
        <div class="row mono-meta"><span>0.000</span><span class="media-length"></span><span class="media-duration"></span></div>
        ${times}
        <div class="actions">${btn('in','Set In here')}${btn('out','Set Out here')}${btn('play','Play range')}</div>
        <div class="actions">${btn('prev','Previous frame')}${btn('next','Next frame')}${btn('pin','Use pin in prompt','ghost')}</div>
        <div class="check-list">${[['range','Time range'],['image','First frame'],['audio','Audio clip'],['video','Video clip']].map(([key, label]) =>
          `<label class="check-label"><input type="checkbox" name="${key}" ${key==='range'?'checked':''}>${label}</label>`).join('')}</div>
        <div class="actions">${btn('use','Use in prompt','primary')}${btn('mark','Mark first frame')}</div>
        <span class="muted media-help"></span>
      </div>${btn('retry','Reload timeline','ghost')}`;
    const reload = action(root,'retry');
    reload.hidden = true;
    reload.onclick = () => timeline(host, ep, add);
    busy(root, 'Reading frame times and audio levels...', async () => {
      let index;
      try { index = await post('timeline', scope); }
      catch (e) { reload.hidden = false; throw e; }
      if (!root.isConnected) return;
      const {duration, frames, peaks, revision} = index;
      const start = field(root,'In'), end = field(root,'Out');
      const canvas = root.querySelector('canvas');
      const ctx = canvas.getContext('2d');
      const w = canvas.width, h = canvas.height;
      const colors = getComputedStyle(root);
      const color = key => colors.getPropertyValue('--' + key);
      const wave = document.createElement('canvas');
      wave.width = w; wave.height = h;
      const base = wave.getContext('2d');
      base.fillStyle = color('muted');
      base.fillRect(0, h/2, w, 2);
      peaks.forEach((level, i) => {
        const size = Math.max(2, level * h);
        const dx = index.peakInterval * w / duration;
        base.fillRect(i * dx, (h-size)/2, Math.ceil(dx), size);
      });
      field(root,'audio').disabled = !peaks.length;
      field(root,'image').disabled = !frames.length;
      field(root,'video').disabled = !frames.length;
      root.querySelector('.media-duration').textContent = seconds(duration) + ' s';
      root.querySelector('.media-help').textContent = (peaks.length ? 'Drag the waveform' : 'No audio track. Drag the timeline') + ' or enter seconds. Out is excluded. Frame steps move In.';
      root.querySelector('.media-controls').hidden = false;
      host.dataset.revision = revision;
      if (saved?.revision === revision) {
        start.value = saved.start; end.value = saved.end;
        for (const input of root.querySelectorAll('input[type=checkbox]')) input.checked = saved.kinds.includes(input.name);
      } else {
        start.value = '0.000'; end.value = Math.min(duration, 3);
      }
      const play = action(root, 'play');
      let stop = null;
      function paint() {
        const a = start.valueAsNumber, b = end.valueAsNumber;
        const valid = a >= 0 && b > a && b <= duration;
        const x = a * w / duration, width = (b-a) * w / duration;
        root.querySelector('.media-length').textContent = valid ? `${seconds(b-a)} s selected` : 'Check In and Out';
        ctx.clearRect(0,0,w,h);
        ctx.drawImage(wave,0,0);
        if (valid) {
          ctx.fillStyle = color('accent-soft'); ctx.fillRect(x,0,width,h);
          ctx.strokeStyle = color('accent'); ctx.lineWidth = 5; ctx.strokeRect(x,2,width,h-4);
        }
        ctx.fillStyle = color('text'); ctx.fillRect(player.currentTime * w / duration,0,4,h);
        action(root,'prev').disabled = !frames.length || !(a > frames[0]);
        action(root,'next').disabled = !frames.length || !(a < frames.at(-1));
      }
      function seek(n) {
        stop = null; player.pause();
        player.currentTime = n;
        play.textContent = 'Play range';
      }
      function inPoint(n) {
        seek(n); start.value = n;
        if (!(end.valueAsNumber > n)) end.value = Math.min(duration, n+1);
        paint();
      }
      start.oninput = end.oninput = paint;
      start.onchange = () => { if (start.valueAsNumber >= 0 && start.valueAsNumber < duration) seek(start.valueAsNumber); };
      action(root, 'in').onclick = () => inPoint(player.currentTime);
      action(root, 'out').onclick = () => { end.value = player.currentTime; paint(); };
      action(root, 'prev').onclick = () => inPoint(frames.findLast(t => t < start.valueAsNumber));
      action(root, 'next').onclick = () => inPoint(frames.find(t => t > start.valueAsNumber));
      player.addEventListener('timeupdate', paint);
      player.addEventListener('pause', () => { stop = null; play.textContent = 'Play range'; });
      function follow() {
        if (stop === null || !root.isConnected) return;
        if (player.currentTime >= stop) seek(stop);
        else requestAnimationFrame(follow);
      }
      play.onclick = async () => {
        if (stop !== null) { seek(player.currentTime); return; }
        try {
          const span = range(root,0,duration);
          player.currentTime = span.start; stop = span.end;
          await player.play();
          play.textContent = 'Pause'; follow();
        } catch(e) { stop = null; message(root,e.message,true); }
      };
      let anchor;
      const timeAt = ev => {
        const r = canvas.getBoundingClientRect();
        return Math.min(duration, +seconds(clamp((ev.clientX-r.left)/r.width)*duration));
      };
      canvas.onpointerdown = ev => {
        if (!ev.isPrimary) return;
        canvas.setPointerCapture(ev.pointerId); anchor = timeAt(ev); player.pause();
      };
      canvas.onpointermove = ev => {
        if (!canvas.hasPointerCapture(ev.pointerId)) return;
        const now = timeAt(ev);
        start.value = Math.min(now, anchor); end.value = Math.max(now, anchor); paint();
      };
      canvas.onpointerup = ev => {
        if (!canvas.hasPointerCapture(ev.pointerId)) return;
        if (timeAt(ev) === anchor) inPoint(anchor);
        else { canvas.onpointermove(ev); seek(start.valueAsNumber); }
      };
      const use = (mark, pin) => busy(root, 'Preparing selection...', async () => {
        const kinds = pin ? ['pin'] : ['range','image','audio','video'].filter(k => field(root,k).checked || (mark && k === 'image'));
        if (!kinds.length) throw Error('Choose a time range, frame, audio or video clip.');
        const span = pin ? {start:player.currentTime} : range(root,0,duration);
        const {items} = await post('select', {...scope, revision, ...span, kinds});
        if (!root.isConnected) return;
        if (!mark) return add(items);
        const i = kinds.indexOf('image');
        await edit(ep.id, items[i], replacement => {
          if (!root.isConnected) throw Error('Reopen this episode to use the selection.');
          items[i] = replacement;
          return add(items);
        });
      });
      action(root,'use').onclick = () => use(false,false);
      action(root,'mark').onclick = () => use(true,false);
      action(root,'pin').onclick = () => use(false,true);
      paint();
    });
  }

  function describe(item) {
    const parts = [item.kind];
    if (item.track) parts.push(item.track);
    if (Number.isFinite(item.start)) parts.push(`${seconds(item.start)}${Number.isFinite(item.end) ? ' to ' + seconds(item.end) : ''} s`);
    if (Number.isFinite(item.timestamp)) parts.push(`frame ${seconds(item.timestamp)} s`);
    if (item.width) parts.push(`${item.width} x ${item.height}`);
    return parts.join(' / ');
  }
  function preview(episode, item, replace) {
    const timed = ['audio','video','range'].includes(item.kind);
    const player = ['audio','video'].includes(item.kind);
    const dialog = modal(item.label, `<div class="media-preview"></div><span class="mono-meta"></span>
      ${timed ? times + `<div class="actions">${player ? btn('in','Set In here') + btn('out','Set Out here') : ''}
        ${btn('trim','Trim selection','primary')}${item.kind !== 'audio' ? btn('still','Replace with frame at In') : ''}</div>` : ''}`);
    dialog.querySelector('.mono-meta').textContent = describe(item);
    const body = dialog.querySelector('.media-preview');
    if (item.kind === 'cue' || item.kind === 'note') {
      const ep = S.data.episodes.find(e => e.id === episode);
      const entry = item.kind === 'cue' ? ep?.cues.find(c => c.index === item.index) : ep?.notes.find(n => n.id === item.note_id);
      body.textContent = entry?.text || entry?.note || 'Source unavailable. Select it again.';
      return;
    }
    busy(dialog, 'Checking source...', async () => {
      const {metadata} = await post('inspect', {episode,item});
      if (!dialog.open) return;
      if (item.kind === 'text') body.textContent = metadata.text;
      if (player || item.kind === 'image') {
        const media = document.createElement(player ? item.kind : 'img');
        media.alt = item.label;
        media.controls = media.playsInline = true;
        media.src = asset(item);
        media.onerror = () => message(dialog, 'Preview unavailable. Check the source or choose another format.', true);
        body.append(media);
        if (player) {
          for (const name of ['In','Out']) action(dialog,name.toLowerCase()).onclick = () => {
            field(dialog, name).value = Math.min(item.end, item.start + media.currentTime);
          };
        }
      }
      if (!timed) return;
      field(dialog, 'In').value = item.start; field(dialog, 'Out').value = item.end;
      const apply = kind => busy(dialog, 'Preparing excerpt...', async () => {
        const span = range(dialog, item.start, item.end);
        const {items} = await post('select', {episode,item,...span,kinds:[kind]});
        await replace({...items[0],label:item.label});
        dialog.close();
      });
      action(dialog,'trim').onclick = () => apply(item.kind);
      if (item.kind !== 'audio') action(dialog,'still').onclick = () => apply('image');
    });
  }
  function note(episode, replace, item) {
    const dialog = modal(item ? 'Replace with text' : 'Add text note', `<label>Label<input type="text" maxlength="100" name="label"></label>
      <label>Note, description or transcript<textarea name="note" rows="7"></textarea></label>
      <div>${btn('save','Use in prompt','primary')}</div>`);
    field(dialog,'label').value = item?.label || 'Text note';
    field(dialog,'note').focus();
    dialog.oninput = () => { dialog.dirty = true; };
    action(dialog,'save').onclick = () => busy(dialog,'Saving note...',async () => {
      const data = await readData(new Blob([field(dialog,'note').value],{type:'text/plain'}));
      const response = await post('upload',{episode,data,kind:'text',label:field(dialog,'label').value});
      await replace(response.item); dialog.close();
    });
  }
  function tray(host, episode, items, onChange) {
    const root = document.createElement('div');
    root.className = 'media-tray';
    host.replaceChildren(root);
    root.innerHTML = `${status}<div class="media-controls flow"><div class="media-list"></div>
      <div class="media-drop flow" tabindex="0" role="group" aria-label="Drop or paste attachments">
        <div class="actions">${btn('files','Use files in prompt')}${btn('note','Text note','ghost')}${btn('blank','Blank canvas','ghost')}</div>
        <span class="muted">Drop or paste images, sound, video or text here. Up to 32 MiB per file.</span>
        <input type="file" multiple hidden accept="image/png,image/jpeg,image/webp,audio/*,video/*,text/plain,.md">
      </div></div>`;
    const change = next => {
      if (!root.isConnected) throw Error('The attachment list changed. Reopen the selection and try again.');
      return onChange(next);
    };
    const insert = (list, i) => {
      const next = items.slice();
      if (i === undefined) next.push(...list); else next.splice(i,1,...list);
      return change(next);
    };
    const picker = root.querySelector('input[type=file]');
    const files = (list, i) => busy(root,'Reading local files...', async () => {
      const added = [];
      for (const file of list) added.push(await upload(episode,file));
      if (added.length) return insert(added,i);
    });
    function choose(i) {
      picker.multiple = i === undefined;
      picker.value = '';
      picker.onchange = () => files([...picker.files],i);
      picker.click();
    }
    action(root,'files').onclick = () => choose();
    action(root,'note').onclick = () => note(episode,item => insert([item]));
    action(root,'blank').onclick = () => busy(root,'Creating canvas...',async () => {
      const blank = document.createElement('canvas');
      blank.width = 1080; blank.height = 1920;
      const ctx = blank.getContext('2d'); ctx.fillStyle = 'white'; ctx.fillRect(0,0,blank.width,blank.height);
      const {item} = await post('upload',{episode,label:'Sketch',data:blank.toDataURL().split(',')[1]});
      if (root.isConnected) await edit(episode,item,newItem => insert([newItem]));
    });
    const drop = root.querySelector('.media-drop');
    root.ondragover = ev => { ev.preventDefault(); drop.classList.add('media-over'); };
    root.ondragleave = ev => { if (!root.contains(ev.relatedTarget)) drop.classList.remove('media-over'); };
    function transfer(ev, data) {
      ev.preventDefault(); drop.classList.remove('media-over');
      if (data.files.length) return files([...data.files]);
      const text = data.getData('text/plain');
      if (text) files([new File([text],'Pasted note',{type:'text/plain'})]);
    }
    root.ondrop = ev => transfer(ev,ev.dataTransfer);
    root.onpaste = ev => { if (!ev.target.matches('input,textarea')) transfer(ev,ev.clipboardData); };
    items.forEach((item, i) => {
      const line = document.createElement('div');
      line.className = 'media-line flow';
      line.innerHTML = `<div class="media-title"><label class="control-label">${i+1}. Label<input type="text" maxlength="100" name="label"></label>
        ${btn('rename','Rename')}</div><span class="mono-meta"></span>
        ${item.kind==='image' && item.region ? `<label>Send to model<select name="variant"><option value="annotated">Annotated image</option><option value="mask">Mask</option><option value="original">Original</option></select></label>` : ''}
        <div class="actions">${btn('preview',item.kind==='audio'||item.kind==='video'||item.kind==='range'?'Preview / trim':'Preview')}
          ${item.kind==='image'?btn('edit','Mark image'):''}${btn('up','Up','ghost')}${btn('down','Down','ghost')}${btn('remove','Remove','ghost-bad')}</div>
        <details><summary>Replace</summary><div class="actions">${btn('replace','Choose file')}${btn('describe','Description or transcript')}</div></details>`;
      const replace = updated => insert([updated],i);
      const label = field(line,'label');
      label.value = item.label;
      const rename = action(line,'rename');
      rename.disabled = true;
      label.oninput = () => { rename.disabled = !label.value.trim() || /[\\/]/.test(label.value) || label.value.trim() === item.label; };
      label.onkeydown = ev => { if (ev.key === 'Enter') { ev.preventDefault(); rename.click(); } };
      rename.onclick = () => replace({...item,label:label.value.trim()});
      line.querySelector('.mono-meta').textContent = describe(item);
      const variant = field(line,'variant');
      if (variant) {
        variant.value = item.variant;
        variant.onchange = () => replace({...item,variant:variant.value});
      }
      for (const [key, delta] of [['up',-1],['down',1]]) {
        const button = action(line,key);
        button.disabled = i + delta < 0 || i + delta >= items.length;
        button.onclick = () => {
          const next = items.slice();
          [next[i],next[i+delta]] = [next[i+delta],next[i]];
          change(next);
        };
      }
      action(line,'preview').onclick = () => preview(episode,item,replace);
      if (item.kind === 'image') action(line,'edit').onclick = () => busy(root,'Opening image...',() => edit(episode,item,replace));
      action(line,'remove').onclick = () => insert([],i);
      action(line,'replace').onclick = () => choose(i);
      action(line,'describe').onclick = () => note(episode,replace,item);
      root.querySelector('.media-list').append(line);
    });
  }

  // The canvas is exactly the image, not the viewport. Its client rect includes pan and zoom.
  async function edit(episode, item, save) {
    const image = new Image();
    image.src = asset(item,'original');
    const [{marks:original}] = await Promise.all([post('inspect',{episode,item}), image.decode()]);
    const tools = {pen:'Pen',ellipse:'Ellipse',arrow:'Arrow',box:'Box',text:'Text',mask:'Region / mask',erase:'Erase',pan:'Pan'};
    const dialog = modal('Mark image', `<div class="actions media-tools">${Object.entries(tools).map(([key,label]) => btn(key,label)).join('')}</div>
      <div class="actions media-options">
        <label>Ink <input name="color" type="color" value="#ff4422"></label>
        <label>Size <input name="size" type="range" min="1" max="50" value="8"></label>
        <label>Zoom <input name="zoom" type="range" min="1" max="6" step=".1" value="1"></label>
        ${btn('fit','Fit','ghost')}
      </div>
      <label hidden>Text to place<input type="text" name="words" maxlength="100"></label>
      <div class="media-viewport"><canvas tabindex="0" aria-label="Mark image. Move with arrow keys, Enter to start and finish a mark."></canvas></div>
      <div class="actions">${btn('undo','Undo')}${btn('redo','Redo')}${btn('reset','Reset','ghost')}${btn('save','Save to prompt','primary')}</div>
      <div class="muted">Drag on the image, or use arrow keys and Enter. Use Region / mask to isolate a specific area. Choose the model image in the tray.</div>`);
    dialog.classList.add('media-editor');
    const canvas = dialog.querySelector('canvas'), viewport = canvas.parentElement;
    const w = canvas.width = image.naturalWidth, h = canvas.height = image.naturalHeight;
    const ctx = canvas.getContext('2d');
    canvas.style.backgroundImage = `url("${image.src}")`;
    const zoom = field(dialog,'zoom'), words = field(dialog,'words');
    let tool = 'pen', panX = 0, panY = 0, drag = null, mark = null, cursor = null;
    let marks = original;
    const undo = [], redo = [];
    function fit() {
      const vw = viewport.clientWidth, vh = viewport.clientHeight;
      const scale = Math.min(vw/w,vh/h)*+zoom.value;
      const dx = Math.max(0,(w*scale-vw)/2), dy = Math.max(0,(h*scale-vh)/2);
      panX = clamp(panX,-dx,dx); panY = clamp(panY,-dy,dy);
      canvas.style.width = w * scale + 'px'; canvas.style.height = h * scale + 'px';
      canvas.style.transform = `translate(${panX}px,${panY}px)`;
    }
    const observer = new ResizeObserver(fit);
    observer.observe(viewport);
    dialog.addEventListener('close', () => observer.disconnect());
    zoom.oninput = fit;
    action(dialog,'fit').onclick = () => { zoom.value = 1; fit(); };
    function draw(op) {
      const pts = op.points.map(([a,b]) => [a*w,b*h]);
      const [x,y] = pts[0], [u,v] = pts.at(-1);
      const line = Math.max(1,Math.round(op.size * Math.min(w,h)));
      ctx.save(); ctx.beginPath(); ctx.lineJoin = ctx.lineCap = 'round'; ctx.lineWidth = line;
      ctx.fillStyle = ctx.strokeStyle = op.color;
      switch (op.tool) {
        case 'erase': case 'pen':
          if (op.tool === 'erase') ctx.globalCompositeOperation = 'destination-out';
          ctx.moveTo(x,y); for (const p of pts) ctx.lineTo(...p); ctx.stroke(); break;
        case 'ellipse':
          ctx.ellipse((x+u)/2,(y+v)/2,Math.abs(x-u)/2,Math.abs(y-v)/2,0,0,2*Math.PI); ctx.stroke(); break;
        case 'mask': case 'box':
          ctx.strokeRect(x,y,u-x,v-y);
          if (op.tool === 'mask') { ctx.globalAlpha = .31; ctx.fillRect(x,y,u-x,v-y); }
          break;
        case 'text':
          ctx.font = `${clamp(line*5,8,256)}px sans-serif`; ctx.textBaseline = 'top'; ctx.fillText(op.text,x,y); break;
        case 'arrow': {
          const angle = Math.atan2(v-y,u-x);
          ctx.moveTo(x,y); ctx.lineTo(u,v); ctx.stroke(); ctx.beginPath(); ctx.moveTo(u,v);
          for (const d of [-.5,.5]) ctx.lineTo(u-4*line*Math.cos(angle+d),v-4*line*Math.sin(angle+d));
          ctx.fill(); break;
        }
      }
      ctx.restore();
    }
    function repaint() {
      ctx.clearRect(0,0,w,h); marks.forEach(draw);
      if (mark) draw(mark);
      if (cursor) {
        const [x,y] = cursor, s = Math.min(w,h)*.025;
        ctx.lineWidth = Math.max(1,s/5); ctx.strokeStyle = 'black'; ctx.strokeRect(x*w-s,y*h-s,2*s,2*s);
        ctx.strokeStyle = 'white'; ctx.lineWidth /= 2; ctx.strokeRect(x*w-s,y*h-s,2*s,2*s);
      }
      action(dialog,'undo').disabled = !undo.length; action(dialog,'redo').disabled = !redo.length;
      action(dialog,'reset').disabled = !marks.length;
      dialog.dirty = marks !== original || !!mark;
    }
    function select(key) {
      tool = key; mark = null;
      for (const name of Object.keys(tools)) action(dialog,name).setAttribute('aria-pressed',String(name===key));
      canvas.style.cursor = key === 'pan' ? 'grab' : 'crosshair';
      words.parentElement.hidden = key !== 'text';
      if (key === 'text') words.focus();
      repaint();
    }
    for (const key of Object.keys(tools)) action(dialog,key).onclick = () => select(key);
    function begin(point) {
      if (tool === 'text' && !words.value.trim()) { words.focus(); message(dialog,'Enter text before placing it.',true); return; }
      message(dialog,'');
      mark = {tool,points:[point],color:field(dialog,'color').value,size:+field(dialog,'size').value/1000};
      if (tool === 'text') mark.text = words.value;
      repaint();
    }
    function move(point) {
      if (!mark) return;
      if (tool === 'pen' || tool === 'erase') mark.points.push(point);
      else if (tool !== 'text') mark.points[1] = point;
      repaint();
    }
    function commit(next) {
      undo.push(marks); redo.length = 0; marks = next; mark = null; repaint();
    }
    function finish() { if (mark) commit([...marks, mark]); }
    function point(ev) {
      const r = canvas.getBoundingClientRect();
      return [clamp((ev.clientX-r.left)/r.width),clamp((ev.clientY-r.top)/r.height)];
    }
    canvas.onpointerdown = ev => {
      if (!ev.isPrimary || ev.button !== 0) return;
      canvas.setPointerCapture(ev.pointerId); cursor = null;
      if (tool === 'pan') drag = [ev.clientX-panX,ev.clientY-panY]; else begin(point(ev));
    };
    canvas.onpointermove = ev => {
      if (!canvas.hasPointerCapture(ev.pointerId)) return;
      if (drag) { panX = ev.clientX-drag[0]; panY = ev.clientY-drag[1]; fit(); }
      else move(point(ev));
    };
    canvas.onpointerup = ev => {
      if (!canvas.hasPointerCapture(ev.pointerId)) return;
      drag = null; move(point(ev)); finish();
    };
    canvas.onpointercancel = () => { drag = mark = null; repaint(); };
    canvas.onkeydown = ev => {
      const arrow = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[ev.key];
      if (!arrow && ev.key !== 'Enter') return;
      ev.preventDefault();
      if (tool === 'pan') {
        if (arrow) { panX += arrow[0]*20; panY += arrow[1]*20; fit(); }
        return;
      }
      cursor ||= [.5,.5];
      if (arrow) {
        cursor = cursor.map((n,i) => clamp(n+arrow[i]*(ev.shiftKey ? .05 : .005)));
        if (mark) move(cursor); else repaint();
      } else if (mark) finish(); else { begin(cursor); if (tool === 'text') finish(); }
    };
    canvas.onblur = () => { cursor = null; repaint(); };
    action(dialog,'undo').onclick = () => { mark = null; redo.push(marks); marks = undo.pop(); repaint(); };
    action(dialog,'redo').onclick = () => { mark = null; undo.push(marks); marks = redo.pop(); repaint(); };
    action(dialog,'reset').onclick = () => commit([]);
    action(dialog,'save').onclick = () => busy(dialog,'Saving overlay...',async () => {
      finish();
      const result = marks === original ? item : (await post('annotate',{episode,item,marks})).item;
      await save(result); dialog.close();
    });
    select(tool); fit();
  }
  window.Media = {timeline,tray,asset};
})();
