import cv2


def pick_best_face(faces):
    if not faces:
        return None

    def area(face):
        x1, y1, x2, y2 = face.bbox
        return max(0, x2 - x1) * max(0, y2 - y1)

    return max(faces, key=area)


def filter_usable_references(image_paths, face_engine, min_det_score=0.50):
    """Keep only reference images where a confident single face was found.

    TMDB profile photos are sometimes group shots, heavily stylized, or
    mistagged -- this rejects images we can't get a clean face crop from
    rather than letting a bad reference silently poison recognition.
    """
    usable = []
    rejected = []

    for image_path in image_paths:
        image = cv2.imread(str(image_path))

        if image is None:
            rejected.append((image_path, "could not read image"))
            continue

        faces = face_engine.detect_faces(image)
        best_face = pick_best_face(faces)

        if best_face is None:
            rejected.append((image_path, "no face detected"))
            continue

        if best_face.det_score < min_det_score:
            rejected.append((image_path, f"low detection confidence ({best_face.det_score:.2f})"))
            continue

        usable.append(image_path)

    return usable, rejected
