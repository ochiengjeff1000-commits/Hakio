from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError

from .models import Notification


def _row(n):
    return {"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "read": n.read_at is not None,
            "created_at": n.created_at}


class NotificationListView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([_row(n) for n in Notification.objects.filter(user=request.user)[:50]])


class NotificationReadView(APIView):
    @extend_schema(request=None, responses=dict)
    def post(self, request, notification_id):
        n = Notification.objects.filter(id=notification_id, user=request.user).first()
        if not n:
            raise ApiError("not_found", "Notification not found.", 404)
        if not n.read_at:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at"])
        return Response(_row(n))


class NotificationReadAllView(APIView):
    @extend_schema(request=None, responses=dict)
    def post(self, request):
        n = Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": n})
