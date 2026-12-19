import uuid
from pathlib import Path
from flask import current_app

from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXEL = 40_000_000
ALLOWED_FORMAT = {"JPEG", "PNG", "WEBP"}
MAX_SIDE = 1000
URL_PREFIX = '/static/uploads/'

def upload_dir():
    path = Path(current_app.static_folder) / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path

def save_product_image(file_storage):

    try:
        img = Image.open(file_storage.stream)
        if img.format not in ALLOWED_FORMAT:
            raise ValueError('use JPEG, PNG or WEBP photo')
        img = ImageOps.exif_transpose(img)

        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGBA')
            background = Image.new('RGBA', img.size, 'white')
            background.paste(img, mask=img.split()[-1])
            img = background
        else:
            img = img.convert('RGBA')

        img.thumbnail((MAX_SIDE, MAX_SIDE))
        name = uuid.uuid4().hex + ".webp"
        img.save(upload_dir() / name, "WEBP", quality=80, method=6)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("That file isn't a valid image.")
    return URL_PREFIX + name

def delete_product_image(url):
    if not url or not url.startswith(URL_PREFIX):
        return
    name = url[len(URL_PREFIX):]
    if name != Path(name).name:        
        return
    (upload_dir() / name).unlink(missing_ok=True)