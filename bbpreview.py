"""Read palette colors and apply them to indexed character sheets."""
from io import BytesIO
from pathlib import Path
import struct
import sys
import zlib

from PIL import Image

import bbimage
import bbmedia


CHARACTERS = (
    'Ragna', 'Jin', 'Noel', 'Rachel', 'Taokaka', 'Tager', 'Litchi', 'Arakune',
    'Bang', 'Carl', 'Hakumen', 'Nu-13', 'Tsubaki', 'Hazama', 'Mu-12', 'Makoto',
    'Valkenhayn', 'Platinum', 'Relius', 'Izayoi', 'Amane', 'Bullet', 'Azrael',
    'Kagura', 'Kokonoe', 'Terumi', 'Celica', 'Lambda-11', 'Hibiki', 'Nine',
    'Naoto', 'Izanami', 'Susanoo', 'Es', 'Mai', 'Jubei',
)


def read_palette(path):
    if path.is_dir():
        name, data, _ = bbmedia.rebuild(path)
        path = Path(name)
    else:
        if path.suffix.lower() not in ('.cfpl', '.hpl'):
            raise ValueError('Choose a CFPL or HPL palette.')
        data = path.read_bytes()
    if path.suffix.lower() == '.cfpl':
        slots = bbmedia.cfpl_slots(path, data)
        colors = [bbimage.decode(bbmedia.HPL_HEADER + data[s]) for s in slots.values()]
        return path.name, data[16], colors
    if not data.startswith(b'HPAL') or len(data) < 1056 or data[12:16] != b'\0\1\0\0':
        raise ValueError('Choose a CFPL or 256-color HPL palette.')
    return path.name, None, [bbimage.decode(data)]


def template_folder():
    root = Path(__file__).resolve().parent
    home = Path(sys.executable).parent if getattr(sys, 'frozen', False) else root
    for folder in (home/'preview-templates', home/'images', root/'preview-templates'):
        if folder.is_dir() and ((folder/'00.bmp').is_file() or (folder/'00.png').is_file() or (folder/'palmod').is_dir()):
            return folder
    return None


def character_sheet(folder, character, colors):
    if folder is None:
        raise ValueError('Select the preview templates folder.')
    stem = f'{character:02X}'
    png = folder/(stem + '.png')
    path = png if png.is_file() else folder/(stem + '.bmp')
    if not path.is_file():
        raise ValueError(f'Missing {stem}.bmp or {stem}.png in the templates folder.')
    with Image.open(path, formats=['PNG', 'BMP']) as source:
        if source.size != (1200, 1000) or source.mode != 'P':
            raise ValueError(f'{path.name} must be an indexed 1200 x 1000 sheet.')
        sheet = source.copy()
    # Keep the template's index map and transparency, including Amane's partial alpha.
    sheet.putpalette(colors.convert('RGB').tobytes())
    sheet.info.setdefault('transparency', 0)
    return sheet


def save_png(image, path):
    stream = BytesIO()
    image.save(stream, 'PNG')
    bbmedia.write_file(path, stream.getvalue())

# PalMod stores BBCF units alphabetically, starting at 0x17 in group 1.
PALMOD_ORDER = (20, 7, 22, 8, 21, 9, 26, 33, 10, 13, 28, 5, 31, 19, 1, 35, 23, 24,
                27, 6, 34, 15, 14, 30, 29, 2, 11, 17, 3, 0, 18, 32, 4, 12, 16, 25)


def palmod_records(path):
    with path.open('rb') as stream:
        def read(size):
            data = stream.read(size)
            if len(data) != size:
                raise ValueError('Incomplete PalMod image data.')
            return data

        header = read(6)
        if header[:2] != b'\xea\x07':
            raise ValueError('Choose PalMod img2020.dat.')
        for _ in range(header[5]):
            group, count, offset = struct.unpack('<BHI', read(7))
            if group == 1:
                break
        else:
            raise ValueError('No BBCF images found in this file.')
        for i in range(count):
            stream.seek(offset)
            record = read(16)
            unit, slot, w, h, codec, size, following = struct.unpack('<HBHHBII', record)
            if following != offset + 16 + size and not (i == count-1 and following == 0):
                raise ValueError('Unsupported PalMod image directory.')
            offset = following
            if 0x17 <= unit < 0x17 + len(PALMOD_ORDER) and slot == 0:
                if codec != 3 or not 0 < w*h <= 16000000 or size > 16000000:
                    raise ValueError('Unsupported PalMod sheet.')
                yield PALMOD_ORDER[unit-0x17], record + read(size)


def palmod_sheet(source, character, colors):
    if source is None:
        raise ValueError('Select PalMod img2020.dat.')
    if source.is_dir():
        path = source/f'{character:02X}.dat'
        record = path.read_bytes() if path.is_file() else None
    else:
        record = next((r for code, r in palmod_records(source) if code == character), None)
    if not record or len(record) < 16:
        raise ValueError('No PalMod sheet for this character.')
    unit, slot, w, h, codec, size, _ = struct.unpack_from('<HBHHBII', record)
    if (not 0 < w*h <= 16000000 or size != len(record)-16 or codec != 3 or slot != 0
            or character not in PALMOD_ORDER or unit != 0x17 + PALMOD_ORDER.index(character)):
        raise ValueError('Invalid PalMod sheet.')
    decoder = zlib.decompressobj(-15)
    try:
        indices = decoder.decompress(record[16:], w*h+1)
    except zlib.error as exc:
        raise ValueError('Invalid PalMod image data.') from exc
    if not decoder.eof or len(indices) != w*h:
        raise ValueError('Incomplete PalMod sheet.')
    sheet = Image.frombytes('P', (w,h), indices)
    sheet.putpalette(bytes(3) + colors.convert('RGB').tobytes()[3:])
    sheet.info['transparency'] = 0
    return sheet


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Prepare PalMod main sheets for a local BlazTools build.')
    parser.add_argument('img2020', type=Path, help='Path to PalMod img2020.dat')
    records = dict(palmod_records(parser.parse_args().img2020))
    if set(records) != set(range(len(CHARACTERS))):
        parser.error('Expected 36 BBCF main sheets.')
    folder = Path(__file__).resolve().parent/'preview-templates'/'palmod'
    for code, data in records.items():
        bbmedia.write_file(folder/f'{code:02X}.dat', data)
    print(f'{len(records)} PalMod sheets saved in {folder}')
