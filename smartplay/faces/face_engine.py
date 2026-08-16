import os
from pathlib import Path

import numpy as np
import onnxruntime as ort

ort.preload_dlls(directory="")

from insightface import model_zoo
from insightface.app import FaceAnalysis


class FaceEngine:
    def __init__(self):
        self.providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        self.detection_size = self.get_detection_size()

        # Detection only. Face embeddings are calculated separately when needed.
        self.detector = FaceAnalysis(
            name="buffalo_l",
            allowed_modules=["detection"],
            providers=self.providers,
        )

        if self.detection_size is None:
            self.detector.prepare(ctx_id=0)
        else:
            self.detector.prepare(ctx_id=0, det_size=(self.detection_size, self.detection_size))

        recognition_model_path = Path.home() / ".insightface" / "models" / "buffalo_l" / "w600k_r50.onnx"

        if not recognition_model_path.exists():
            raise FileNotFoundError(f"Recognition model not found: {recognition_model_path}")

        self.recognition_model = model_zoo.get_model(str(recognition_model_path), providers=self.providers)
        self.recognition_model.prepare(ctx_id=0)

    def get_detection_size(self):
        value = os.environ.get("SMARTPLAY_FACE_DET_SIZE")

        # 320 measured identical detections to 512 on real footage (SCRFD's
        # forward cost isn't actually the bottleneck; ArcFace recognition on
        # fixed 112x112 crops is), so use the smaller/cheaper size by default.
        if value is None:
            return 320

        value = value.strip().lower()

        # Useful for testing InsightFace's automatic multi-scale mode.
        if value == "auto":
            return None

        try:
            detection_size = int(value)
        except ValueError:
            raise ValueError("SMARTPLAY_FACE_DET_SIZE must be an integer or 'auto'.")

        if detection_size <= 0:
            raise ValueError("SMARTPLAY_FACE_DET_SIZE must be greater than zero.")

        return detection_size

    def detect_faces(self, image):
        return self.detector.get(image)

    def get_embedding(self, image, face):
        embedding = self.recognition_model.get(image, face)
        embedding = embedding.astype(np.float32)

        norm = np.linalg.norm(embedding)

        if norm == 0:
            return None

        return embedding / norm

    def compare_embeddings(self, embedding_a, embedding_b):
        return float(np.dot(embedding_a, embedding_b))
