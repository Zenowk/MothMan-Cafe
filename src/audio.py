"""Synthesize a story with one consistent narrator, then print both audio mixes."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import subprocess

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import gaussian_filter1d

from narration import Narrator, PLAYBACK, PROFILES
from stories import EPISODES, audio_dir, get_episode, validate

RATE = 48000
TRANSLATE = str.maketrans({'’': "'", '“': '', '”': ''})


def _tempo(x, seconds, pitch=0):
    ratio = len(x) / (RATE * seconds)
    if not pitch and .95 <= ratio <= 1.012:
        return x
    shifted = round(RATE * 2 ** (pitch / 12))
    tempo = max(.94, ratio) * RATE / shifted
    filters = f'atempo={tempo}'
    if pitch:
        filters = f'asetrate={shifted},aresample={RATE},' + filters
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-loglevel','error','-f','f32le',
               '-ar',str(RATE),'-ac','1','-i','pipe:0','-af',filters,
               '-f','f32le','pipe:1']
    encoded = subprocess.run(command,input=x.tobytes(),stdout=subprocess.PIPE,check=True)
    return np.frombuffer(encoded.stdout,dtype='f4')


def _master(x):
    def band(low,high):
        sos=signal.butter(2,[low,high],btype='bandpass',fs=RATE,output='sos')
        return signal.sosfilt(sos,x).astype('f4')
    # Near-mic presence, light de-essing and syllable-level compression.
    x=signal.sosfilt(signal.butter(2,76,btype='highpass',fs=RATE,output='sos'),x).astype('f4')
    x += .19*band(1450,4000) - .12*band(5800,9500)
    hop = RATE // 200
    energy = np.add.reduceat(x*x,np.arange(0,len(x),hop)) / hop
    levels = np.sqrt(gaussian_filter1d(energy,7))
    env = np.interp(np.arange(len(x)),np.arange(len(levels))*hop+hop/2,levels).astype('f4')
    x *= (.10/np.maximum(.048,env))**.54
    x = .76*np.tanh(x*(.18/np.sqrt(np.mean(x*x))))
    x[:480] *= np.linspace(0,1,480)
    x[-1440:] *= np.linspace(1,0,1440)
    return x


def _groups(words):
    # Keep articles with their nouns and never run across a punctuation pause.
    start=0
    for i,word in enumerate(words):
        total=i-start+1
        if (word[-1] in ',.!?:;' or i+1==len(words) or total==3
                or len(' '.join(words[start:i+2]))>16
                or (total==2 and words[i+1].lower() in ('the','a','an','my','your','our','her','his','their','and'))):
            yield start, ' '.join(words[start:i+1]).upper()
            start=i+1


def _offsets(tokenizer,phones,words):
    # Kokoro filters phonemes through the token vocabulary before returning them.
    # Word linking can remove a space (e.g. “out of”). In that case align the
    # caption phrases to the spoken phonemes rather than changing the performance.
    groups=list(_groups(words))
    positions=[0]+[i+1 for i,c in enumerate(phones) if c==' ']
    if len(positions)==len(words):
        return [(positions[i],label) for i,label in groups]
    parts=[tokenizer.phonemize(' '.join(words[a:b])) for (a,_),b in
           zip(groups,[idx for idx,_ in groups[1:]]+[len(words)])]
    joined=' '.join(parts)
    blocks=SequenceMatcher(None,joined,phones,autojunk=False).get_matching_blocks()
    offsets=[]
    cursor=0
    for part,(_,label) in zip(parts,groups):
        match=next(block for block in blocks if block.a+block.size>cursor)
        offsets.append((max(0,match.b+cursor-match.a),label))
        cursor+=len(part)+1
    return offsets


def _clip(narrator, spoken, available=None):
    """Return the mastered cue and its phone timing on the final playback clock."""
    phones = narrator.tokenizer.phonemize(spoken)
    speed = 1.0 if narrator.playback else np.clip(len(phones)/(available*18.5), .95, 1.24)
    waveform, durations, offsets = narrator.take(spoken, phones, speed)
    waveform = waveform.ravel()
    samples_per_frame = len(waveform) / durations.sum()
    if narrator.kitten:
        waveform = waveform[:-5000]  # Non-speech tail after Kitten's end marker.
    on, off = np.flatnonzero(np.abs(waveform) > .005)[[0, -1]]
    first = max(0, on - 840)
    trimmed = waveform[first:off + 1680]
    if narrator.playback:
        # One resample from 24 to 48 kHz, raising both pitch and speed. No atempo.
        x = signal.resample_poly(trimmed, 200, narrator.playback)
    else:
        x = _tempo(signal.resample_poly(trimmed, 2, 1), available, narrator.pitch)
    # Duration[0] is the pad token. Its end is the first phone's start.
    edges = (durations.ravel().cumsum() * samples_per_frame - first) * (len(x) / RATE / len(trimmed))
    return _master(x), phones, edges, offsets


def _speech(narrator, lines, duration):
    stem=np.zeros(round(duration*RATE),'f4')
    captions=[]
    for i,(start,text) in enumerate(lines):
        end = lines[i+1][0] if i+1<len(lines) else duration
        spoken = text.translate(TRANSLATE)
        available = end-start-(.42 if end==duration else .16)
        if available <= 0:
            raise ValueError(f'Not enough time for cue at {start}s')
        x, phones, edges, offsets = _clip(narrator, spoken, available)
        length=len(x)/RATE
        if narrator.playback and length > available:
            raise ValueError(f'Cue at {start}s needs {length:.3f}s of speech, has {available:.3f}s. '
                             f'Shorten the line or move the cut: {spoken}')
        if start+length>end:
            raise ValueError(f'Narration overruns cut at {end}: {spoken}')
        pos=round(start*RATE)
        stem[pos:pos+len(x)]=x
        for group,(offset,label) in enumerate(_offsets(narrator.tokenizer,phones,spoken.split())):
            cue=start if not group else start+edges[offsets[offset]]-.035
            cue=round(float(cue),3)
            if group: captions[-1][1]=cue
            captions.append([cue,round(start+length,3),label])
    if any(not 0<=a<b<=duration for a,b,_ in captions):
        raise ValueError('Caption outside spoken phrase')
    return stem,captions


def produce(story):
    from soundtrack import mix
    ep=get_episode(story)
    validate(ep.script,ep.duration)
    narrator = Narrator(ep.voice)
    stem,cues=_speech(narrator,ep.script,ep.duration)
    scored,clean=mix(story,stem)
    folder=audio_dir(story)
    folder.mkdir(parents=True,exist_ok=True)
    for name,data in [('narration',stem),('mix',scored),('clean',clean)]:
        sf.write(folder/f'{name}.wav',data,RATE,subtype='PCM_24')
    (folder/'captions.json').write_text(json.dumps(cues,indent=1),encoding='utf-8')
    print(f'{story}: {ep.voice}, {narrator.hits}/{len(ep.script)} cached takes, {len(cues)} captions -> {folder}')


def audition(path, wpm, profiles):
    """Read one private script at fixed playback rates or fit it to a WPM target."""
    texts = [s.strip() for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if not texts or not texts[0].startswith('In this town,'):
        raise ValueError('Begin the audition with "In this town,"')
    lines = []
    words = 0
    fixed = all(name in PLAYBACK for name in profiles)
    for text in texts:
        if not fixed:
            lines.append((words * 60 / wpm, text))
        words += len(text.split())
    suffix = 'playback' if fixed else wpm
    folder = Path('work/auditions') / f'{path.stem}-{suffix}'
    folder.mkdir(parents=True, exist_ok=True)
    with sf.SoundFile(folder / 'comparison.wav', 'w', RATE, 1, subtype='PCM_16') as reel:
        for i, name in enumerate(profiles):
            narrator = Narrator(name)
            if narrator.playback:
                stem = np.concatenate([_clip(narrator, text.translate(TRANSLATE))[0] for text in texts])
            else:
                stem, cues = _speech(narrator, lines, words * 60 / wpm + .42)
                stem = stem[:round(cues[-1][1] * RATE)]
            sf.write(folder / f'{name}.wav', stem, RATE, subtype='PCM_16')
            if i:
                reel.write(np.zeros(round(.8 * RATE), dtype='f4'))
            print(f'{reel.tell()/RATE:5.1f}s  {name}: {len(stem)/RATE:.2f}s, '
                  f'{words*60*RATE/len(stem):.0f} WPM, {narrator.hits}/{len(texts)} cached takes')
            reel.write(stem)
    print(folder / 'comparison.wav')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('story', nargs='?', choices=EPISODES)
    mode.add_argument('--audition', type=Path, metavar='TEXT_FILE')
    parser.add_argument('--wpm', type=int, default=225, help='Target pace for timed voices only; Adam and Classic have fixed playback rates')
    parser.add_argument('--voices', nargs='+', choices=PROFILES, help='Audition voices in playback order')
    args = parser.parse_args()
    if args.audition:
        if not 100 <= args.wpm <= 280:
            parser.error('Audition pace must be 100 to 280 WPM')
        audition(args.audition, args.wpm, args.voices or [p for p in PROFILES if p not in PLAYBACK])
    else:
        produce(args.story)
