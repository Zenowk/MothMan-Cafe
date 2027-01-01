"""Review presets layer private versions over the bundled, read-only Markdown skills."""
from collections import Counter
from pathlib import Path
from uuid import uuid4

from review_store import ROOT, digest, read_json, write_json

BUNDLE = Path(__file__).resolve().parents[1] / '.agents' / 'skills'
PRESETS = ROOT / 'presets.json'
FIELDS = {
    'episode.title': 'Title', 'creator.request': 'Intent', 'creator.locks': 'Preserve',
    'selection.start': 'Time', 'selection.end': 'Time', 'frames': 'Image references',
    'region': 'Normalized marked region', 'audio': 'Audio references', 'video': 'Video references',
    'attachments': 'Ordered manifest', 'cue.text': 'Selected narration', 'voice.direction': 'Performance',
    'intro.seed': 'Inspiration', 'intro.policy': 'Spoken opening', 'pitch.fields': 'Selected pitch',
    'context': 'Pinned context', 'notes': 'Selected notes', 'role': 'Handoff role',
}
MEDIA = ('image', 'audio', 'video', 'text')
TOOLS = ('frame', 'transcript', 'check')
STAGES = ('brainstorm', 'pitch', 'script', 'voice', 'dailies')
DEPTHS = ('quick', 'directed', 'studio')
DEFAULTS = {'depth': 'quick', 'variation': 'balanced', 'tone': '', 'pacing': '', 'audience': '',
            'duration': '', 'aspect': '9:16', 'calls': 1, 'tokens': 2048}


def timecode(value):
    if type(value) not in (float, int) or not 0 <= value < 86400:
        raise ValueError('Expected a finite time in seconds within one day.')
    minutes, ms = divmod(round(value * 1000), 60000)
    return f'{minutes:02d}:{ms // 1000:02d}.{ms % 1000:03d}'


def field_value(values, key):
    if key not in FIELDS:
        raise ValueError(f'Unknown field: {key[:80]}. Choose a field from Insert.')
    value = values.get(key)
    if value is None or value == '':
        return ''
    if FIELDS[key] == 'Time':
        return timecode(value)
    if not isinstance(value, str):
        raise ValueError(f'{key} must be text.')
    return value.strip()


def expand(template, values, *, inspect_only=False):
    """A flat, single-pass grammar. Inserted text is never parsed as another template."""
    if not isinstance(template, str) or not template.strip() or len(template) > 16000:
        raise ValueError('Use a non-empty template of at most 16,000 characters.')
    out, cursor, block, show = [], 0, None, True
    while cursor < len(template):
        left = template.find('{{', cursor)
        end = len(template) if left == -1 else left
        if '}}' in template[cursor:end]:
            raise ValueError('Unexpected closing braces in template.')
        if show:
            out.append(template[cursor:end])
        if left == -1:
            break
        right = template.find('}}', left + 2)
        if right == -1:
            raise ValueError('Unclosed template field.')
        key = template[left + 2:right].strip()
        cursor = right + 2
        if key.startswith('#if '):
            if block is not None:
                raise ValueError('Optional blocks cannot nest.')
            block = key[4:].strip()
            show = bool(field_value(values, block))
        elif key == '/if':
            if block is None:
                raise ValueError('Unexpected /if in template.')
            block, show = None, True
        else:
            value = field_value(values, key)
            if show:
                if not value and not inspect_only:
                    raise ValueError(f'Missing {key}: {FIELDS[key]}. Add it or use an optional block.')
                out.append(value)
    if block is not None:
        raise ValueError(f'Close the optional block for {block} with {{{{/if}}}}.')
    return ''.join(out).strip()


def render(skill, values):
    for key in skill['required']:
        if not field_value(values, key):
            raise ValueError(f'Missing {key}: {FIELDS[key]}.')
    return expand(skill['prompt'], values)


def options(data):
    if not isinstance(data, dict) or data.keys() - DEFAULTS.keys():
        raise ValueError('Use the supported direction settings only.')
    result = {**DEFAULTS, **data}
    for key, allowed in (('depth', DEPTHS), ('variation', ('focused', 'balanced', 'bold')),
                         ('aspect', ('9:16', '16:9', '1:1', '4:5')), ('calls', (1, 2))):
        if result[key] not in allowed:
            raise ValueError(f'Choose a supported {key}.')
    for key in ('tone', 'pacing', 'audience'):
        if not isinstance(result[key], str) or len(result[key]) > 240:
            raise ValueError(f'Keep {key} under 240 characters.')
    if result['duration'] != '' and (type(result['duration']) not in (int, float)
                                     or not 0 < result['duration'] <= 7200):
        raise ValueError('Target duration must be 0 to 7200 seconds, exclusive of zero.')
    if type(result['calls']) is not int or type(result['tokens']) is not int or not 256 <= result['tokens'] <= 32768:
        raise ValueError('Choose 1 or 2 calls and 256 to 32768 total output tokens.')
    return result


