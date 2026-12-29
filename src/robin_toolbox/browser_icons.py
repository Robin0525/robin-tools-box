"""Read an EXE's real Windows icon, with no network or extra dependencies."""
import ctypes as c
from ctypes import wintypes as w
import struct
import zlib
import tkinter as tk


def executable_icon(master, path, size=32):
    if not path:
        return None
    try:
        shell, user, gdi = c.WinDLL('shell32'), c.WinDLL('user32'), c.WinDLL('gdi32')
        shell.ExtractIconExW.argtypes = [w.LPCWSTR, c.c_int, c.POINTER(w.HICON), c.POINTER(w.HICON), w.UINT]
        shell.ExtractIconExW.restype = w.UINT
        user.DestroyIcon.argtypes = [w.HICON]
        user.DrawIconEx.argtypes = [w.HDC, c.c_int, c.c_int, w.HICON, c.c_int, c.c_int, w.UINT, w.HBRUSH, w.UINT]
        gdi.CreateCompatibleDC.argtypes = [w.HDC]; gdi.CreateCompatibleDC.restype = w.HDC
        gdi.DeleteDC.argtypes = [w.HDC]
        gdi.SelectObject.argtypes = [w.HDC, w.HANDLE]; gdi.SelectObject.restype = w.HANDLE
        gdi.DeleteObject.argtypes = [w.HANDLE]
        gdi.CreateDIBSection.argtypes = [w.HDC, c.c_void_p, w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD]
        gdi.CreateDIBSection.restype = w.HBITMAP
        icon = w.HICON()
        if not shell.ExtractIconExW(str(path), 0, c.byref(icon), None, 1):
            return None
        dc, bitmap, old = None, None, None
        try:
            dc = gdi.CreateCompatibleDC(None)
            header = c.create_string_buffer(struct.pack('<IiiHHIIiiII', 40, size, -size, 1, 32, 0, 0, 0, 0, 0, 0))
            pixels = c.c_void_p()
            bitmap = gdi.CreateDIBSection(dc, header, 0, c.byref(pixels), None, 0)
            if not bitmap:
                return None
            old = gdi.SelectObject(dc, bitmap)
            # Opaque dock background also handles legacy icons with no alpha channel.
            background = bytes((39, 29, 21, 255)) * size * size
            c.memmove(pixels, background, len(background))
            if not user.DrawIconEx(dc, 0, 0, icon, size, size, 0, None, 3):
                return None
            raw = c.string_at(pixels, size * size * 4)
            rows = bytearray()
            for y in range(size):
                rows.append(0)
                for x in range(size):
                    b, g, r, _ = raw[(y * size + x) * 4:(y * size + x + 1) * 4]
                    rows.extend((r, g, b))
            def chunk(name, data):
                return struct.pack('!I', len(data)) + name + data + struct.pack('!I', zlib.crc32(name + data) & 0xffffffff)
            png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', size, size, 8, 2, 0, 0, 0))
            png += chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')
            return tk.PhotoImage(master=master, data=png)
        finally:
            if old: gdi.SelectObject(dc, old)
            if bitmap: gdi.DeleteObject(bitmap)
            if dc: gdi.DeleteDC(dc)
            user.DestroyIcon(icon)
    except (AttributeError, OSError, tk.TclError):
        return None
