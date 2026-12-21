"""BlazTools for BlazBlue CSE, CPE and CF.

  python bbchar.py <file>
      Unpack a PAC, HIP, HPL or DDS file. Keep the original filename.
      PNG conversion requires Pillow.

  python bbchar.py <folder>
      Rebuild the file in ready_for_game beside the unpacked folder.

  python bbchar.py unpack <file.pac> [out_folder]
      Extract top-level entries without conversion.

  python bbchar.py script <scr_xx.bin> <commanddb.json> [out.txt]
      Decode a move script using db/<game>_commanddb.json (cse, cpe or cf).
      The CPE command database comes from dantarion's bbtools.
"""
from pathlib import Path
import bbmedia
import json
import os
import struct
import sys
import zlib


class MT19937:
    def __init__(self, seed):
        self.mt = [0] * 624
        self.i = 624
        self.mt[0] = seed & 0xFFFFFFFF
        for k in range(1, 624):
            self.mt[k] = (1812433253 * (self.mt[k - 1] ^ (self.mt[k - 1] >> 30)) + k) & 0xFFFFFFFF

    def next(self):
        if self.i >= 624:
            mt = self.mt
            for k in range(624):
                y = (mt[k] & 0x80000000) | (mt[(k + 1) % 624] & 0x7FFFFFFF)
                mt[k] = mt[(k + 397) % 624] ^ (y >> 1) ^ (0x9908B0DF if y & 1 else 0)
            self.i = 0
        y = self.mt[self.i]
        self.i += 1
        y ^= y >> 11
        y ^= (y << 7) & 0x9D2C5680
        y ^= (y << 15) & 0xEFC60000
        y ^= y >> 18
        return y


def name_key(path):
    """Hash the uppercase filename using signed bytes."""
    h = 0
    for c in os.path.basename(path).upper().encode('latin-1'):
        h = (h * 137 + (c - 256 if c >= 128 else c)) & 0xFFFFFFFF
    return h


def open_pac(data, key):
    """Return the uncompressed FPAC data."""
    if data[:4] == b'FPAC':
        return data
    if data[:8] == b'DFASFPAC':
        return zlib.decompress(data[16:])
    n = len(data) // 4
    words = struct.unpack('<%dI' % n, data[:n * 4])
    mt = MT19937(key)
    prev = 0x43415046  # 'FPAC'
    out = []
    for w in words:
        prev = mt.next() ^ w ^ prev
        out.append(prev)
    plain = struct.pack('<%dI' % n, *out) + data[n * 4:]
    if plain[:8] == b'DFASFPAC':
        return zlib.decompress(plain[16:])
    if plain[:4] != b'FPAC':
        raise ValueError('not a BlazBlue .pac, or the file was renamed (the key comes from its name)')
    return plain


def fpac_files(pac):
    """Yield (name, bytes) pairs in archive order."""
    data_start, total, count, flags, name_len = struct.unpack_from('<5I', pac, 4)
    rec = (data_start - 0x20) // count if count else 0
    for i in range(count):
        base = 0x20 + i * rec
        name = pac[base:base + name_len].split(b'\0')[0].decode('latin-1')
        _, off, size = struct.unpack_from('<3I', pac, base + name_len)
        yield name, pac[data_start + off:data_start + off + size]


