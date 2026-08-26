import logging
import threading
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile

from .models import ProcessedImage, ProcessingTask, UploadedImage
from .services.images import (
    blur_background,
    remove_background,
    remove_object,
    remove_text,
    swap_faces,
)

logger = logging.getLogger(__name__)

try:
    from celery import shared_task
except ImportError:
    class _EagerResult:
        def __init__(self):
            self.id = f'local-{uuid4().hex}'

    class _LocalTask:
        def __init__(self, func):
            self.func = func

        def delay(self, *args, **kwargs):
            self.func(*args, **kwargs)
            return _EagerResult()

        def __call__(self, *args, **kwargs):
            return self.func(*args, **kwargs)

    def shared_task(func):
        return _LocalTask(func)


@shared_task
def run_processing_task(task_id):
    try:
        task = ProcessingTask.objects.select_related('uploaded_image', 'user').get(pk=task_id)
    except ProcessingTask.DoesNotExist:
        return

    _mark_running(task, 15, 'Processing started.')

    try:
        name, content = _run_tool(task)
        processed = ProcessedImage.objects.create(
            user=task.user,
            uploaded_image=task.uploaded_image,
            tool=task.tool,
            operation_name=task.operation_name,
        )
        processed.image.save(name, content, save=True)
        task.processed_image = processed
        task.status = ProcessingTask.STATUS_SUCCESS
        task.progress = 100
        task.message = 'Processing complete.'
        task.save()
    except Exception as exc:
        task.status = ProcessingTask.STATUS_FAILED
        task.progress = 100
        task.message = str(exc)
        task.save()


def enqueue_processing_task(task):
    """
    Enqueues the processing task via Celery.
    If Celery is configured in eager mode, or if Redis/Broker is unavailable,
    it falls back to asynchronous thread execution so the web application never crashes.
    """
    eager_mode = getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False)
    if eager_mode:
        thread = threading.Thread(target=run_processing_task, args=(task.pk,), daemon=True)
        thread.start()
        task.task_id = f'local-thread-{task.pk}'
        task.save(update_fields=['task_id', 'updated_at'])
        return task

    try:
        async_result = run_processing_task.delay(task.pk)
        task.task_id = getattr(async_result, 'id', '')
        task.save(update_fields=['task_id', 'updated_at'])
        return task
    except Exception as exc:
        logger.warning("Celery broker unavailable (%s). Falling back to background thread.", exc)
        thread = threading.Thread(target=run_processing_task, args=(task.pk,), daemon=True)
        thread.start()
        task.task_id = f'fallback-thread-{task.pk}'
        task.save(update_fields=['task_id', 'updated_at'])
        return task


def cancel_processing_task(task):
    if task.status not in {ProcessingTask.STATUS_PENDING, ProcessingTask.STATUS_RUNNING}:
        return task
    if task.task_id and not task.task_id.startswith(('local-', 'fallback-')):
        try:
            from imagestudio.celery import app
            if app:
                app.control.revoke(task.task_id, terminate=True)
        except Exception:
            pass
    task.status = ProcessingTask.STATUS_FAILED
    task.progress = 100
    task.message = 'Processing was canceled.'
    task.save(update_fields=['status', 'progress', 'message', 'updated_at'])
    return task


def _run_tool(task):
    if task.tool == ProcessedImage.TOOL_BACKGROUND_REMOVAL:
        _mark_running(task, 40, 'Removing background (segmenting foreground)...')
        result = remove_background(task.uploaded_image)
        _mark_running(task, 90, 'Finalizing transparent cutout...')
        return result

    if task.tool == ProcessedImage.TOOL_BACKGROUND_BLUR:
        _mark_running(task, 40, 'Segmenting subject...')
        blur_intensity = task.parameters.get('blur_intensity', 25)
        result = blur_background(task.uploaded_image, blur_intensity)
        _mark_running(task, 90, 'Applying depth blur...')
        return result

    if task.tool == ProcessedImage.TOOL_FACE_SWAP:
        _mark_running(task, 40, 'Detecting and swapping faces...')
        source_upload = UploadedImage.objects.get(pk=task.parameters['source_upload_id'], user=task.user)
        result = swap_faces(source_upload, task.uploaded_image)
        _mark_running(task, 90, 'Blending face features...')
        return result

    if task.tool == ProcessedImage.TOOL_TEXT_REMOVAL:
        _mark_running(task, 40, 'Detecting text regions...')
        threshold = task.parameters.get('confidence_threshold', 0.4)
        result = remove_text(task.uploaded_image, threshold)
        _mark_running(task, 90, 'Inpainting text area...')
        return result

    if task.tool == ProcessedImage.TOOL_OBJECT_REMOVAL:
        _mark_running(task, 40, 'Segmenting selected object...')
        region = {
            'x': task.parameters['x'],
            'y': task.parameters['y'],
            'width': task.parameters['width'],
            'height': task.parameters['height'],
        }
        result = remove_object(task.uploaded_image, region)
        _mark_running(task, 90, 'Inpainting object area...')
        return result

    raise ValueError(f'Unsupported queued tool: {task.tool}')


def _mark_running(task, progress, message):
    task.status = ProcessingTask.STATUS_RUNNING
    task.progress = progress
    task.message = message
    task.save(update_fields=['status', 'progress', 'message', 'updated_at'])
