"""PNG conversion for HIP sprites, HPL palettes and DDS textures."""
from io import BytesIO
import struct
from itertools import groupby


def _pillow():
    try:
        from PIL import Image
    except ImportError:
        raise ValueError('PNG conversion requires Pillow. Install it or use BlazTools.exe.') from None
    return Image


def _pixels(size):
    w, h = size
    if not (0 < w <= 32768 and 0 < h <= 32768 and w * h <= 33554432):
        raise ValueError('Unsupported image size')
    return w * h


def _expand(data, step, count, compression):
    need = count * step
    if compression == 0 and len(data) == need:
        return data
    out = bytearray()
    if compression == 1:
        if len(data) % (step + 1) or sum(data[step::step+1]) != count:
            raise ValueError('Unexpected HIP run lengths')
        for i in range(0, len(data), step + 1):
            out += data[i:i+step] * data[i+step]
    elif compression == 2 and len(data) >= 2 and data[1] == step:
        esc, pos = data[0], 2
        while pos < len(data) and len(out) < need:
            if data[pos] == esc:
                if pos + 1 >= len(data):
                    raise ValueError('Truncated HIP escape')
                pos += 1
                if data[pos] != esc:
                    if pos+1 >= len(data):
                        raise ValueError('Truncated HIP run')
                    back, length = (data[pos]+1)*step, data[pos+1]*step
                    if back > len(out):
                        raise ValueError('Invalid HIP back reference')
                    chunk = out[-back:]
                    out += (chunk * ((length+back-1)//back))[:length]
                    pos += 2
                    continue
            out += data[pos:pos+step]
            pos += step
        if pos != len(data):
            raise ValueError('Unexpected data after HIP image')
    if len(out) != need:
        raise ValueError('Unsupported or incomplete HIP pixel data')
    return bytes(out)


def _compress(data, step, compression, original):
    if compression == 0:
        return data
    out = bytearray()
    if compression == 1:
        values = (data[i:i+step] for i in range(0, len(data), step))
        for pixel, run in groupby(values):
            n = sum(1 for _ in run)
            full, left = divmod(n, 255)
            out += (pixel + b'\xff') * full
            if left:
                out += pixel + bytes([left])
    elif compression == 2:
        # Reuse the original escape byte.
        esc = original[0]
        out += original[:2]
        pos, recent = 0, {}
        while pos < len(data):
            key = data[pos:pos+step*3]
            prev = recent.get(key, -1000*step)
            recent[key] = pos
            distance = (pos-prev)//step - 1
            if len(key) == step*3 and distance <= 255 and distance != esc:
                length = 3
                while (length < 255 and pos+(length+1)*step <= len(data) and
                       data[prev+length*step:prev+(length+1)*step] ==
                       data[pos+length*step:pos+(length+1)*step]):
                    length += 1
                out.extend((esc, distance, length))
                pos += length*step
            else:
                if data[pos] == esc:
                    out.append(esc)
                out += data[pos:pos+step]
                pos += step
            if len(recent) > 8192:
                recent.clear()
    else:
        raise ValueError('Unsupported HIP compression')
    return bytes(out)


def _layout(blob):
    if len(blob) < 32:
        raise ValueError('Incomplete image header')
    magic, version, length, colors, w, h, encoding, extra = struct.unpack_from('<4s7I', blob)
    if magic != b'HIP\0' or length > len(blob) or extra > length-32:
        raise ValueError('Unrecognized HIP layout')
    if extra >= 16:
        w, h = struct.unpack_from('<2I', blob, 32)
    kind, compression = encoding & 255, (encoding >> 8) & 255
    step = {1: 1, 4: 2, 16: 4}.get(kind)
    start = 32 + extra + 4*colors
    if not step or (kind == 1 and colors > 256) or start > length:
        raise ValueError('Unsupported HIP color format')
    return (w,h), start, step, compression, colors, length


def decode(blob, external_palette=None):
    Image = _pillow()
    if blob.startswith(b'HPAL'):
        n = struct.unpack_from('<I', blob, 12)[0]
        if not 1 <= n <= 4096 or len(blob) < 32 + n*4:
            raise ValueError('Unsupported HPL layout')
        size = (16,n//16) if n % 16 == 0 else (n,1)
        return Image.frombytes('RGBA', size, blob[32:32+n*4], 'raw', 'BGRA')
    if blob.startswith(b'DDS '):
        # Only single-level 2D textures can be rebuilt from one PNG.
        if len(blob)<128 or blob[84:88] not in (b'DXT1', b'DXT3', b'DXT5'):
            raise ValueError('Keep native DDS')
        h,w = struct.unpack_from('<II',blob,12)
        _pixels((w,h))
        if (struct.unpack_from('<I',blob,28)[0] > 1 or any(blob[112:116]) or
                len(blob) != 128+((w+3)//4)*((h+3)//4)*(8 if blob[84:88]==b'DXT1' else 16)):
            raise ValueError('Keep native DDS')
        with Image.open(BytesIO(blob), formats=['DDS']) as image:
            return image.convert('RGBA')
    size, start, step, compression, n, length = _layout(blob)
    pixels = _expand(blob[start:length], step, _pixels(size), compression)
    if step == 4:
        return Image.frombytes('RGBA', size, pixels, 'raw', 'BGRA')
    if step == 2:
        return Image.frombytes('LA', size, pixels)
    if n:
        colors = blob[start-4*n:start]
    else:
        n = 256
        colors = external_palette or b''.join(bytes((i,i,i,255)) for i in range(n))
    palette = Image.frombytes('RGBA', (n,1), colors, 'raw', 'BGRA')
    image = Image.frombytes('P', size, pixels)
    if image.getextrema()[1] >= n:
        raise ValueError('Invalid palette index')
    image.putpalette(palette.convert('RGB').tobytes())
    image.info['transparency'] = b'\0' + palette.getchannel('A').tobytes()[1:]
    return image


def indexed_grid(colors):
    # One PNG index per HPL slot, even when colors repeat.
    grid = _pillow().frombytes('P', (16,16), bytes(range(256)))
    grid.putpalette(colors.convert('RGB').tobytes())
    grid.info['transparency'] = colors.getchannel('A').tobytes()
    return grid


def png(blob, external_palette=None):
    if not blob.startswith((b'HIP\0', b'HPAL', b'DDS ')):
        return None
    try:
        image = decode(blob, external_palette)
        if blob.startswith(b'HPAL') and image.size == (16,16):
            image = indexed_grid(image)
    except (IndexError, KeyError, OSError, ValueError, struct.error, NotImplementedError):
        return None
    stream = BytesIO()
    image.save(stream, 'PNG', compress_level=2)
    return stream.getvalue()


def _indexed(edit, base, pal):
    n = len(pal)//4
    if edit.mode == 'P' and edit.getextrema()[1] < n:
        # Identical colors can occupy different palette slots.
        rgb = edit.getpalette() or []
        trans = edit.info.get('transparency', b'')
        data = bytearray(pal)
        for i in range(min(n, len(rgb)//3)):
            r,g,b = rgb[i*3:i*3+3]
            a = pal[i*4+3]
            if i and isinstance(trans, bytes) and i < len(trans):
                a = trans[i]
            elif i and isinstance(trans, int):
                a = 0 if i == trans else 255
            data[4*i:4*i+4] = bytes((b,g,r,a))
        return data, edit.tobytes()
    # RGBA loses palette indices. Keep the original index for unchanged pixels.
    old = base.tobytes()
    known = [(r,g,b,a if i else 0) for i,(b,g,r,a) in enumerate(struct.iter_unpack('4B',pal))]
    lookup = {color:i for i,color in reversed(list(enumerate(known)))}
    new = bytearray(len(old))
    for offset, color in enumerate(edit.convert('RGBA').getdata()):
        if color == known[old[offset]]:
            new[offset] = old[offset]
        elif color[3] == 0:
            new[offset] = 0
        elif color in lookup:
            new[offset] = lookup[color]
        else:
            raise ValueError('New colors require an indexed PNG. Use the original palette or change the HPL swatches.')
    return pal, new


def apply(blob, png_bytes):
    Image = _pillow()
    base = decode(blob)
    with Image.open(BytesIO(png_bytes), formats=['PNG']) as edit:
        if edit.size != base.size or getattr(edit, 'n_frames', 1) != 1:
            raise ValueError('Keep a single PNG at %d x %d pixels.' % base.size)
        edit.load()
        if blob.startswith(b'HPAL'):
            colors = edit.convert('RGBA').tobytes('raw','BGRA')
            return blob[:32] + colors + blob[32+len(colors):]
        if blob.startswith(b'DDS '):
            if base.tobytes() == edit.convert('RGBA').tobytes():
                return blob
            buf = BytesIO()
            edit.convert('RGBA').save(buf, 'DDS', pixel_format=blob[84:88].decode('ascii'))
            if len(buf.getvalue()) != len(blob):
                raise ValueError('DDS layout changed. Replace the native DDS instead.')
            return blob[:128] + buf.getvalue()[128:]
        size, start, step, comp, n, length = _layout(blob)
        header = bytearray(blob[:start])
        if step == 1 and not n:
            if edit.mode != 'P':
                raise ValueError('Keep this sprite indexed. Its colors are stored in a separate HPL.')
            pixels = edit.tobytes()
        elif step == 1:
            palette, pixels = _indexed(edit, base, blob[start-4*n:start])
            header[start-4*n:start] = palette
        elif step == 2:
            rgba = edit.convert('RGBA')
            r,g,b,_ = rgba.split()
            if r.tobytes() != g.tobytes() or r.tobytes() != b.tobytes():
                raise ValueError('This image supports grayscale and alpha only.')
            pixels = rgba.convert('LA').tobytes()
        else:
            pixels = edit.convert('RGBA').tobytes('raw','BGRA')
    if _expand(blob[start:length], step, size[0]*size[1], comp) == pixels:
        return bytes(header) + blob[start:]
    payload = _compress(pixels, step, comp, blob[start:length])
    if _expand(payload, step, size[0]*size[1], comp) != pixels:
        raise ValueError('Image verification failed')
    struct.pack_into('<I', header, 8, start+len(payload))
    return bytes(header) + payload + blob[length:]
