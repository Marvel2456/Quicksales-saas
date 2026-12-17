from django.apps import AppConfig


class ImsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ims'
    
    def ready(self):
        from ims.utils.image_optimizer import configure_pillow
        configure_pillow()
        import ims.signals
        import ims.cache_signals  # Import cache invalidation signals
