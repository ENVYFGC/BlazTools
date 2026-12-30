"""Extraction and repacking of FPAC archives and standalone media."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import struct
import tempfile
import zlib

import bbimage


META = '.blaztools'
DIRECT = ('.hip', '.hpl', '.cfpl', '.dds')
TYPES = ('.pac',) + DIRECT
INPUT_HINT = 'Choose a ' + ', '.join(ext[1:].upper() for ext in TYPES) + ' file or an unpacked folder.'
LIMIT = 512 * 1024 * 1024

HPL_HEADER = struct.pack('<4s7I', b'HPAL', 0x125, 1056, 256, 0, 0, 0x10000001, 0)


def cfpl_slots(path, source):
    # BBCF_IM stores eight BGRA tables after 129 bytes of palette metadata.
    if not source.startswith(b'IMPLCF\0\0'):
        raise ValueError('Invalid CFPL header. Choose a BBCF_IM palette.')
    if len(source) != 8344 or struct.unpack_from('<II', source, 8) != (20, 8321):
        raise ValueError('Incomplete or unsupported CFPL layout. Expected an 8344-byte BBCF_IM palette.')
    slots = {}
    for i in range(8):
        suffix = f'_effect{i:02d}' if i else ''
        key = f'{path.stem}{suffix}.hpl'
        if not safe_name(key):
            raise ValueError('Choose a shorter CFPL filename.')
        start = 20 + 129 + i * 1024
        slots[key] = slice(start, start + 1024)
    return slots


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    return (bool(name) and len(name) <= 180 and name == name.rstrip(' .')
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            and not PureWindowsPath(name).is_reserved())


def extracted(path, output_dir=None):
    if output_dir is not None:
        path = Path(output_dir)/path.name
    return path.with_suffix('') if path.suffix.lower() == '.pac' else path.with_name(path.name + '_files')


def destination(folder, output_dir=None):
    index = folder / META / 'index.json'
    if index.is_file():
        name = read_index(folder)['name']
    elif folder.name.lower().endswith('_scr') and not (folder/META).exists() and not (folder/'raw').exists():
        name = folder.name + '.pac'
    else:
        raise ValueError('Choose the whole folder created by Unpack, including .blaztools.')
    parent = Path(output_dir) if output_dir is not None else folder.parent / 'ready_for_game'
    return parent / name


def read_index(folder):
    message = 'Invalid media index. Unpack the original into a fresh folder.'
    try:
        index = json.loads((folder/META/'index.json').read_text(encoding='utf-8'))
    except ValueError:
        raise ValueError(message) from None
    if not isinstance(index, dict) or index.get('version') != 1:
        raise ValueError(message)
    name = index.get('name')
    entries = index.get('entries')
    if (not isinstance(name, str) or not safe_name(name) or Path(name).suffix.lower() not in TYPES
            or not isinstance(entries, dict) or not isinstance(index.get('sha256'), str)):
        raise ValueError(message)
    if Path(name).suffix.lower() in ('.hip', '.hpl', '.dds') and entries.keys() != {name}:
        raise ValueError(message)
    for item in entries.values():
        if (not isinstance(item, dict) or not isinstance(item.get('raw'), str)
                or ('png' in item and not isinstance(item['png'], str))):
            raise ValueError(message)
    return index


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def records(data):
    if len(data)<32 or data[:4] != b'FPAC':
        raise ValueError('This file is not a supported FPAC archive.')
    start,total,count,flags,width = struct.unpack_from('<5I',data,4)
    if not (32 <= start <= total <= len(data) and count <= 100000):
        raise ValueError('Invalid archive table or unsupported size.')
    if total != len(data) and (total % 16 or len(data) % 16):
        raise ValueError('Invalid archive size or alignment.')
    stride = (start-32)//count if count else 0
    if count and ((start-32)%count or stride < width+12 or width > 4096):
        raise ValueError('Unsupported archive directory layout.')
    used = set()
    rows = []
    for i in range(count):
        pos = 32+i*stride
        name = data[pos:pos+width].split(b'\0')[0].decode('latin-1')
        if not safe_name(name) or name.casefold() in used:
            name = 'entry_%06d.bin' % i
            while name.casefold() in used:
                name = '_' + name
        used.add(name.casefold())
        field = pos+width+4
        offset,length = struct.unpack_from('<II',data,field)
        if start+offset+length > total:
            raise ValueError('Archive entry outside the file.')
        rows.append((name,field,start+offset,length))
    return start,rows


def repack(data, start, rows, changes):
    # Preserve record widths, IDs, flags and table padding.
    total = struct.unpack_from('<I', data, 8)[0]
    order = sorted(range(len(rows)), key=lambda i:(rows[i][2],rows[i][3]))
    out = bytearray(data[:start])
    end = start
    for i in order:
        name,field,offset,length = rows[i]
        if offset < end:
            raise ValueError('Overlapping archive entries cannot be resized.')
        pad = data[end:offset]
        if len(out) != end:
            if (offset-start)%16 or any(pad):
                raise ValueError('Unusual archive padding. Use a same-size replacement.')
            pad = bytes((start-len(out))%16)
        out += pad
        blob = changes.get(i)
        if blob is None:
            blob = data[offset:offset+length]
        struct.pack_into('<II',out,field,len(out)-start,len(blob))
        out += blob
        end = offset+length
    if len(out) == end:
        out += data[end:total]
    elif any(data[end:total]):
        raise ValueError('Unrecognized data at the end of this archive.')
    else:
        out += bytes(-len(out)%16)
    struct.pack_into('<I',out,8,len(out))
    # P4U2 stores additional bytes outside the FPAC's declared length.
    out += data[total:]
    result = bytes(out)
    _,check = records(result)
    for i,(_,_,p,n) in enumerate(check):
        _,_,old,length = rows[i]
        if result[p:p+n] != (changes[i] if i in changes else data[old:old+length]):
            raise ValueError('Rebuilt archive did not verify.')
    return result


def nested(data):
    if data.startswith(b'FPAC'):
        return data
    if data.startswith(b'DFASFPAC') and len(data)>=16:
        length,stored = struct.unpack_from('<II',data,8)
        if length <= LIMIT and stored == len(data)-16:
            dec = zlib.decompressobj()
            raw = dec.decompress(data[16:], length+1)
            if dec.eof and len(raw)==length and raw.startswith(b'FPAC'):
                return raw


def walk(data, path, visit, depth=0):
    start,rows = records(data)
    changes = {}
    for i,(name,field,p,n) in enumerate(rows):
        blob = data[p:p+n]
        key = path / name
        child = None
        if depth < 10 and blob.startswith((b'FPAC',b'DFASFPAC')):
            try:
                child = nested(blob)
                if child is not None and not records(child)[1]:
                    child = None
            except (ValueError,zlib.error):
                child = None
        if child is None:
            updated = visit(key,blob)
        else:
            updated = walk(child,key,visit,depth+1)
            if updated is not None and blob.startswith(b'DFASFPAC'):
                zipped = zlib.compress(updated,9)
                updated = struct.pack('<8sII',b'DFASFPAC',len(updated),len(zipped))+zipped
        if updated is not None and updated != blob:
            changes[i] = updated
    return repack(data,start,rows,changes) if changes else None


def checked(root, rel):
    file = root/rel
    if not file.resolve().is_relative_to(root.resolve()):
        raise ValueError('File path outside the unpacked folder.')
    return file


def character_palette(src):
    match = re.fullmatch(r'char_(\w+)_(?:img|mgn|vri)\.pac', src.name, re.I)
    if not match:
        return None
    code = match[1].lower()
    path = src.with_name(f'char_{code}_pal.pac')
    try:
        if not path.is_file() or path.stat().st_size > 16*1024*1024:
            return None
        data = path.read_bytes()
        for name, _, offset, size in records(data)[1]:
            if name.lower() == f'{code}00_00.hpl' and size == 1056:
                hpl = data[offset:offset+size]
                if hpl.startswith(b'HPAL'):
                    return hpl[32:]
    except (ValueError, OSError):
        return None


def unpack(src, source, plain, progress=None, output_dir=None):
    folder = extracted(src, output_dir)
    if folder.is_symlink() or getattr(folder, 'is_junction', lambda: False)():
        raise ValueError('Choose a regular destination folder.')
    ext = src.suffix.lower()
    slots = cfpl_slots(src, source) if ext == '.cfpl' else None
    if not slots and ext in DIRECT and not source.startswith((b'HIP\0',b'HPAL',b'DDS ')):
        raise ValueError('Unrecognized image or palette header.')
    entries = {}
    palette = character_palette(src)
    folder.mkdir(parents=True, exist_ok=True)
    meta = checked(folder,META)
    meta.mkdir(exist_ok=True)
    (meta/'index.json').unlink(missing_ok=True)

    def export(key, blob):
        raw = checked(folder,Path('raw')/key)
        raw.parent.mkdir(parents=True,exist_ok=True)
        raw.write_bytes(blob)
        row = {'raw':digest(blob)}
        png = bbimage.png(blob, palette)
        if png is not None:
            side = checked(folder,Path('png')/(key.as_posix()+'.png'))
            side.parent.mkdir(parents=True,exist_ok=True)
            side.write_bytes(png)
            row['png'] = digest(png)
        entries[key.as_posix()] = row
        if progress and len(entries) % 25 == 0:
            progress(f'Unpacked {len(entries)} files...')

    if slots:
        for key, region in slots.items():
            export(Path(key), HPL_HEADER + source[region])
    elif ext in DIRECT:
        export(Path(src.name),source)
    else:
        walk(plain,Path(),export)
    images = sum('png' in item for item in entries.values())
    index = dict(version=1,name=src.name,sha256=digest(source),entries=entries)
    write_file(meta/'source.bin',source)
    write_file(meta/'index.json',json.dumps(index,indent=1).encode('utf-8'))
    print(f'{len(entries)} files, {images} PNGs -> {folder}')
    return len(entries),images


def rebuild(folder, read_archive=None, write_archive=None, progress=None):
    index = read_index(folder)
    name = index['name']
    source = (folder/META/'source.bin').read_bytes()
    if digest(source) != index['sha256']:
        raise ValueError('Original archive copy changed. Unpack the original again.')
    ext = Path(name).suffix.lower()
    if read_archive is None and ext not in ('.cfpl', '.hpl'):
        raise ValueError('Choose an unpacked CFPL or HPL palette.')
    slots = cfpl_slots(Path(name), source) if ext == '.cfpl' else None
    if slots and slots.keys() != index['entries'].keys():
        raise ValueError('Incomplete CFPL index. Unpack the original again.')
    changes = {}
    for number,(key,item) in enumerate(index['entries'].items(),1):
        if progress and number % 25 == 0:
            progress(f"Checking {number} of {len(index['entries'])} files...")
        if not key or not all(safe_name(part) for part in key.split('/')):
            raise ValueError('Invalid filename in index.')
        raw = checked(folder,Path('raw')/key)
        if not raw.is_file():
            raise ValueError(f'Missing raw file: {key}')
        native = raw.read_bytes()
        replaced = digest(native) != item['raw']
        if 'png' in item:
            side = checked(folder,Path('png')/(key+'.png'))
            if side.is_file():
                image = side.read_bytes()
                if digest(image) != item['png']:
                    if replaced:
                        raise ValueError(f'{key}: both native and PNG changed. Keep only one edit.')
                    try:
                        native = bbimage.apply(native,image)
                    except Exception as exc:
                        raise ValueError(f'{key}: {exc}') from exc
                    replaced = digest(native) != item['raw']
        if replaced:
            changes[key] = native

    if progress:
        progress('Writing output...')
    result = source
    count = len(changes)
    if changes and slots:
        result = bytearray(source)
        for key, region in slots.items():
            if key in changes:
                hpl = changes.pop(key)
                if (len(hpl) != 1056 or not hpl.startswith(b'HPAL') or
                        struct.unpack_from('<II', hpl, 8) != (1056, 256)):
                    raise ValueError(f'{key}: expected a 256-color HPL file.')
                result[region] = hpl[32:]
    elif changes and ext in DIRECT:
        result = changes.pop(name)
    elif changes:
        plain = read_archive(source,name)
        def replace(key,blob):
            if digest(blob) != index['entries'][key.as_posix()]['raw']:
                raise ValueError('Archive index mismatch.')
            return changes.pop(key.as_posix(),None)
        rebuilt = walk(plain,Path(),replace)
        if rebuilt is not None:
            result = write_archive(source,name,rebuilt)
            if read_archive(result,name) != rebuilt:
                raise ValueError('The output did not pass verification.')
    if changes:
        raise ValueError('Unmatched files in archive index.')
    return name, bytes(result), count


def pack(folder, read_archive, write_archive, progress=None, output_dir=None):
    name, result, count = rebuild(folder, read_archive, write_archive, progress)
    out = destination(folder, output_dir)
    write_file(out,result)
    print(f'{count} changed files -> {out}')
    return count
