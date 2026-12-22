from django.urls import path
from . import views as core
from . import board_views
urlpatterns = [
    path('projects/<int:project_id>/data-dashboard/board/',board_views.board),
    path('projects/<int:project_id>/data-dashboard/board/drill/',board_views.drill),
    path('projects/<int:project_id>/data-dashboard/board/history/',board_views.history),
    path('projects/<int:project_id>/data-dashboard/', core.dashboard),
]