_BASE = 'Intent: {{creator.request}}\n{{#if creator.locks}}Preserve: {{creator.locks}}{{/if}}'
_RETAKE = '''Revise only {{selection.start}} to {{selection.end}} in {{episode.title}}.
Intent: {{creator.request}}
Preserve: {{creator.locks}}
{{#if frames}}Inspect {{frames}} and the marked region {{region}}.{{/if}}
{{#if audio}}Use {{audio}} as a timing reference only.{{/if}}
Keep fixes turn-local (One-Shot Scope) without changing studio-wide defaults. Tie each fix to the selected evidence. Judge the change muted. Stop for my choice.'''
_VOICE = '''Direct this performance without editing spoken text or captions: {{cue.text}}
{{#if voice.direction}}Current direction: {{voice.direction}}{{/if}}
Direct by speaker objective (warn, stall, conceal, dare), never vague mood adverbs. Mark one stressed anchor word, state pauses or breaths in tenths of a second (e.g. 0.2s before a twist noun), and hold register and contractions steady under climax.
''' + _BASE
_SCRIPT_REVIEW = _BASE + '''
Selected cues: {{cue.text}}
Enforce Rule 8 (straight quotes, zero em or en dashes), physical evidence over emotion labels, active verbs, and zero filter verbs, binary negation contrasts, tricolons, trailing -ing clauses or summary morals. End cold on the final concrete fact and keep beat state notes separate from narration.'''
_PITCH_REVISION = _BASE + '''
Selected fields: {{pitch.fields}}
Preserve the opening policy, four-beat causal spine and planted first-half payoff. Use concrete visible actions, Rule 8 straight punctuation and zero filler contrasts or renamed retellings.'''
_UPLOAD_PACKAGE = _BASE + '''
{{#if episode.title}}Episode: {{episode.title}}{{/if}}
{{#if notes}}Notes: {{notes}}{{/if}}
Draft Stage B platform upload metadata copy (TikTok 61s+ caption, hashtags, sound keyword and comment question; Instagram Reels 2-line visual teaser, hashtags and share trigger; YouTube Shorts <=60 char title, 2-sentence synopsis and tags; optional 16:9 Long-Form chapters) matching upload-package.json and Rule 8 straight punctuation. Propose copy only; never approve, move files to ready-to-publish or run upload.'''
_BUNDLED_TEMPLATES = {
    'media-researcher': _BASE + '''
{{#if intro.policy}}Spoken opening: {{intro.policy}}{{/if}}
{{#if intro.seed}}Concept seed (inspiration only): {{intro.seed}}{{/if}}
{{#if notes}}Notes: {{notes}}{{/if}}
Study the named source and bring back one usable structure: three timestamped moments, what the viewer expected, what they got, one thing to try and what would prove it wrong. Borrow a structure, never a plot, line, design or sound. Cite only sources you opened and say what you could not check.''',
    'channel-growth': _BASE + '''
{{#if intro.policy}}Spoken opening: {{intro.policy}}{{/if}}
{{#if intro.seed}}Concept seed (inspiration only): {{intro.seed}}{{/if}}
{{#if notes}}Notes: {{notes}}{{/if}}
Read results only from posts after the channel's start date. Under ten posts, say it is too early to tell. Then write what was asked: a follow-up idea with a new cast, place, cause and payoff, platform captions, sound picks or thumbnail words. Keep predicted scores apart from audience results.''',
    'directing-craft': _BASE + '''
{{#if episode.title}}Episode: {{episode.title}}{{/if}}
{{#if selection.start}}Start: {{selection.start}}{{/if}}
{{#if selection.end}}End: {{selection.end}}{{/if}}
{{#if frames}}Inspect {{frames}}.{{/if}}
{{#if region}}Marked region: {{region}}.{{/if}}
{{#if audio}}Timing reference: {{audio}}.{{/if}}
Verify Frame-1 (0.0s) and 1.0s muted scroll-stop readability, 10-15s visual resets, Anti-Wallpaper Staging (landmark, plot or payoff), Beat State Ledger room/prop continuity and 9:16 caption-safe framing.''',
    'video-critic': _BASE + '''
{{#if episode.title}}Episode: {{episode.title}}{{/if}}
{{#if selection.start}}Start: {{selection.start}}{{/if}}
{{#if selection.end}}End: {{selection.end}}{{/if}}
{{#if frames}}Inspect {{frames}}.{{/if}}
{{#if audio}}Audio reference: {{audio}}.{{/if}}
Rank exact timestamped defects across all six dimensions (Frame-1 muted hook, set integrity, rig/scale, phone lighting, story-vs-caption plus adjacent-beat prop/door/lighting continuity, audio/pacing). Preserve working moments, keep beat-specific fixes One-Shot Scope turn-local and request a 4-6 panel proof before rendering.''',
}


