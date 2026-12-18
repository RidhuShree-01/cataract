import os
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
ALLOWED_FORMATS = {"JPEG", "PNG"}
MAX_IMAGE_DIMENSION = 10000


class ImageValidationError(ValueError):
    pass


def decode_image(content: bytes) -> np.ndarray:
    if not content:
        raise ImageValidationError("The uploaded image is empty.")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ImageValidationError("The uploaded file is not a readable JPG or PNG image.")
    height, width = image.shape[:2]
    if width < 32 or height < 32:
        raise ImageValidationError("Image dimensions must be at least 32 by 32 pixels.")
    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
        raise ImageValidationError("Image dimensions are too large to process.")
    return image


def validate_image(filename: str, content: bytes) -> None:
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ImageValidationError("Only JPG, JPEG, and PNG images are accepted.")
    decode_image(content)


def save_private_image(content: bytes, original_filename: str) -> Path:
    extension = Path(original_filename).suffix.lower()
    if extension == ".jpeg":
        extension = ".jpg"
    if extension not in {".jpg", ".png"}:
        raise ImageValidationError("Only JPG, JPEG, and PNG images are accepted.")
    base = Path(os.getenv("PRIVATE_IMAGE_DIR", Path(__file__).resolve().parents[2] / "storage" / "images"))
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{uuid4().hex}{extension}"
    image = decode_image(content)
    encode_options = [cv2.IMWRITE_JPEG_QUALITY, 95] if extension == ".jpg" else [cv2.IMWRITE_PNG_COMPRESSION, 3]
    success, sanitized = cv2.imencode(extension, image, encode_options)
    if not success:
        raise ImageValidationError("The uploaded image could not be safely stored.")
    path.write_bytes(sanitized.tobytes())
    return path
