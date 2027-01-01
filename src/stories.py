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


def spoken_prefix(policy='default', prefix=''):
    """Only an exact policy requires a phrase. 'default' and 'free' both mean a cold open."""
    if policy in ('default', 'free'):
        return ''
    if policy == 'exact':
        if not isinstance(prefix, str) or not prefix.strip() or len(prefix) > 256 or '\n' in prefix:
            raise ValueError('Enter an exact spoken prefix (one line, up to 256 characters).')
        return prefix.strip()
    raise ValueError('Choose Free opening or Exact prefix.')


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
    duration: float      # whole or half seconds
    script: list[tuple[float, str]] | tuple[tuple[float, str], ...]
    scene_module: str
    sound_key: str
    extra_textures: int = 0
    voice: str = 'classic'
    style: str = 'roblox'
    # Dialogue casting: script cue index -> narration profile (e.g. {13: 'mom'}); other cues use `voice`.
    cast: dict[int, str] = field(default_factory=dict)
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
    # Opt-in mixed media (src/vfx.py). Empty and 'full' leave the render and mix untouched.
    impact_cues: list[dict] = field(default_factory=list)
    frame_style: str = 'full'
    # Opt-in 9:16 caption heights: [(from second, centre as a fraction of frame height), ...]. Default .685.
    caption_y: list[tuple[float, float]] = field(default_factory=list)

    @property
    def spoken_prefix(self):
        return spoken_prefix(self.opening_policy, self.opening_prefix)

    def validate_script(self):
        validate(self.script, self.duration)
        validate_opening(self.script[0][1], self.spoken_prefix)
        if self.impact_cues or self.frame_style != 'full':
            from vfx import check_frame_style, parse_cues
            check_frame_style(self.frame_style)
            parse_cues(self.impact_cues, self.duration)

    @property
    def slug(self) -> str:
        if self.part is not None:
            return f'{self.title}-Part-{self.part}'
        return self.title


def _stamp():
    """The newest change to the catalog or to any story file."""
    kit = CATALOG.with_name('kit')
    found = [p.stat().st_mtime_ns for p in (CATALOG, *(kit.glob('*.json') if kit.is_dir() else ())) if p.is_file()]
    return (max(found), len(found)) if found else None


def _collect(hand_written) -> dict[str, Episode]:
    # A hand-written entry wins, so an old film keeps its own scene.
    from stage import episodes as from_files
    return {**from_files(), **hand_written}


EPISODES: dict[str, Episode] = {}
_CATALOG_MTIME = None


def _first_load():
    global _CATALOG_MTIME
    written = {}
    if CATALOG.is_file():
        from productions.catalog import episodes
        written = episodes()
    EPISODES.update(_collect(written))
    _CATALOG_MTIME = _stamp()


def reload_episodes() -> dict[str, Episode]:
    """Reload private productions.catalog when its file mtime changes on disk."""
    global _CATALOG_MTIME
    stamp = _stamp()
    if stamp != _CATALOG_MTIME:
        written = {}
        if CATALOG.is_file():
            mod = sys.modules.get('productions.catalog')
            written = (importlib.reload(mod) if mod is not None else importlib.import_module('productions.catalog')).episodes()
        found = _collect(written)
        EPISODES.clear()
        EPISODES.update(found)
        _CATALOG_MTIME = stamp
    return EPISODES


def draft_path(story):
    return ROOT / 'drafts' / f'{digest(story)}.json'


def source_revision(ep):
    return digest([ep.id, ep.slug, ep.duration, ep.script, ep.style,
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


def validate(lines, duration):
    if duration < 60 or not lines or lines[0][0] != 0:
        raise ValueError('Episodes must run at least one minute and open at zero.')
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


_first_load()
