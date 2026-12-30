import ctypes as ct
import os
import sys

import bbchar
import bbmedia
from bbversion import TITLE

HELP = f"""{TITLE}  |  Archives and images  |  CSE, CPE, CF, P4U2

Open BlazTools.exe to choose Unpack or Pack, or drop files and folders on it.

  BlazTools.exe --version
  BlazTools.exe --cli char_rg_scr.pac
  BlazTools.exe --cli char_rg_scr
  BlazTools.exe --cli Jin.cfpl
  BlazTools.exe --cli Jin.cfpl_files
  BlazTools.exe unpack <file.pac> [output_folder]
  BlazTools.exe script <script.bin> <commanddb.json> [output.txt]
"""


def cli(args):
    if args == ['--version']:
        print(TITLE)
        return 0
    if not args or args[0] in ('--help', '-h', '/?'):
        print(HELP)
        return 0
    if args[0] == 'unpack' and len(args) in (2, 3):
        bbchar.cmd_unpack(*args[1:])
        return 0
    if args[0] == 'script' and len(args) in (3, 4):
        return 0 if bbchar.cmd_script(*args[1:]) else 1
    result = 0
    for arg in args:
        try:
            if os.path.isdir(arg):
                bbchar.cmd_pack(arg)
            elif arg.lower().endswith(bbmedia.TYPES):
                bbchar.cmd_auto(arg)
            else:
                raise ValueError(bbmedia.INPUT_HINT)
        except Exception as exc:
            print(f'{arg}: {exc}', file=sys.stderr)
            result = 1
    return result


def redirected_output(handle_id):
    # Windowed builds can inherit a pipe or file even when sys.stdout is None.
    import _winapi
    import msvcrt
    try:
        handle = _winapi.GetStdHandle(handle_id)
        if handle and _winapi.GetFileType(handle) in (_winapi.FILE_TYPE_PIPE, _winapi.FILE_TYPE_DISK):
            fd = msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
            return os.fdopen(fd, 'w', encoding='utf-8', line_buffering=True)
    except OSError:
        return None


def main(args):
    if args and args[0] in ('--version', '--cli', 'unpack', 'script', '--help', '-h', '/?'):
        if sys.platform == 'win32':
            sys.stdout = sys.stdout or redirected_output(-11)
            sys.stderr = sys.stderr or redirected_output(-12)
        if sys.stdout is None or sys.stderr is None:
            attached = ct.windll.kernel32.AttachConsole(-1)
            stream = 'CONOUT$' if attached else os.devnull
            sys.stdout = sys.stdout or open(stream, 'w')
            sys.stderr = sys.stderr or open(stream, 'w')
        try:
            return cli(args[1:] if args[0] == '--cli' else args)
        except Exception as exc:
            print(exc, file=sys.stderr)
            return 1

    from desktop import run
    run(args)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
