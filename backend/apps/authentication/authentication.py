from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.accounts.models import AccountStatus

from .models import UserSession


class SessionBoundJWTAuthentication(JWTAuthentication):
    """Access tokens are valid only while their session is alive and the account is in good standing.
    This makes logout, 'sign out other devices' and suspension take effect immediately."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        sid = token.payload.get("sid")
        session = UserSession.objects.filter(id=sid, user=user, revoked_at__isnull=True).first() if sid else None
        if session is None:
            raise AuthenticationFailed("Session is no longer valid.", code="session_revoked")
        if user.status not in (AccountStatus.ACTIVE, AccountStatus.UNDER_REVIEW):
            raise AuthenticationFailed("This account can't be used right now.", code="account_unavailable")
        request.session_id = session.id
        return user, token
