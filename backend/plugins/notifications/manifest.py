from platform_core.registry import Plugin
plugin = Plugin(id='notifications', version='1.1.0', django_app='plugins.notifications.apps.NotificationsConfig', requires=('approval',), dependency_versions={'approval':'>=1.0.0,<2.0.0'}, urls='plugins.notifications.urls', setup='plugins.notifications.handlers.setup', permission_rules=(('notifications/', ('GET','PATCH'), 'project.view'),))
