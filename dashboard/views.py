from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from processing.forms import ImageUploadForm
from processing.models import ProcessedImage, ProcessingTask, UploadedImage


def home(request):
    return render(request, 'dashboard/home.html')


@login_required
def dashboard(request):
    operation = request.GET.get('operation', '')
    date = request.GET.get('date', '')
    uploads = UploadedImage.objects.filter(user=request.user).order_by('-created_at')[:8]
    processed = ProcessedImage.objects.filter(user=request.user).order_by('-created_at')
    if operation:
        processed = processed.filter(tool=operation)
    if date:
        processed = processed.filter(created_at__date=date)
    processed = processed[:8]
    tasks = ProcessingTask.objects.filter(user=request.user).order_by('-created_at')[:8]
    return render(
        request,
        'dashboard/dashboard.html',
        {
            'upload_form': ImageUploadForm(),
            'uploads': uploads,
            'processed_images': processed,
            'tasks': tasks,
            'operation_filter': operation,
            'date_filter': date,
            'operation_choices': ProcessedImage.TOOL_CHOICES,
        },
    )
