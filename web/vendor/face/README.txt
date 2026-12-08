Face model for "Find me" (laptop only; never sent to phones).

From @vladmandic/face-api 1.7.15 (MIT licence, see LICENSE), https://github.com/vladmandic/face-api
- face-api.js: dist/face-api.js, which bundles TensorFlow.js 4.22.0 (Apache-2.0, see LICENSE-tensorflowjs.txt)
- ssd_mobilenetv1_model*: face detector
- face_landmark_68_model*: face landmarks (to line faces up)
- face_recognition_model*: 128-number face descriptors

Files are unchanged copies. Nothing is downloaded at runtime: chhobighor.py serves
them at /vendor/face/<name> (FACE_FILES) to the laptop's own browser.
