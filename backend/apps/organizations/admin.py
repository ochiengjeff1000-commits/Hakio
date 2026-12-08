from django.contrib import admin

from .models import (Organization, OrganizationDocument, OrganizationMember, OrganizationRole, OrganizationVerification)

admin.site.register([Organization, OrganizationMember, OrganizationRole, OrganizationVerification, OrganizationDocument])
