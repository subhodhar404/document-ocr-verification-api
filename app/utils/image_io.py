from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}


def decode_image(file_bytes: bytes) -> Image.Image | None:
    """Decode uploaded bytes as an RGB image, honoring EXIF orientation."""
    try:
        image = Image.open(BytesIO(file_bytes))
        image = ImageOps.exif_transpose(image)
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _resize_if_small(gray: np.ndarray) -> np.ndarray:
    """Upscale small scans so OCR has more pixels to read."""
    height, width = gray.shape[:2]
    shortest_side = min(height, width)

    if shortest_side >= 900:
        return gray

    scale = min(2.5, max(1.0, 900 / max(shortest_side, 1)))
    return cv2.resize(
        gray,
        None,
        fx=scale,
        fy=scale,
        interpolation=cv2.INTER_CUBIC,
    )


def preprocess_for_ocr(image: Image.Image) -> list[Image.Image]:
    """Create conservative image variants for Tesseract OCR."""
    rgb = image.convert("RGB")
    np_rgb = np.array(rgb)
    gray = cv2.cvtColor(np_rgb, cv2.COLOR_RGB2GRAY)
    gray = _resize_if_small(gray)
    upscaled = cv2.resize(
        gray,
        None,
        fx=2.0,
        fy=2.0,
        interpolation=cv2.INTER_CUBIC,
    )

    # Denoising and thresholding help with compressed or low-contrast uploads.
    denoised = cv2.fastNlMeansDenoising(gray, None, h=8, templateWindowSize=7, searchWindowSize=21)
    upscaled_denoised = cv2.fastNlMeansDenoising(
        upscaled,
        None,
        h=8,
        templateWindowSize=7,
        searchWindowSize=21,
    )
    adaptive = cv2.adaptiveThreshold(
        upscaled_denoised,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        35,
        11,
    )

    return [
        rgb,
        Image.fromarray(gray),
        Image.fromarray(upscaled),
        Image.fromarray(denoised),
        Image.fromarray(upscaled_denoised),
        Image.fromarray(adaptive),
    ]
