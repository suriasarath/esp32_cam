import hashlib
from io import BytesIO
import logging
import secrets
import uuid

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from PIL import Image, UnidentifiedImageError

from .detection import detect
from .models import APIKey


logger = logging.getLogger(__name__)
User = get_user_model()


@require_http_methods(["GET", "POST"])
def register(request):
    context = {}
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        if not username or not password:
            context["error"] = "Enter both a username and password."
        elif User.objects.filter(username=username).exists():
            context["error"] = "That username is already registered."
        else:
            user = User(username=username)
            try:
                validate_password(password, user)
            except ValidationError as error:
                context["error"] = " ".join(error.messages)
            else:
                user = User.objects.create_user(username=username, password=password)
                raw_key = f"yolo_{secrets.token_urlsafe(32)}"
                APIKey.objects.create(
                    user=user,
                    prefix=raw_key[:12],
                    key_hash=hashlib.sha256(raw_key.encode("utf-8")).hexdigest(),
                )
                context["api_key"] = raw_key
    return render(request, "detector/register.html", context)


@csrf_exempt
@require_POST
def detect_image(request):
    raw_key = request.headers.get("X-API-Key", "")
    if not raw_key:
        return JsonResponse({"error": "Provide your API key in the X-API-Key header."}, status=401)

    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    if not APIKey.objects.filter(key_hash=key_hash).exists():
        return JsonResponse({"error": "Invalid API key."}, status=401)

    uploaded_file = request.FILES.get("image")
    if uploaded_file is not None:
        if uploaded_file.size > settings.MAX_UPLOAD_SIZE:
            return JsonResponse({"error": "Image must be 8 MB or smaller."}, status=413)
        image_bytes = uploaded_file.read()
    elif request.content_type == "image/jpeg":
        if len(request.body) > settings.MAX_UPLOAD_SIZE:
            return JsonResponse({"error": "Image must be 8 MB or smaller."}, status=413)
        image_bytes = request.body
    else:
        return JsonResponse(
            {"error": "Upload a file as multipart field 'image' or send a raw image/jpeg body."},
            status=400,
        )

    try:
        image = Image.open(ContentFile(image_bytes))
        image.verify()
        image = Image.open(ContentFile(image_bytes)).convert("RGB")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
    ):
        return JsonResponse({"error": "The uploaded file is not a valid image."}, status=400)

    try:
        detections, annotated = detect(image)
    except (ImportError, OSError, RuntimeError):
        logger.exception("YOLO detection could not be completed")
        return JsonResponse({"error": "The YOLO model is unavailable. Check server logs."}, status=503)

    output = BytesIO()
    Image.fromarray(annotated).save(output, format="JPEG")
    image_path = default_storage.save(
        f"detections/{uuid.uuid4().hex}.jpg",
        ContentFile(output.getvalue()),
    )

    return JsonResponse(
        {
            "detections": detections,
            "labels": [detection["label"] for detection in detections],
            "annotated_image": request.build_absolute_uri(settings.MEDIA_URL + image_path),
        }
    )
