#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 OE4JHW
"""Ultrabeam and SteppIR antenna control for macOS, Linux and Windows.

Ultrabeam: old controller (RS-232) and RCU-06 (USB or DATA IN). SteppIR: SDA 100 and
SDA 2000 (Data Out port), see "Transceiver interface operation" by SteppIR.

Two modes for Ultrabeam:
  native  Ultrabeam protocol at 19200 baud: frequency, direction, retract and
          feedback. DTR (pin 4) switches the controller to this protocol.
          The old controller (firmware 1.32) sends a 10 byte status.
          Tried automatically when connecting.
  cat     Fallback: the app acts as a Kenwood/K3 radio (19200 8N2).
          Frequency only, no feedback.
Can follow the radio through a Hamlib NET rigctl server (read only).
Messages go to the page as "@key|value" and are translated there.
Python standard library only. Start: python3 ultrabeam.py [--no-browser]
"""
import collections, glob, json, os, select, shutil, signal, socket, struct, subprocess
import sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
if WINDOWS:
    import ctypes, winreg
    from ctypes import wintypes
else:
    import fcntl, termios

HTTP_PORT = 8573
RANGES = {"20": (13900, 54000), "40": (6900, 54000), "80": (3400, 54000)}      # kHz
CONF = os.path.expanduser("~/.ultrabeam.json")
DEMO = "Demo"
URL = "http://127.0.0.1:%d/" % HTTP_PORT
# Versuche fuer das Ultrabeam-Protokoll: Name, 2 Stoppbits, RTS, Pause je Byte.
# DTR bleibt immer an, denn damit schaltet der Controller um.
VARIANTS = [["8N2, RTS on", True, True, 0], ["8N1, RTS on", False, True, 0],
            ["8N2, RTS on, 5 ms/byte", True, True, 0.005],
            ["8N2, RTS off", True, False, 0]]

STX, ETX, DLE = 0xF5, 0xFA, 0xF6


# ---------- Ultrabeam-Protokoll ----------
def checksum(data):
    c = 0x55
    for b in data:
        c = ((c ^ b) + 1) & 0xFF
    return c


def pack(seq, com, dat=b""):
    body = bytes([seq, com]) + bytes(dat)
    body += bytes([checksum(body)])
    out = bytearray([STX])
    for b in body:
        out += bytes([DLE, b & 0x7F]) if b in (STX, ETX, DLE) else bytes([b])
    return bytes(out + bytes([ETX]))


class Decoder:
    """Liefert (seq, com, daten) fuer jedes gueltige Paket."""
    def __init__(self):
        self.buf, self.esc = None, False

    def feed(self, data):
        res = []
        for b in data:
            if b == STX:
                self.buf, self.esc = bytearray(), False
            elif self.buf is None:
                continue
            elif b == ETX:
                p, self.buf = bytes(self.buf), None
                if len(p) >= 3 and checksum(p[:-1]) == p[-1]:
                    res.append((p[0], p[1], p[2:-1]))
            elif b == DLE:
                self.esc = True
            else:
                self.buf.append(b | 0x80 if self.esc else b)
                self.esc = False
                if len(self.buf) > 200:
                    self.buf = None
        return res


# ---------- SteppIR ----------
# Status: "?A<CR>", Antwort und Befehl haben 11 Byte:
# @ A 0 Fh Fm Fl ac dir cmd 0 <CR>, Frequenz in 10 Hz, hoechstes Byte zuerst
SIR_DIR = (0x00, 0x40, 0x80, 0x20)           # normal, 180 Grad, bidirektional, 3/4 Lambda
SIR_BAUD = (19200, 9600, 4800, 2400, 1200)


def sir_set(khz, direction, cmd):
    """cmd: 1 = einstellen, R = Fernsteuerung ein (nach S noetig), S = einfahren"""
    return b"@A\0" + (khz * 100).to_bytes(3, "big") + bytes([0, SIR_DIR[direction]]) + cmd + b"0\r"


def sir_frames(buf):
    """Vollstaendige Statusantworten und unverarbeiteter Rest"""
    res = []
    while True:
        i = buf.find(b"@A\0")
        if i < 0:
            return res, buf[-2:]
        buf = buf[i:]
        if len(buf) < 11:
            return res, buf
        if buf[10] == 0x0D:
            res.append(buf[:11])
            buf = buf[11:]
        else:
            buf = buf[1:]


# ---------- Kenwood/K3 ----------
def cat_fa(khz):
    return b"FA%011d;" % (khz * 1000)


def cat_if(khz):
    # K3-Format, 38 Zeichen
    return b"IF%011d     +000000 00" % (khz * 1000) + b"0200000" + b"1 ;"


def cat_answer(cmd, khz):
    """Antwort auf eine Abfrage des Controllers. Ohne gewaehlte Frequenz wird
    keine genannt, damit die Antenne nicht ungewollt faehrt."""
    if cmd in (b"FA", b"FB", b"IF"):
        if khz is None:
            return None
        if cmd == b"IF":
            return cat_if(khz)
        return cat_fa(khz).replace(b"FA", cmd)
    return {b"ID": b"ID017;", b"AI": b"AI0;", b"FR": b"FR0;", b"FT": b"FT0;",
            b"MD": b"MD2;", b"PS": b"PS1;", b"TQ": b"TQ0;"}.get(cmd)


# ---------- Serielle Anschluesse ----------
# Alle haben: setup, lines, ready (wartet hoechstens 0,1 s), read, write, close
class PosixPort:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, termios.TIOCEXCL)
        except OSError:
            pass

    def setup(self, stop2, dtr, rts, baud=19200):
        """8N1 oder 8N2. False, wenn DTR/RTS nicht gehen."""
        try:
            a = termios.tcgetattr(self.fd)
            a[0] = a[1] = a[3] = 0
            a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            if stop2:
                a[2] |= termios.CSTOPB
            a[4] = a[5] = getattr(termios, "B%d" % baud)
            a[6][termios.VMIN], a[6][termios.VTIME] = 0, 0
            termios.tcsetattr(self.fd, termios.TCSANOW, a)
        except termios.error as e:
            raise OSError(*e.args)
        try:
            for bit, on in ((termios.TIOCM_DTR, dtr), (termios.TIOCM_RTS, rts)):
                fcntl.ioctl(self.fd, termios.TIOCMBIS if on else termios.TIOCMBIC,
                            struct.pack("i", bit))
        except OSError:
            return False
        return True

    def lines(self):
        """CTS, DSR, DCD oder None"""
        try:
            v = struct.unpack("i", fcntl.ioctl(self.fd, termios.TIOCMGET, struct.pack("i", 0)))[0]
        except OSError:
            return None
        return [bool(v & b) for b in (termios.TIOCM_CTS, termios.TIOCM_DSR, termios.TIOCM_CD)]

    def ready(self):
        return bool(select.select([self.fd], [], [], 0.1)[0])

    def read(self):
        try:
            data = os.read(self.fd, 512)
        except BlockingIOError:
            return b""
        if not data:
            raise OSError("@gone")
        return data

    def write(self, data):
        try:
            return os.write(self.fd, data)
        except BlockingIOError:
            return 0

    def close(self):
        os.close(self.fd)


