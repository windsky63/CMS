from django.urls import path
from .views import inbox, center
urlpatterns = [path('notifications/', inbox), path('platform/notifications/inbox/', center)]
