import ctypes as ct
import os
import sys

import bbchar
import bbmedia

HELP = """BlazTools  |  BlazBlue archives and images  |  CSE, CPE, CF

Open BlazTools.exe to choose Unpack or Pack, or drop files and folders on it.

  BlazTools.exe --cli char_rg_scr.pac
  BlazTools.exe --cli char_rg_scr
  BlazTools.exe unpack <file.pac> [output_folder]
  BlazTools.exe script <script.bin> <commanddb.json> [output.txt]
"""


def cli(args):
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
                raise ValueError('Choose a PAC, HIP, HPL, DDS or an unpacked folder.')
        except Exception as exc:
            print(f'{arg}: {exc}', file=sys.stderr)
            result = 1
    return result


def main(args):
    if args and args[0] in ('--cli', 'unpack', 'script', '--help', '-h', '/?'):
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
