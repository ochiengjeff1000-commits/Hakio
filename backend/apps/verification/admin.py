from django.contrib import admin

from .models import IdentityVerification, VerificationEvent, VerificationEvidence

admin.site.register([IdentityVerification, VerificationEvidence, VerificationEvent])
