"""Episode registry and shooting scripts. Seconds mark hard sync points, not speech pauses."""
from dataclasses import dataclass, field, replace
from collections.abc import Callable
import importlib
from pathlib import Path
import sys

from review_store import ROOT, digest, read_json

DURATION = 68
FPS = 30
CATALOG = Path(__file__).with_name('productions') / 'catalog.py'


def spoken_prefix(policy='default', prefix='', style='roblox', require_town_hook=None):
    """The creative seed never imposes a phrase. Existing episodes keep their style override."""
    if policy == 'free':
        return ''
    if policy == 'exact':
        if not isinstance(prefix, str) or not prefix.strip() or len(prefix) > 256 or '\n' in prefix:
            raise ValueError('Enter an exact spoken prefix (one line, up to 256 characters).')
        return prefix.strip()
    if policy != 'default':
        raise ValueError('Choose Style default, Exact prefix or Free opening.')
    required = style == 'roblox' if require_town_hook is None else require_town_hook
    return 'In this town,' if required else ''


def validate_opening(text, prefix):
    if not text.strip():
        raise ValueError('Enter a spoken opening line.')
    if prefix and not text.startswith(prefix):
        raise ValueError(f'Start the spoken opening with "{prefix}".')


@dataclass(frozen=True)
class Episode:
    """Metadata and pipeline hooks for a single standalone or multi-part episode."""

    id: str
    title: str
    part: int | None
    duration: int
    script: list[tuple[float, str]] | tuple[tuple[float, str], ...]
    scene_module: str
    sound_key: str
    extra_textures: int = 0
    voice: str = 'classic'
    style: str = 'roblox'
    # Dialogue casting: script cue index -> narration profile (e.g. {13: 'mom'}); other cues use `voice`.
    cast: dict[int, str] = field(default_factory=dict)
    require_town_hook: bool | None = None
    renderer: str = 'eevee'
    storyboard_times: tuple[float, ...] = ()
    # Cue index -> vocal arrangement, returning absolute caption group boundaries.
    arrangements: dict[int, Callable] = field(default_factory=dict)
    # Alternate spoken spelling by cue, retaining the original words in captions.
    pronunciations: dict[int, str] = field(default_factory=dict)
    # Cue index -> WAV to use instead of synthesis. An optional .json beside it holds [[start, end, word], ...] for captions.
    recordings: dict[int, str] = field(default_factory=dict)
    # Phone, radio or through-the-wall treatment: voice_fx(stem, script, cast) edits the mono stem in place.
    voice_fx: Callable | None = None
    # Put the score in TikTok.mp4, for posting without an in-app sound.
    music_in_tiktok: bool = False

    opening_policy: str = 'default'
    opening_prefix: str = ''
    intro_seed: str = ''
    voice_directions: dict[int, str] = field(default_factory=dict)

    @property
    def spoken_prefix(self):
        return spoken_prefix(self.opening_policy, self.opening_prefix, self.style, self.require_town_hook)

    def validate_script(self):
        validate(self.script, self.duration, require_town_hook=False)
        validate_opening(self.script[0][1], self.spoken_prefix)

    @property
    def slug(self) -> str:
        if self.part is not None:
            return f'{self.title}-Part-{self.part}'
        return self.title


EPISODES: dict[str, Episode] = {}
_CATALOG_MTIME: float | None = None
if CATALOG.is_file():
    from productions.catalog import episodes

    EPISODES = episodes()
    _CATALOG_MTIME = CATALOG.stat().st_mtime


def reload_episodes() -> dict[str, Episode]:
    """Reload private productions.catalog when its file mtime changes on disk."""
    global _CATALOG_MTIME
    if not CATALOG.is_file():
        EPISODES.clear()
        _CATALOG_MTIME = None
        return EPISODES
    mtime = CATALOG.stat().st_mtime
    if mtime != _CATALOG_MTIME:
        mod = sys.modules.get('productions.catalog')
        mod = importlib.reload(mod) if mod is not None else importlib.import_module('productions.catalog')
        EPISODES.clear()
        EPISODES.update(mod.episodes())
        _CATALOG_MTIME = mtime
    return EPISODES


def draft_path(story):
    return ROOT / 'drafts' / f'{digest(story)}.json'


def source_revision(ep):
    return digest([ep.id, ep.slug, ep.duration, ep.script, ep.style, ep.require_town_hook,
                   ep.opening_policy, ep.opening_prefix, ep.intro_seed, ep.voice, ep.cast,
                   ep.voice_directions, ep.pronunciations, {i: str(p) for i, p in ep.recordings.items()}])


def apply_draft(base, draft):
    return replace(base, script=[tuple(cue) for cue in draft['script']],
                   voice_directions={int(i): v for i, v in draft['directions'].items()},
                   opening_policy=draft['policy'], opening_prefix=draft['prefix'], intro_seed=draft['seed'])


def get_episode(story: str) -> Episode:
    if story not in EPISODES:
        raise KeyError(f'Unknown story id: {story!r}')
    base = EPISODES[story]
    draft = read_json(draft_path(story), None)
    # Never transplant edits onto a changed catalog. The app offers recovery of the detached draft.
    if draft and draft['base'] == source_revision(base):
        return apply_draft(base, draft)
    return base


def validate(lines, duration, *, require_town_hook=True):
    if duration < 60 or not lines or lines[0][0] != 0:
        raise ValueError('Episodes must run at least one minute and open at zero.')
    if require_town_hook:
        validate_opening(lines[0][1], spoken_prefix())
    end = duration
    for start, text in reversed(lines):
        if not 0 <= start < end or not text.strip():
            raise ValueError(f'Invalid narration cue at {start}s')
        end = start


def audio_dir(story):
    return Path('work/audio') / story


def review_dir(story):
    return Path('review') / EPISODES[story].slug


def publish_dir(story):
    return Path('ready-to-publish') / EPISODES[story].slug


def published_dir(story):
    return Path('published-videos') / EPISODES[story].slug
