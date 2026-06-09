# transcription/urls.py  —  COMPLETE FILE (replace your existing one)
from .views import register_view
from django.urls import path
from . import views
from .views import export_pdf


urlpatterns = [
    path('',                              views.dashboard,            name='dashboard'),
    path('upload/',                       views.upload_audio,         name='upload_audio'),
    path('document/<int:pk>/',            views.view_document,        name='view_document'),
    path('document/<int:pk>/export/pdf/', views.export_pdf,           name='export_pdf'),
    path('admin-dashboard/',              views.admin_dashboard,      name='admin_dashboard'),
    path('register/',                     register_view,              name='register'),
    path('document/<int:pk>/download/', views.export_pdf,             name='download_pdf'),
    path('list/',                         views.transcription_list,   name='transcription_list'),
    path('record/<int:pk>/',              views.transcription_detail, name='transcription_detail'),
    path('search/',                       views.search_patient,       name='search_patient'),
    path('patient/<str:patient_name>/',   views.patient_history,      name='patient_history'),
    path('record/<int:pk>/edit/',         views.edit_transcription,   name='edit_transcription'),

]