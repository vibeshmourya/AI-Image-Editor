from django.conf import settings
from django.db import models


class UploadedImage(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='uploads/%Y/%m/')
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_filename


class ProcessedImage(models.Model):
    TOOL_SKETCH = 'sketch'
    TOOL_BACKGROUND_REMOVAL = 'background_removal'
    TOOL_BACKGROUND_BLUR = 'background_blur'
    TOOL_ENHANCEMENT = 'enhancement'
    TOOL_FACE_SWAP = 'face_swap'
    TOOL_TEXT_REMOVAL = 'text_removal'
    TOOL_OBJECT_REMOVAL = 'object_removal'
    TOOL_CHOICES = (
        (TOOL_SKETCH, 'Sketch Generator'),
        (TOOL_BACKGROUND_REMOVAL, 'Background Removal'),
        (TOOL_BACKGROUND_BLUR, 'Background Blur'),
        (TOOL_ENHANCEMENT, 'Image Enhancement'),
        (TOOL_FACE_SWAP, 'Face Swap'),
        (TOOL_TEXT_REMOVAL, 'Text Removal'),
        (TOOL_OBJECT_REMOVAL, 'Object Removal'),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    uploaded_image = models.ForeignKey(UploadedImage, on_delete=models.CASCADE)
    image = models.ImageField(upload_to='processed/%Y/%m/')
    tool = models.CharField(max_length=40, choices=TOOL_CHOICES)
    operation_name = models.CharField(max_length=120, blank=True)
    processing_summary = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.operation_name or self.get_tool_display()} for {self.uploaded_image}'


class ProcessingTask(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_RUNNING = 'running'
    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_RUNNING, 'Running'),
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    uploaded_image = models.ForeignKey(UploadedImage, on_delete=models.CASCADE)
    processed_image = models.ForeignKey(ProcessedImage, on_delete=models.SET_NULL, blank=True, null=True)
    task_id = models.CharField(max_length=255, blank=True)
    tool = models.CharField(max_length=80, choices=ProcessedImage.TOOL_CHOICES)
    operation_name = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    progress = models.PositiveSmallIntegerField(default=0)
    message = models.TextField(blank=True)
    parameters = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.tool} - {self.status}'
