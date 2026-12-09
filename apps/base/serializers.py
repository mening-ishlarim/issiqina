from django.conf import settings
from rest_framework import serializers


def validate_latitude(value):
    if value is not None and not (-90 <= value <= 90):
        raise serializers.ValidationError("Latitude -90 dan 90 gacha bo'lishi kerak.")
    return value


def validate_longitude(value):
    if value is not None and not (-180 <= value <= 180):
        raise serializers.ValidationError("Longitude -180 dan 180 gacha bo'lishi kerak.")
    return value


class TranslatedFieldsRequiredMixin:
    """Validate that required translated fields receive a base or language-specific value on create."""

    required_translated_fields = ()

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not self.instance:
            langs = [code for code, _ in settings.LANGUAGES]
            for field in self.required_translated_fields:
                candidates = [field, *(f"{field}_{lang}" for lang in langs)]
                if not any(attrs.get(key) for key in candidates):
                    raise serializers.ValidationError(
                        {field: f"'{field}' maydoni kiritilishi shart."}
                    )
        return attrs
