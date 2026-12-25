from django.urls import path
from . import views

urlpatterns = [path('pcf_idf/uploads/', views.upload), path('pcf_idf/jobs/<int:job_id>/result/', views.result)]
urlpatterns += [path('pcf_idf/sources/files/', views.source_files), path('pcf_idf/runs/', views.run)]
urlpatterns += [path('pcf_idf/sources/selection/',views.selection_preview)]
