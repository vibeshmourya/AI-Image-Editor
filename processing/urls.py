from django.urls import path

from . import views

app_name = 'processing'

urlpatterns = [
    path('studio/', views.wizard_upload, name='wizard_upload'),
    path('studio/category/', views.wizard_category, name='wizard_category'),
    path('studio/automatic/', views.wizard_auto, name='wizard_auto'),
    path('studio/tool/', views.wizard_tool, name='wizard_tool'),
    path('studio/configure/', views.wizard_config, name='wizard_config'),
    path('studio/processing/', views.wizard_process, name='wizard_process'),
    path('studio/result/', views.wizard_result, name='wizard_result'),
    path('studio/reset/', views.wizard_reset, name='wizard_reset'),
    path('upload/', views.upload_image, name='upload'),
    path('images/<int:pk>/', views.upload_detail, name='detail'),
    path('images/<int:pk>/sketch/', views.run_sketch, name='sketch'),
    path('images/<int:pk>/background-removal/', views.run_background_removal, name='background_removal'),
    path('images/<int:pk>/background-blur/', views.run_background_blur, name='background_blur'),
    path('images/<int:pk>/enhancement/', views.run_enhancement, name='enhancement'),
    path('images/<int:pk>/face-swap/', views.run_face_swap, name='face_swap'),
    path('images/<int:pk>/text-removal/', views.run_text_removal, name='text_removal'),
    path('images/<int:pk>/object-removal/', views.run_object_removal, name='object_removal'),
    path('tasks/<int:pk>/', views.task_detail, name='task_detail'),
    path('tasks/<int:pk>/cancel/', views.cancel_task, name='cancel_task'),
    path('api/tasks/<int:pk>/', views.api_task_status, name='api_task_status'),
    path('processed/<int:pk>/preview/', views.preview_processed, name='preview'),
    path('processed/<int:pk>/download/', views.download_processed, name='download'),
    path('api/history/', views.api_history, name='api_history'),
]
