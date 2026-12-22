// Terminal-style captions: small white pixel type on a thin smoked strip, three or four words at a time.
// Turn on in a scene's setup(): `ctx.captions.mode = 'analog'`. The other values tune it.
export const CAPTION_DEFAULTS = {
  mode: 'punch', // 'punch' is the bold black box; 'analog' is this preset
  words: 4, // most words on screen at once
  size: 0.075, // type size, as a share of the frame width
  y: 0.7, // height of the strip, as a share of the frame height
  strip: 0.5, // darkness of the strip
  ink: '#f4f6f0',
};

const count = (s) => s.split(/\s+/).length;

// Join short cues into longer lines. Never across a sentence end or a pause.
export function groupCues(cues, words = 4) {
  const out = [];
  for (const [start, end, text] of cues || []) {
    const last = out[out.length - 1];
    if (last && start - last[1] < 0.06 && !/[.!?]$/.test(last[2]) && count(last[2]) + count(text) <= words) {
      last[1] = end;
      last[2] += ` ${text}`;
    } else out.push([start, end, text]);
  }
  return out;
}

export function drawAnalogCaption(g, text, { width, height }, o) {
  // VT323 is drawn on a 16-unit grid: whole multiples keep its pixels square.
  const base = Math.max(16, Math.round((Math.min(width, height) * o.size) / 16) * 16);
  g.save();
  g.textAlign = 'left';
  g.textBaseline = 'alphabetic';
  let size = base;
  g.font = `${size}px VT323, Consolas, monospace`;
  while (g.measureText(text).width > width * 0.86 && size > 16) {
    size -= 16;
    g.font = `${size}px VT323, Consolas, monospace`;
  }
  const w = Math.round(g.measureText(text).width), px = size / 16;
  const x = Math.round((width - w) / 2), y = Math.round(height * o.y);
  g.fillStyle = `rgba(3, 5, 8, ${o.strip})`;
  g.fillRect(x - 5 * px, y - Math.round(size * 0.42), w + 10 * px, Math.round(size * 0.84));
  g.fillStyle = 'rgba(0, 0, 0, 0.85)';
  g.fillText(text, x + px, y + Math.round(size * 0.24) + px);
  g.fillStyle = o.ink;
  g.fillText(text, x, y + Math.round(size * 0.24));
  g.restore();
}
