import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

from ai_model.preprocess import preprocess_image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
configured_model_path = Path(
    os.getenv("CATARACT_MODEL_PATH", PROJECT_ROOT / "model" / "cataract_mobilenetv2.keras")
).expanduser()
MODEL_PATH = configured_model_path if configured_model_path.is_absolute() else PROJECT_ROOT / configured_model_path
CLASS_PATH = MODEL_PATH.with_name("classes.json")


class ModelUnavailableError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_model_bundle():
    if not MODEL_PATH.is_file() or not CLASS_PATH.is_file():
        raise ModelUnavailableError(
            "No trained model is installed. Train and validate the model before enabling inference."
        )
    try:
        import tensorflow as tf

        model = tf.keras.models.load_model(MODEL_PATH)
        classes = json.loads(CLASS_PATH.read_text(encoding="utf-8"))
    except Exception as error:
        raise ModelUnavailableError(
            "The configured model could not be loaded. Check the trained model and TensorFlow installation."
        ) from error
    if not isinstance(classes, list) or len(classes) != 2 or not all(isinstance(item, str) for item in classes):
        raise ModelUnavailableError("The model class metadata is invalid; expected exactly two class names.")
    if not {"normal", "cataract"}.issubset({name.lower() for name in classes}):
        raise ModelUnavailableError("The model must contain both normal and cataract classes.")
    if model.output_shape[-1] != len(classes):
        raise ModelUnavailableError("The model output does not match the saved class metadata.")
    return tf, model, classes


def predict_image(content: bytes) -> dict[str, str | float]:
    tf, model, classes = load_model_bundle()
    batch = preprocess_image(content)
    scores = np.asarray(model.predict(batch, verbose=0))[0]
    if (
        scores.ndim != 1
        or scores.shape[0] != len(classes)
        or not np.isfinite(scores).all()
        or np.any(scores < 0)
        or np.any(scores > 1)
        or not np.isclose(float(scores.sum()), 1.0, atol=1e-2)
    ):
        raise ModelUnavailableError("The configured model returned an invalid prediction output.")
    predicted_index = int(np.argmax(scores))
    predicted_class = classes[predicted_index].strip().lower()
    return {
        "prediction": "Normal" if predicted_class == "normal" else "Cataract Suspected",
        "confidence": float(scores[predicted_index]),
        "model_version": MODEL_PATH.stem,
    }
