# ESP32-CAM YOLO detection MVP

This Django MVP creates a one-time API key for each registered user and uses
Ultralytics YOLO to detect objects in images uploaded by an ESP32-CAM. The API
returns each object's label, confidence, pixel bounding box (`x1`, `y1`, `x2`,
`y2`), a top-level list of labels, and a URL for the annotated image.

## Setup

Run these commands from this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r req.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

Open `http://127.0.0.1:8000/` to register. Copy the API key when it is
displayed; it cannot be retrieved later. Ultralytics downloads the default
`yolov8n.pt` model the first time inference runs. Set `YOLO_MODEL` to use a
different Ultralytics model file.

## Detection API

`POST /api/detect/` accepts either a multipart upload with field `image` or a
raw JPEG request body. Include `X-API-Key: <your-key>`. The response contains
`detections` and `annotated_image`; each detection's `location` uses pixel
coordinates from the top-left corner of the original image. Uploads are
limited to 8 MB.

Example from PowerShell:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/detect/ `
  -H "X-API-Key: YOUR_API_KEY" `
  -F "image=@photo.jpg"
```

For a quick live test, start the Django server and run:

```powershell
python test_api.py photo.jpg
```

The script prompts for your API key without displaying it. Alternatively, set
`YOLO_API_KEY` in your environment before running it.

## ESP32-CAM

Configure `DETECTION_API_URL` in `esp32cam_test1.ino` to use the computer's
LAN IP address (not `127.0.0.1`) and set `DETECTION_API_KEY` to the key from
registration. The sketch keeps its camera stream and also posts one JPEG every
10 seconds to the detection endpoint. The ESP32 and Django server must be on
the same reachable network. Do not expose this development server directly to
the public internet.

For an isolated upload test, open `esp32cam_api_test\esp32cam_api_test.ino` as
its own Arduino sketch. Set its Wi-Fi credentials, Django computer LAN IP, and
API key, then upload it to an AI Thinker ESP32-CAM. Open Serial Monitor at
115200 baud to see the HTTP response and detected labels. It sends a photo
immediately after connecting and then every 10 seconds.

## Tests

```powershell
python manage.py test
```

## Render deployment

Do not use `python manage.py runserver 0.0.0.0:80` for deployment. Use the
included `render.yaml` configuration:

- Build: `pip install -r req.txt && python manage.py migrate`
- Start: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --timeout 300 --graceful-timeout 60`
- Set `DJANGO_DEBUG=0`
- Set `DJANGO_ALLOWED_HOSTS` to the deployed hostname
- Keep `DJANGO_DB_PATH` and `DJANGO_MEDIA_ROOT` on a mounted persistent disk
