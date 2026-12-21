from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import struct
import tempfile
import unittest

from PIL import Image
import bbchar
import bbimage
import bbmedia


def palette():
    header = struct.pack('<4s7I', b'HPAL', 0x125, 1056, 256, 0, 0, 0x10000001, 0)
    return header + b''.join(bytes([i, i, i, 255]) for i in range(256))


class Conversion(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        log = redirect_stdout(StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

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
            image.putpixel((1,0), (24,55,82,198))
            image.save(path)
        (folder/'raw/inner.pac/native.dat').write_bytes(bytes(125))
        self.assertEqual(bbchar.cmd_pack(str(folder)), 2)
        outer = dict(bbchar.fpac_files(target.read_bytes()))
        self.assertEqual(outer['other.dat'], b'unchanged')
        result = dict(bbchar.fpac_files(outer['inner.pac']))
        self.assertEqual(result['colors.hpl'][36:40], bytes([82,55,24,198]))
        self.assertEqual(result['native.dat'], bytes(125))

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
