"""Escritura atómica de ficheros: o queda el contenido nuevo entero, o el anterior."""
from __future__ import annotations

import ctypes
import hashlib
import os
import time
from ctypes import wintypes
from pathlib import Path

REPLACE_RETRIES = 5  # OneDrive o un antivirus pueden bloquear el destino un instante


def atomic_write_text(path: Path, text: str) -> None:
    """Escribe en un temporal junto a `path` y lo renombra encima. Propaga OSError."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        for attempt in range(REPLACE_RETRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == REPLACE_RETRIES - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def read_text_retrying(path: Path, encoding: str = "utf-8") -> str:
    """read_text() que aguanta el instante en que otro proceso hace os.replace() encima.

    En Windows, abrir el fichero justo durante el reemplazo da PermissionError; sin esto,
    la recarga en caliente daría el cambio por visto sin haberlo leído.
    """
    for attempt in range(REPLACE_RETRIES):
        try:
            return path.read_text(encoding=encoding)
        except PermissionError:
            if attempt == REPLACE_RETRIES - 1:
                raise
            time.sleep(0.05 * (attempt + 1))
    raise AssertionError("inalcanzable")


class InterProcessLock:
    """Mutex con nombre de Windows: excluye a otros procesos y a otros hilos.

    El hilo que ya lo tiene puede volver a tomarlo (como un RLock). Lo usa events.json: la
    ventana de configuración (otro proceso) puede borrar eventos antiguos mientras la app
    añade los nuevos.
    """

    WAIT_ABANDONED = 0x80  # el dueño anterior murió sin soltarlo: lo heredamos

    def __init__(self, name: str, timeout: float = 5.0) -> None:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
        self._kernel32 = kernel32
        self._timeout_ms = int(timeout * 1000)
        self._handle = kernel32.CreateMutexW(None, False, name)
        if not self._handle:
            raise ctypes.WinError()

    @classmethod
    def for_file(cls, path: Path, timeout: float = 5.0) -> InterProcessLock:
        key = hashlib.sha1(str(Path(path).resolve()).lower().encode("utf-8")).hexdigest()[:16]
        return cls(f"Local\\SpotifyCoordinator.file.{key}", timeout)

    def __enter__(self) -> InterProcessLock:
        result = self._kernel32.WaitForSingleObject(self._handle, self._timeout_ms)
        if result not in (0, self.WAIT_ABANDONED):  # WAIT_OBJECT_0
            raise TimeoutError("otro proceso tiene el fichero bloqueado")
        return self

    def __exit__(self, *exc: object) -> None:
        self._kernel32.ReleaseMutex(self._handle)
