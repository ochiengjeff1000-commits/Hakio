from drf_spectacular.extensions import OpenApiAuthenticationExtension


class SessionBoundJWTScheme(OpenApiAuthenticationExtension):
    target_class = "apps.authentication.authentication.SessionBoundJWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
