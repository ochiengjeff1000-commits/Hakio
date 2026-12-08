from django.contrib import admin

from .models import Permission, Role, RoleRequest, UserRole

admin.site.register([Permission, Role, UserRole, RoleRequest])
