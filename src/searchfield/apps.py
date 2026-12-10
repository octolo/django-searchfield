"""Django application configuration."""

from django.apps import AppConfig


class SearchfieldConfig(AppConfig):
    """Application that exposes the search-field management command."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "searchfield"
    verbose_name = "Search field"
