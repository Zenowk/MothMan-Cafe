"""Synthesize a story with one consistent narrator, then print both audio mixes."""
import argparse
from difflib import SequenceMatcher
import json
import mmap
from pathlib import Path
import subprocess

import imageio_ffmpeg
import numpy as np
import onnxruntime as ort
import soundfile as sf
from kokoro_onnx.tokenizer import Tokenizer
from scipy import signal
from scipy.ndimage import gaussian_filter1d

from stories import DURATION, EPISODES, audio_dir, get_episode, validate

VOICES = Path('assets/voice')
RATE = 48000
NARRATOR = 'am_eric'


def _model():
    # Kokoro v1.0 publishes only the waveform. Expose its per-token durations
    # in the private graph copy so caption timing comes from the same take.
    with (VOICES / 'kokoro-v1.0.onnx').open('rb') as file, mmap.mmap(
        file.fileno(), 0, access=mmap.ACCESS_COPY
    ) as graph:
        offset = graph.rfind(b'\x0a\x18/encoder/Gather_output_0') - 2
        if offset < 0 or graph[offset:offset + 2] != b'\x6a\x2e':
            raise ValueError('Expected Kokoro v1.0 with per-token encoder frame counts')
        graph[offset] = 0x62
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        return ort.InferenceSession(graph[:], options, providers=['CPUExecutionProvider'])


def _tempo(x,seconds):
    # Only trim the difference between model delivery and the picture edit.
    # Tempo, not sample rate: the narrator keeps his pitch across cuts.
    ratio = len(x) / (RATE * seconds)
    if .95 <= ratio <= 1.012:
        return x
    ratio = max(.94, ratio)
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-loglevel','error','-f','f32le',
               '-ar',str(RATE),'-ac','1','-i','pipe:0','-af',f'atempo={ratio}',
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


def _speech(model,tokenizer,voice,lines,duration=DURATION):
    stem=np.zeros(duration*RATE,'f4')
    captions=[]
    for i,(start,text) in enumerate(lines):
        end = lines[i+1][0] if i+1<len(lines) else duration
        spoken=text.translate(str.maketrans({'’':"'",'“':'','”':''}))
        phones=tokenizer.phonemize(spoken)
        tokens=tokenizer.tokenize(phones)
        # Slightly slower reveals, faster connective phrases, no long closing tail.
        available = end-start-(.42 if end==duration else .16)
        speed=np.clip(len(phones)/(available*18.5),.95,1.24)
        waveform,durations=model.run(None,{'tokens':np.array([[0,*tokens,0]],np.int64),
            'style':voice[len(tokens)-1],'speed':np.array([speed],np.float32)})
        waveform=waveform.ravel()
        on,off=np.flatnonzero(np.abs(waveform)>.005)[[0,-1]]
        first=max(0,on-840)
        raw=signal.resample_poly(waveform[first:off+1680],2,1)
        x=_master(_tempo(raw,available))
        length=len(x)/RATE
        if start+length>end:
            raise ValueError(f'Narration overruns cut at {end}: {spoken}')
        pos=round(start*RATE)
        stem[pos:pos+len(x)]=x
        # Duration[0] is the pad token. Its end is the first phone's start.
        edges=durations.ravel().cumsum()*(len(waveform)/durations.sum())
        for group,(offset,label) in enumerate(_offsets(tokenizer,phones,spoken.split())):
            cue=start if not group else start+(edges[offset]-first)*2*length/len(raw)-.035
            cue=round(float(cue),3)
            if group: captions[-1][1]=cue
            captions.append([cue,round(start+length,3),label])
        print(f'{start:5.2f} - {start+length:5.2f}   {spoken}',flush=True)
    if any(not 0<=a<b<=duration for a,b,_ in captions):
        raise ValueError('Caption outside spoken phrase')
    return stem,captions


def produce(story):
    from soundtrack import mix
    ep=get_episode(story)
    validate(ep.script,ep.duration)
    with np.load(VOICES/'voices-v1.0.bin') as voices:
        voice=voices[NARRATOR]
    stem,cues=_speech(_model(),Tokenizer(),voice,ep.script,ep.duration)
    scored,clean=mix(story,stem)
    folder=audio_dir(story)
    folder.mkdir(parents=True,exist_ok=True)
    for name,data in [('narration',stem),('mix',scored),('clean',clean)]:
        sf.write(folder/f'{name}.wav',data,RATE,subtype='PCM_24')
    (folder/'captions.json').write_text(json.dumps(cues,indent=1),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('story',choices=EPISODES)
    produce(parser.parse_args().story)
