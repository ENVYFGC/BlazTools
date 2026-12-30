from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zlib

from PIL import Image
import bbchar
import bbimage
import bbmedia
import bbpreview


def palette():
    header = struct.pack('<4s7I', b'HPAL', 0x125, 1056, 256, 0, 0, 0x10000001, 0)
    return header + b''.join(bytes([i, i, i, 255]) for i in range(256))


def cfpl():
    header = struct.pack('<8sIII', b'IMPLCF', 20, 8321, 1)
    meta = struct.pack('<32s32s64sB', b'Ice', b'Author', b'Test palette', 1)
    colors = b''.join(bytes([slot, index, 24, 128]) for slot in range(8) for index in range(256))
    return header + meta + colors + b'\x01\x02\x03'


class Conversion(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        log = redirect_stdout(StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

    def test_script_repack_keeps_existing_files(self):
        path = self.base/'char_rg_scr.pac'
        db = bbchar.db_path('cf')
        script = bbchar.compile_script('Sprite(rg200_00, 2)', db)
        path.write_bytes(bbchar.build_fpac([('scr_rg.bin', script)]))
        folder = bbmedia.extracted(path)
        folder.mkdir()
        prior = folder/'scr_old.txt'
        prior.write_text('existing edit')
        (folder/'scr_old.bin').write_bytes(bytes(80))
        bbchar.cmd_auto(str(path))
        self.assertEqual(prior.read_text(), 'existing edit')
        prior.unlink()
        (folder/'scr_old.bin').unlink()
        check = folder/'scr_rg.bin.check.tmp'
        check.write_bytes(b'existing file')
        txt = folder/'scr_rg.txt'
        txt.write_text(txt.read_text().replace('rg200_00, 2', 'rg200_00, 5'))
        bbchar.cmd_pack(str(folder))
        self.assertEqual(check.read_bytes(), b'existing file')
        output = bbmedia.destination(folder)
        plain = bbchar.read_archive(output.read_bytes(), output.name)
        self.assertEqual(dict(bbchar.fpac_files(plain)),
                         {'scr_rg.bin': bbchar.compile_script('Sprite(rg200_00, 5)', db)})

    def test_missing_script_binary(self):
        folder = self.base/'char_rg_scr'
        folder.mkdir()
        (folder/'scr_rg.txt').write_text('Sprite(rg200_00, 2)')
        (folder/'another.bin').write_bytes(bytes(4))
        with self.assertRaisesRegex(bbchar.TextError, 'scr_rg.bin'):
            bbchar.cmd_pack(str(folder))
        self.assertFalse(bbmedia.destination(folder).exists())

    def test_broken_palette_index(self):
        path = self.base/'Ice.hpl'
        path.write_bytes(palette())
        bbchar.cmd_auto(str(path))
        folder = bbmedia.extracted(path)
        index = folder/bbmedia.META/'index.json'
        original = json.loads(index.read_text())
        for entries in ([], {}, {'Ice.hpl': None}, {'other.hpl': {'raw': 'bad'}}):
            index.write_text(json.dumps(dict(original, entries=entries)))
            with self.assertRaisesRegex(ValueError, 'Invalid media index'):
                bbpreview.read_palette(folder)
            with self.assertRaisesRegex(ValueError, 'Invalid media index'):
                bbchar.cmd_pack(str(folder))

    def test_cfpl_round_trip(self):
        path = self.base/'Ice Blue.CFPL'
        original = cfpl()
        path.write_bytes(original)
        self.assertEqual(bbchar.cmd_auto(str(path)), (8, 8))
        folder = self.base/'Ice Blue.CFPL_files'
        for slot in range(8):
            key = 'Ice Blue.hpl' if not slot else f'Ice Blue_effect{slot:02d}.hpl'
            start = 149 + slot*1024
            raw = (folder/'raw'/key).read_bytes()
            self.assertEqual(raw, palette()[:32] + original[start:start+1024])
            with Image.open(folder/'png'/(key+'.png')) as image:
                self.assertEqual(image.size, (16, 16))
                self.assertEqual(image.mode, 'P')
                self.assertEqual(image.tobytes(), bytes(range(256)))
                self.assertEqual(image.convert('RGBA').getpixel((15,15)), (24,255,slot,128))
        path.unlink()
        target = bbmedia.destination(folder)
        self.assertEqual(bbchar.cmd_pack(str(folder)), 0)
        self.assertEqual(target.read_bytes(), original)
        (folder/'raw/Ice Blue.hpl').write_bytes(palette())
        png = folder/'png/Ice Blue_effect07.hpl.png'
        with Image.open(png) as image:
            image = image.convert('RGBA')
            image.putpixel((15,15), (1,2,3,4))
            image.save(png)
        self.assertEqual(bbchar.cmd_pack(str(folder)), 2)
        expected = bytearray(original)
        expected[149:1173] = palette()[32:]
        expected[-7:-3] = bytes([3,2,1,4])
        self.assertEqual(target.read_bytes(), expected)

    def test_invalid_cfpl(self):
        path = self.base/'bad.cfpl'
        folder = bbmedia.extracted(path)
        for blob in (palette(), cfpl()[:-4], cfpl()[:8] + bytes(8) + cfpl()[16:]):
            path.write_bytes(blob)
            with self.assertRaisesRegex(ValueError, 'CFPL'):
                bbchar.cmd_auto(str(path))
            self.assertFalse(folder.exists())
        path.write_bytes(cfpl())
        bbchar.cmd_auto(str(path))
        (folder/'raw/bad_effect01.hpl').write_bytes(palette()[:-4])
        with self.assertRaisesRegex(ValueError, '256-color HPL'):
            bbchar.cmd_pack(str(folder))
        self.assertFalse(bbmedia.destination(folder).exists())

    def test_community_preview(self):
        path = self.base/'Ice.cfpl'
        path.write_bytes(cfpl())
        bbchar.cmd_auto(str(path))
        folder = bbmedia.extracted(path)
        (folder/'raw/Ice.hpl').write_bytes(palette())
        name, character, colors = bbpreview.read_palette(folder)
        self.assertEqual((name, character, len(colors)), ('Ice.cfpl', 1, 8))
        template = Image.new('P', (1200,1000), 9)
        template.putpalette(bytes(range(256))*3)
        template.save(self.base/'01.png', transparency=0)
        sheet = bbpreview.character_sheet(self.base, character, colors[0])
        self.assertEqual(sheet.convert('RGBA').getpixel((1,1)), (9,9,9,255))
        self.assertFalse(bbmedia.destination(folder).exists())

    def test_palmod_preview(self):
        header = struct.pack('<H4BBHI', 2026, 10, 16, 0, 1, 1, 1, 13)
        stream = zlib.compress(bytes([0, 1, 127]), wbits=-15)
        record = struct.pack('<HBHHBII', 0x34, 0, 3, 1, 3, len(stream), 0)
        path = self.base/'img2020.dat'
        path.write_bytes(header + record + stream)
        colors = bbimage.decode(palette())
        image = bbpreview.palmod_sheet(path, 0, colors)
        target = self.base/'test.png'
        bbpreview.save_png(image, target)
        with Image.open(target) as result:
            self.assertEqual(result.mode, 'P')
            self.assertEqual(result.info['transparency'], 0)
            self.assertEqual(result.tobytes(), bytes([0,1,127]))
            self.assertEqual(result.convert('RGB').getpixel((2,0)), (127,127,127))
        path.write_bytes(header + record + stream[:-2])
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            bbpreview.palmod_sheet(path, 0, colors)

    def test_nested_archive_with_replacements(self):
        inner = bbchar.build_fpac([('colors.hpl', palette()), ('native.dat', b'xyz')])
        archive = bbchar.build_fpac([('inner.pac', inner), ('other.dat', b'unchanged')])
        file = self.base / 'sample.pac'
        file.write_bytes(archive)
        folder = file.with_suffix('')
        self.assertEqual(bbchar.cmd_auto(str(file)), (3, 1))
        target = bbmedia.destination(folder)
        file.unlink()
        self.assertEqual(bbchar.cmd_pack(str(folder)), 0)
        self.assertEqual(target.read_bytes(), archive)
        path = folder/'png/inner.pac/colors.hpl.png'
        with Image.open(path) as image:
            image = image.convert('RGBA')
            image.putpixel((1,0), (24,55,82,198))
            image.save(path)
        (folder/'raw/inner.pac/native.dat').write_bytes(bytes(125))
        self.assertEqual(bbchar.cmd_pack(str(folder)), 2)
        outer = dict(bbchar.fpac_files(target.read_bytes()))
        self.assertEqual(outer['other.dat'], b'unchanged')
        result = dict(bbchar.fpac_files(outer['inner.pac']))
        self.assertEqual(result['colors.hpl'][36:40], bytes([82,55,24,198]))
        self.assertEqual(result['native.dat'], bytes(125))

    def test_p4u2_archive_and_external_palette(self):
        trailer = bytes(range(80))
        pixels = bytes([3,64])
        header = struct.pack('<4s7I', b'HIP\0', 0x125, 66, 0, 128, 128, 0x22010101, 32)
        sprite = header + struct.pack('<8I', 8, 8, 21, 36, 0, 0, 0, 0) + pixels
        src = self.base/'char_test_img.pac'
        archive = bbchar.build_fpac([('test.hip',sprite), ('tail.bin',b'xyz')])
        src.write_bytes(archive + trailer)
        pal = self.base/'char_test_pal.pac'
        colors = palette()[:32] + bytes([9,19,29,255])*256
        pal.write_bytes(bbchar.build_fpac([('test00_00.hpl',colors)]) + trailer)
        self.assertEqual(bbchar.cmd_auto(str(src)), (2,1))
        folder = bbmedia.extracted(src)
        target = bbmedia.destination(folder)
        self.assertEqual(bbchar.cmd_pack(str(folder)), 0)
        self.assertEqual(target.read_bytes(), src.read_bytes())
        png = folder/'png/test.hip.png'
        with Image.open(png) as image:
            self.assertEqual(image.mode, 'P')
            self.assertEqual(image.convert('RGBA').getpixel((1,2)), (29,19,9,255))
            image.putdata(list(range(64)))
            image.save(png)
        self.assertEqual(bbchar.cmd_pack(str(folder)), 1)
        result = target.read_bytes()
        self.assertGreater(len(result), len(src.read_bytes()))
        total = struct.unpack_from('<I',result,8)[0]
        self.assertEqual(result[total:], trailer)
        entries = dict(bbchar.fpac_files(result[:total]))
        self.assertEqual(entries['tail.bin'],b'xyz')
        self.assertEqual(bbimage.decode(entries['test.hip']).tobytes(), bytes(range(64)))
        self.assertEqual(entries['test.hip'][32:64],sprite[32:64])
        self.assertEqual(struct.unpack_from('<I',entries['test.hip'],12)[0],0)

    def test_entry_cannot_point_into_trailer(self):
        data = bytearray(bbchar.build_fpac([('sprite.bin',b'xyz')]))
        start, rows = bbmedia.records(data)
        struct.pack_into('<I',data,rows[0][1],len(data)-start)
        with self.assertRaisesRegex(ValueError,'outside'):
            bbmedia.records(data + bytes(16))

    def test_hip_trailer(self):
        header = struct.pack('<4s7I', b'HIP\0', 0x125, 35, 0, 8, 8, 0x104, 0)
        blob = header + bytes([18,255,64]) + b'trailer'
        png = bbimage.png(blob)
        self.assertEqual(bbimage.apply(blob,png),blob)
        with Image.open(BytesIO(png)) as edit:
            edit.putpixel((2,1),(35,255))
            buf = BytesIO()
            edit.save(buf,'PNG')
        rebuilt = bbimage.apply(blob,buf.getvalue())
        self.assertEqual(rebuilt[struct.unpack_from('<I',rebuilt,8)[0]:],b'trailer')
        self.assertEqual(bbimage.decode(rebuilt).getpixel((2,1)),(35,255))

    def test_preview_save_indexed_grid(self):
        windows = str(Path(bbpreview.__file__).parent/'windows')
        with patch.object(sys, 'path', [windows, *sys.path]):
            from palette_preview import PalettePreview, filedialog

        hpl = palette()[:32] + bytes([7,8,9,0, 7,8,9,143, 7,8,9,143, 7,8,9,255])*64
        for name, data, views in [('test.hpl', hpl, [0]), ('test.cfpl', cfpl(), range(2,10))]:
            path = self.base/name
            path.write_bytes(data)
            window = Mock(wide=False)
            window.name, window.character, window.colors = bbpreview.read_palette(path)
            for view in views:
                slot = max(0, view-2)
                window.view.current.return_value = view
                window.view.get.return_value = f'Effect {slot:02d}' if slot else 'Base colors'
                PalettePreview.refresh(window)
                saved = self.base/'preview.png'
                with patch.object(filedialog, 'asksaveasfilename', return_value=str(saved)):
                    PalettePreview.save(window)
                with Image.open(saved) as png:
                    self.assertEqual((png.mode, png.size), ('P', (16,16)))
                    self.assertEqual(png.tobytes(), bytes(range(256)))
                    self.assertEqual(png.convert('RGBA').tobytes(), window.colors[slot].tobytes())

    def test_indexed_swatches(self):
        colors = palette()[:32] + bytes([3,7,9,141])*256
        with Image.open(BytesIO(bbimage.png(colors))) as image:
            self.assertEqual(image.tobytes(), bytes(range(256)))
            rgb = image.getpalette()
            rgb[3:6] = [8,7,6]
            image.putpalette(rgb)
            buf = BytesIO()
            image.save(buf,'PNG')
        self.assertEqual(bbimage.apply(colors,buf.getvalue()), colors[:36]+bytes([6,7,8,141])+colors[40:])

    def test_duplicate_indices_and_placement(self):
        header = struct.pack('<4s7I', b'HIP\0', 0x125, 64+1024+4, 256,
                             512, 512, 0x20010101, 32)
        placement = struct.pack('<8I', 3, 2, 23, 72, 0, 0, 0, 0)
        blob = header + placement + bytes([7,7,7,255])*256 + bytes([1,3,2,3])
        png = bbimage.png(blob)
        self.assertEqual(bbimage.apply(blob, png), blob)
        with Image.open(BytesIO(png)) as image:
            image.putpixel((1,0), 5)
            buf = BytesIO()
            image.save(buf, 'PNG')
        result = bbimage.apply(blob, buf.getvalue())
        self.assertEqual(result[32:64], placement)
        self.assertEqual(bbimage.decode(result).tobytes(), bytes([1,5,1,2,2,2]))

    def test_compression(self):
        for step in (1,2,4):
            for codec in (0,1,2):
                pixels = bytes([254,3,5,0])*500 + bytes(2048)
                raw = bbimage._compress(pixels, step, codec, bytes([254,step]))
                self.assertEqual(bbimage._expand(raw, step, len(pixels)//step, codec), pixels)

    def test_conflicts_and_dimensions(self):
        path = self.base/'colors.hpl'
        path.write_bytes(palette())
        bbchar.cmd_auto(str(path))
        folder = bbmedia.extracted(path)
        target = bbmedia.destination(folder)
        bbchar.cmd_pack(str(folder))
        original = target.read_bytes()
        png = folder/'png/colors.hpl.png'
        Image.new('RGB',(20,1)).save(png)
        with self.assertRaisesRegex(ValueError,'16 x 16'):
            bbchar.cmd_pack(str(folder))
        raw = folder/'raw/colors.hpl'
        raw.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'both native and PNG'):
            bbchar.cmd_pack(str(folder))
        raw.unlink()
        with self.assertRaisesRegex(ValueError,'Missing raw'):
            bbchar.cmd_pack(str(folder))
        self.assertEqual(original,target.read_bytes())

    def test_unrecognized_media(self):
        src = self.base/'audio.pac'
        src.write_bytes(bbchar.build_fpac([('bank.xwb', b'WBND'), ('file.hip',b'HIP\0')]))
        self.assertEqual(bbchar.cmd_auto(str(src)),(2,0))
        folder = bbmedia.extracted(src)
        self.assertEqual(bbchar.cmd_pack(str(folder)),0)
        self.assertEqual(bbmedia.destination(folder).read_bytes(),src.read_bytes())

    def test_custom_output_locations(self):
        source = self.base/'sample.pac'
        source.write_bytes(bbchar.build_fpac([('colors.hpl', palette())]))
        first, second = self.base/'extracted files', self.base/'packed files'
        bbchar.cmd_auto(str(source), output_dir=first)
        folder = first/'sample'
        self.assertTrue((folder/'png/colors.hpl.png').is_file())
        self.assertFalse(source.with_suffix('').exists())
        bbchar.cmd_pack(str(folder), output_dir=second)
        self.assertEqual((second/source.name).read_bytes(), source.read_bytes())
        self.assertFalse((first/'ready_for_game').exists())
