import hashlib
import io
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
import numpy as np
from PIL import Image

from .models import APIKey


class RegistrationTests(TestCase):
    def test_registration_rejects_weak_password(self):
        response = self.client.post(
            "/",
            {"username": "camera-user", "password": "short"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="camera-user").exists())

    def test_registration_shows_key_once_and_stores_only_hash(self):
        response = self.client.post(
            "/",
            {"username": "camera-user", "password": "a-strong-test-password"},
        )

        self.assertEqual(response.status_code, 200)
        user = get_user_model().objects.get(username="camera-user")
        api_key = APIKey.objects.get(user=user)
        raw_key = response.context["api_key"]
        self.assertTrue(raw_key.startswith("yolo_"))
        self.assertEqual(api_key.key_hash, hashlib.sha256(raw_key.encode()).hexdigest())
        self.assertNotEqual(api_key.key_hash, raw_key)


class DetectionAPITests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.media_settings.enable()
        user = get_user_model().objects.create_user(
            username="camera-user",
            password="a-strong-test-password",
        )
        self.api_key = "yolo_test_key"
        APIKey.objects.create(
            user=user,
            prefix=self.api_key[:12],
            key_hash=hashlib.sha256(self.api_key.encode()).hexdigest(),
        )
        image = Image.new("RGB", (4, 4), "white")
        output = io.BytesIO()
        image.save(output, format="JPEG")
        self.image_bytes = output.getvalue()

    def tearDown(self):
        self.media_settings.disable()
        self.media_dir.cleanup()

    def test_requires_valid_api_key(self):
        response = self.client.post(
            "/api/detect/",
            data=self.image_bytes,
            content_type="image/jpeg",
        )
        self.assertEqual(response.status_code, 401)

    @patch(
        "detector.views.detect",
        return_value=(
            [
                {
                    "label": "person",
                    "confidence": 0.9,
                    "location": {"x1": 0, "y1": 1, "x2": 3, "y2": 4},
                }
            ],
            np.zeros((4, 4, 3), dtype=np.uint8),
        ),
    )
    def test_accepts_raw_jpeg_and_returns_detection_response(self, _detect):
        response = self.client.post(
            "/api/detect/",
            data=self.image_bytes,
            content_type="image/jpeg",
            HTTP_X_API_KEY=self.api_key,
            HTTP_HOST="testserver",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["detections"][0]["label"], "person")
        self.assertEqual(response.json()["labels"], ["person"])
        self.assertEqual(
            response.json()["detections"][0]["location"],
            {"x1": 0, "y1": 1, "x2": 3, "y2": 4},
        )
        self.assertIn("/media/detections/", response.json()["annotated_image"])

    @patch(
        "detector.views.detect",
        return_value=([], np.zeros((4, 4, 3), dtype=np.uint8)),
    )
    def test_accepts_multipart_image_upload(self, _detect):
        response = self.client.post(
            "/api/detect/",
            data={
                "image": SimpleUploadedFile(
                    "camera.jpg",
                    self.image_bytes,
                    content_type="image/jpeg",
                )
            },
            HTTP_X_API_KEY=self.api_key,
        )
        self.assertEqual(response.status_code, 200)

    def test_rejects_invalid_image(self):
        response = self.client.post(
            "/api/detect/",
            data=b"not an image",
            content_type="image/jpeg",
            HTTP_X_API_KEY=self.api_key,
        )
        self.assertEqual(response.status_code, 400)
