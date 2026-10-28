"""Escritura atómica de ficheros: o queda el contenido nuevo entero, o el anterior."""
from __future__ import annotations

import os
import time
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
