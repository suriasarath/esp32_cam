from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def get_model():
    from ultralytics import YOLO

    return YOLO(settings.YOLO_MODEL)


def detect(image):
    result = get_model().predict(
        source=image,
        imgsz=640,
        conf=0.25,
        verbose=False,
    )[0]
    detections = []

    for box in result.boxes:
        coordinates = box.xyxy[0].tolist()
        class_id = int(box.cls[0].item())
        detections.append(
            {
                "label": result.names[class_id],
                "confidence": round(float(box.conf[0].item()), 4),
                "location": {
                    "x1": round(coordinates[0]),
                    "y1": round(coordinates[1]),
                    "x2": round(coordinates[2]),
                    "y2": round(coordinates[3]),
                },
            }
        )

    annotated = result.plot()
    return detections, annotated[:, :, ::-1]
