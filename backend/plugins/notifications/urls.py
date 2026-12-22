from django.urls import path
from .views import inbox
urlpatterns = [path('notifications/', inbox)]
