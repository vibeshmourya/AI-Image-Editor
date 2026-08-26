from django.contrib import admin

from .models import ProcessedImage, ProcessingTask, UploadedImage


@admin.register(UploadedImage)
class UploadedImageAdmin(admin.ModelAdmin):
    list_display = ('original_filename', 'user', 'size', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('original_filename', 'user__username')


@admin.register(ProcessedImage)
class ProcessedImageAdmin(admin.ModelAdmin):
    list_display = ('uploaded_image', 'user', 'tool', 'created_at')
    list_filter = ('tool', 'created_at')


@admin.register(ProcessingTask)
class ProcessingTaskAdmin(admin.ModelAdmin):
    list_display = ('tool', 'user', 'status', 'progress', 'updated_at')
    list_filter = ('status', 'tool')
