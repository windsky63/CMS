from django.urls import path
from .views import example

urlpatterns = [path('platform/tutorials/example/', example)]
