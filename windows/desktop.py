import ctypes as ct
import io
import math
import os
import queue
import struct
import threading
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font, messagebox

import bbchar
import bbmedia
import bbpreview
from bbversion import TITLE
from filedrop import enable_drop
from batch_report import BatchReport, rows_for
from palette_preview import PalettePreview


FACE = '#d4d0c8'
BLUE = '#000080'
GREEN = '#005b17'
AMBER = '#7f4700'
RED = '#980000'
ICON = Path(__file__).with_name('BlazTools.ico')


def header_logo(size):
    """Load the closest matching PNG from the application icon."""
    data = ICON.read_bytes()
    count = struct.unpack_from('<H', data, 4)[0]
    frames = {}
    for i in range(count):
        width, length, offset = struct.unpack_from('<B7xII', data, 6 + 16*i)
        frames[width or 256] = data[offset:offset + length]
    width = next((w for w in sorted(frames) if w >= size), max(frames))
    image = tk.PhotoImage(data=frames[width], format='png')
    if width == size:
        return image
    # Limit intermediate bitmap sizes at fractional DPI scales.
    size = max(8, round(size / 8) * 8)
    unit = math.gcd(width, size)
    return image.zoom(size // unit).subsample(width // unit)


def convert(path, packing, progress=None, output_dir=None):
    log = io.StringIO()
    with redirect_stdout(log), redirect_stderr(log):
        if packing:
            result = bbchar.cmd_pack(str(path), progress, output_dir)
        else:
            result = bbchar.cmd_auto(str(path), progress, output_dir)
    return log.getvalue(), result


FOLDER = (
    '....................',
    '..######............',
    '.#yyyyyy#...........',
    '.#ywwwwyy#########..',
    '.#ywyyyyyyyyyyyyyo#.',
    '.#yooooooooooooooo#.',
    '.#yo###############.',
    '.#yo#wwwwwwwwwwwwyw#',
    '.#y#yyyyyyyyyyyyyy#.',
    '.#y#yyyyyyyyyyyyyo#.',
    '.##yyyyyyyyyyyyyo#..',
    '.##yyyyyyyyyyyyyo#..',
    '.#yyyyyyyyyyyyyo#...',
    '.#oooooooooooooo#...',
    '..##############....',
    '....................',
)
DISK = (
    '..###############...',
    '..#bb#ssssss#bbbg#..',
    '..#bb#s#ssws#bbbb#..',
    '..#bb#s#ssws#bbbb#..',
    '..#bb#s#ssws#bbbb#..',
    '..#bb#gggggg#bbbb#..',
    '..#bbbbbbbbbbbbbb#..',
    '..#b###########bb#..',
    '..#b#wwwwwwwww#bb#..',
    '..#b#wwgggggww#bb#..',
    '..#b#wwwwwwwww#bb#..',
    '..#b#wwgggggww#bb#..',
    '..#b#wwwwwwwww#bw#..',
    '..#b#rrrrrrrrr#bb#..',
    '..###############...',
    '....................',
)


def symbol(rows, scale):
    palette = {'#': '#141414', 'w': '#ffffff', 'y': '#ffeb83', 'o': '#ce903a',
               'b': '#224890', 'g': '#808080', 's': '#c0c0c0', 'r': '#bd3425'}
    img = tk.PhotoImage(width=20 * scale, height=16 * scale)
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key in palette:
                img.put(palette[key], to=(x * scale, y * scale, (x+1) * scale, (y+1) * scale))
    return img


class Window:
    def __init__(self, root):
        self.root = root
        root.title(TITLE)
        root.configure(bg=FACE)
        root.iconbitmap(str(ICON))
        root.resizable(False, False)
        self.scale = root.winfo_fpixels('1i') / 96
        px = self.px
        self.events = queue.Queue()
        self.busy = False
        self.output = None
        self.report_rows = []
        self.report_window = None
        self.preview_window = None
        self.templates = bbpreview.template_folder()
        self.palmod = self.templates/'palmod' if self.templates else None
        self.layout = 'Community'
        self.palettes = []
        self.last_dir = None
        self.save_dirs = {}
        self.font = ('Tahoma', -px(12))
        root.option_add('*Font', self.font)
        root.option_add('*Background', FACE)
        root.option_add('*activeBackground', FACE)
        root.option_add('*Foreground', '#000000')
        root.option_add('*activeForeground', '#000000')
        root.option_add('*highlightThickness', 0)
        root.option_add('*BorderWidth', 2)
        root.option_add('*Button.relief', 'raised')
        root.option_add('*Button.overRelief', 'raised')
        root.option_add('*Button.padX', px(6))

        body = tk.Frame(root, width=px(410), height=px(218), bd=0)
        body.pack()
        banner = tk.Canvas(body, bg='black', highlightthickness=0, bd=0)
        banner.place(x=px(10), y=px(10), width=px(390), height=px(54))
        for x in range(px(68), px(390)):
            f = (x - px(68)) / px(322)
            color = '#%02x%02x%02x' % (int(26*f), int(103*f), int(182*f**0.65))
            banner.create_line(x, 0, x, px(54), fill=color)
        self.logo = header_logo(px(64))
        banner.create_image(px(36), px(29), image=self.logo)
        banner.create_text(px(56), px(44), anchor='w', fill='white', text='BlazTools',
                           font=('Tahoma', -px(10), 'bold', 'italic'))
        banner.create_text(px(378), px(27), anchor='e', fill='white',
                           text='CSE  |  CPE  |  CF  |  P4U2', font=('Tahoma', -px(11), 'bold'))

        self.text_font = font.Font(root=root, font=('Tahoma', -px(14), 'bold'))
        self.status = tk.Label(body, font=self.text_font, anchor='w', bd=0, relief='flat')
        self.status.place(x=px(15), y=px(75), width=px(380), height=px(22))
        self.hint = tk.Label(body, anchor='nw', justify='left', bd=0, relief='flat',
                             wraplength=px(380))
        self.hint.place(x=px(15), y=px(102), width=px(380), height=px(45))
        tk.Frame(body, relief='sunken', bd=1).place(x=px(10), y=px(154),
                                                    width=px(390), height=px(2))
        self.icons = [symbol(rows, max(1, round(self.scale))) for rows in (FOLDER, DISK)]

        def action(title, command, icon=None):
            button = tk.Button(body, text=title, bd=2, relief='raised', command=command)
            if icon is not None:
                button.configure(image=self.icons[icon], compound='left', text='  '+title)
            button.bind('<Return>', lambda e: button.invoke())
            return button

        self.buttons = [action('Unpack file...', lambda: self.choose(0), 0),
                        action('Pack folder...', lambda: self.choose(1), 1)]
        self.browse = action('Preview palette...', self.preview_files)
        self.preview = action('Preview', lambda: self.show_preview(self.palettes))
        self.link = action('Open folder', self.open_result, 0)
        self.repack = action('Pack this folder', self.pack_output, 1)
        self.reset = action('New task', self.home)
        self.visible = ()
        for shortcut in ('<Control-u>', '<Alt-u>'):
            root.bind(shortcut, lambda e: self.choose(0))
        for shortcut in ('<Control-p>', '<Alt-p>'):
            root.bind(shortcut, lambda e: self.choose(1))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.update_idletasks()
        enabled = enable_drop(root, lambda paths: self.events.put(('drop', paths)))
        self.drop_target = 'here' if enabled else 'on BlazTools.exe'
        self.home()
        root.after(80, self.poll)

    def show_actions(self, *buttons):
        if self.palettes and self.link in buttons:
            buttons = (*buttons[:-1], self.preview, buttons[-1])
        for old in self.visible:
            old.place_forget()
        self.visible = buttons
        if not buttons:
            return
        if self.repack in buttons:
            if len(buttons) == 4:
                self.link.configure(text='Open folder', image='')
                self.repack.configure(text='Pack this folder', image='')
            else:
                self.repack.configure(text='  Pack this folder', image=self.icons[1])
        width = (390 - (len(buttons)-1)*8) / len(buttons)
        widths = (98, 114, 74, 80) if len(buttons) == 4 else [width]*len(buttons)
        x = 10
        for button, size in zip(buttons, widths):
            button.place(x=self.px(x), y=self.px(168), width=self.px(size), height=self.px(38))
            x += size + 8

    def home(self):
        if self.busy:
            return
        self.output = None
        self.report_rows = []
        self.set_status('Drag and drop or use the buttons below', BLUE)
        self.hint.configure(text=f'Drop files or unpacked folders {self.drop_target}.\n'
                                 'Then choose where to save the results.')
        self.palettes = []
        self.show_actions(*self.buttons, self.browse)

    def preview_files(self):
        parent = self.preview_window
        if parent is None or not parent.winfo_exists():
            parent = self.root
        paths = filedialog.askopenfilenames(parent=parent, title='Preview palettes',
                    filetypes=[('Palettes', '*.cfpl *.hpl')], initialdir=self.last_dir or '')
        if paths:
            self.last_dir = Path(paths[0]).parent
            self.show_preview(paths)

    def show_preview(self, paths):
        if self.preview_window and self.preview_window.winfo_exists():
            self.preview_window.set_files(paths)
        else:
            self.preview_window = PalettePreview(self, paths)

    def pack_output(self):
        if not self.busy and self.output and self.repack in self.visible:
            self.start([self.output])

    def px(self, n):
        return round(n * self.scale)

    def fit_name(self, name, width):
        if self.text_font.measure(name) <= self.px(width):
            return name
        end = name[-8:]
        start = name[:-8]
        while start and self.text_font.measure(start + '...' + end) > self.px(width):
            start = start[:-1]
        return start + '...' + end

    def display_folder(self, folder):
        path = str(folder)
        if self.text_font.measure(path) <= self.px(330):
            return path
        tail = folder.name
        for parent in folder.parents:
            candidate = str(Path(parent.name)/tail)
            if not parent.name or self.text_font.measure(candidate) > self.px(300):
                break
            tail = candidate
        return '...' + os.sep + self.fit_name(tail, 300)

    def choose(self, index):
        if self.busy:
            return
        opts = {'parent': self.root}
        if self.last_dir:
            opts['initialdir'] = str(self.last_dir)
        if index == 0:
            media = ' '.join('*' + ext for ext in bbmedia.DIRECT)
            paths = filedialog.askopenfilenames(title='Unpack game files',
                    filetypes=[('Supported files', '*.pac ' + media), ('PAC archives', '*.pac'),
                               ('Images and palettes', media), ('BBCF_IM palettes', '*.cfpl')], **opts)
        else:
            folder = filedialog.askdirectory(title='Pack - Select the unpacked input folder',
                                             mustexist=True, **opts)
            paths = [folder] if folder else []
        self.start(paths)

    def set_status(self, message, color):
        self.status.configure(text=message, fg=color)

    def start(self, paths):
        if not paths or self.busy:
            return
        self.busy = True
        candidates = []
        problems = []
        for path in dict.fromkeys(Path(p).absolute() for p in paths):
            pack = path.is_dir()
            if pack and path.name.lower() in ('raw', 'png', bbmedia.META) and (
                    path.parent / bbmedia.META / 'index.json').is_file():
                problems.append((path, f'You chose the "{path.name}" subfolder. To pack the whole archive, '
                                f'drop its parent folder "{path.parent.name}" {self.drop_target}.'))
                continue
            if not pack and (not path.is_file() or path.suffix.lower() not in bbmedia.TYPES):
                problems.append((path, bbmedia.INPUT_HINT))
                continue
            self.last_dir = path.parent
            try:
                out = bbmedia.destination(path) if pack else bbmedia.extracted(path)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                problems.append((path, str(exc)))
                continue
            candidates.append((path, pack, out.name))
        jobs = []
        if candidates:
            try:
                jobs = self.choose_output(candidates, problems)
            except (OSError, ValueError, tk.TclError) as exc:
                self.busy = False
                messagebox.showerror('Cannot use output folder', str(exc), parent=self.root)
                return
            if jobs is None:
                # Cancel keeps the previous result available for repacking.
                self.busy = False
                return
        self.output = None
        self.report_rows = []
        self.show_actions()
        if not jobs:
            self.finish([], problems, {})
            return
        self.hint.configure(text='Please wait. BlazTools will show the result here.')
        self.set_status('Working…', BLUE)
        threading.Thread(target=self.work, args=(jobs, problems), daemon=False).start()

    def choose_output(self, candidates, problems):
        modes = {pack for _, pack, _ in candidates}
        mode = 'Pack' if modes == {True} else 'Unpack' if modes == {False} else 'Batch'
        first, packing, filename = candidates[0]
        default = first.parent / 'ready_for_game' if packing else first.parent
        initial = self.save_dirs.get(mode, default)
        if not initial.is_dir():
            initial = first.parent
        target = filename if len(candidates) == 1 else f'{len(candidates)} items'
        chosen = filedialog.askdirectory(parent=self.root, mustexist=True,
                    title=f'{mode} - Choose output folder for {target}', initialdir=str(initial))
        if not chosen:
            return None
        folder = Path(chosen).resolve()
        self.save_dirs[mode] = folder
        inputs = {path.resolve() for path, _, _ in candidates}
        outputs = {}
        for path, pack, name in candidates:
            outputs.setdefault(folder / name, []).append((path, pack))
        jobs = []
        existing = []
        for out, sources in outputs.items():
            if len(sources) > 1:
                for path, _ in sources:
                    problems.append((path, f'Several inputs would create {out.name}. '
                                           'Process them separately in different output folders.'))
                continue
            path, pack = sources[0]
            if out.resolve() in inputs or out.is_symlink() or getattr(out, 'is_junction', lambda: False)():
                problems.append((path, f'{out} overlaps an input or link. Choose another output folder.'))
                continue
            if pack and folder.is_relative_to(path.resolve()):
                problems.append((path, 'Save the packed file outside the unpacked input folder.'))
                continue
            if out.exists():
                if out.is_dir() == pack:
                    problems.append((path, f'Cannot write {out}. A file or folder has the same name.'))
                    continue
                existing.append(out)
            jobs.append((path, pack, out))
        if existing:
            if len(existing) == 1:
                prompt = f'"{existing[0].name}" already exists in the output folder.'
            else:
                prompt = f'{len(existing)} outputs already exist in the chosen folder.'
            if not messagebox.askyesno('Replace existing files?',
                    prompt + '\n\nReplace existing files? This can overwrite previous changes. '
                    'Choose No to cancel the entire batch.', default='no', parent=self.root):
                return None
        return jobs

    def work(self, jobs, problems):
        done, warnings = [], {}
        for i, (path, pack, out) in enumerate(jobs, 1):
            verb = 'Packing' if pack else 'Unpacking'
            self.events.put(('status', f'{verb}…  {i} of {len(jobs)}'))
            try:
                report, result = convert(path, pack, lambda text: self.events.put(('status', text)), out.parent)
                if 'could not read it all the way' in report:
                    warnings[out] = f'Incomplete scripts cannot be packed safely.\n{report}'
                done.append((out, pack, result))
            except Exception as exc:
                problems.append((path, str(exc)))
        self.events.put(('done', (done, problems, warnings)))

    def poll(self):
        while not self.events.empty():
            event, value = self.events.get_nowait()
            if event == 'drop':
                if not self.busy:
                    self.start(value)
            elif event == 'status':
                self.set_status(value, BLUE)
            else:
                self.finish(*value)
        self.root.after(80, self.poll)

    def finish(self, done, problems, warnings):
        self.busy = False
        self.palettes = [out for out, _, _ in done if
                         out.name.lower().endswith(('.cfpl_files', '.hpl_files', '.cfpl', '.hpl'))]
        if problems or warnings or len(done) > 1:
            self.report_rows = rows_for(done, problems, warnings)
            if problems or warnings:
                self.set_status('Could not finish' if not done else 'Finished with warnings',
                                RED if problems else AMBER)
                self.hint.configure(text='View the report for the affected files and details.')
            else:
                self.set_status(f'Completed {len(done)} items', GREEN)
                self.hint.configure(text='View the report to find or open an output folder.')
            self.link.configure(text='View report', image='')
            self.show_actions(self.link, self.reset)
            if problems or warnings:
                self.open_result()
        elif done:
            out, pack, result = done[0]
            self.output = out.parent if pack else out
            self.link.configure(text='  Open folder', image=self.icons[0])
            if pack:
                self.set_status('Packed ' + self.fit_name(out.name, 305), GREEN)
                self.hint.configure(text=f'Saved in {self.display_folder(out.parent)}\n'
                                         f'You can drop another file or folder {self.drop_target}.')
                self.show_actions(self.link, self.reset)
            else:
                self.set_status('Unpacked ' + self.fit_name(out.name, 280), GREEN)
                summary = 'The script files are in the selected output folder.'
                if result is not None:
                    count, images = result
                    summary = f'{count} file{"s" if count != 1 else ""} extracted'
                    if images:
                        summary += f' and {images} PNG{"s" if images != 1 else ""} exported'
                    summary += '.'
                self.hint.configure(text=summary + '\nChoose "Pack this folder" to save a rebuilt copy.')
                self.show_actions(self.link, self.repack, self.reset)
        else:
            self.home()
            self.set_status('Canceled. No files changed.', BLUE)

    def open_result(self, event=None):
        if self.report_rows:
            if self.report_window and self.report_window.winfo_exists():
                self.report_window.lift()
                return
            self.report_window = BatchReport(self.root, self.report_rows, self.px)
        elif self.output:
            try:
                os.startfile(self.output)
            except OSError as exc:
                messagebox.showerror('Cannot open folder', str(exc), parent=self.root)

    def close(self):
        if self.busy:
            self.set_status('Please wait for the current task to finish.', BLUE)
        else:
            self.root.destroy()


def run(paths):
    ct.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    app = Window(root)
    if paths:
        root.after(120, app.start, paths)
    root.mainloop()
