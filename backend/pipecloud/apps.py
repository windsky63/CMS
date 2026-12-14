from django.apps import AppConfig


class PipecloudConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'pipecloud'

    def ready(self):
        from . import business_table_signals  # noqa: F401

