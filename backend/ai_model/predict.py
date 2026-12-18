"""Thin inference entry point used by the API; implementation lives in services.inference."""

from services.inference import ModelUnavailableError, predict_image

__all__ = ["ModelUnavailableError", "predict_image"]
