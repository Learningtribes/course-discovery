from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = 'course_discovery.apps.core'
    verbose_name = 'Core'

    def ready(self):
        super().ready()
        from course_discovery.apps.core import checks  # pylint: disable=unused-import