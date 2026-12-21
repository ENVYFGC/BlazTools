"""Extraction and repacking of nested FPAC archives."""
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
DIRECT = ('.hip', '.hpl', '.dds')
TYPES = ('.pac',) + DIRECT
LIMIT = 512 * 1024 * 1024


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
    index = json.loads((folder/META/'index.json').read_text(encoding='utf-8'))
    name = index['name']
    if (index['version'] != 1 or not safe_name(name) or
            Path(name).suffix.lower() not in TYPES):
        raise ValueError('Invalid media folder. Unpack the original into a fresh folder.')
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
    if not (32 <= start <= len(data) and total == len(data) and count <= 100000):
        raise ValueError('Invalid archive table or unsupported size.')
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
        if start+offset+length > len(data):
            raise ValueError('Archive entry outside the file.')
        rows.append((name,field,start+offset,length))
    return start,rows


def repack(data, start, rows, changes):
    # Preserve record widths, IDs, flags and table padding.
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
        out += data[end:]
    elif any(data[end:]):
        raise ValueError('Unrecognized data at the end of this archive.')
    else:
        out += bytes(-len(out)%16)
    struct.pack_into('<I',out,8,len(out))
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


def unpack(src, source, plain, progress=None, output_dir=None):
    folder = extracted(src, output_dir)
    if folder.is_symlink() or getattr(folder, 'is_junction', lambda: False)():
        raise ValueError('Choose a regular destination folder.')
    standalone = src.suffix.lower() in DIRECT
    if standalone and not source.startswith((b'HIP\0',b'HPAL',b'DDS ')):
        raise ValueError('Unrecognized image or palette header.')
    entries = {}
    folder.mkdir(parents=True, exist_ok=True)
    meta = checked(folder,META)
    meta.mkdir(exist_ok=True)
    (meta/'index.json').unlink(missing_ok=True)

    def export(key, blob):
        raw = checked(folder,Path('raw')/key)
        raw.parent.mkdir(parents=True,exist_ok=True)
        raw.write_bytes(blob)
        row = {'raw':digest(blob)}
        png = bbimage.png(blob)
        if png is not None:
            side = checked(folder,Path('png')/(key.as_posix()+'.png'))
            side.parent.mkdir(parents=True,exist_ok=True)
            side.write_bytes(png)
            row['png'] = digest(png)
        entries[key.as_posix()] = row
        if progress and len(entries) % 25 == 0:
            progress(f'Unpacked {len(entries)} files...')

    if standalone:
        export(Path(src.name),source)
    else:
        walk(plain,Path(),export)
    images = sum('png' in item for item in entries.values())
    index = dict(version=1,name=src.name,sha256=digest(source),entries=entries)
    write_file(meta/'source.bin',source)
    write_file(meta/'index.json',json.dumps(index,indent=1).encode('utf-8'))
    print(f'{len(entries)} files, {images} PNGs -> {folder}')
    return len(entries),images


def pack(folder, read_archive, write_archive, progress=None, output_dir=None):
    index = read_index(folder)
    name = index['name']
    source = (folder/META/'source.bin').read_bytes()
    if digest(source) != index['sha256']:
        raise ValueError('Original archive copy changed. Unpack the original again.')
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
    if changes and Path(name).suffix.lower() in DIRECT:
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
    out = destination(folder, output_dir)
    write_file(out,result)
    print(f'{count} changed files -> {out}')
    return count
