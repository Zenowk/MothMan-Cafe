"""Scoped threads, preview receipts, local tools and review-only draft transactions."""
from collections import Counter
from datetime import datetime, timezone
import json
import re
from secrets import token_hex
import threading
from uuid import uuid4

import check
import publish
import review_media as media
import review_prompts as prompts
import review_providers as providers
import review_skills as skills
import stories
from review_store import ROOT, digest, read_json, write_json

STALE = 'The source changed. Reopen the selection and preview again.'
LOCKS = ('dialogue', 'music', 'voice', 'visuals', 'pitch', *prompts.PITCH_FIELDS)
PREFS = ROOT / 'appearance.json'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def empty_draft(skill):
    return {'skill': skill['id'], 'mode': 'propose', 'request': '', 'locks': '', 'protected': [],
            'settings': skill['defaults'], 'items': [], 'pinned': [], 'context': '', 'profile': '',
            'temperature': None, 'intro': {}, 'focus': None}


def _thread(skill, name='Untitled thread'):
    return {'id': uuid4().hex, 'name': name, 'version': 0, 'draft': empty_draft(skill), 'turns': [], 'events': []}


def _find(items, key, kind):
    item = next((x for x in items if x['id'] == key), None)
    if not item:
        raise ValueError(f'No such {kind} in this workspace.')
    return item


def _proposal(turn, index):
    choices = turn.get('proposals', [])
    if type(index) is not int or not 0 <= index < len(choices):
        raise ValueError('Choose a proposal to review.')
    return choices[index]


def _context(thread):
    draft = thread['draft']
    parts = [prompts.text(draft['context'], 'pinned context', 8000)]
    for key in draft['pinned']:
        t = _find(thread['turns'], key, 'pinned turn')
        answer = {k: t[k] for k in ('answer', 'question', 'proposals', 'result') if k in t}
        parts.append(f"Earlier request: {t['input']['request']}\nReply: {json.dumps(answer, ensure_ascii=False)}")
    if draft['focus']:
        choice = draft['focus']
        t = _find(thread['turns'], choice['turn'], 'turn')
        parts.append('Selected option: ' + json.dumps(_proposal(t, choice['option']), ensure_ascii=False))
    return '\n'.join(p for p in parts if p)


def _validate_draft(draft):
    if not isinstance(draft, dict) or set(draft) != set(empty_draft({'id': '', 'defaults': {}})):
        raise ValueError('The composer fields changed. Reopen the thread.')
    if draft['mode'] not in ('ask', 'propose', 'revise'):
        raise ValueError('Choose Ask, Propose or Revise Selection.')
    if not isinstance(draft['protected'], list) or any(x not in LOCKS for x in draft['protected']):
        raise ValueError('Choose supported protection fields.')
    if not isinstance(draft['pinned'], list) or len(draft['pinned']) > 12:
        raise ValueError('Pin at most 12 decisions.')
    if not isinstance(draft['items'], list) or len(draft['items']) > 24:
        raise ValueError('Use at most 24 selections.')
    if len(json.dumps(draft)) > 384000:
        raise ValueError('Trim the composer. Attach media by ID, not as inline data.')
    for field in ('request', 'locks', 'context', 'profile', 'skill'):
        prompts.text(draft[field], field, 8000)
    return draft


def _scope_signature(ep, card):
    return digest([stories.source_revision(ep) if ep else None, card])


def episode_draft(ep):
    return {'base': stories.source_revision(stories.EPISODES[ep.id]), 'script': [list(c) for c in ep.script],
            'directions': {str(k): v for k, v in ep.voice_directions.items()}, 'policy': ep.opening_policy,
            'prefix': ep.opening_prefix, 'seed': ep.intro_seed}


def draft_conflict(ep):
    saved = read_json(stories.draft_path(ep.id), None)
    return saved if saved and saved['base'] != stories.source_revision(stories.EPISODES[ep.id]) else None


