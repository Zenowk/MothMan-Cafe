"""Phone-scale lighting proof from existing frames, without rendering or grading them again."""
from PIL import Image, ImageDraw, ImageFilter, ImageOps


def light_sheet(samples, aspect):
    """Show true color, values and large light masses. Metrics describe the frame, never a face."""
    w, h = (224, 126) if aspect == '16:9' else (108, 192)
    cols = 2 if w > h else 3
    cell = 3 * w + 14
    rows = (len(samples) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cell, 42 + rows * (h + 34)), '#10141a')
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 10), 'LIGHTING   /   color     grayscale     blurred values        Luma P10 / P50 / P90 (0-255)', fill='#ffcf8a')
    for i, (t, frame) in enumerate(samples):
        x, y = 6 + (i % cols) * cell, 39 + (i // cols) * (h + 34)
        tile = ImageOps.contain(frame.convert('RGB'), (w, h), Image.Resampling.LANCZOS)
        gray = tile.convert('L')
        blur = gray.filter(ImageFilter.GaussianBlur(min(tile.size) / 22))
        for j, view in enumerate((tile, gray, blur)):
            sheet.paste(view, (x + w*j, y))
        levels = sorted(gray.tobytes())
        values = ' / '.join(str(levels[round((len(levels)-1)*q)]) for q in (.1, .5, .9))
        draw.text((x, y+h+5), f'{t:.2f}s       {values}', fill='#e6edf4')
    return sheet
