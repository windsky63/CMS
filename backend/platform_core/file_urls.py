from django.urls import path
from . import file_views as views

urlpatterns = [
    path('retention/', views.retention),
    path('folders/', views.folders),
    path('folders/<int:folder_id>/', views.folder_detail),
    path('move/', views.move),
    path('uploads/',views.start_upload),
    path('uploads/<uuid:session_id>/',views.upload_chunk),
    path('uploads/<uuid:session_id>/complete/',views.finish_upload),
    path('', views.collection),
    path('<int:file_id>/', views.detail),
    path('<int:file_id>/content/', views.content),
    path('<int:file_id>/restore/', views.restore),
    path('<int:file_id>/references/', views.reference),
]
