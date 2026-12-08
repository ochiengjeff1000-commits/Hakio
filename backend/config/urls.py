from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health(request):
    return JsonResponse({"status": "ok", "service": "hakio-api"})


api_v1 = [
    path("health/", health),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("", include("apps.authentication.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.organizations.urls")),
    path("", include("apps.access.urls")),
    path("", include("apps.verification.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.products.urls")),
    path("", include("apps.lifecycle.urls")),
    path("", include("apps.trust.urls")),
    path("", include("apps.marketplace.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.ai.urls")),
]

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
]
# Profile photos are public-by-URL avatars. Nginx serves /media/ in production (see deploy/nginx.conf).
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
