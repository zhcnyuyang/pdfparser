from __future__ import annotations

import ctypes
import logging
from collections.abc import Callable
from ctypes import wintypes
from threading import Event, Thread


logger = logging.getLogger(__name__)
WAIT_OBJECT_0 = 0
WAIT_ABANDONED = 0x80
WAIT_TIMEOUT = 0x102


class SingleInstance:
    def __init__(self, name: str = r"Local\PdfParser.SingleInstance"):
        self.name = name
        self.is_primary = False
        self._mutex = None
        self._activation = None
        self._listener = None
        self._stopping = Event()
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        for function_name, arguments, result in (
            ("CreateMutexW", [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
            ("CreateEventW", [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
            ("WaitForSingleObject", [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
            ("SetEvent", [wintypes.HANDLE], wintypes.BOOL),
            ("ReleaseMutex", [wintypes.HANDLE], wintypes.BOOL),
            ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
        ):
            function = getattr(self._kernel32, function_name)
            function.argtypes = arguments
            function.restype = result

    def __enter__(self):
        try:
            self._activation = self._kernel32.CreateEventW(None, False, False, self.name + ".Activate")
            if not self._activation:
                raise ctypes.WinError(ctypes.get_last_error())
            self._mutex = self._kernel32.CreateMutexW(None, False, self.name + ".Mutex")
            if not self._mutex:
                raise ctypes.WinError(ctypes.get_last_error())
            result = self._kernel32.WaitForSingleObject(self._mutex, 0)
            if result in (WAIT_OBJECT_0, WAIT_ABANDONED):
                self.is_primary = True
            elif result == WAIT_TIMEOUT:
                if not self._kernel32.SetEvent(self._activation):
                    raise ctypes.WinError(ctypes.get_last_error())
            else:
                raise ctypes.WinError(ctypes.get_last_error())
            return self
        except BaseException:
            self.close()
            raise

    def listen(self, activate: Callable[[], None]) -> None:
        if not self.is_primary or self._listener is not None:
            raise RuntimeError("Only the primary instance can start the activation listener once")
        self._listener = Thread(target=self._listen, args=(activate,), name="instance-activation", daemon=True)
        self._listener.start()

    def _listen(self, activate: Callable[[], None]) -> None:
        while not self._stopping.is_set():
            result = self._kernel32.WaitForSingleObject(self._activation, 200)
            if self._stopping.is_set():
                return
            if result == WAIT_OBJECT_0:
                try:
                    activate()
                except Exception:
                    logger.exception("Failed to activate the existing window")
            elif result != WAIT_TIMEOUT:
                logger.error("Activation wait failed: %s", ctypes.WinError(ctypes.get_last_error()))
                return

    def close(self) -> None:
        self._stopping.set()
        if self._listener is not None:
            self._listener.join()
            self._listener = None
        if self._mutex is not None:
            if self.is_primary:
                self._kernel32.ReleaseMutex(self._mutex)
            self._kernel32.CloseHandle(self._mutex)
            self._mutex = None
        if self._activation is not None:
            self._kernel32.CloseHandle(self._activation)
            self._activation = None
        self.is_primary = False

    def __exit__(self, exception_type, exception, traceback):
        self.close()