def _frontmatter_description(text, fallback):
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return fallback
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
    if end is None:
        return fallback
    fm = lines[1:end]
    for idx, line in enumerate(fm):
        if not line.startswith('description:'):
            continue
        rest = line[len('description:'):].strip()
        parts = []
        if rest in ('>', '|', '>-', '|-', '>+', '|+'):
            for sub in fm[idx + 1:]:
                if sub and not sub[0].isspace():
                    break
                parts.append(sub.strip())
            raw = ' '.join(p for p in parts if p)
        else:
            parts.append(rest)
            for sub in fm[idx + 1:]:
                if not sub or not sub[0].isspace():
                    break
                parts.append(sub.strip())
            raw = ' '.join(p for p in parts if p)
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
            quote = raw[0]
            raw = raw[1:-1]
            if quote == '"':
                raw = raw.replace('\\"', '"')
        return raw.strip() or fallback
    return fallback


OPT_IN_DISABLED = ('roblox-studio-engine', 'roblox-rigging')


def _preset(key, stage, purpose, prompt=_BASE, required=(), *, title=None, checks='',
            stop='Stop for the creator.', tools=None, enabled=None):
    required = list(dict.fromkeys(('creator.request', *required)))
    default_tools = TOOLS if stage in ('voice', 'script', 'dailies') else ()
    is_enabled = (key not in OPT_IN_DISABLED) if enabled is None else bool(enabled)
    return {
        'id': key, 'name': title or key.replace('-', ' ').title(), 'stage': stage, 'purpose': purpose,
        'prompt': prompt, 'required': required, 'optional': [k for k in FIELDS if k not in required],
        'media': list(MEDIA), 'tools': list(default_tools if tools is None else tools),
        'defaults': {**DEFAULTS, 'depth': 'directed' if key == 'targeted-retake' else 'quick',
                     'tokens': 6000 if stage == 'brainstorm' else 2048},
        'outputs': ['evidence', 'preserve', 'check', 'decision'], 'checks': checks or 'Verify against selected evidence.',
        'stop': stop, 'enabled': is_enabled,
    }


def _bundled():
    result = [
        _preset('targeted-retake', 'dailies', 'Fix one selected moment without changing the rest of the cut.',
                _RETAKE, ('selection.start', 'selection.end', 'creator.locks'),
                checks='State the timestamped defect, protected moments, One-Shot Scope bounds and a 4-6 panel proof before rendering.',
                stop='Stop for my choice of fix and proof review.'),
        _preset('voice-direction', 'voice', 'Direct one speaker using the selected line and timing.', _VOICE,
                ('cue.text',),
                checks='Name speaker objective, one stressed anchor word and pause timing in tenths of a second; compare at matched loudness for pronunciation, cue fit and sync.',
                stop='Let me choose a performance. Do not generate or replace a take.'),
        _preset('script-review', 'script', 'Rewrite only selected narration cues.',
                _SCRIPT_REVIEW, ('cue.text',),
                checks='Verify Rule 8 straight punctuation, physical evidence over emotion labels, zero filler contrasts or morals, cold ending and separated beat state notes.',
                stop='Stop for script review.'),
        _preset('pitch-revision', 'pitch', 'Revise the selected idea card, not a new batch.',
                _PITCH_REVISION, ('pitch.fields',),
                checks='Verify opening policy, causal four-beat spine, planted payoff and Rule 8 concrete phrasing.',
                stop='Stop for selection, not production.'),
        _preset('upload-package', 'dailies',
                'Draft Stage B YouTube Shorts, Instagram Reels, and TikTok upload metadata copy without approving or uploading.',
                _UPLOAD_PACKAGE, (),
                checks='Verify duration eligibility, Rule 8 straight punctuation, typo-free titles and concrete hooks; confirm upload reads only from ready-to-publish/<slug>/ after approval.',
                stop='Stop for creator review. Do not approve, move files to ready-to-publish or upload.',
                tools=()),
    ]
    for path in sorted(BUNDLE.glob('*/SKILL.md')):
        key = path.parent.name
        if (key in ('impeccable', 'ui-ux-pro-max') or not key.isascii()
                or not key.replace('-', '').isalnum() or not path.resolve().is_relative_to(BUNDLE.resolve())):
            continue
        raw_text = path.read_text(encoding='utf-8-sig')
        description = _frontmatter_description(raw_text, key)
        existing = next((s for s in result if s['id'] == key), None)
        if existing:
            existing['purpose'] = description
            continue
        stage = 'brainstorm' if key in ('channel-growth', 'media-researcher') else 'dailies'
        skill = _preset(key, stage, description, prompt=_BUNDLED_TEMPLATES.get(key, _BASE), checks={
            'directing-craft': 'Show muted frames 0 and 1, 10-15s visual resets, Anti-Wallpaper Staging, Beat State Ledger continuity and caption-safe space.',
            'video-critic': 'Cite exact defects, adjacent-beat continuity and intact moments; keep fixes turn-local and request a 4-6 panel proof before rendering.',
            'channel-growth': 'Check the number of posts behind each claim, the text limits for each platform and that no earlier post is used as a guide.',
            'media-researcher': 'Check that every source was opened, every moment has a timestamp and nothing but the structure was borrowed.',
        }.get(key, 'Name the evidence, change and acceptance test.'))
        result.append(skill)
    return {s['id']: s for s in result}


