from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import bbimage
import bbpreview
from batch_report import work_area
from filedrop import enable_drop


class PalettePreview(tk.Toplevel):
    def __init__(self, app, paths):
        super().__init__(app.root)
        self.withdraw()
        self.app = app
        self.title('BlazTools - Palette preview')
        self.transient(app.root)
        self.configure(bd=0)
        self.bind('<Escape>', lambda e: self.destroy())
        self.bind('<Control-o>', lambda e: app.preview_files())
        self.bind('<Control-s>', lambda e: self.save())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        px = app.px
        bar = tk.Frame(self, bd=0)
        bar.grid(row=0, column=0, sticky='ew', padx=px(9), pady=px(8))
        bar.grid_columnconfigure(1, weight=1)
        tk.Label(bar, text='Palette', bd=0).grid(row=0, column=0, padx=(0,px(6)))
        self.files = ttk.Combobox(bar, state='readonly', width=10)
        self.files.grid(row=0, column=1, sticky='ew')
        self.files.bind('<<ComboboxSelected>>', self.load)
        tk.Button(bar, text='Open...', command=app.preview_files).grid(row=0, column=2, padx=px(6))
        self.view = ttk.Combobox(bar, state='readonly', width=14)
        self.view.grid(row=0, column=3, sticky='ew')
        self.view.bind('<<ComboboxSelected>>', self.refresh)
        self.canvas = tk.Canvas(self, bg='#0e1025', relief='sunken', bd=2)
        self.canvas.grid(row=1, column=0, sticky='nsew', padx=px(9))
        self.canvas.bind('<Configure>', self.resize)
        self.timer = None
        self.image = None
        footer = tk.Frame(self, bd=0)
        footer.grid(row=2, column=0, sticky='ew', padx=px(9), pady=px(8))
        footer.columnconfigure(0, weight=1)
        self.status = tk.Label(footer, anchor='w', bd=0, text='')
        self.status.grid(row=0, column=0, sticky='ew')
        templates = tk.Menubutton(footer, text='Templates', relief='raised', indicatoron=True)
        menu = tk.Menu(templates, tearoff=False)
        menu.add_command(label='Community images folder...', command=self.templates)
        menu.add_command(label='PalMod img2020.dat...', command=self.palmod)
        templates.configure(menu=menu)
        templates.grid(row=0, column=1)
        self.save_button = tk.Button(footer, text='Save PNG...', command=self.save)
        self.save_button.grid(row=0, column=2, padx=px(6))
        self.save_all = tk.Button(footer, text='Save all...', command=self.save_batch)
        self.save_all.grid(row=0, column=3, padx=(0,px(6)))
        tk.Button(footer, text='Close', width=8, command=self.destroy).grid(row=0, column=4)

        self.wide = False
        self.fit_window()
        self.deiconify()
        self.update_idletasks()
        enable_drop(self, lambda items: self.after_idle(self.set_files, items))
        self.set_files(paths)

    def fit_window(self):
        app = self.app
        px = app.px
        left, top, right, bottom = work_area(app.root)
        h = min(px(450 if self.wide else 670), bottom-top-px(80))
        w = min(px(1120 if self.wide else 728), right-left-px(32))
        x = max(left+8, min(right-w-12, app.root.winfo_rootx() + (app.root.winfo_width()-w)//2))
        y = max(top+px(36), min(bottom-h-15, app.root.winfo_rooty() + (app.root.winfo_height()-h)//2))
        self.minsize(min(w,px(460)), min(h,px(340)))
        self.geometry(f'{w}x{h}+{x}+{y}')

    def set_files(self, paths):
        self.paths = [Path(p) for p in paths]
        if len(paths) > 1 and all(p.name.lower().endswith(('.cfpl', '.cfpl_files')) for p in self.paths):
            self.save_all.grid()
        else:
            self.save_all.grid_remove()
        self.files.configure(values=[p.name.removesuffix('_files') for p in self.paths])
        self.files.current(0)
        self.load()
        self.lift()

    def load(self, event=None):
        self.colors = []
        self.view.set('')
        self.view.configure(values=())
        try:
            self.name, self.character, self.colors = bbpreview.read_palette(self.paths[self.files.current()])
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.error(str(exc))
            return
        views = ['Base colors']
        if self.character is not None:
            views = ['Community', 'PalMod', 'Base colors'] + [f'Effect {i:02d}' for i in range(1,8)]
        self.view.configure(values=views)
        self.view.current(views.index(self.app.layout) if self.app.layout in views else 0)
        self.refresh()

    def templates(self):
        folder = filedialog.askdirectory(parent=self, mustexist=True,
                       title='Choose the images folder with 00.bmp through 23.bmp')
        if folder:
            self.app.templates = Path(folder)
            if self.colors and self.character is not None:
                self.view.current(0)
                self.refresh()

    def palmod(self):
        chosen = filedialog.askopenfilename(parent=self, title='Choose PalMod image data',
                     filetypes=[('PalMod image data', 'img2020.dat'), ('DAT files', '*.dat')])
        if chosen:
            self.app.palmod = Path(chosen)
            if self.colors and self.character is not None:
                self.view.current(1)
                self.refresh()

    def render_sheet(self, character, colors):
        if self.view.get() == 'PalMod':
            return bbpreview.palmod_sheet(self.app.palmod, character, colors)
        return bbpreview.character_sheet(self.app.templates, character, colors)

    def error(self, text):
        self.image = None
        self.save_button.configure(state='disabled')
        self.status.configure(text='Preview unavailable')
        self.canvas.delete('all')
        self.canvas.create_text(self.canvas.winfo_width()//2, self.canvas.winfo_height()//2,
                                text=text, fill='white', justify='center', width=self.app.px(360))

    def refresh(self, event=None):
        if not self.colors:
            return
        view = self.view.get()
        self.sheet = view in ('Community', 'PalMod')
        self.save_all.configure(state='normal' if self.sheet else 'disabled')
        self.canvas.configure(bg='black' if view == 'PalMod' else '#0e1025')
        if self.sheet:
            try:
                self.image = self.render_sheet(self.character, self.colors[0])
            except (ValueError, OSError) as exc:
                self.error(f'{exc}\n\nUse Templates to locate the {view} files\nor select Base colors above.')
                return
            self.app.layout = view
            names = bbpreview.CHARACTERS
            title = names[self.character] if self.character < len(names) else self.name
            self.status.configure(text=f'{title}    {self.image.width} x {self.image.height}')
        else:
            index = max(0, self.view.current()-2)
            self.image = bbimage.indexed_grid(self.colors[index])
            self.status.configure(text='16 x 16    Indexed PNG')
        wide = self.image.width > 2*self.image.height
        if wide != self.wide:
            self.wide = wide
            self.fit_window()
            self.update_idletasks()
        self.save_button.configure(state='normal')
        self.draw()

    def resize(self, event):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = self.after(60, self.draw)

    def draw(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer = None
        if self.image is None:
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        scale = min((w-8)/self.image.width, (h-8)/self.image.height)
        if scale <= 0:
            return
        size = tuple(round(v*scale) for v in self.image.size)
        mode = Image.Resampling.LANCZOS if self.sheet else Image.Resampling.NEAREST
        self.photo = ImageTk.PhotoImage(self.image.convert('RGBA').resize(size, mode))
        self.canvas.delete('all')
        self.canvas.create_image(w//2, h//2, image=self.photo)

    def save_batch(self):
        chosen = filedialog.askdirectory(parent=self, mustexist=True,
                                         title='Save all character previews in folder')
        if not chosen:
            return
        folder = Path(chosen)
        suffix = '_PalMod.png' if self.view.get() == 'PalMod' else '.png'
        targets = [folder/(Path(p.name.removesuffix('_files')).stem + suffix) for p in self.paths]
        if len(set(targets)) != len(targets):
            messagebox.showerror('Duplicate filenames', 'Save palettes with the same name separately.', parent=self)
            return
        if any(path.exists() for path in targets) and not messagebox.askyesno(
                'Replace existing previews?', 'Replace matching PNG files in this folder?',
                default='no', parent=self):
            return
        try:
            self.configure(cursor='watch')
            for i, (path, target) in enumerate(zip(self.paths, targets), 1):
                self.status.configure(text=f'Saving {i} of {len(targets)}')
                self.update_idletasks()
                _, character, colors = bbpreview.read_palette(path)
                sheet = self.render_sheet(character, colors[0])
                bbpreview.save_png(sheet, target)
            self.status.configure(text=f'Saved {len(targets)} previews')
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.status.configure(text=f'Saved {i-1} previews')
            messagebox.showerror('Cannot save preview', f'{path.name}\n{exc}', parent=self)
        finally:
            self.configure(cursor='')

    def save(self):
        if self.image is None:
            return
        suffix = '' if self.view.get() == 'Community' else '_' + self.view.get().replace(' ', '')
        path = filedialog.asksaveasfilename(parent=self, title='Save palette preview',
                   initialfile=Path(self.name).stem + suffix + '.png', defaultextension='.png',
                   filetypes=[('PNG image', '*.png')])
        if path:
            try:
                if Path(path).suffix.lower() != '.png':
                    raise ValueError('Choose a .png filename.')
                bbpreview.save_png(self.image, Path(path))
            except (ValueError, OSError) as exc:
                messagebox.showerror('Cannot save preview', str(exc), parent=self)
