"""Model-compatible image preprocessing shared with training and inference."""

import cv2
import numpy as np

from services.images import decode_image

IMAGE_SIZE = (224, 224)


def preprocess_image(content: bytes) -> np.ndarray:
    import tensorflow as tf

    image = decode_image(content)
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    image = cv2.resize(image, IMAGE_SIZE, interpolation=cv2.INTER_AREA)
    batch = np.expand_dims(image.astype(np.float32), axis=0)
    return tf.keras.applications.mobilenet_v2.preprocess_input(batch)