BUNDLED = _bundled()


def validate(skill):
    if not isinstance(skill, dict) or not set(BUNDLED['script-review']).issubset(skill):
        raise ValueError('Incomplete preset. Start with a duplicate.')
    if skill['stage'] not in STAGES or type(skill['enabled']) is not bool:
        raise ValueError('Choose a stage and enabled state.')
    for key in ('name', 'purpose', 'checks', 'stop'):
        if not isinstance(skill[key], str) or not skill[key].strip() or len(skill[key]) > (80 if key == 'name' else 2000):
            raise ValueError(f'Enter a concise {key}.')
    for key, allowed in [('media', MEDIA), ('tools', TOOLS), ('required', FIELDS), ('optional', FIELDS)]:
        items = skill[key]
        if not isinstance(items, list) or not all(isinstance(x, str) and x in allowed for x in items):
            raise ValueError(f'Choose supported {key}.')
    if set(skill['required']) & set(skill['optional']):
        raise ValueError('An input cannot be both optional and required.')
    outputs = skill['outputs']
    if (not isinstance(outputs, list) or not 1 <= len(outputs) <= 12 or
            not all(isinstance(x, str) and x.isidentifier() and len(x) <= 40 and x not in
                    ('changes', 'reasoning', 'thought', 'analysis') for x in outputs)):
        raise ValueError('Use one to twelve output field names with letters, digits or underscores.')
    expand(skill['prompt'], {}, inspect_only=True)
    return {**{k: skill[k] for k in BUNDLED['script-review']}, 'defaults': options(skill['defaults'])}


def _state():
    return read_json(PRESETS, {'order': list(BUNDLED), 'versions': {}})


def _list(state):
    result = []
    for key in dict.fromkeys([*state['order'], *BUNDLED]):
        versions = state['versions'].get(key, [])
        current = versions[-1] if versions else BUNDLED.get(key)
        if current:
            result.append({**current, 'version': len(versions), 'bundled': key in BUNDLED})
    return result


def get(key):
    for skill in _list(_state()):
        if skill['id'] == key and skill['enabled']:
            return skill
    raise ValueError('Choose an enabled skill.')


def disabled_skill_ids(presets_path: Path | None = None) -> list[str]:
    """Return sorted IDs of bundled or custom skills currently toggled off."""
    state = read_json(presets_path or PRESETS, {'order': list(BUNDLED), 'versions': {}})
    return sorted(s['id'] for s in _list(state) if not s.get('enabled', True))


def dispatch(action, body):
    state = _state()
    current = {s['id']: s for s in _list(state)}
    key = body.get('id')
    if action == 'test':
        skill = validate(body['skill'])
        return {'text': render(skill, body['values'])}
    if action == 'history':
        versions = state['versions'].get(key, [])
        return {'versions': versions, 'original': BUNDLED.get(key)}
    if action != 'list':
        if body.get('revision') != digest(state):
            raise ValueError('Skills changed. Reload before saving this version.')
        if action == 'order':
            if Counter(body['order']) != Counter(current.keys()):
                raise ValueError('Reorder the existing presets only.')
            state['order'] = body['order']
        elif action in ('save', 'reset', 'toggle'):
            if not key and action == 'save':
                key = uuid4().hex
                state['order'].append(key)
            elif key not in current:
                raise ValueError('Select an existing skill.')
            versions = state['versions'].setdefault(key, [])
            if action == 'reset':
                skill = BUNDLED[key] if key in BUNDLED else versions[0]
            elif action == 'toggle':
                next_enabled = body['enabled'] if type(body.get('enabled')) is bool else (not current[key]['enabled'])
                skill = validate({**{k: current[key][k] for k in BUNDLED['script-review']}, 'id': key, 'enabled': next_enabled})
            else:
                skill = validate({**body['skill'], 'id': key})
            versions.append(skill)
        else:
            raise ValueError('Unknown preset action.')
        write_json(PRESETS, state)
    return {'skills': _list(state), 'revision': digest(state), 'id': key, 'fields': FIELDS,
            'stages': STAGES, 'media': MEDIA, 'tools': TOOLS, 'defaults': DEFAULTS}
