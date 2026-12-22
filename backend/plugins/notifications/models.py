from django.db import models
from django.conf import settings

class Notification(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    key = models.CharField(max_length=160)
    title = models.CharField(max_length=200)
    instance_id = models.PositiveBigIntegerField(null=True, blank=True)
    resource = models.JSONField(default=dict)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','key'], name='notification_user_key')]
