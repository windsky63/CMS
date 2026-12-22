from django.urls import path
from .views import workflows
urlpatterns = [
    path('workflows/definitions/', workflows.definitions),
    path('workflows/instances/', workflows.instances),
    path('workflows/instances/<int:instance_id>/', workflows.detail),
]
