from pathlib import Path


VERSION = '1.1.0'
TITLE = f'BlazTools v{VERSION}'


def windows_resource():
    major, minor, patch = map(int, VERSION.split('.'))
    numbers = (major, minor, patch, 0)
    if any(n < 0 or n > 65535 for n in numbers):
        raise ValueError('Windows version fields must be between 0 and 65535.')
    return f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'BlazTools'),
            StringStruct('FileVersion', '{VERSION}.0'),
            StringStruct('InternalName', 'BlazTools'),
            StringStruct('OriginalFilename', 'BlazTools.exe'),
            StringStruct('ProductName', 'BlazTools'),
            StringStruct('ProductVersion', '{VERSION}.0')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
"""


def badge():
    label = f'v{VERSION}'
    width = 60 + 12 + 7 * len(label)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{TITLE}">
  <title>{TITLE}</title>
  <rect width="{width}" height="20" rx="3" fill="#165eab"/>
  <path d="M3 0H60V20H3Q0 20 0 17V3Q0 0 3 0" fill="#39424c"/>
  <g fill="white" font-family="Verdana, sans-serif" font-size="11" text-anchor="middle">
    <text x="30" y="14">version</text>
    <text x="{(60+width)/2:g}" y="14">{label}</text>
  </g>
</svg>
"""


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    (root/'build').mkdir(exist_ok=True)
    (root/'build/version.txt').write_text(windows_resource(), encoding='utf-8')
    icon = root/'docs/version.svg'
    if not icon.exists() or icon.read_text(encoding='utf-8') != badge():
        icon.parent.mkdir(exist_ok=True)
        icon.write_text(badge(), encoding='utf-8', newline='\n')
