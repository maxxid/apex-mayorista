"""Almacenamiento local de imágenes de productos.

Las imágenes se guardan en ``data/productos_imagenes`` y se sirven por
``/media/productos/<archivo>``. El producto guarda esa URL en ``imagen_url``
(también puede ser una URL externa si se carga a mano).
"""

import os
import uuid
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
IMAGENES_DIR = os.path.join(PROJECT_ROOT, "data", "productos_imagenes")
MEDIA_PREFIX = "/media/productos/"
MAX_BYTES = 5 * 1024 * 1024

ALLOWED = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}


def _firma_valida(contenido: bytes, extension: str) -> bool:
    if extension == "jpg":
        return contenido[:3] == b"\xff\xd8\xff"
    if extension == "png":
        return contenido[:8] == b"\x89PNG\r\n\x1a\n"
    if extension == "gif":
        return contenido[:6] in (b"GIF87a", b"GIF89a")
    if extension == "webp":
        return contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP"
    return False


def guardar_imagen(producto_id: int, contenido: bytes, content_type: Optional[str]) -> str:
    """Valida y guarda la imagen. Devuelve la URL pública ``/media/productos/...``."""
    if not contenido:
        raise ValueError("La imagen está vacía")
    if len(contenido) > MAX_BYTES:
        raise ValueError("La imagen no puede superar 5 MB")
    ct = (content_type or "").split(";")[0].strip().lower()
    extension = ALLOWED.get(ct)
    if not extension:
        raise ValueError("Formato no soportado. Usá JPG, PNG, WebP o GIF.")
    if not _firma_valida(contenido, extension):
        raise ValueError("El archivo no parece una imagen válida.")

    os.makedirs(IMAGENES_DIR, exist_ok=True)
    nombre = f"producto_{int(producto_id)}_{uuid.uuid4().hex[:12]}.{extension}"
    ruta = os.path.join(IMAGENES_DIR, nombre)
    with open(ruta, "wb") as archivo:
        archivo.write(contenido)
    return MEDIA_PREFIX + nombre


def ruta_archivo(filename: str) -> Optional[str]:
    """Ruta local segura para un nombre de archivo (evita path traversal)."""
    nombre = os.path.basename(str(filename or ""))
    if not nombre or nombre != filename or nombre.startswith("."):
        return None
    return os.path.join(IMAGENES_DIR, nombre)


def eliminar_si_local(url: Optional[str]) -> None:
    """Borra el archivo asociado si la URL apunta a una imagen local."""
    if not url or not str(url).startswith(MEDIA_PREFIX):
        return
    filename = str(url)[len(MEDIA_PREFIX):].split("?")[0]
    ruta = ruta_archivo(filename)
    if ruta and os.path.isfile(ruta):
        try:
            os.remove(ruta)
        except OSError:
            pass
