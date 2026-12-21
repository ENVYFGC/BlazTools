import ctypes as ct
from ctypes import wintypes as wt


def enable_drop(root, receive):
    shell = ct.windll.shell32
    controls = ct.windll.comctl32
    hwnd = wt.HWND(int(root.frame(), 0))
    proto = ct.WINFUNCTYPE(ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                           ct.c_size_t, ct.c_size_t)
    query = shell.DragQueryFileW
    query.argtypes = (wt.HANDLE, wt.UINT, wt.LPWSTR, wt.UINT)
    query.restype = wt.UINT
    controls.DefSubclassProc.restype = ct.c_ssize_t
    controls.DefSubclassProc.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    controls.SetWindowSubclass.argtypes = (wt.HWND, proto, ct.c_size_t, ct.c_size_t)
    controls.RemoveWindowSubclass.argtypes = (wt.HWND, proto, ct.c_size_t)

    @proto
    def handler(window, msg, wp, lp, subclass_id, data):
        if msg == 0x0233:  # WM_DROPFILES
            paths = []
            try:
                for i in range(query(wp, 0xFFFFFFFF, None, 0)):
                    buf = ct.create_unicode_buffer(query(wp, i, None, 0) + 1)
                    query(wp, i, buf, len(buf))
                    paths.append(buf.value)
            finally:
                shell.DragFinish(wt.HANDLE(wp))
            receive(paths)
            return 0
        if msg == 0x0082:  # WM_NCDESTROY
            controls.RemoveWindowSubclass(window, handler, subclass_id)
        return controls.DefSubclassProc(window, msg, wp, lp)

    if controls.SetWindowSubclass(hwnd, handler, 1, 0):
        root.drop_handler = handler  # Windows retains only the callback pointer.
        shell.DragAcceptFiles(hwnd, True)
        return True
    return False