if WINDOWS:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]

    class DCB(ctypes.Structure):
        _fields_ = [("DCBlength", wintypes.DWORD), ("BaudRate", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("wReserved", wintypes.WORD),
                    ("XonLim", wintypes.WORD), ("XoffLim", wintypes.WORD),
                    ("ByteSize", ctypes.c_ubyte), ("Parity", ctypes.c_ubyte),
                    ("StopBits", ctypes.c_ubyte), ("chars", ctypes.c_ubyte * 5),
                    ("wReserved1", wintypes.WORD)]

    class ComStat(ctypes.Structure):
        _fields_ = [("flags", wintypes.DWORD), ("cbInQue", wintypes.DWORD),
                    ("cbOutQue", wintypes.DWORD)]

    class WinPort:
        def __init__(self, name):
            # Lesen und Schreiben, exklusiv, OPEN_EXISTING
            h = k32.CreateFileW("\\\\.\\" + name, 0xC0000000, 0, None, 3, 0, None)
            if h in (None, wintypes.HANDLE(-1).value):
                raise ctypes.WinError(ctypes.get_last_error())
            self.h = wintypes.HANDLE(h)
            # Lesen kehrt sofort zurueck, Schreiben wartet hoechstens 1 s
            self.call("SetCommTimeouts", (wintypes.DWORD * 5)(0xFFFFFFFF, 0, 0, 0, 1000))

        def call(self, name, *args):
            if not getattr(k32, name)(self.h, *args):
                raise ctypes.WinError(ctypes.get_last_error())

        def setup(self, stop2, dtr, rts, baud=19200):
            d = DCB()
            d.DCBlength = ctypes.sizeof(d)
            self.call("GetCommState", ctypes.byref(d))
            d.BaudRate, d.ByteSize, d.Parity, d.StopBits = baud, 8, 0, 2 if stop2 else 0
            d.flags = 1 | (0x10 if dtr else 0) | (0x1000 if rts else 0)    # fBinary, DTR, RTS
            self.call("SetCommState", ctypes.byref(d))
            return bool(k32.EscapeCommFunction(self.h, 5 if dtr else 6)
                        and k32.EscapeCommFunction(self.h, 3 if rts else 4))

        def lines(self):
            v = wintypes.DWORD()
            if not k32.GetCommModemStatus(self.h, ctypes.byref(v)):
                return None
            return [bool(v.value & b) for b in (0x10, 0x20, 0x80)]

        def ready(self):
            for _ in range(5):
                e, st = wintypes.DWORD(), ComStat()
                self.call("ClearCommError", ctypes.byref(e), ctypes.byref(st))
                if st.cbInQue:
                    return True
                time.sleep(0.02)
            return False

        def read(self):
            buf, n = ctypes.create_string_buffer(512), wintypes.DWORD()
            self.call("ReadFile", buf, 512, ctypes.byref(n), None)
            return buf.raw[:n.value]

        def write(self, data):
            n = wintypes.DWORD()
            self.call("WriteFile", bytes(data), len(data), ctypes.byref(n), None)
            return n.value

        def close(self):
            k32.CloseHandle(self.h)


# ---------- Verbindung ----------
class Link:
    def __init__(self):
        self.lock = threading.RLock()        # Zustand und Schreiben
        self.xact = threading.Lock()         # eine Anfrage zur Zeit
        self.dev = None
        self.gen = 0
        self.port = ""
        self.mode = "cat"
        self.verified = False                # natives Protokoll bestaetigt
        self.target = None
        self.status = None
        self.progress = None
        self.lost = 0
        self.error = ""
        self.seq = 0
        self.replies = collections.deque(maxlen=20)
        self.event = threading.Condition()
        self.log = collections.deque(maxlen=400)
        self.logn = 0
        self.raw = b""
        self.gap = 0                         # Pause zwischen den Bytes in s
        self.tset = 0
        self.busy = threading.Lock()
        self.connecting = False
        self.wanted = True                   # False nach "Trennen"
        self.kind = "ub"                     # ub = Ultrabeam, sir = SteppIR

    def note(self, kind, text):
        self.logn += 1
        self.log.append([self.logn, time.strftime("%H:%M:%S"), kind, text])

    def note_bytes(self, kind, data):
        txt = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
        self.note(kind, data.hex(" ").upper() + "   |" + txt + "|")

    def configure(self, stop2, dtr, rts=False, baud=19200):
        if not self.dev.setup(stop2, dtr, rts, baud):
            self.note("info", "@nolines")

    def note_lines(self):
        """Eingangsleitungen melden: zeigt, was am Stecker wirklich ankommt."""
        v = self.dev.lines()
        if v:
            self.note("info", "@lines|CTS %d, DSR %d, DCD %d" % tuple(v))

    def cable_test(self):
        """Bei gebruecktem Pin 2-3 kommt der gesendete Text zurueck."""
        if self.dev is None:
            raise ValueError("@notconn")
        if self.mode == "native":
            raise ValueError("@cablefine")
        self.raw = b""
        self.note("info", "@cabletest")
        self.write(b"UB-TEST;")
        time.sleep(0.6)
        ok = b"UB-TEST;" in self.raw
        self.note("info", "@cableyes" if ok else "@cableno")
        return ok

    def open(self, port):
        self.close()
        with self.lock:
            if port not in ports():
                raise ValueError("@portmissing|" + port)
            self.port, self.kind = port, settings()["ctl"]
            self.dev = Demo(self.kind) if port == DEMO else WinPort(port) if WINDOWS else PosixPort(port)
            try:
                if self.kind == "sir":
                    self.configure(False, False)
                else:
                    self.configure(True, True, True)
            except Exception:
                self.dev.close()
                self.dev = None
                raise
            self.mode, self.verified, self.error, self.lost = "cat", False, "", 0
            self.gap = 0
            self.gen += 1
            self.note("info", "@connected|%s" % port)
            threading.Thread(target=self.reader, args=(self.gen,), daemon=True).start()
            threading.Thread(target=self.poller, args=(self.gen,), daemon=True).start()

    def close(self):
        with self.lock:
            self.gen += 1
            if self.dev is not None:
                self.dev.close()
                self.dev = None
                self.note("info", "@closed")
            self.mode, self.verified = "cat", False
            self.target = self.status = self.progress = None

    def write(self, data, quiet=False):
        with self.lock:
            if self.dev is None:
                raise ValueError("@notconn")
            end = time.time() + 2
            rest = data
            while rest:
                n = self.dev.write(rest[:1] if self.gap else rest)
                rest = rest[n:]
                if n == 0 and time.time() > end:
                    raise ValueError("@portstuck")
                time.sleep(self.gap if n else 0.01)
            if not quiet:
                self.note_bytes("TX", data)

    def reader(self, gen):
        dec, cat, sir = Decoder(), b"", b""
        while True:
            with self.lock:
                if gen != self.gen:
                    return
                dev = self.dev
            try:
                if not dev.ready():
                    continue
                with self.lock:
                    if gen != self.gen:
                        return
                    data = dev.read()
                if not data:
                    continue
            except (OSError, ValueError) as e:
                with self.lock:
                    if gen == self.gen:
                        self.close()
                        self.error = "@lost|%s" % e
                        self.note("info", self.error)
                return
            self.raw = (self.raw + data)[-200:]
            if self.kind == "sir":
                frames, sir = sir_frames(sir + data)
                packets = [("sir", 0, f) for f in frames]
            else:
                packets = dec.feed(data)
            if packets:
                with self.event:
                    self.replies.extend(packets)
                    self.event.notify_all()
            if self.mode != "native":
                self.note_bytes("RX", data)
                if self.kind == "sir":
                    continue
                cat = (cat + data)[-200:]
                while b";" in cat:
                    cmd, cat = cat.split(b";", 1)
                    # Nur kurz nach einer Eingabe antworten, sonst wuerde eine
                    # am Controller gewaehlte Frequenz sofort ueberschrieben.
                    if time.time() - self.tset > 3:
                        continue
                    ans = cat_answer(cmd[-2:], self.target)
                    if ans:
                        try:
                            self.write(ans)
                        except (OSError, ValueError):
                            pass

    def request(self, com, dat=b"", timeouts=(1, 1), quiet=False):
        """Paket senden, auf die Antwort mit gleicher Nummer warten."""
        with self.xact:
            self.seq = (self.seq + 1) & 0x7F
            return self.ask(self.seq, pack(self.seq, com, dat), timeouts, quiet)

    def ask(self, tag, data, timeouts, quiet):
        for timeout in timeouts:
            with self.event:
                self.replies.clear()
            self.write(data, quiet)
            end = time.time() + timeout
            with self.event:
                while True:
                    for s, c, d in self.replies:
                        if s == tag:
                            if not quiet:
                                self.note("RX", "@reply|%d|%s" % (c, d.hex(" ").upper() or "-"))
                            return c, d
                    left = end - time.time()
                    if left <= 0:
                        break
                    self.event.wait(left)
        return None

    def slow(self):
        """Der RCU-06 braucht beim Speichern selten bis zu 30 s."""
        return (1, 1) if self.status["old"] else (1.5, 1.5, 6)

    def sir_send(self, khz, direction, cmd):
        with self.xact:
            self.write(sir_set(khz, direction, cmd))
            time.sleep(0.15)                 # mindestens 0,1 s zwischen zwei Befehlen

    def sir_status(self, quiet):
        with self.xact:
            r = self.ask("sir", b"?A\r", (1,), quiet)
            time.sleep(0.1)
        if not r:
            return False
        d, old = r[1], self.status
        khz = round(int.from_bytes(d[3:6], "big") / 100)
        direction = {0x40: 1, 0x80: 2, 0x20: 3}.get(d[7] & 0xE0, 0)
        if d[6] == 0xFF and old:             # Befehl in Arbeit, Werte noch nicht gueltig
            khz, direction = old["khz"], old["dir"]
        self.status = {"name": "SteppIR", "fw": d[8:10].decode("ascii", "replace"), "khz": khz,
                       "dir": direction, "moving": bool(d[6] & 0xFC or d[7] & 0x08),
                       "track": bool(d[7] & 0x04), "min": 0, "max": 0, "old": True}
        return True

    def read_status(self, quiet=True):
        if self.kind == "sir":
            return self.sir_status(quiet)
        r = self.request(1, quiet=quiet, timeouts=(1,))
        if not r or r[0] != 0 or len(r[1]) < 7:
            return False
        d = r[1] + bytes(12 - min(12, len(r[1])))     # der alte Controller meldet evtl. weniger
        old = len(r[1]) < 12
        self.status = {"name": "Ultrabeam" if old else "RCU-06", "fw": "%d.%02d" % (d[1], d[0]), "khz": d[3] | d[4] << 8,
                       "dir": d[6] & 15, "moving": d[9] != 0, "min": d[10], "max": d[11],
                       "old": old}
        return True

    def poller(self, gen):
        while True:
            time.sleep(0.7)
            if gen != self.gen:
                return
            if self.mode != "native" or not self.verified:
                continue
            try:
                ok = self.read_status()
                if gen != self.gen:
                    return
                self.lost = 0 if ok else self.lost + 1
                self.progress = None
                # Kommando 10 ist nur fuer den RCU-06 beschrieben
                if ok and self.status["moving"] and not self.status["old"]:
                    r = self.request(10, quiet=True, timeouts=(1,))
                    if r and r[0] == 0 and len(r[1]) >= 4:
                        self.progress = min(100, round((r[1][2] | r[1][3] << 8) * 100 / 60))
            except (OSError, ValueError):
                pass

    def probe(self, quick=False):
        """Nur Status lesen (Kommando 1), in mehreren Varianten."""
        if self.dev is None:
            raise ValueError("@notconn")
        if self.verified:
            return True
        if self.kind == "sir":
            return self.sir_probe(quick)
        best = load().get("variant")
        order = sorted(VARIANTS, key=lambda x: x[0] != best)
        for i, v in enumerate(order[:1] if quick else order):
            name, stop2, rts, gap = v
            if not quick:
                self.note("info", "@probe|%s" % name)
            with self.lock:
                self.configure(stop2, True, rts)
                self.gap = gap
            time.sleep(0.3 if i else 1.5)       # Zeit zum Umschalten des Protokolls
            if not quick:
                self.note_lines()
            for _ in range(1 if quick else 3):
                if self.read_status(quiet=quick):
                    self.verified, self.mode, self.lost = True, "native", 0
                    save(variant=name)
                    self.note("info", "@found|" + self.status["fw"])
                    return True
        self.gap = 0
        with self.lock:
            self.configure(True, False)
        if not quick:
            self.note("info", "@nofound")
        return False

    def sir_probe(self, quick):
        """Baudrate suchen. DTR und RTS bleiben aus, SteppIR braucht nur Pin 2, 3 und 5."""
        best = load().get("sirbaud")
        order = sorted(SIR_BAUD, key=lambda x: x != best)
        for baud in order[:1] if quick else order:
            if not quick:
                self.note("info", "@sirprobe|%d" % baud)
            with self.lock:
                self.configure(False, False, False, baud)
            time.sleep(0.2)
            for _ in range(1 if quick else 2):
                if self.read_status(quiet=quick):
                    self.verified, self.mode, self.lost = True, "native", 0
                    save(sirbaud=baud)
                    self.note("info", "@found|" + self.status["fw"])
                    return True
        if not quick:
            self.note("info", "@sirnone")
        return False

    def connect(self, port):
        """Oeffnen und Protokoll suchen, von Hand oder automatisch."""
        if not self.busy.acquire(blocking=False):
            raise ValueError("@isconnecting")
        try:
            self.connecting = True
            self.open(port)
            return self.probe()
        finally:
            self.connecting = False
            self.busy.release()

    def auto(self):
        """Automatisch verbinden: beim Start und wenn der Adapter wiederkommt."""
        later = 0
        while True:
            time.sleep(1)
            c = settings()
            if not c["auto"] or not self.wanted or not c["port"] or time.time() < later:
                continue
            try:
                if self.dev is None:
                    if c["port"] in ports():
                        self.connect(c["port"])
                        later = time.time() + 5
                elif self.mode == "cat" and self.target is None and self.busy.acquire(blocking=False):
                    # Controller war beim Verbinden wohl noch aus
                    try:
                        self.probe(quick=True)
                    finally:
                        self.busy.release()
                    later = time.time() + 5
            except (OSError, ValueError, TypeError, AttributeError) as e:
                self.note("info", "@autofail|%s" % e)
                later = time.time() + 10

    def set_freq(self, khz, direction=None):
        if self.dev is None:
            raise ValueError("@notconn")
        khz = int(khz)
        lo, hi = limits()
        if not lo <= khz <= hi:
            raise ValueError("@range|%.1f|%.1f" % (lo / 1000, hi / 1000))
        if self.mode == "native":
            if direction is None:
                direction = self.status["dir"]
            direction = int(direction)
            if direction not in directions():
                if "dir" in self.status and direction == self.status["dir"]:
                    direction = 0            # am Controller anders gewaehlt
                else:
                    raise ValueError("@badset")
            if self.kind == "sir":
                self.sir_freq(khz, direction)
            else:
                self.check(self.request(3, struct.pack("<HB", khz, direction), self.slow()))
                self.read_status()
        elif self.kind == "sir":
            raise ValueError("@noanswer")
        else:
            if direction is not None:
                raise ValueError("@needreply")
            self.write(cat_fa(khz) + cat_if(khz))
            self.tset = time.time()
        self.target = khz

    def sir_freq(self, khz, direction):
        if not self.status["track"]:
            self.sir_send(0, direction, b"R")
        self.sir_send(khz, direction, b"1")
        seen = False
        for _ in range(8):                   # Status folgt bis zu 1 s spaeter
            time.sleep(0.25)
            if self.read_status():
                seen = True
                if abs(self.status["khz"] - khz) <= 5 and self.status["dir"] == direction:
                    return
        raise ValueError("@sirrefused" if seen else "@noanswer")

    def retract(self):
        if self.mode != "native" or not self.verified:
            raise ValueError("@needreply")
        if self.kind == "sir":
            self.sir_send(0, self.status["dir"], b"S")
        else:
            self.check(self.request(2, timeouts=self.slow()))
        self.target = None
        self.read_status()

    @staticmethod
    def check(r):
        if r is None:
            raise ValueError("@noanswer")
        if r[0]:
            raise ValueError({1: "@badcmd", 2: "@refused"}
                             .get(r[0], "@ctlerr"))

    def state(self, since):
        return {"connected": self.dev is not None, "port": self.port, "mode": self.mode,
                "target": self.target, "status": self.status, "progress": self.progress,
                "lost": self.lost >= 3, "error": self.error, "ports": ports(),
                "connecting": self.connecting, "quit": "--child" not in sys.argv, "conf": settings(), "rig": rig.state(),
                "log": [e for e in list(self.log) if e[0] > since]}


# ---------- Demo: einfacher simulierter Controller ----------
class Demo:
    mute = False                             # fuer Tests: Controller ausgeschaltet

    def __init__(self, kind="ub"):
        self.kind, self.buf, self.track = kind, b"", True
        self.khz, self.dir, self.t0 = 14200, 0, 0
        self.dec, self.out = Decoder(), b""

    def setup(self, stop2, dtr, rts, baud=19200):
        return True

    def lines(self):
        return None

    def ready(self):
        if not self.out:
            time.sleep(0.05)
        return bool(self.out)

    def read(self):
        data, self.out = self.out, b""
        return data

    def close(self):
        pass

    def steppir(self, data):
        self.buf = (self.buf + data)[-50:]
        if self.buf.endswith(b"?A\r"):
            self.buf = b""
            ac = 0x3D if time.time() - self.t0 < 4 else 1
            self.out += (b"@A\0" + (self.khz * 100).to_bytes(3, "big")
                         + bytes([ac, SIR_DIR[self.dir] | (4 if self.track else 0)]) + b"05\r")
        for f in sir_frames(self.buf)[0]:
            self.buf, cmd, self.t0 = b"", f[8:9], time.time()
            if cmd == b"S":
                self.khz, self.track = 0, False
            elif cmd == b"R":
                self.track = True
            elif cmd == b"1" and self.track:
                self.khz = int.from_bytes(f[3:6], "big") // 100
                self.dir = SIR_DIR.index(f[7])

    def write(self, data):
        if self.kind == "sir":
            if not self.mute:
                self.steppir(data)
            return len(data)
        for seq, com, d in [] if self.mute else self.dec.feed(data):
            t = time.time() - self.t0
            res, out = 0, b""
            if com == 1:
                out = struct.pack("<BBBHBBBBB", 32, 1, 0, self.khz, 0, self.dir,
                                  0, 0x13, 7 if t < 4 else 0)
            elif com == 2:
                self.khz, self.t0 = 0, time.time()
            elif com == 3 and len(d) in (2, 3):
                f = d[0] | d[1] << 8
                if 6900 <= f <= 54000:
                    self.khz, self.t0 = f, time.time()
                    if len(d) == 3:
                        self.dir = d[2]
                else:
                    res = 2
            else:
                res = 1
            self.out += pack(seq, res, out)
        return len(data)


# ---------- Hilfen ----------
def ports():
    p = []
    if WINDOWS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as k:
                p = [winreg.EnumValue(k, i)[1] for i in range(winreg.QueryInfoKey(k)[1])]
        except OSError:
            pass                             # kein COM-Port vorhanden
        p.sort(key=lambda x: (len(x), x))
    elif MAC:
        p = [x for x in sorted(glob.glob("/dev/cu.*"))
             if not any(w in x for w in ("Bluetooth", "debug-console", "wlan-debug"))]
    else:
        # by-id bleibt auch an einer anderen USB-Buchse gleich
        p = sorted(glob.glob("/dev/serial/by-id/*"))
        known = {os.path.realpath(x) for x in p}
        for x in sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyS*")):
            try:
                if "/ttyS" in x:             # nur wirklich vorhandene eingebaute Ports
                    with open("/sys/class/tty/%s/type" % os.path.basename(x)) as f:
                        if f.read().strip() == "0":
                            continue
            except OSError:
                continue
            if x not in known:
                p.append(x)
    return p + [DEMO]


def load():
    try:
        with open(CONF) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


save_lock = threading.Lock()


def save(**kw):
    with save_lock:
        data = dict(load(), **kw)
        try:
            with open(CONF + ".neu", "w") as f:
                json.dump(data, f)
            os.replace(CONF + ".neu", CONF)
        except OSError:
            pass


LANGS = ("de", "en", "fr", "es", "pt")
STEPS = (0, 25, 50, 100)                     # kHz, 0 = sofort


def settings():
    c = load()
    return {"ant": c.get("ant") if c.get("ant") in RANGES else "20",
            "addr": c.get("addr") or "127.0.0.1:4532",
            "lang": c.get("lang") if c.get("lang") in LANGS else "",
            "ctl": "sir" if c.get("ctl") == "sir" else "ub", "vert": c.get("vert") is True,
            "port": c.get("port") or "", "auto": c.get("auto") is True,
            "step": c.get("step") if c.get("step") in STEPS else 50}


def limits():
    lo, hi = RANGES[settings()["ant"]]
    st = link.status
    if st and 0 < st["min"] < st["max"]:     # der RCU-06 nennt seine Grenzen in MHz
        lo, hi = max(lo, st["min"] * 1000), min(hi, st["max"] * 1000 + 999)
    return lo, hi


def directions():
    """0 normal, 1 180 Grad, 2 bidirektional, 3 = 3/4 Lambda (nur SteppIR-Vertikalantennen)"""
    c = settings()
    return (0, 3) if c["ctl"] == "sir" and c["vert"] else (0, 1, 2)


# ---------- Dem Funkgeraet folgen (Hamlib NET rigctl) ----------
class Rig:
    """Liest nur Frequenz (f) und Sendestatus (t), stellt am Funkgeraet nichts."""

    def __init__(self):
        self.follow = False
        self.sock = self.file = None
        self.khz = self.ptt = None
        self.since = 0                       # seit wann die Frequenz steht
        self.done = None                     # zuletzt nachgefuehrte Frequenz
        self.pause = 0
        self.free = 0                        # seit wann nicht gesendet wird
        self.hold = True                     # erst nach einem Frequenzwechsel fahren
        self.base = None
        self.seen = 0
        self.text = ""
        threading.Thread(target=self.loop, daemon=True).start()

    def set(self, on, hold=False):
        self.done, self.pause, self.text = None, 0, "@rconn" if on else ""
        self.hold, self.base = hold, None
        self.khz = self.ptt = None
        self.follow = bool(on)

    def drop(self):
        if self.sock:
            self.sock.close()
        self.sock = self.file = None
        self.khz = self.ptt = None

    def ask(self, cmd):
        self.sock.sendall(cmd + b"\n")
        line = self.file.readline(200)
        if not line.endswith(b"\n"):
            raise OSError("no reply")
        try:
            return float(line)
        except ValueError:
            return None                      # z. B. RPRT -11

    def loop(self):
        addr = None
        while True:
            time.sleep(0.4)
            if not self.follow:
                self.drop()
                continue
            try:
                want = settings()["addr"]
                if self.sock is None or want != addr:
                    self.drop()
                    addr = want
                    host, _, port = addr.rpartition(":")
                    self.sock = socket.create_connection((host, int(port)), 2)
                    self.sock.settimeout(3)
                    self.file = self.sock.makefile("rb")
                f, t = self.ask(b"f"), self.ask(b"t")
                if self.seen and time.time() - self.seen > 30:
                    self.hold, self.base = True, None    # Funkgeraet war laenger weg
                self.seen = time.time()
                khz = round(f / 1000) if f else None
                if khz != self.khz:
                    self.khz, self.since = khz, time.time()
                ptt = None if t is None else t != 0
                if ptt is not False or self.ptt is not False:
                    self.free = time.time()
                self.ptt = ptt
                if self.follow:
                    self.step()
            except (OSError, ValueError, OverflowError):
                self.drop()
                self.text = "@rnone|%s" % addr
                time.sleep(2)

    def step(self):
        """Antenne nachfuehren, direkt nach frisch gelesenem Sendestatus."""
        st, now = link.status, time.time()
        lo, hi = limits()
        if self.khz is None:
            self.text = "@rnofreq"
        elif link.mode != "native" or not st or link.lost >= 3:
            self.text = "@rnoctl"
            self.hold, self.base = True, None
        elif not st["khz"]:
            self.text = "@rretracted"
        elif not lo <= self.khz <= hi:
            self.text = "@rrange"
        elif self.ptt is None:
            self.text = "@rnoptt"
        elif self.ptt:
            self.text = "@rtx"
        else:
            conf = settings()["step"]
            step = max(conf, 1)
            near = abs(self.khz - st["khz"]) < step
            if self.hold:
                if self.base is None:
                    self.base = self.khz
                if near:                     # Antenne passt schon
                    self.hold = False
                elif self.khz == self.base:
                    self.text = "@rwait"
                    return
            self.text = "@rfollow"
            # Frequenz muss kurz stehen, auch nach dem Senden (Split-Versatz)
            if now - max(self.since, self.free) < (1.0 if conf else 0.5) or now < self.pause:
                return
            if self.hold:
                self.hold, self.done = False, None
            # Bezug ist die zuletzt nachgefuehrte Frequenz: Von Hand Verstelltes
            # bleibt stehen, bis sich das Funkgeraet um die Schwelle bewegt.
            if self.done is not None and abs(self.khz - self.done) < step:
                return
            if self.done is None and near:
                self.done = st["khz"]
                return
            try:
                link.set_freq(self.khz)
                self.done = self.khz
            except (OSError, ValueError) as e:
                self.pause = now + 10
                link.note("info", "@followfail|%s" % e)

    def state(self):
        return {"follow": self.follow, "khz": self.khz, "ptt": self.ptt, "text": self.text,
                "wait": self.follow and self.text == "@rwait"}


HTML = r"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Ultrabeam</title>
<style>
:root{--bg:#15171a;--p:#202327;--l:#363b42;--t:#f1efea;--m:#a7adb5;--o:#ff9416;color-scheme:dark}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--t);font:19px/1.35 -apple-system,system-ui,sans-serif}
main{max-width:600px;margin:0 auto;padding:10px;display:grid;grid-template-columns:minmax(0,1fr);gap:11px}
button,select,input{font:inherit;color:inherit;background:var(--p);border:1px solid var(--l);border-radius:10px;height:48px;padding:0 12px;min-width:0}
button{cursor:pointer;white-space:nowrap}button:hover:not(:disabled){border-color:var(--o)}
button:disabled{opacity:.4;cursor:default}
:focus-visible{outline:2px solid var(--o);outline-offset:1px}
.on{background:var(--o);border-color:var(--o);color:#1b1104;font-weight:600}
.row{display:flex;gap:9px;align-items:center}.row>*{flex:1}.row>.fix{flex:none}
.f{background:var(--p);border-radius:13px;padding:12px;text-align:center}
#f{font-size:66px;line-height:1.1;font-weight:600;color:var(--o);font-variant-numeric:tabular-nums}
#s{color:var(--m)}#s.w{color:#ff8d7d;font-weight:600}
#bands button{height:57px}#bands button,#go button{padding:0}
#bands{gap:7px}#name{color:var(--m);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}#rs.o{color:var(--o)}
p{margin:0;color:var(--m)}#err{color:#ff8d7d}
label.k{display:flex;align-items:center;gap:10px;cursor:pointer}
input[type=checkbox]{height:24px;width:24px;accent-color:var(--o);margin:0;padding:0}
#rs{text-align:right;color:var(--m);overflow:hidden;text-overflow:ellipsis}
.g{display:grid;grid-template-columns:auto 1fr;gap:9px 15px;align-items:center}
.g label,.g .l{color:var(--m)}.g a{color:var(--o);justify-self:start;padding:9px 0}
pre{flex:1 1 0;min-height:200px;overflow:auto;background:#0e0f11;border-radius:10px;padding:11px;margin:0;font:15px/1.45 ui-monospace,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
#pan{display:grid;grid-template-columns:minmax(0,1fr)}
#pan>section{grid-area:1/1;visibility:hidden;display:grid;grid-template-columns:minmax(0,1fr);gap:11px;align-content:start}
#pan>section.show{visibility:visible}#pan>#p2{display:flex;flex-direction:column}
#err{min-height:26px}
nav{display:flex;margin:0 -10px -10px;border-top:1px solid var(--l);background:var(--p)}
nav button{flex:1;height:56px;border:0;border-top:3px solid transparent;border-radius:0;background:none;color:var(--m)}
nav button[aria-selected=true]{color:var(--o);border-top-color:var(--o);font-weight:600}
nav button:focus-visible{outline-offset:-3px}
</style></head><body><main>
<div id="pan">
<section id="p0" role="tabpanel" aria-labelledby="t0">
<div class="row"><span id="name"></span><button id="con" class="fix"></button></div>
<div class="f"><div id="f">--.---</div><div id="s"></div></div>
<div class="row" id="bands" role="group" data-a="band"></div>
<form class="row" id="go"><button type="button" data-d="-100">−100</button><button type="button" data-d="-25">−25</button><input id="in" style="flex:1.5" inputmode="decimal" placeholder="MHz" data-a="freq"><button id="ok">OK</button><button type="button" data-d="25">+25</button><button type="button" data-d="100">+100</button></form>
<div class="row"><button data-r="0" data-t="normal"></button><button data-r="1">180°</button><button data-r="2" data-t="bidir"></button><button data-r="3">3/4 λ</button><button id="ret" data-t="retract"></button></div>
<div id="hint" class="row" hidden><p id="hintt"></p><button id="probe" class="fix" data-t="reconnect"></button></div>
<div class="row"><label class="k fix"><input type="checkbox" id="fol"><span data-t="follow"></span></label><span id="rs"></span></div>
</section>
<section id="p1" role="tabpanel" aria-labelledby="t1"><div class="g">
<label for="ctl" data-t="ctl"></label><select id="ctl"><option value="ub">Ultrabeam (RCU-06, RCU-01)</option><option value="sir">SteppIR (SDA 100, SDA 2000)</option></select>
<p id="sirw" style="grid-column:1/3;color:var(--o)" data-t="sirwarn" hidden></p>
<label for="vert" data-t="vert"></label><input type="checkbox" id="vert">
<label for="port" data-t="port"></label><select id="port"></select>
<label for="auto" data-t="auto"></label><input type="checkbox" id="auto">
<label for="ant" data-t="ant"></label><select id="ant"><option value="20"></option><option value="40"></option><option value="80"></option></select>
<label for="step" data-t="pull"></label><select id="step"><option value="0"></option><option value="25"></option><option value="50"></option><option value="100"></option></select>
<label for="addr" data-t="rig"></label><input id="addr" spellcheck="false" autocomplete="off">
<label for="lang" data-t="lang"></label><select id="lang"><option value="de">Deutsch</option><option value="en">English</option><option value="fr">Français</option><option value="es">Español</option><option value="pt">Português</option></select>
<span class="l" data-t="web"></span><div class="row"><a id="web" href="http://127.0.0.1:8573/" target="_blank" rel="noopener">http://127.0.0.1:8573/</a><button id="quit" data-t="quit" class="fix" style="padding:0 24px" hidden></button></div></div></section>
<section id="p2" role="tabpanel" aria-labelledby="t2"><pre id="log" tabindex="0"></pre><div class="row"><button id="copy" data-t="copy"></button><button id="cable" data-t="cable"></button></div></section>
</div>
<p id="err" role="alert"></p>
<nav role="tablist"><button id="t0" role="tab" aria-controls="p0" data-t="tmain"></button><button id="t1" role="tab" aria-controls="p1" data-t="tset"></button><button id="t2" role="tab" aria-controls="p2" data-t="tlog"></button></nav>
</main><script>
const LN=["de","en","fr","es","pt"],T={
tmain:["Hauptschirm","Main","Principal","Principal","Principal"],
tset:["Einstellungen","Settings","Réglages","Ajustes","Definições"],
tlog:["Datenverkehr","Data log","Trafic","Tráfico","Tráfego"],
band:["Band","Band","Bande","Banda","Banda"],
freq:["Frequenz in MHz","Frequency in MHz","Fréquence en MHz","Frecuencia en MHz","Frequência em MHz"],
connect:["Verbinden","Connect","Connecter","Conectar","Conectar"],
connecting:["Verbinde (bis 15 s)","Connecting (up to 15 s)","Connexion (15 s max.)","Conectando (hasta 15 s)","A conectar (até 15 s)"],
disconnect:["Trennen","Disconnect","Déconnecter","Desconectar","Desconectar"],
noport:["Kein COM-Port gewählt","No COM port selected","Aucun port COM choisi","Ningún puerto COM elegido","Nenhuma porta COM escolhida"],
notconn:["Nicht verbunden","Not connected","Non connecté","Sin conexión","Sem ligação"],
sentonly:["Gesendet, ohne Rückmeldung","Sent, no feedback","Envoyé, sans retour","Enviado, sin respuesta","Enviado, sem resposta"],
connonly:["Verbunden, ohne Rückmeldung","Connected, no feedback","Connecté, sans retour","Conectado, sin respuesta","Conectado, sem resposta"],
noanswer:["Der Controller antwortet nicht","The controller is not responding","Le contrôleur ne répond pas","El controlador no responde","O controlador não responde"],
txwarn:["NICHT SENDEN, Elemente fahren","DO NOT TRANSMIT, elements moving","NE PAS ÉMETTRE, éléments en mouvement","NO TRANSMITIR, elementos en movimiento","NÃO TRANSMITIR, elementos em movimento"],
moving:["Elemente fahren, nicht senden","Elements moving, do not transmit","Éléments en mouvement, ne pas émettre","Elementos en movimiento, no transmitir","Elementos em movimento, não transmitir"],
ready:["Bereit","Ready","Prêt","Listo","Pronto"],
retracted:["Elemente eingefahren","Elements retracted","Éléments rentrés","Elementos recogidos","Elementos recolhidos"],
normal:["Normal","Normal","Normal","Normal","Normal"],
bidir:["Bidir","Bidir","Bidir","Bidir","Bidir"],
retract:["Einfahren","Retract","Rentrer","Recoger","Recolher"],
retractask:["Alle Elemente einfahren? Das Folgen wird dabei ausgeschaltet.","Retract all elements? This turns off following.","Rentrer tous les éléments ? Le suivi sera désactivé.","¿Recoger todos los elementos? El seguimiento se desactivará.","Recolher todos os elementos? O seguimento será desativado."],
hint:["Der Controller antwortet nicht. Nur die Frequenz geht, über Kenwood/K3.","The controller is not responding. Only frequency works, via Kenwood/K3.","Le contrôleur ne répond pas. Seule la fréquence fonctionne, via Kenwood/K3.","El controlador no responde. Solo funciona la frecuencia, por Kenwood/K3.","O controlador não responde. Só a frequência funciona, por Kenwood/K3."],
reconnect:["Erneut verbinden","Reconnect","Reconnecter","Reconectar","Reconectar"],
follow:["Dem Funkgerät folgen","Follow the radio","Suivre la radio","Seguir a la radio","Seguir o rádio"],
ctl:["Controller","Controller","Contrôleur","Controlador","Controlador"],
sirwarn:["SteppIR: nur Pin 2, 3 und 5 der Buchse „Data Out“ verbinden. Andere Pins führen Spannung.","SteppIR: connect only pins 2, 3 and 5 of the Data Out socket. Other pins carry voltage.","SteppIR : reliez seulement les broches 2, 3 et 5 de la prise Data Out. D'autres broches sont sous tension.","SteppIR: conecte solo los pines 2, 3 y 5 del conector Data Out. Otros pines llevan tensión.","SteppIR: ligue só os pinos 2, 3 e 5 da tomada Data Out. Outros pinos têm tensão."],
sirhint:["Keine Antwort. Prüfe Kabel (2 und 3 gekreuzt) und Buchse „Data Out“.","No reply. Check the cable (2 and 3 crossed) and the Data Out socket.","Pas de réponse. Vérifiez le câble (2 et 3 croisés) et la prise Data Out.","Sin respuesta. Revise el cable (2 y 3 cruzados) y el conector Data Out.","Sem resposta. Verifique o cabo (2 e 3 cruzados) e a tomada Data Out."],
sirprobe:["SteppIR-Test, {0} Baud","SteppIR test, {0} baud","Test SteppIR, {0} bauds","Prueba SteppIR, {0} baudios","Teste SteppIR, {0} baud"],
sirnone:["Keine Antwort vom SteppIR-Controller","No reply from the SteppIR controller","Pas de réponse du contrôleur SteppIR","Sin respuesta del controlador SteppIR","Sem resposta do controlador SteppIR"],
sirrefused:["Der Controller hat das nicht übernommen. Ist AUTOTRACK eingeschaltet?","The controller did not accept this. Is AUTOTRACK switched on?","Le contrôleur n'a pas accepté. AUTOTRACK est-il activé ?","El controlador no lo aceptó. ¿Está activado AUTOTRACK?","O controlador não aceitou. O AUTOTRACK está ligado?"],
ctlbusy:["Bitte zuerst trennen","Please disconnect first","Déconnectez d'abord","Desconecte primero","Desligue primeiro"],
vert:["Vertikalantenne","Vertical antenna","Antenne verticale","Antena vertical","Antena vertical"],
port:["COM-Port","COM port","Port COM","Puerto COM","Porta COM"],
choose:["Bitte wählen","Please select","À choisir","Elegir","Escolher"],
unplugged:["{0} (nicht angesteckt)","{0} (not plugged in)","{0} (non branché)","{0} (no conectado)","{0} (não ligado)"],
auto:["Automatisch verbinden","Connect automatically","Connexion automatique","Conexión automática","Ligação automática"],
ant:["Antenne","Antenna","Antenne","Antena","Antena"],
antr:["{0} bis 6 m","{0} to 6 m","{0} à 6 m","{0} a 6 m","{0} a 6 m"],
pull:["Antenne nachziehen","Retune antenna","Réaccorder l'antenne","Reajustar la antena","Reajustar a antena"],
now:["sofort","immediately","immédiatement","al instante","imediatamente"],
from:["ab {0} kHz","from {0} kHz","dès {0} kHz","desde {0} kHz","a partir de {0} kHz"],
rig:["Funkgerät (rigctl)","Radio (rigctl)","Radio (rigctl)","Radio (rigctl)","Rádio (rigctl)"],
quit:["Beenden","Quit","Quitter","Salir","Sair"],
web:["Webseite","Web page","Page web","Página web","Página web"],
lang:["Sprache","Language","Langue","Idioma","Idioma"],
copy:["Protokoll kopieren","Copy log","Copier le journal","Copiar registro","Copiar registo"],
copied:["Kopiert","Copied","Copié","Copiado","Copiado"],
nocopy:["Nicht möglich","Not possible","Impossible","No es posible","Não é possível"],
cable:["Kabel testen","Test cable","Tester le câble","Probar cable","Testar cabo"],
cableask:["Kabel am Controller abziehen und am freien Kabelende Pin 2 mit Pin 3 verbinden. Ist das erledigt?","Unplug the cable at the controller and connect pin 2 to pin 3 at the free cable end. Is that done?","Débranchez le câble du contrôleur et reliez les broches 2 et 3 à l'extrémité libre. Est-ce fait ?","Desconecte el cable del controlador y una el pin 2 con el pin 3 en el extremo libre. ¿Ya está hecho?","Desligue o cabo do controlador e una o pino 2 ao pino 3 na ponta livre. Já está feito?"],
cableok:["Adapter und Kabel leiten Daten durch.","Adapter and cable pass data.","L'adaptateur et le câble transmettent les données.","El adaptador y el cable transmiten datos.","O adaptador e o cabo transmitem dados."],
cablebad:["Es kam nichts zurück. Prüfe Brücke, Kabel, Adapter und Anschluss.","Nothing came back. Check jumper, cable, adapter and port.","Rien n'est revenu. Vérifiez le pont, le câble, l'adaptateur et le port.","No volvió nada. Revise el puente, el cable, el adaptador y el puerto.","Nada voltou. Verifique a ponte, o cabo, o adaptador e a porta."],
badfreq:["Bitte die Frequenz in MHz eingeben, z. B. 14,250.","Enter the frequency in MHz, e.g. 14.250.","Saisissez la fréquence en MHz, p. ex. 14,250.","Introduzca la frecuencia en MHz, p. ej. 14,250.","Introduza a frequência em MHz, p. ex. 14,250."],
stopped:["Die App läuft nicht mehr. Bitte neu starten.","The app has stopped. Please restart it.","L'application s'est arrêtée. Veuillez la relancer.","La aplicación se ha detenido. Reiníciela.","A aplicação parou. Reinicie-a."],
nolines:["DTR/RTS lassen sich an diesem Adapter nicht setzen","DTR/RTS cannot be set on this adapter","DTR/RTS non réglables sur cet adaptateur","DTR/RTS no se pueden ajustar en este adaptador","DTR/RTS não podem ser definidos neste adaptador"],
lines:["Eingangsleitungen: {0}","Input lines: {0}","Lignes d'entrée : {0}","Líneas de entrada: {0}","Linhas de entrada: {0}"],
cablefine:["Der Controller antwortet bereits, das Kabel ist in Ordnung","The controller already responds, the cable is fine","Le contrôleur répond déjà, le câble est bon","El controlador ya responde, el cable está bien","O controlador já responde, o cabo está bom"],
cabletest:["Kabeltest","Cable test","Test du câble","Prueba del cable","Teste do cabo"],
cableyes:["Kabeltest: Text kam zurück","Cable test: text came back","Test du câble : texte reçu","Prueba del cable: texto recibido","Teste do cabo: texto recebido"],
cableno:["Kabeltest: nichts zurückgekommen","Cable test: nothing came back","Test du câble : rien reçu","Prueba del cable: nada recibido","Teste do cabo: nada recebido"],
portmissing:["Anschluss nicht gefunden: {0}","Port not found: {0}","Port introuvable : {0}","Puerto no encontrado: {0}","Porta não encontrada: {0}"],
connected:["Verbunden: {0}","Connected: {0}","Connecté : {0}","Conectado: {0}","Conectado: {0}"],
closed:["Getrennt","Disconnected","Déconnecté","Desconectado","Desconectado"],
portstuck:["Der Anschluss nimmt keine Daten an","The port does not accept data","Le port n'accepte pas de données","El puerto no acepta datos","A porta não aceita dados"],
gone:["Verbindung getrennt","Connection closed","Connexion interrompue","Conexión interrumpida","Ligação interrompida"],
lost:["Anschluss verloren: {0}","Port lost: {0}","Port perdu : {0}","Puerto perdido: {0}","Porta perdida: {0}"],
reply:["Antwort {0}, Daten {1}","Reply {0}, data {1}","Réponse {0}, données {1}","Respuesta {0}, datos {1}","Resposta {0}, dados {1}"],
probe:["Protokolltest, 19200 {0}, DTR an","Protocol test, 19200 {0}, DTR on","Test du protocole, 19200 {0}, DTR actif","Prueba de protocolo, 19200 {0}, DTR activo","Teste de protocolo, 19200 {0}, DTR ativo"],
found:["Controller antwortet, Firmware {0}","Controller responds, firmware {0}","Le contrôleur répond, firmware {0}","El controlador responde, firmware {0}","O controlador responde, firmware {0}"],
nofound:["Keine gültige Antwort, weiter mit Kenwood/K3","No valid reply, continuing with Kenwood/K3","Pas de réponse valide, suite avec Kenwood/K3","Sin respuesta válida, se sigue con Kenwood/K3","Sem resposta válida, continua com Kenwood/K3"],
isconnecting:["Verbindet gerade","Already connecting","Connexion en cours","Conexión en curso","Ligação em curso"],
autofail:["Automatisch verbinden: {0}","Connect automatically: {0}","Connexion automatique : {0}","Conexión automática: {0}","Ligação automática: {0}"],
range:["Die Antenne kann nur {0} bis {1} MHz","The antenna only covers {0} to {1} MHz","L'antenne couvre seulement {0} à {1} MHz","La antena solo cubre de {0} a {1} MHz","A antena só cobre de {0} a {1} MHz"],
needreply:["Das geht erst, wenn der Controller antwortet","This needs a responding controller","Possible seulement si le contrôleur répond","Solo es posible si el controlador responde","Só é possível se o controlador responder"],
badcmd:["Kommando unbekannt","Unknown command","Commande inconnue","Comando desconocido","Comando desconhecido"],
refused:["Wert vom Controller abgelehnt","Value refused by the controller","Valeur refusée par le contrôleur","Valor rechazado por el controlador","Valor recusado pelo controlador"],
ctlerr:["Fehler im Controller","Controller error","Erreur du contrôleur","Error del controlador","Erro do controlador"],
badset:["Ungültige Einstellung","Invalid setting","Réglage non valide","Ajuste no válido","Definição inválida"],
badaddr:["Adresse bitte als 127.0.0.1:4532 eingeben","Enter the address as 127.0.0.1:4532","Saisissez l'adresse sous la forme 127.0.0.1:4532","Introduzca la dirección como 127.0.0.1:4532","Introduza o endereço como 127.0.0.1:4532"],
needport:["Bitte zuerst den COM-Port wählen","Please select the COM port first","Choisissez d'abord le port COM","Elija primero el puerto COM","Escolha primeiro a porta COM"],
followfail:["Nachziehen fehlgeschlagen: {0}","Retuning failed: {0}","Échec du réaccord : {0}","Error al reajustar: {0}","Falha ao reajustar: {0}"],
error:["Fehler: {0}","Error: {0}","Erreur : {0}","Error: {0}","Erro: {0}"],
rconn:["Verbinde","Connecting","Connexion","Conectando","A conectar"],
rnone:["Funkgerät nicht erreichbar ({0})","Radio not reachable ({0})","Radio injoignable ({0})","Radio no accesible ({0})","Rádio inacessível ({0})"],
rnofreq:["Keine Frequenz vom Funkgerät","No frequency from the radio","Pas de fréquence de la radio","Sin frecuencia de la radio","Sem frequência do rádio"],
rnoctl:["Controller nicht verbunden","Controller not connected","Contrôleur non connecté","Controlador sin conexión","Controlador sem ligação"],
rretracted:["Eingefahren, Band wählen","Retracted, select a band","Rentrés, choisir une bande","Recogidos, elija una banda","Recolhidos, escolha a banda"],
rrange:["Außerhalb der Antenne","Outside antenna range","Hors plage de l'antenne","Fuera del rango","Fora da gama da antena"],
rnoptt:["Sendestatus unbekannt","TX status unknown","État TX inconnu","Estado TX desconocido","Estado TX desconhecido"],
rtx:["Sendet","Transmitting","Émission","Transmitiendo","A transmitir"],
rwait:["Wartet auf Frequenzwechsel","Waiting for a QSY","Attend un changement","Espera un cambio","Aguarda mudança"],
rfollow:["Folgt","Following","Suit","Siguiendo","A seguir"]};
let L=1;
// Uebersetzt "schluessel" mit Werten oder eine Server-Meldung "@schluessel|wert|wert"
const t=(k,...p)=>T[k][L].replace(/\{(\d)\}/g,(_,i)=>p[i]??"");
const tr=m=>{if(m[0]!="@")return m;const i=m.indexOf("|"),k=m.slice(1,i<0?undefined:i),r=i<0?"":m.slice(i+1);if(!T[k])return m;
 if(["error","lost","autofail","followfail"].includes(k))return t(k,tr(r));const p=r.split("|");return t(k,...(k=="range"&&L!=1?p.map(x=>x.replace(".",",")):p))};
const $=i=>document.getElementById(i),B=[[80,3650,3500,3800],[60,5354,5351,5367],[40,7100,7000,7200],[30,10125,10100,10150],[20,14200,14000,14350],[17,18118,18068,18168],[15,21225,21000,21450],[12,24940,24890,24990],[10,28500,28000,29700],[6,50150,50000,52000]];
let st={},n=0,sig="",busy=false,downs=0,se="";
for(const b of B){const e=document.createElement("button");e.textContent=b[0]+" m";e.onclick=()=>act("freq",{khz:b[1]});$("bands").append(e)}
let em="";function err(m){em=m||"";$("err").textContent=em&&tr(em)}
function tab(i){[0,1,2].forEach(x=>{$("t"+x).setAttribute("aria-selected",x==i);$("p"+x).className=x==i?"show":""});if(i==2)$("log").scrollTop=1e9}
[0,1,2].forEach(i=>$("t"+i).onclick=()=>tab(i));tab(0);
const lines=[],line=l=>l[1]+"  "+l[2]+"  "+tr(l[3])+"\n";
function setLang(c){const i=Math.max(0,LN.indexOf(c));if(document.documentElement.lang==LN[i]&&$("t0").textContent)return;L=i;document.documentElement.lang=LN[i];
 document.querySelectorAll("[data-t]").forEach(e=>e.textContent=t(e.dataset.t));document.querySelectorAll("[data-a]").forEach(e=>e.setAttribute("aria-label",t(e.dataset.a)));
 for(const o of $("ant").options)o.text=t("antr",o.value);for(const o of $("step").options)o.text=o.value=="0"?t("now"):t("from",o.value);
 $("log").textContent=lines.map(line).join("");$("log").scrollTop=1e9;sig="";err(em);
 const w=window.webkit&&webkit.messageHandlers&&webkit.messageHandlers.lang;if(w)w.postMessage(LN[i])}
const sys=()=>{const c=(navigator.language||"").slice(0,2).toLowerCase();return LN.includes(c)?c:"en"};setLang(sys());
async function act(a,d={}){if(busy)return;busy=true;err("");draw();
 try{const r=await fetch("/api/"+a,{method:"POST",headers:{"X-Ultrabeam":"1"},body:JSON.stringify(d)});const j=await r.json();if(j.error){err(j.error);if(j.error=="@needport")tab(1)}return j}
 catch(e){err("@stopped")}finally{busy=false;tick()}}
const short=p=>p.replace(/^\/dev\/(cu\.|serial\/by-id\/)?/,"");
const cur=()=>st.mode=="native"&&st.status?st.status.khz:st.target,mhz=k=>(k/1000).toFixed(3).replace(".",L==1?".":",");
document.querySelectorAll("[data-d]").forEach(e=>e.onclick=()=>act("freq",{khz:cur()+ +e.dataset.d}));
document.querySelectorAll("[data-r]").forEach(e=>e.onclick=()=>act("freq",{khz:cur(),dir:+e.dataset.r}));
$("go").onsubmit=e=>{e.preventDefault();const v=parseFloat($("in").value.replace(",","."));if(!isFinite(v)){err("@badfreq");return}$("in").value="";act("freq",{khz:Math.round(v>1000?v:v*1000)})};
$("con").onclick=()=>st.connected?act("close"):act("open");
$("ret").onclick=()=>{if(confirm(t("retractask")))act("retract")};
$("probe").onclick=()=>act("probe");
$("fol").onchange=()=>act("follow",{on:$("fol").checked});
const C=["port","ant","step","addr","ctl"];$("lang").onchange=()=>{const c=$("lang").value;if(st.conf)st.conf.lang=c;setLang(c);save()};for(const i of[...C,"auto","vert"])$(i).onchange=save;function save(){const x=st.conf||{};return act("conf",{port:$("port").value||x.port||"",auto:$("auto").checked,ant:$("ant").value,step:+$("step").value,addr:$("addr").value,lang:$("lang").value,ctl:$("ctl").value,vert:$("vert").checked})}
$("web").onclick=e=>{if(window.webkit&&webkit.messageHandlers&&webkit.messageHandlers.size){e.preventDefault();act("browser")}};   // Mac-App: im Standardbrowser oeffnen
$("quit").onclick=()=>act("quit");
$("cable").onclick=async()=>{if(!confirm(t("cableask")))return;const j=await act("cable");if(j&&!j.error)err(j.ok?"@cableok":"@cablebad")};
$("copy").onclick=()=>{const a=document.createElement("textarea");a.value=$("log").textContent;document.body.append(a);a.select();const k=document.execCommand("copy");a.remove();$("copy").textContent=t(k?"copied":"nocopy");setTimeout(()=>$("copy").textContent=t("copy"),1500)};
function draw(){const c=st.connected,nat=c&&st.mode=="native",k=c?cur():null,g=st.rig||{},mv=nat&&st.status.moving;
 $("f").textContent=k?mhz(k):"--.---";
 let s=t("notconn");
 if(c&&!nat)s=t(k?"sentonly":"connonly");
 if(nat)s=st.lost?t("noanswer"):mv?(g.ptt?t("txwarn"):t("moving")+(st.progress!=null?" · "+st.progress+" %":"")):t(k?"ready":"retracted");
 $("s").textContent=s;$("s").className=mv&&g.ptt?"w":"";
 const a=st.conf||{ant:"20",port:""},sir=a.ctl=="sir",vert=sir&&a.vert,w=st.connecting||busy&&!c;
 $("con").textContent=t(w?"connecting":c?"disconnect":"connect");$("con").disabled=busy||w;$("port").disabled=c||busy||w;
 $("name").textContent=a.port?short(a.port)+(nat?" · "+st.status.name+(sir?"":" "+st.status.fw):""):t("noport");$("name").title=$("name").textContent;$("hintt").textContent=t(sir?"sirhint":"hint");$("sirw").hidden=$("vert").hidden=document.querySelector("label[for=vert]").hidden=!sir;$("ctl").disabled=c||busy||w;
 [...$("bands").children].forEach((e,i)=>{e.hidden=B[i][0]>+a.ant;e.disabled=!c||busy||sir&&!nat;e.className=k>=B[i][2]&&k<=B[i][3]?"on":""});
 document.querySelectorAll("[data-d]").forEach(e=>e.disabled=!k||busy);$("ok").disabled=!c||busy||sir&&!nat;
 document.querySelectorAll("[data-r]").forEach(e=>{e.hidden=!(vert?"03":"012").includes(e.dataset.r);e.disabled=!nat||!k||busy;e.className=nat&&st.status.dir==e.dataset.r?"on":""});
 $("quit").hidden=!st.quit;$("ret").disabled=!nat||busy;$("hint").hidden=!c||nat||busy||w;$("cable").disabled=!c||nat||busy;
 if(!busy)$("fol").checked=!!g.follow;
 $("rs").textContent=g.follow?(g.khz?mhz(g.khz)+" · ":"")+tr(g.text):"";$("rs").className=g.wait?"o":"";$("rs").title=$("rs").textContent;
 if(st.conf&&!busy){for(const i of C)if(document.activeElement!==$(i))$(i).value=st.conf[i];$("auto").checked=st.conf.auto;$("vert").checked=st.conf.vert;if(document.activeElement!==$("lang"))$("lang").value=LN[L]}}
async function tick(){try{st=await(await fetch("/api/state?since="+n)).json();if(downs>1)err("");downs=0;
 if(!busy)setLang(st.conf.lang||sys());const v=st.conf.port,P=st.ports.includes(v)?st.ports:[v,...st.ports],g=P.join();
 if(g!=sig){sig=g;$("port").replaceChildren(...P.map(p=>{const x=short(p);return new Option(!p?t("choose"):st.ports.includes(p)?x:t("unplugged",x),p)}));$("port").value=v}
 if(st.error)err(st.error);else if(se)err("");se=st.error;
 for(const l of st.log){if(l[0]<=n)continue;n=l[0];lines.push(l);if(lines.length>1000)lines.shift();$("log").append(line(l));$("log").scrollTop=1e9}draw()}
 catch(e){if(++downs>1){st={ports:[]};draw();err("@stopped")}}}
// Mac-App: Fenster an den Inhalt anpassen. Browser: Inhalt an das Fenster anpassen.
const M=document.querySelector("main"),W=window.webkit&&webkit.messageHandlers&&webkit.messageHandlers.size;let lh=0;
function fit(){const h=M.offsetHeight;if(W){if(h!=lh)W.postMessage(lh=h);return}
 const k=Math.min(innerWidth/600,innerHeight/h);M.style.transform="translateX("+Math.max(0,(innerWidth-600*k)/2)+"px) scale("+k+")"}
if(!W){document.body.style.overflow="hidden";Object.assign(M.style,{position:"absolute",top:0,left:0,width:"600px",transformOrigin:"0 0"});addEventListener("resize",fit)}
new ResizeObserver(fit).observe(M);
addEventListener("pagehide",()=>navigator.sendBeacon("/api/bye"));
tick();setInterval(()=>{if(!busy)tick()},700);
</script></body></html>"""

link = Link()
rig = Rig()


class Web(BaseHTTPRequestHandler):
    polled = left = 0                        # letzte Abfrage, letztes Schliessen
    window = False                           # Seite laeuft in einem eigenen Fenster

    def log_message(self, *a):
        pass

    def reply(self, body, ctype="application/json", code=200):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        if self.headers.get("Host") in ("127.0.0.1:%d" % HTTP_PORT, "localhost:%d" % HTTP_PORT):
            return True
        self.reply({"error": "Nur lokal"}, code=403)

    def do_GET(self):
        if not self.local():
            return
        path, _, q = self.path.partition("?")
        if path == "/":
            self.reply(HTML.encode(), "text/html")
        elif path == "/api/state":
            Web.polled = time.time()
            v = q.replace("since=", "")
            self.reply(link.state(int(v) if v.isdigit() else 0))
        else:
            self.reply({"error": "Unbekannt"}, code=404)

    def do_POST(self):
        if not self.local():
            return
        if self.path == "/api/bye":          # Seite geschlossen oder neu geladen
            Web.left = time.time()
            return self.reply({"ok": True})
        if not self.headers.get("X-Ultrabeam"):      # schuetzt vor fremden Webseiten
            return self.reply({"error": "Nicht erlaubt"}, code=403)
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            a = self.path
            ok = True
            link.error = ""
            if a == "/api/open":
                port = settings()["port"]
                if not port:
                    raise ValueError("@needport")
                link.wanted = True
                ok = link.connect(port)
            elif a == "/api/close":
                link.wanted = False
                link.close()
            elif a == "/api/freq":
                link.set_freq(d["khz"], d.get("dir"))
            elif a == "/api/retract":
                rig.set(False)                # nach dem Einfahren nicht wieder ausfahren
                save(follow=False)
                link.retract()
            elif a == "/api/probe":
                ok = link.probe()
            elif a == "/api/follow":
                rig.set(d["on"])
                save(follow=bool(d["on"]))
            elif a == "/api/conf":
                if d["ant"] not in RANGES or d["step"] not in STEPS:
                    raise ValueError("@badset")
                host, _, port = d["addr"].strip().rpartition(":")
                if not host or not port.isdigit() or not 0 < int(port) < 65536:
                    raise ValueError("@badaddr")
                ctl = d.get("ctl", settings()["ctl"])
                if ctl not in ("ub", "sir"):
                    raise ValueError("@badset")
                if ctl != settings()["ctl"] and link.dev is not None:
                    raise ValueError("@ctlbusy")
                save(ctl=ctl, vert=d.get("vert", False) is True, ant=d["ant"], step=d["step"], addr=host + ":" + port,
                     port=str(d["port"]), auto=d["auto"] is True,
                     lang=d.get("lang") if d.get("lang") in LANGS else "")
            elif a == "/api/browser":
                if MAC:
                    subprocess.run(["open", URL], check=True, timeout=10)
                else:
                    webbrowser.open(URL)
            elif a == "/api/quit":
                stop.set()
            elif a == "/api/cable":
                ok = link.cable_test()
            else:
                raise ValueError("Unbekannt")
            self.reply({"ok": ok})
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as e:
            link.note("info", "@error|%s" % e)
            self.reply({"error": str(e)})


stop = threading.Event()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WINDOWS        # unter Windows liefe die App sonst doppelt


def browser():
    """Browser, der die Seite als eigenes Fenster ohne Adresszeile zeigen kann."""
    if WINDOWS:
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
            for exe in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
                p = os.path.join(os.environ.get(base, ""), exe)
                if os.path.isabs(p) and os.path.isfile(p):
                    return p
        return None
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
              "microsoft-edge", "microsoft-edge-stable", "brave-browser"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def show(owner):
    """Seite zeigen. Schliesst man das eigene Fenster, endet auch die App (owner)."""
    if "--no-browser" in sys.argv:
        return
    if MAC:
        subprocess.run(["open", URL])
        return
    exe = browser()
    if exe:
        base = os.environ.get("LocalAppData") if WINDOWS else os.path.expanduser("~/.local/share")
        t = time.time()
        try:
            p = subprocess.Popen([exe, "--app=" + URL, "--window-size=620,580", "--no-first-run",
                                  "--no-default-browser-check", "--disable-background-mode",
                                  "--user-data-dir=" + os.path.join(base or os.path.expanduser("~"), "Ultrabeam", "browser")],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            p = None
        if p and not owner:
            return
        if p:
            Web.window = True
            code = p.wait()
            if time.time() - t > 5:
                stop.set()
                return
            if code == 0:                    # an einen laufenden Browser uebergeben
                return
            Web.window = False
    webbrowser.open(URL)


def main():
    try:
        srv = Server(("127.0.0.1", HTTP_PORT), Web)
    except OSError:
        print("Port %d is in use, the app is probably already running." % HTTP_PORT)
        show(False)
        return
    rig.set(load().get("follow", False), hold=True)
    threading.Thread(target=link.auto, daemon=True).start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("Ultrabeam: " + URL, flush=True)
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *a: stop.set())
    threading.Thread(target=show, args=(True,), daemon=True).start()
    parent = os.getppid() if "--child" in sys.argv else None
    while not stop.wait(1):
        if parent and os.getppid() != parent:
            break                            # die Mac-App ist weg
        if Web.window and Web.left and time.time() - max(Web.left, Web.polled) > 4:
            break                            # Fenster zu und keine Seite mehr offen
    time.sleep(0.3)                          # letzte Antwort noch senden
    link.close()
    print("Ended.")


if __name__ == "__main__":
    main()
