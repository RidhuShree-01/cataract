"""Train a patient-separated binary MobileNetV2 classifier from a CSV manifest."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import classification_report, confusion_matrix

IMAGE_SIZE = (224, 224)
CLASS_NAMES = ["cataract", "normal"]


def split_by_patient(frame: pd.DataFrame, seed: int = 42):
    required = {"image_path", "label", "patient_id"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Manifest must contain columns: {', '.join(sorted(required))}")
    frame = frame.dropna(subset=list(required)).copy()
    frame["label"] = frame["label"].str.strip().str.lower()
    if set(frame["label"].unique()) != set(CLASS_NAMES):
        raise ValueError("Manifest labels must include exactly 'cataract' and 'normal'.")
    if frame["patient_id"].nunique() < 5:
        raise ValueError("At least five distinct patient IDs are required for grouped train/validation/test splits.")

    outer = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=seed)
    train_validation_idx, test_idx = next(outer.split(frame, groups=frame["patient_id"]))
    train_validation = frame.iloc[train_validation_idx]
    test = frame.iloc[test_idx]

    validation_fraction_of_remaining = 0.15 / 0.85
    inner = GroupShuffleSplit(n_splits=1, test_size=validation_fraction_of_remaining, random_state=seed + 1)
    train_idx, validation_idx = next(inner.split(train_validation, groups=train_validation["patient_id"]))
    train = train_validation.iloc[train_idx]
    validation = train_validation.iloc[validation_idx]

    partitions = {"train": train, "validation": validation, "test": test}
    for name, partition in partitions.items():
        missing = set(CLASS_NAMES) - set(partition["label"].unique())
        if missing:
            raise ValueError(f"The {name} split does not include both required classes.")
    group_sets = {name: set(partition["patient_id"]) for name, partition in partitions.items()}
    if (
        group_sets["train"] & group_sets["validation"]
        or group_sets["train"] & group_sets["test"]
        or group_sets["validation"] & group_sets["test"]
    ):
        raise RuntimeError("Patient leakage detected between data splits.")
    return train, validation, test


def load_image(path: str, label: int):
    contents = tf.io.read_file(path)
    image = tf.io.decode_image(contents, channels=3, expand_animations=False)
    image.set_shape([None, None, 3])
    image = tf.image.resize(image, IMAGE_SIZE)
    image = tf.keras.applications.mobilenet_v2.preprocess_input(tf.cast(image, tf.float32))
    return image, label


def make_dataset(frame: pd.DataFrame, batch_size: int, training: bool):
    labels = frame["label"].map({name: index for index, name in enumerate(CLASS_NAMES)}).to_numpy(dtype=np.int32)
    dataset = tf.data.Dataset.from_tensor_slices((frame["image_path"].to_numpy(), labels))
    if training:
        dataset = dataset.shuffle(len(frame), seed=42, reshuffle_each_iteration=True)
    dataset = dataset.map(load_image, num_parallel_calls=tf.data.AUTOTUNE)
    return dataset.batch(batch_size).prefetch(tf.data.AUTOTUNE)


def build_model():
    augmentation = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal"),
            tf.keras.layers.RandomRotation(0.04),
            tf.keras.layers.RandomZoom(0.08),
        ],
        name="training_augmentation",
    )
    base = tf.keras.applications.MobileNetV2(
        input_shape=(*IMAGE_SIZE, 3),
        include_top=False,
        weights="imagenet",
    )
    base.trainable = False
    inputs = tf.keras.Input(shape=(*IMAGE_SIZE, 3))
    x = augmentation(inputs)
    x = base(x, training=False)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.25)(x)
    outputs = tf.keras.layers.Dense(len(CLASS_NAMES), activation="softmax")(x)
    model = tf.keras.Model(inputs, outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy", tf.keras.metrics.AUC(name="auc")],
    )
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("dataset/manifest.csv"))
    parser.add_argument("--output", type=Path, default=Path("model"))
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1:
        parser.error("--epochs and --batch-size must be positive.")
    tf.keras.utils.set_random_seed(args.seed)

    manifest_path = args.manifest.resolve()
    frame = pd.read_csv(manifest_path, dtype={"patient_id": str, "label": str})
    frame["image_path"] = frame["image_path"].map(
        lambda value: str((manifest_path.parent / value).resolve())
        if not Path(value).is_absolute()
        else str(Path(value).resolve())
    )
    missing_files = [path for path in frame["image_path"] if not Path(path).is_file()]
    if missing_files:
        raise FileNotFoundError(f"{len(missing_files)} manifest image path(s) do not exist.")
    train, validation, test = split_by_patient(frame, seed=args.seed)
    partitions = {"train": train, "validation": validation, "test": test}
    print(
        "Patient-separated split sizes: "
        f"train={len(train)} ({train['patient_id'].nunique()} patients), "
        f"validation={len(validation)} ({validation['patient_id'].nunique()} patients), "
        f"test={len(test)} ({test['patient_id'].nunique()} patients)"
    )

    model = build_model()
    model.fit(
        make_dataset(train, args.batch_size, training=True),
        validation_data=make_dataset(validation, args.batch_size, training=False),
        epochs=args.epochs,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True),
        ],
    )
    test_metrics = model.evaluate(make_dataset(test, args.batch_size, training=False), return_dict=True)
    predictions = model.predict(make_dataset(test, args.batch_size, training=False), verbose=0).argmax(axis=1)
    actual = test["label"].map({name: index for index, name in enumerate(CLASS_NAMES)}).to_numpy()
    report = classification_report(actual, predictions, target_names=CLASS_NAMES, output_dict=True, zero_division=0)
    args.output.mkdir(parents=True, exist_ok=True)
    model.save(args.output / "cataract_mobilenetv2.keras")
    (args.output / "classes.json").write_text(json.dumps(CLASS_NAMES, indent=2), encoding="utf-8")
    evaluation = {
        "test_metrics": {key: float(value) for key, value in test_metrics.items()},
        "classification_report": report,
        "confusion_matrix": confusion_matrix(actual, predictions).tolist(),
        "patient_counts": {name: int(part["patient_id"].nunique()) for name, part in partitions.items()},
        "note": "Experimental evaluation only; obtain appropriate independent clinical validation before use.",
    }
    (args.output / "evaluation.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    print(json.dumps(evaluation, indent=2))


if __name__ == "__main__":
    main()
