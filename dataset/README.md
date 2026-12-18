# Dataset manifest

Training expects a manifest at `dataset/manifest.csv` with columns:

```csv
image_path,label,patient_id
images/example_001.png,normal,patient_001
images/example_002.jpg,cataract,patient_002
```

Labels must be exactly `normal` and `cataract`; paths may be relative to the manifest or absolute. `patient_id` must be a stable, non-identifying grouping key that keeps every image from one patient in a single split. The trainer creates patient-disjoint training, validation, and held-out test sets and verifies that both labels appear in all three. It refuses to train if the groups or labels are insufficient. Do not put direct patient identifiers in the manifest.

No dataset or pretrained cataract classifier is included. Obtain a dataset only when its license, consent, provenance, image quality, and intended-use terms have been reviewed. The included MobileNetV2 training script is a starting point for research and does not by itself establish clinical validity.
