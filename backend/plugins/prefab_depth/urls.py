from django.urls import path
from . import views

urlpatterns = [path('prefab_depth/configuration/', views.configuration),
               path('prefab_depth/sources/selection/',views.selection_preview),
               path('prefab_depth/sources/files/', views.source_files),
               path('prefab_depth/runs/', views.run),
               path('prefab_depth/uploads/', views.upload),
               path('prefab_depth/jobs/<int:job_id>/result/', views.result)]