def build_fpac(files):
    """Build an FPAC from ordered (name, bytes) pairs."""
    name_len = (max(len(n) for n, _ in files) // 4 + 1) * 4
    rec = (name_len + 12 + 15) // 16 * 16
    data_start = 0x20 + len(files) * rec
    table, data = b'', b''
    for i, (name, blob) in enumerate(files):
        table += struct.pack('<%dsIII' % name_len, name.encode('latin-1'), i, len(data), len(blob)).ljust(rec, b'\0')
        data += blob + b'\0' * (-len(blob) % 16)
    head = struct.pack('<4s7I', b'FPAC', data_start, data_start + len(data), len(files), 1, name_len, 0, 0)
    return head + table + data


def seal_pac(pac, key, level=9, lock=True):
    """Wrap an FPAC in DFASFPAC with optional encryption."""
    z = zlib.compress(pac, level)
    plain = struct.pack('<8sII', b'DFASFPAC', len(pac), len(z)) + z
    if not lock:
        return plain
    plain += b'\0' * (-len(plain) % 4)
    n = len(plain) // 4
    words = struct.unpack('<%dI' % n, plain)
    mt = MT19937(key)
    prev = 0x43415046  # 'FPAC'
    out = []
    for w in words:
        out.append(mt.next() ^ w ^ prev)
        prev = w
    return struct.pack('<%dI' % n, *out)


def extract_files(src, out, pac):
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    _, rows = bbmedia.records(pac)
    for name, _, pos, size in rows:
        target = bbmedia.checked(folder, name)
        target.write_bytes(pac[pos:pos+size])
    print('%s: %d files -> %s' % (src, len(rows), out))


def cmd_unpack(src, out=None):
    out = out or os.path.splitext(src)[0]
    extract_files(src, out, read_archive(Path(src).read_bytes(), src))


BLOCKS = {0: 1, 4: 5, 54: 55, 56: 57, 8: 9, 15: 16}  # opener -> closer
CLOSERS = set(BLOCKS.values())


def load_db(path):
    db = {}
    for k, v in json.load(open(path, encoding='utf-8')).items():
        fmt = '<' + v.get('format', '')
        size = v.get('size') or struct.calcsize(fmt) + 4
        extra = size - 4 - struct.calcsize(fmt)  # Preserve fields missing from the command database.
        if extra > 0:
            fmt += '%di' % (extra // 4) if extra // 4 else ''
            fmt += '%dB' % (extra % 4) if extra % 4 else ''
        hexes = v.get('hex') or ()
        if hexes is True:
            hexes = range(64)
        db[int(k)] = (v.get('name') or 'op%s' % k, fmt, size, set(hexes))
    return db


def show(v, as_hex=False):
    if isinstance(v, bytes):
        return v.split(b'\0')[0].decode('latin-1')
    if as_hex:
        return '0x%08X' % (v & 0xFFFFFFFF)  # 0xAARRGGBB
    return str(v)


def cmd_script(src, dbpath, out=None, note=None):
    db = load_db(dbpath)
    data = open(src, 'rb').read()
    count = struct.unpack_from('<I', data, 0)[0]
    code = 4 + count * 0x24
    lines, depth, p, unknown = ([note] if note else []), 0, code, 0
    while p + 4 <= len(data):
        op = struct.unpack_from('<I', data, p)[0]
        if op not in db:
            lines.append('# stopped: unknown instruction %d at 0x%X' % (op, p - code))
            unknown += 1
            break
        name, fmt, size, hexes = db[op]
        try:
            args = struct.unpack_from(fmt, data, p + 4) if len(fmt) > 1 else ()
            text = ', '.join(show(a, i in hexes) for i, a in enumerate(args))
        except struct.error:
            text = data[p + 4:p + size].hex()
        if op in CLOSERS:
            depth = max(depth - 1, 0)
        if op in (0, 8):
            lines.append('')
        lines.append('    ' * depth + ('%s(%s)' % (name, text) if len(fmt) > 1 else name))
        if op in BLOCKS:
            depth += 1
        p += size
    result = '\n'.join(lines) + '\n'
    if out:
        open(out, 'w', encoding='utf-8').write(result)
    else:
        sys.stdout.write(result)
    ok = p == len(data) and not unknown
    print('%s: %d states, %d lines, %s' % (src, count, len(lines), 'read to the end' if ok else 'did NOT reach the end'), file=sys.stderr)
    return ok


def fields(fmt):
    """Expand repeat counts, keeping fixed-width strings as one field."""
    out, num = [], ''
    for c in fmt.lstrip('<'):
        if c.isdigit():
            num += c
        elif c == 's':
            out.append(num + 's')
            num = ''
        else:
            out += [c] * int(num or 1)
            num = ''
    return out


class TextError(Exception):
    pass


def compile_script(text, dbpath):
    """Compile script text and rebuild the state table."""
    db = load_db(dbpath)
    by_name = {}
    for op, (name, fmt, size, _) in db.items():
        by_name[name] = op
        by_name['op%d' % op] = op
    by_lower = {k.lower(): v for k, v in by_name.items()}
    code, states = [], []
    pos = 0
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if line.startswith('# stopped:'):
            raise TextError('this text was not read all the way to the end when the file was opened,\n'
                            '  so packing it would lose the rest of the moves. This file can\'t be packed back.')
        if not line or line.startswith('#'):
            continue
        if '(' in line:
            if not line.endswith(')'):
                raise TextError('line %d: missing ")" at the end:  %s' % (no, line))
            name, inner = line[:-1].split('(', 1)
            values = [v.strip() for v in inner.split(',')]
        else:
            name, values = line, []
        name = name.strip()
        op = by_name.get(name, by_lower.get(name.lower()))
        if op is None:
            raise TextError('line %d: unknown step "%s" (check the spelling):  %s' % (no, name, line))
        _, fmt, size, _ = db[op]
        kinds = fields(fmt)
        if values == [''] and not kinds:
            values = []
        if len(values) != len(kinds):
            raise TextError('line %d: %s needs %d value(s), found %d:  %s' % (no, name, len(kinds), len(values), line))
        args = []
        for kind, v in zip(kinds, values):
            if kind.endswith('s'):
                b = v.encode('latin-1')
                if len(b) >= int(kind[:-1]):
                    raise TextError('line %d: "%s" is too long (max %d letters):  %s' % (no, v, int(kind[:-1]) - 1, line))
                args.append(b)
                continue
            try:
                n = int(v, 0)
            except ValueError:
                raise TextError('line %d: "%s" should be a number:  %s' % (no, v, line))
            if kind == 'i':
                n = (n + 0x80000000) % 0x100000000 - 0x80000000
            elif kind == 'I':
                n &= 0xFFFFFFFF
            elif kind == 'B':
                n &= 0xFF
            args.append(n)
        blob = struct.pack('<I', op) + struct.pack(fmt, *args)
        blob = blob.ljust(size, b'\0')
        if op == 0:
            states.append((args[0], pos))
        code.append(blob)
        pos += len(blob)
    head = struct.pack('<I', len(states)) + b''.join(struct.pack('<32sI', n, o) for n, o in states)
    return head + b''.join(code)


GAMES = {'cse': 'CSE', 'cpe': 'CPE', 'cf': 'CF'}
UNLOCKED = {'cf'}  # games whose .pac files are not encrypted
NOTE = '# game: %s   (bbchar reads this line when packing, leave it here)'


def db_path(game):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'db', '%s_commanddb.json' % game)


def quiet_script(path, game, out, note=None):
    stderr, sys.stderr = sys.stderr, open(os.devnull, 'w')
    try:
        return cmd_script(path, db_path(game), out, note)
    finally:
        sys.stderr.close()
        sys.stderr = stderr


def pick_game(folder, candidates):
    """Use the first database that decodes the largest script in full."""
    bins = sorted((n for n in os.listdir(folder) if n.startswith('scr_') and n.endswith('.bin')),
                  key=lambda n: -os.path.getsize(os.path.join(folder, n)))
    if bins:
        for game in candidates:
            if quiet_script(os.path.join(folder, bins[0]), game, os.devnull):
                return game
    return candidates[0]


def game_of_folder(folder):
    """Read the game tag or fall back to script detection."""
    for n in os.listdir(folder):
        if n.startswith('scr_') and n.endswith('.txt'):
            first = open(os.path.join(folder, n), encoding='utf-8').readline()
            for key, label in GAMES.items():
                if first.startswith('# game: %s ' % label):
                    return key
    return pick_game(folder, list(GAMES))


SKIP = {'desktop.ini', 'thumbs.db', '.ds_store'}


def read_archive(source, name):
    return open_pac(source, name_key(name))


def write_archive(source, name, plain):
    if source.startswith(b'FPAC'):
        return plain
    return seal_pac(plain, name_key(name), lock=not source.startswith(b'DFASFPAC'))


def cmd_pack(folder, progress=None, output_dir=None):
    """Rebuild an unpacked archive or standalone image."""
    folder = os.path.abspath(folder.rstrip('\\/'))
    root = Path(folder)
    if (root / bbmedia.META).exists() or (root / 'raw').exists():
        return bbmedia.pack(root, read_archive, write_archive, progress, output_dir)
    pac_name = os.path.basename(folder) + '.pac'
    if not pac_name.lower().endswith('_scr.pac'):
        raise TextError('Choose the top-level folder produced by Unpack. For older media folders, unpack the original again.')
    names = sorted((n for n in os.listdir(folder)
                    if os.path.isfile(os.path.join(folder, n)) and not n.lower().endswith('.txt')
                    and n.lower() not in SKIP), key=lambda s: s.lower())
    if not names:
        raise TextError('%s has no files to pack' % folder)
    game = game_of_folder(folder)
    db = db_path(game)
    print('  game: %s' % GAMES[game])
    files = []
    for n in names:
        blob = open(os.path.join(folder, n), 'rb').read()
        txt = os.path.join(folder, n[:-4] + '.txt')
        if n.startswith('scr_') and n.endswith('.bin') and os.path.exists(txt):
            # Reject edits if the original script fails a byte-for-byte round trip.
            check = os.path.join(folder, n + '.check.tmp')
            try:
                quiet_script(os.path.join(folder, n), game, check)
                same = compile_script(open(check, encoding='utf-8').read(), db) == blob
            except TextError:
                same = False
            finally:
                if os.path.exists(check):
                    os.remove(check)
            if not same:
                raise TextError('%s can\'t be packed back safely: this tool doesn\'t read it 100%% correctly.' % n)
            new = compile_script(open(txt, encoding='utf-8').read(), db)
            print('  %s -> %s%s' % (n[:-4] + '.txt', n, '' if new != blob else ' (no changes)'))
            blob = new
        files.append((n, blob))
    out = bbmedia.destination(root, output_dir)
    bbmedia.write_file(out, seal_pac(build_fpac(files), name_key(pac_name), lock=game not in UNLOCKED))
    print('%s: %d files -> %s' % (os.path.basename(folder), len(files), out))


def cmd_auto(src, progress=None, output_dir=None):
    """Unpack scripts as text and media in their native formats."""
    path = Path(src).absolute()
    source = path.read_bytes()
    if path.suffix.lower() in bbmedia.DIRECT:
        return bbmedia.unpack(path, source, None, progress, output_dir)
    plain = read_archive(source, path.name)
    _, rows = bbmedia.records(plain)
    if not (path.name.lower().endswith('_scr.pac') and
            any(n.startswith('scr_') and n.endswith('.bin') for n, *_ in rows)):
        return bbmedia.unpack(path, source, plain, progress, output_dir)
    out = str(bbmedia.extracted(path, output_dir))
    extract_files(src, out, plain)
    scripts = sorted((n for n in os.listdir(out) if n.startswith('scr_') and n.endswith('.bin')),
                     key=lambda n: -os.path.getsize(os.path.join(out, n)))
    if not scripts:
        return
    locked = open(src, 'rb').read(4) not in (b'FPAC', b'DFAS')
    game = pick_game(out, [g for g in GAMES if (g in UNLOCKED) != locked])
    print('  game: %s' % GAMES[game])
    for name in scripts:
        path = os.path.join(out, name)
        if quiet_script(path, game, path[:-4] + '.txt', NOTE % GAMES[game]):
            print('  %s -> %s' % (name, name[:-4] + '.txt'))
        else:
            print('  %s: could not read it all the way (see %s)' % (name, name[:-4] + '.txt'))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 1 and os.path.isdir(a[0]):
        try:
            cmd_pack(a[0])
        except (TextError, ValueError, OSError) as e:
            print('PROBLEM, nothing was packed:\n  %s' % e)
            sys.exit(1)
    elif len(a) == 1 and a[0].lower().endswith(bbmedia.TYPES):
        try:
            cmd_auto(a[0])
        except (TextError, ValueError, OSError) as e:
            print('Could not unpack:', e)
            sys.exit(1)
    elif len(a) >= 2 and a[0] == 'unpack':
        cmd_unpack(*a[1:3])
    elif len(a) >= 3 and a[0] == 'script':
        sys.exit(0 if cmd_script(*a[1:4]) else 1)
    else:
        print(__doc__)
