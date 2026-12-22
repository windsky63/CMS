from django.urls import path
from . import directory_views as views
urlpatterns=[
    path('',views.catalog),
    path('picker/',views.picker),
    path('departments/',views.departments),
    path('departments/<int:department_id>/',views.department),
    path('members/<int:user_id>/',views.person),
    path('dictionaries/',views.dictionaries),
    path('dictionaries/<int:dictionary_id>/',views.dictionary),
]
