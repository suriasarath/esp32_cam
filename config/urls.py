from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path

from detector.views import detect_image, register


urlpatterns = [
    path("", register, name="register"),
    path("admin/", admin.site.urls),
    path("api/detect/", detect_image, name="detect"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
