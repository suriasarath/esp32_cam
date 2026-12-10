"""Send a local image to the running YOLO detection API and verify its response."""

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_URL = "http://127.0.0.1:8000/api/detect/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Path to a JPEG image to upload")
    parser.add_argument("--url", default=DEFAULT_URL, help="Detection endpoint URL")
    args = parser.parse_args()

    if not args.image.is_file():
        parser.error(f"Image file does not exist: {args.image}")

    api_key = os.environ.get("YOLO_API_KEY") or getpass.getpass("API key: ")
    if not api_key:
        parser.error("An API key is required.")

    request = urllib.request.Request(
        args.url,
        data=args.image.read_bytes(),
        headers={
            "Content-Type": "image/jpeg",
            "X-API-Key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        print(f"API returned HTTP {error.code}: {details}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"Could not reach the detection API: {error}", file=sys.stderr)
        return 1
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        print(f"API did not return valid JSON: {error}", file=sys.stderr)
        return 1

    detections = result.get("detections")
    labels = result.get("labels")
    annotated_image = result.get("annotated_image")
    if not isinstance(detections, list) or not isinstance(annotated_image, str):
        print("API response is missing detections or annotated_image.", file=sys.stderr)
        print(json.dumps(result, indent=2))
        return 1
    if not isinstance(labels, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("label"), str)
        for item in detections
    ):
        print("API response is missing labels.", file=sys.stderr)
        print(json.dumps(result, indent=2))
        return 1

    print(f"Success: found {len(detections)} object(s).")
    print(f"Labels: {', '.join(labels) if labels else '(none detected)'}")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