def invalidate(ep, *, script=True):
    changes = {'storyboard_status': 'wfa', 'motion_status': 'wfa', 'review_status': 'wfa'}
    if script:
        changes['script_status'] = 'wfa'
    publish._update_note_frontmatter(ep.slug, changes)


def _store_draft(ep, draft):
    if draft_conflict(ep):
        raise ValueError('An older draft uses a different catalog. Recover or detach it before editing.')
    effective = stories.apply_draft(ep, draft)
    check.check_script(effective)
    previous = episode_draft(ep)
    if previous == draft:
        raise ValueError('The draft has not changed.')
    record = {'id': uuid4().hex, 'before': previous, 'after': draft, 'at': now()}
    path = ROOT / 'history' / digest(ep.id) / f"{record['id']}.json"
    write_json(path, record)
    invalidate(ep, script=any(previous[k] != draft[k] for k in ('script', 'policy', 'prefix')))
    write_json(stories.draft_path(ep.id), {**draft, 'version': record['id']})
    return record['id']


def _undo_draft(ep, version):
    current = read_json(stories.draft_path(ep.id), None)
    if not current or current['version'] != version or draft_conflict(ep):
        raise ValueError(STALE)
    record = read_json(ROOT / 'history' / digest(ep.id) / f'{version}.json', None)
    if not record or record['after'] != episode_draft(ep):
        raise ValueError(STALE)
    _store_draft(ep, record['before'])


def manual_edit(ep, action, body):
    if body.get('source') != stories.source_revision(ep):
        raise ValueError(STALE)
    if action == 'detach':
        old = draft_conflict(ep)
        if not old or body.get('detached') != digest(old):
            raise ValueError(STALE)
        dest = ROOT / 'detached' / f'{digest(old)}.json'
        dest.parent.mkdir(parents=True, exist_ok=True)
        stories.draft_path(ep.id).replace(dest)
        return {'ok': True}
    if action == 'undo-draft':
        _undo_draft(ep, body.get('version'))
        return {'ok': True}
    draft = episode_draft(ep)
    if action == 'opening':
        spec = prompts.opening({**vars(ep), **{k: body[k] for k in ('opening_policy', 'opening_prefix', 'intro_seed')}})
        draft.update(policy=spec['opening_policy'], prefix=spec['opening_prefix'], seed=spec['intro_seed'])
        index = 0
    else:
        index = body['index']
        if type(index) is not int or not 0 <= index < len(ep.script):
            raise ValueError('Select an existing cue.')
    draft['script'][index][1] = prompts.text(body['text'], 'narration', required=True)
    return {'version': _store_draft(ep, draft)}


def _assert_writable(ep):
    if ep:
        note = publish._note_path_for_slug(ep.slug)
        if note.is_file():
            fm, _ = publish._parse_frontmatter(note.read_text(encoding='utf-8'))
            if 'scrapped' in (fm.get('script_status'), fm.get('review_status')):
                raise ValueError('Restore this episode before editing.')


