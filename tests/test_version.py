from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import unittest

import bbversion
from windows import launcher


class Version(unittest.TestCase):
    def test_cli_version(self):
        for args in (['--version'], ['--cli', '--version']):
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(launcher.main(args), 0)
            self.assertEqual(output.getvalue().strip(), bbversion.TITLE)
        self.assertIn(bbversion.TITLE, launcher.HELP)

    def test_windows_version(self):
        resource = bbversion.windows_resource()
        for key in ('FileVersion', 'ProductVersion'):
            self.assertIn(f"StringStruct('{key}', '{bbversion.VERSION}.0')", resource)

    def test_readme_badge(self):
        root = Path(bbversion.__file__).parent
        self.assertIn('docs/version.svg', (root/'README.md').read_text(encoding='utf-8'))
        self.assertEqual((root/'docs/version.svg').read_text(encoding='utf-8'), bbversion.badge())
