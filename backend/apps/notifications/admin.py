from django.contrib import admin

from .models import EmailDeliveryRecord, Notification, NotificationPreference

admin.site.register([Notification, NotificationPreference, EmailDeliveryRecord])