class Workspace:
    def __init__(self, *, lock, reload_catalog, handoff, pitches, save_pitches, notes, save_notes):
        self.lock, self.reload, self.handoff = lock, reload_catalog, handoff
        self.pitches, self.save_pitches = pitches, save_pitches
        self.notes, self.save_notes = notes, save_notes
        self.receipts = {}
        self.jobs = {}

    def _scope(self, body):
        self.reload()
        episode, pitch = body.get('episode', ''), body.get('pitch', '')
        if episode and pitch:
            raise ValueError('Use one episode or one pitch at a time.')
        ep = stories.get_episode(episode) if episode else None
        card = _find(self.pitches(), pitch, 'pitch') if pitch else None
        path = ROOT / 'threads' / f'{digest([episode, pitch])}.json'
        return ep, card, path

    def _resolve(self, ep, items, binary=False, *, paired=False):
        manifest, parts, counts = [], [], Counter()
        total = 0
        for item in items:
            kind = item['kind']
            content = None
            if kind in ('cue', 'note'):
                if not ep:
                    raise ValueError('Choose an episode for this selection.')
                if kind == 'cue':
                    index = item['index']
                    if type(index) is not int or not 0 <= index < len(ep.script):
                        raise ValueError('No such narration cue.')
                    start, line = ep.script[index]
                    end = ep.script[index+1][0] if index+1 < len(ep.script) else ep.duration
                    meta = {'kind': kind, 'index': index, 'start': start, 'end': end, 'text': line,
                            'direction': ep.voice_directions.get(index, ''), 'label': f'Cue {index+1}',
                            'revision': stories.source_revision(ep)}
                else:
                    note = _find(self.notes(ep.slug), item['note_id'], 'note')
                    meta = {'kind': kind, 'label': note['anchor'], 'text': note['text'], 'revision': digest(note)}
                    if note.get('seconds') is not None:
                        meta['start'] = note['seconds']
                if meta['revision'] != item['revision']:
                    raise ValueError(STALE)
                if 'label' in item:
                    meta['label'] = prompts.text(item['label'], 'label', 100, True)
            else:
                meta, content = media.resolve(ep.id if ep else '', item, include_bytes=binary)
                if paired and kind == 'image' and item.get('region'):
                    meta['region'] = item['region']
            kind = meta['kind']
            counts[kind] += 1
            ref = f'{prompts.REF[kind]}{counts[kind]}'
            manifest.append({**meta, 'ref': ref})
            total += meta.get('size', 0)
            if total > 48000000:
                raise ValueError('Trim attachments below 48 MB in total.')
            if content is not None:
                parts.append({'id': ref, 'mime': meta['mime'], 'data': content})
        return manifest, parts

    def _plan(self, ep, card, thread, *, binary=False):
        d = thread['draft']
        skill = skills.get(d['skill'])
        stage, mode = skill['stage'], d['mode']
        if stage in ('script', 'voice', 'dailies') and not ep:
            raise ValueError('Choose an episode in Script or Dailies Review for this skill.')
        if stage == 'pitch' and not card:
            raise ValueError('Save and choose an idea card first.')
        if (ep or card) and stage == 'brainstorm':
            raise ValueError('Resume this story without repitching. Start a new brainstorm in Prompt Creator.')
        if stage == 'brainstorm' and mode == 'revise':
            raise ValueError('Choose a saved pitch to revise a selection.')
        settings = skills.options(d['settings'])
        depth = settings['depth']
        if depth == 'studio' and not d['focus']:
            raise ValueError('Choose Revise this option on an earlier proposal for Studio depth.')
        manifest, parts = self._resolve(ep, d['items'], binary, paired=skill['id']=='targeted-retake')
        if len({m['index'] for m in manifest if m['kind']=='cue'}) != sum(m['kind']=='cue' for m in manifest):
            raise ValueError('Remove repeated cue selections before continuing.')
        kinds = {m['kind'] for m in manifest} & set(skills.MEDIA)
        if kinds - set(skill['media']):
            raise ValueError('This preset does not accept ' + ', '.join(sorted(kinds - set(skill['media']))) + '.')
        if skill['id'] == 'targeted-retake':
            if any(m['kind'] == 'image' and not m.get('region') for m in manifest):
                raise ValueError('Pair every frame with a marked region, or replace it with a description.')
        role, handoff = 'One lead handles this stage.', self.handoff()
        if handoff:
            if stage == 'script' and mode != 'ask':
                role = handoff['instructions']
            else:
                role = f"{handoff['producer']} handles this stage. Return wording requests to {handoff['writer']}."
        request = prompts.text(d['request'], 'your request', 8000, True)
        locks = prompts.text(d['locks'], 'constraints', 8000)
        protected = set(d['protected'])
        for term, key in [('dialogue', 'dialogue'), ('narration', 'dialogue'), ('music', 'music'),
                          ('voice', 'voice'), ('visuals', 'visuals')]:
            if re.search(rf'\b{term}\b', locks, re.I):
                protected.add(key)
        if protected:
            locks = '; '.join(filter(None, (locks, 'Locked: ' + ', '.join(sorted(protected)))))
        intro = prompts.opening(vars(ep) if ep else card or d['intro'])
        values = prompts.values_for(manifest, request, locks, ep=ep, card=card, role=role, context=_context(thread))
        if stage == 'brainstorm':
            source = d['intro'].get('source_mode', 'original')
            if source not in ('original', 'media', 'hybrid'):
                raise ValueError('Choose a supported idea source.')
            intro.update(source_mode=source, media_refs=prompts.text(d['intro'].get('media_refs', ''), 'media references'))
            values['intro.seed'] = intro['intro_seed']
            values['intro.policy'] = prompts.opener(intro)
            if values['intro.seed']:
                values['context'] += '\nConcept seed (inspiration only): ' + values['intro.seed']
        elif stage not in ('script', 'pitch'):
            values['intro.policy'] = ''
        if stage == 'brainstorm' and 'pitch' in protected and mode != 'ask':
            raise ValueError('Pitch changes are locked. Choose Ask or unlock pitches.')
        allowed = prompts.targets(stage, manifest, card, protected)
        tools = [name for name in skill['tools'] if any(prompts.supports(name, m) for m in manifest)]
        schema = prompts.contract(mode, stage, depth, allowed, skill['outputs'], tools)
        if mode == 'revise':
            schema += ' Revise only the named selection. Preserve every unselected word and timing.'
        prompt = prompts.compile_prompt(stage, values, skill=skill, settings=settings, contract=schema)
        if len(prompt) > 100000:
            raise ValueError('Trim the selected text or unpin earlier turns (100,000 character limit).')
        profile = next((p for p in providers.profiles() if p['id'] == d['profile'] and p['purpose'] == 'agent'), None)
        blocked = ''
        if not profile or not profile['usable']:
            blocked = 'Choose a verified Agent connection to run. Copy and manual review work offline.'
        elif kinds - {'text'} - set(profile['media']):
            missing = ', '.join(sorted(kinds - {'text'} - set(profile['media'])))
            blocked = f'Model cannot receive {missing}. Replace with an approved transcript, description or still, or change model.'
        temperature = d['temperature']
        if temperature is not None and (not profile or 'temperature' not in profile['controls'] or
                                        type(temperature) not in (float, int) or not 0 <= temperature <= 2):
            raise ValueError('Clear unsupported sampling controls for this model.')
        source = _scope_signature(ep, card)
        receipt = digest([source, thread['version'], d, prompt, manifest, skill, profile, handoff])
        return {'prompt': prompt, 'manifest': manifest, 'values': values, 'profile': profile,
                'receipt': receipt, 'blocked': blocked, 'stage': stage, 'mode': mode, 'depth': depth,
                'prefix': intro['opening_prefix'], 'intro': intro, 'tools': tools, 'settings': settings,
                'outputs': skill['outputs'], 'source': source, 'allowed': allowed,
                'protected': sorted(protected), 'duration': ep.duration if ep else 0}, parts

    def _tool(self, ep, thread, body):
        d = thread['draft']
        name, target = body['tool'], body['target']
        manifest, _ = self._resolve(ep, d['items'])
        item = next((m for m in manifest if m['ref'] == target), None)
        if not ep or not item or name not in skills.get(d['skill'])['tools'] or not prompts.supports(name, item):
            raise ValueError('Choose a compatible tool and selection.')
        event = {'tool': name, 'target': target, 'at': now()}
        if name == 'check':
            indices = {m['index'] for m in manifest if m['kind'] == 'cue'}
            if len(indices) == len(ep.script):
                labels, words = check.check_script(ep)
                result = f'Entire selected script: {words} words; {len(labels)} captions. '
                if (stories.audio_dir(ep.id) / 'captions.json').exists():
                    check.check_audio(ep, labels)
                    result += 'Audio and caption checks passed.'
                else:
                    result += 'Audio not checked.'
            else:
                duration = item['end'] - item['start']
                result = f"{len(item['text'].split())} words in {duration:.3f}s. "
                result += 'Check pacing: over 15s.' if duration > 15 else 'Within 15s. No audio check.'
        elif name == 'transcript':
            if item['kind'] == 'cue':
                result = 'Script, not ASR: ' + item['text']
            else:
                captions = read_json(stories.audio_dir(ep.id) / 'captions.json', [])
                if not captions:
                    raise ValueError('No aligned captions. Attach a reviewed transcript instead.')
                check.check_captions(ep, captions)
                lines = [label for a, b, label in captions if item['start'] <= a < b <= item['end']]
                if not lines:
                    raise ValueError('No full caption groups inside that range. Widen the selection.')
                result = 'Aligned captions, not ASR: ' + ' '.join(lines)
        else:
            frame = media.dispatch('select', {'episode': ep.id, 'track': item['track'], 'start': item['start'],
                                              'revision': item['revision'], 'kinds': ['image']})
            d['items'].extend(frame['items'])
            result = 'Added the opening frame to the tray. Mark it before sending.'
        event['result'] = result
        thread['events'].append(event)

    def _apply(self, ep, card, turn, body):
        _assert_writable(ep)
        if turn.get('status') != 'proposed':
            raise ValueError('Only a pending proposal can be applied.')
        if turn['source'] != _scope_signature(ep, card):
            raise ValueError(STALE)
        manifest, _ = self._resolve(ep, turn['input']['items'], paired=turn['input']['skill']=='targeted-retake')
        if digest(manifest) != turn['evidence']:
            raise ValueError(STALE)
        proposal = _proposal(turn, body['option'])
        checked = body['checked']
        choices = proposal['changes']
        if (not isinstance(checked, list) or not checked or
                any(type(i) is not int or not 0 <= i < len(choices) for i in checked) or len(set(checked)) != len(checked)):
            raise ValueError('Check one or more proposed changes.')
        changes = [choices[i] for i in sorted(checked)]
        kind = changes[0]['type']
        if kind == 'retake':
            notes = self.notes(ep.slug)
            added = []
            for c in changes:
                a, b = c['start'], c['end']
                note = {'id': uuid4().hex, 'kind': 'video', 'anchor': f'{skills.timecode(a)} to {skills.timecode(b)}',
                        'seconds': a, 'end': b, 'cue_index': None, 'text': c['after'], 'status': 'open',
                        'created_at': now(), 'origin': 'proposal', 'turn': turn['id']}
                added.append(note)
            self.save_notes(ep.slug, notes + added)
            undo = {'notes': added}
        elif kind in ('cue', 'voice'):
            draft = episode_draft(ep)
            indices = {m['ref']: m['index'] for m in manifest if m['kind'] == 'cue'}
            for change in changes:
                i = indices[change['target']]
                if kind == 'cue':
                    draft['script'][i][1] = change['after']
                else:
                    draft['directions'][str(i)] = change['after']
            undo = {'version': _store_draft(ep, draft)}
        else:
            cards = self.pitches()
            if kind == 'pitch':
                updated = {**card, **{c['target']: c['after'] for c in changes}, 'updated_at': now()}
                stories.validate_opening(updated['hook'], prompts.opening(updated)['opening_prefix'])
                cards[cards.index(card)] = updated
                undo = {'previous': card, 'cards': [updated]}
            else:
                added = [{**change['card'], **turn['intro'], 'id': uuid4().hex[:12], 'updated_at': now(),
                          'research_file': '',
                          'research': turn['batch']['research']} for change in changes]
                cards.extend(added)
                undo = {'cards': added}
            self.save_pitches(cards)
        turn.update(status='applied', applied={'option': body['option'], 'checked': checked}, undo=undo)

    def _undo(self, ep, turn):
        _assert_writable(ep)
        if turn['status'] != 'applied':
            raise ValueError('Choose an applied change to undo.')
        undo = turn['undo']
        if 'version' in undo:
            _undo_draft(ep, undo['version'])
        elif 'notes' in undo:
            notes = self.notes(ep.slug)
            if any(n not in notes for n in undo['notes']):
                raise ValueError(STALE)
            self.save_notes(ep.slug, [n for n in notes if n not in undo['notes']])
        else:
            cards = self.pitches()
            if any(c not in cards for c in undo['cards']):
                raise ValueError(STALE)
            if 'previous' in undo:
                cards[cards.index(undo['cards'][0])] = undo['previous']
            else:
                cards = [c for c in cards if c not in undo['cards']]
            self.save_pitches(cards)
        turn['status'] = 'undone'

    @staticmethod
    def _finish(thread, plan, response, usage, attempts):
        turn = {'id': uuid4().hex, 'at': now(), 'input': thread['draft'], 'source': plan['source'],
                'evidence': digest(plan['manifest']), 'intro': plan['intro'], 'usage': usage, 'attempts': attempts,
                'model': plan['profile']['model'] if attempts else 'Manual import',
                'status': 'proposed' if 'proposals' in response else 'read', **response}
        thread['turns'].append(turn)

    def _current_run(self, body, plan, cancel):
        ep, card, path = self._scope(body)
        data = read_json(path, {})
        current = _find(data['threads'], body['thread'], 'thread')
        if cancel.is_set() or current['version'] != body['version'] or self._plan(ep, card, current)[0]['receipt'] != plan['receipt']:
            raise ValueError('Request stopped or context changed. Late reply discarded.')
        return path, data, current

    def _run(self, body, thread, plan, parts, cancel):
        cfg = plan['settings']
        p = plan['profile']
        usage = []
        for attempt in range(cfg['calls']):
            if cancel.is_set():
                raise ValueError('Run stopped.')
            reply = providers.generate(p['id'], p['version'], plan['prompt'], parts,
                                       max_tokens=cfg['tokens'] // cfg['calls'],
                                       temperature=thread['draft']['temperature'], cancel=cancel)
            usage.append(reply['usage'])
            try:
                response = prompts.validate_response(reply['text'], plan)
            except ValueError as error:
                if attempt + 1 == cfg['calls']:
                    raise ValueError(f'No changes saved after {attempt+1} call(s). {error}') from error
                with self.lock:
                    self._current_run(body, plan, cancel)
                continue
            break
        with self.lock:
            path, data, current = self._current_run(body, plan, cancel)
            self._finish(current, plan, response, usage, len(usage))
            return self._commit(path, data, current)

    def _result(self, data, thread):
        return {'threads': [{'id': t['id'], 'name': t['name']} for t in data['threads']],
                'thread': thread, 'running': thread['id'] in self.jobs}

    def _commit(self, path, data, thread):
        self.receipts.pop(thread['id'], None)
        thread['version'] += 1
        write_json(path, data)
        return self._result(data, thread)

    def dispatch(self, action, body):
        with self.lock:
            if action == 'appearance':
                if 'layout' in body:
                    if body['layout'] not in ('tabs', 'tree'):
                        raise ValueError('Choose Top tabs or Tree.')
                    write_json(PREFS, {'layout': body['layout']})
                return read_json(PREFS, {'layout': 'tabs'})
            ep, card, path = self._scope(body)
            if action in ('opening', 'cue', 'undo-draft', 'detach'):
                if not ep:
                    raise ValueError('Select an episode.')
                _assert_writable(ep)
                return manual_edit(ep, action, body)
            data = read_json(path, {'threads': []})
            threads = data['threads']
            default = 'pitch-revision' if card else 'script-review' if ep else 'media-researcher'
            if action in ('open', 'new'):
                if action == 'new' or not threads:
                    selected = body.get('skill', default)
                    try:
                        preset = skills.get(selected)
                    except ValueError:
                        preset = next((s for s in skills.dispatch('list', {})['skills'] if s['enabled']), None)
                        if not preset:
                            raise ValueError('Enable a skill in Skills first.')
                    thread = _thread(preset)
                    threads.append(thread)
                    data['active'] = thread['id']
                    write_json(path, data)
                key = body.get('thread') if action == 'open' else None
                thread = _find(threads, key or data['active'], 'thread')
                if thread['id'] != data['active']:
                    data['active'] = thread['id']
                    write_json(path, data)
                return self._result(data, thread)
            key = body['thread']
            thread = _find(threads, key, 'thread')
            if action == 'progress':
                return {'running': True} if key in self.jobs else self._result(data, thread)
            if action == 'stop':
                if key in self.jobs:
                    self.jobs[key].set()
                return {'stopped': key in self.jobs}
            if body.get('version') != thread['version']:
                raise ValueError('The thread changed in another window. Reopen before continuing.')
            if action == 'save':
                thread['draft'] = _validate_draft(body['draft'])
            elif action == 'rename':
                thread['name'] = prompts.text(body['name'], 'thread name', 100, True)
            elif action == 'delete':
                if key in self.jobs:
                    self.jobs[key].set()
                self.receipts.pop(key, None)
                threads.remove(thread)
                if not threads:
                    threads.append(_thread(skills.get(thread['draft']['skill'])))
                thread = threads[-1]
                data['active'] = thread['id']
            elif action == 'tool':
                self._tool(ep, thread, body)
            elif action in ('branch', 'restore', 'reject', 'apply', 'undo'):
                turn = _find(thread['turns'], body['turn'], 'turn')
                if action == 'branch':
                    branch = _thread({'id': '', 'defaults': {}}, thread['name'][:90] + ' / branch')
                    branch['draft'] = turn['input']
                    branch['turns'] = [{**t, 'status': 'history', 'undo': None}
                                       for t in thread['turns'][:thread['turns'].index(turn)+1]]
                    threads.append(branch)
                    thread = branch
                    data['active'] = branch['id']
                elif action == 'restore':
                    thread['draft'] = turn['input']
                elif action == 'reject':
                    if turn['status'] != 'proposed':
                        raise ValueError('Only a pending proposal can be rejected.')
                    turn['status'] = 'rejected'
                elif action == 'apply':
                    for field in ('protected', 'locks'):
                        if thread['draft'][field] != turn['input'][field]:
                            raise ValueError('The locks changed. Restore the original request or generate a new proposal.')
                    self._apply(ep, card, turn, body)
                else:
                    self._undo(ep, turn)
            elif action in ('preview', 'import', 'run'):
                if action == 'run' and (key in self.jobs or body.get('confirmed') is not True):
                    raise ValueError('A run is active or needs explicit confirmation.')
                plan, parts = self._plan(ep, card, thread, binary=action == 'run')
                if action == 'preview':
                    ticket = token_hex(16)
                    self.receipts[key] = (ticket, plan['receipt'])
                    return {**plan, 'ticket': ticket}
                if self.receipts.pop(key, None) != (body.get('ticket'), plan['receipt']):
                    raise ValueError('Preview changed or already used. Review the exact request again.')
                if action == 'import':
                    response = prompts.validate_response(body['response'], plan)
                    self._finish(thread, plan, response, [], 0)
                else:
                    if plan['blocked']:
                        raise ValueError(plan['blocked'])
                    cancel = threading.Event()
                    self.jobs[key] = cancel
            else:
                raise ValueError('Unknown workspace action.')
            if action != 'run':
                return self._commit(path, data, thread)
        # Never block other local work or cancellation on a provider round trip.
        try:
            result = self._run(body, thread, plan, parts, cancel)
            result['running'] = False
            return result
        finally:
            with self.lock:
                del self.jobs[key]
