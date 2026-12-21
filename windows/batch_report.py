import ctypes as ct
from ctypes import wintypes
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import NamedTuple


class Row(NamedTuple):
    status: str
    path: Path
    detail: str = ''

    @property
    def folder(self):
        if self.status == 'Failed':
            return None
        return self.path.parent if self.status == 'Packed' else self.path


def rows_for(done, problems, warnings):
    rows = [Row('Failed', path, error) for path, error in problems]
    for out, pack, result in done:
        if out in warnings:
            rows.append(Row('Warning', out, warnings[out]))
        elif pack:
            rows.append(Row('Packed', out))
        else:
            rows.append(Row('Unpacked', out))
    return sorted(rows, key=lambda r: r.status not in ('Failed', 'Warning'))


def work_area(root):
    """Return the parent monitor's usable bounds."""
    class MonitorInfo(ct.Structure):
        _fields_ = [('size', wintypes.DWORD), ('bounds', wintypes.RECT),
                    ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    user = ct.windll.user32
    user.MonitorFromWindow.restype = wintypes.HANDLE
    handle = user.MonitorFromWindow(wintypes.HWND(int(root.frame(), 0)), 2)
    info = MonitorInfo()
    info.size = ct.sizeof(info)
    if handle and user.GetMonitorInfoW(wintypes.HANDLE(handle), ct.byref(info)):
        rect = info.work
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class BatchReport(tk.Toplevel):
    def __init__(self, root, rows, px):
        super().__init__(root)
        self.withdraw()
        self.title('BlazTools - Report')
        self.transient(root)
        self.configure(background=root.cget('background'), bd=0)
        self.rows = rows
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', self.dismiss)
        self.bind('<Return>', self.dismiss)
        self.bind('<KP_Enter>', self.dismiss)

        counts = []
        for word in ('Unpacked', 'Packed', 'Warning', 'Failed'):
            count = sum(row.status == word for row in rows)
            if count:
                label = 'warnings' if word == 'Warning' and count > 1 else word.lower()
                counts.append(f'{count:,} {label}')
        self.summary = ', '.join(counts)
        heading = tk.Label(self, anchor='w', text=self.summary, fg='black', bd=0,
                           justify='left', font=('Tahoma', -px(12)))
        heading.grid(row=0, column=0, sticky='ew', padx=px(10), pady=(px(6),px(5)))
        heading.bind('<Configure>', lambda e: heading.configure(wraplength=max(1, e.width-4)))

        view = tk.Frame(self, bd=2, relief='sunken')
        view.grid(row=1, column=0, sticky='nsew', padx=px(10))
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure('Report.Treeview', font=('Tahoma',-px(12)), rowheight=px(19))
        style.configure('Report.Treeview.Heading', font=('Tahoma',-px(12),'bold'))
        self.table = table = ttk.Treeview(view, columns=('status','name'), show='headings',
                                        selectmode='browse', height=1, style='Report.Treeview')
        table.heading('status', text='  Result', anchor='w')
        table.heading('name', text='  File or folder', anchor='w')
        table.column('status', width=px(100), minwidth=px(85), stretch=False)
        table.column('name', width=px(180), minwidth=px(110), stretch=True)
        scroll = tk.Scrollbar(view, orient='vertical', command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        table.grid(row=0, column=0, sticky='nsew')
        scroll.grid(row=0, column=1, sticky='ns')
        table.tag_configure('Failed', foreground='#a00000')
        table.tag_configure('Warning', foreground='#794c00')
        for i, row in enumerate(rows):
            table.insert('', 'end', iid=str(i), values=(row.status, row.path.name),
                         tags=(row.status,))

        pane = tk.Frame(self, bd=0)
        pane.grid(row=2, column=0, sticky='ew', padx=px(10), pady=(px(8),0))
        self.detail = tk.Text(pane, wrap='word', width=1, height=3, bd=2, relief='sunken',
                              font=('Tahoma',-px(12)), bg='white', padx=px(4), pady=px(3),
                              cursor='arrow', selectbackground='#000080', selectforeground='white')
        detail_scroll = tk.Scrollbar(pane, command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side='right',fill='y')
        self.detail.pack(side='left',fill='both',expand=True)

        footer = tk.Frame(self, bd=0)
        footer.grid(row=3, column=0, sticky='ew', padx=px(10), pady=px(10))
        self.copy = tk.Button(footer, text='Copy report', command=self.copy_report)
        self.open = tk.Button(footer, text='Open folder', command=self.open_folder)
        self.ok = tk.Button(footer, text='OK', command=self.destroy, default='active', width=9)
        self.ok.pack(side='right')
        self.copy.pack(side='left')
        self.open.pack(side='left', padx=px(6))
        table.bind('<<TreeviewSelect>>', self.selected)
        table.bind('<Double-Button-1>', self.open_folder)
        table.focus('0')
        table.selection_set('0')
        self.selected()

        left, top, right, bottom = work_area(root)
        max_w = max(1, right-left-px(40))
        max_h = max(1, bottom-top-px(86))
        width = min(max_w, px(540))
        height = min(max_h, px(180+19*min(len(rows),10)))
        self.minsize(min(width, px(380)), min(height, px(230)))
        x = max(left+px(8), min(right-width-px(12), root.winfo_rootx()+(root.winfo_width()-width)//2))
        y = max(top+px(36), min(bottom-height-px(15), root.winfo_rooty()+(root.winfo_height()-height)//2))
        self.geometry(f'{width}x{height}+{x}+{y}')
        self.deiconify()
        self.grab_set()
        self.after_idle(table.focus_set)

    def dismiss(self, event):
        self.destroy()
        return 'break'

    def current(self):
        selected = self.table.selection()
        return self.rows[int(selected[0])] if selected else None

    def selected(self, event=None):
        item = self.current()
        if item:
            text = f'{item.detail}\n{item.path}' if item.detail else str(item.path)
            self.set_detail(text)
        self.open.configure(state='normal' if item and item.folder else 'disabled')

    def set_detail(self, text):
        self.detail.configure(state='normal')
        self.detail.delete('1.0', 'end')
        self.detail.insert('1.0', text)
        self.detail.yview_moveto(0)
        self.detail.configure(state='disabled')

    def open_folder(self, event=None):
        item = self.current()
        if item and item.folder:
            try:
                os.startfile(item.folder)
            except OSError as exc:
                self.set_detail(f'Could not open folder. {exc}\n{item.path}')

    def copy_report(self):
        report = [self.summary, '']
        for item in self.rows:
            report.append(f'{item.status}\t{item.path}')
            if item.detail:
                report.append(item.detail)
        try:
            self.clipboard_clear()
            self.clipboard_append('\n'.join(report))
        except tk.TclError:
            self.set_detail('Clipboard busy. Try copying the report again.')
            return
        self.copy.configure(text='Copied')
        self.after(1200, lambda: self.copy.configure(text='Copy report'))
