from rest_framework import serializers

from .exceptions import ApiError


def validated(serializer_cls, data, **ctx):
    s = serializer_cls(data=data, context=ctx)
    s.is_valid(raise_exception=True)
    return s.validated_data


def page_params(request, default=25, maximum=100):
    try:
        page = max(int(request.query_params.get("page", 1)), 1)
        size = min(max(int(request.query_params.get("page_size", default)), 1), maximum)
    except ValueError:
        raise ApiError("validation_error", "Invalid page parameters.", 400)
    return (page - 1) * size, size


class DecimalMoney(serializers.DecimalField):
    def __init__(self, **kw):
        super().__init__(max_digits=12, decimal_places=2, min_value=1, **kw)
