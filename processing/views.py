from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    BackgroundBlurForm,
    EnhancementForm,
    FaceSwapForm,
    ImageUploadForm,
    ObjectRemovalForm,
    TextRemovalForm,
)
from .models import ProcessedImage, ProcessingTask, UploadedImage
from .services.images import (
    auto_enhance_image,
    deblur_image,
    denoise_image,
    enhance_image,
    face_fix_image,
    generate_anime_style,
    generate_sketch,
    restore_face,
    restore_low_light,
    restore_old_photo,
    upscale_image,
)
from .tasks import cancel_processing_task, enqueue_processing_task
from .wizard import (
    CATEGORIES,
    AUTOMATIC_CATEGORIES,
    AUTOMATIC_WORKFLOWS,
    QUEUED_TOOLS,
    MANUAL_CATEGORIES,
    TOOL_LOOKUP,
    TOOLS,
    WIZARD_STEPS,
    clear_wizard_state,
    get_wizard_state,
    save_wizard_state,
)


@login_required
@require_POST
def upload_image(request):
    form = ImageUploadForm(request.POST, request.FILES)
    if form.is_valid():
        upload = form.save(commit=False)
        upload.user = request.user
        upload.original_filename = request.FILES['image'].name
        upload.content_type = request.FILES['image'].content_type
        upload.size = request.FILES['image'].size
        upload.save()
        messages.success(request, 'Image uploaded. Choose a Phase 1 tool to continue.')
        return redirect('processing:detail', pk=upload.pk)
    messages.error(request, form.errors.as_text())
    return redirect('dashboard:home')


@login_required
def wizard_upload(request):
    state = get_wizard_state(request)
    upload = _state_upload(request, state)
    if request.method == 'POST':
        if request.POST.get('remove_upload'):
            state.pop('upload_id', None)
            save_wizard_state(request, state)
            messages.success(request, 'Image removed. Upload a new image to continue.')
            return redirect('processing:wizard_upload')

        form = ImageUploadForm(request.POST, request.FILES)
        if form.is_valid():
            upload = _save_upload_from_form(request, form)
            state.clear()
            state['upload_id'] = upload.pk
            save_wizard_state(request, state)
            messages.success(request, 'Image uploaded. Choose what you want to do next.')
            return redirect('processing:wizard_category')
        messages.error(request, form.errors.as_text())
    else:
        form = ImageUploadForm()

    return render(
        request,
        'processing/wizard_upload.html',
        _wizard_context('upload', {'form': form, 'upload': upload}),
    )


@login_required
def wizard_category(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')

    if request.method == 'POST':
        category = request.POST.get('category')
        if category not in AUTOMATIC_CATEGORIES and category not in MANUAL_CATEGORIES:
            messages.error(request, 'Choose a valid editing category.')
            return redirect('processing:wizard_category')
        state['category'] = category
        state.pop('tool', None)
        state.pop('settings', None)
        state.pop('task_id', None)
        state.pop('processed_id', None)
        state.pop('summary', None)
        if category in AUTOMATIC_CATEGORIES:
            state['tool'] = AUTOMATIC_WORKFLOWS[category]['key']
            state['settings'] = {}
            save_wizard_state(request, state)
            return redirect('processing:wizard_auto')
        save_wizard_state(request, state)
        return redirect('processing:wizard_tool')

    return render(
        request,
        'processing/wizard_category.html',
        _wizard_context('category', {'categories': CATEGORIES, 'state': state}),
    )


@login_required
def wizard_tool(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')
    category = state.get('category')
    if category in AUTOMATIC_CATEGORIES:
        return redirect('processing:wizard_auto')
    if category not in TOOLS:
        return redirect('processing:wizard_category')

    if request.method == 'POST':
        tool = request.POST.get('tool')
        if tool not in {item['key'] for item in TOOLS[category]}:
            messages.error(request, 'Choose a valid editing tool.')
            return redirect('processing:wizard_tool')
        state['tool'] = tool
        state.pop('settings', None)
        save_wizard_state(request, state)
        return redirect('processing:wizard_config')

    return render(
        request,
        'processing/wizard_tool.html',
        _wizard_context(
            'tool',
            {
                'category': next(item for item in CATEGORIES if item['key'] == category),
                'tools': TOOLS[category],
                'state': state,
            },
        ),
    )


@login_required
def wizard_config(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')
    upload = _state_upload(request, state)
    tool_key = state.get('tool')
    tool = TOOL_LOOKUP.get(tool_key)
    if not tool:
        return redirect('processing:wizard_tool')
    if state.get('category') in AUTOMATIC_CATEGORIES:
        return redirect('processing:wizard_auto')

    if request.method == 'POST':
        settings, error = _wizard_settings_from_request(request, tool_key)
        if error:
            messages.error(request, error)
            return redirect('processing:wizard_config')
        state['settings'] = settings
        save_wizard_state(request, state)
        return redirect('processing:wizard_process')

    return render(
        request,
        'processing/wizard_config.html',
        _wizard_context('tool', {'upload': upload, 'tool': tool, 'state': state}),
    )


@login_required
def wizard_auto(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')
    category = state.get('category')
    workflow = AUTOMATIC_WORKFLOWS.get(category)
    if not workflow:
        return redirect('processing:wizard_tool')
    state['tool'] = workflow['key']
    state['settings'] = {}
    save_wizard_state(request, state)

    if request.method == 'POST':
        state.pop('task_id', None)
        state.pop('processed_id', None)
        state.pop('summary', None)
        save_wizard_state(request, state)
        return redirect('processing:wizard_process')

    return render(
        request,
        'processing/wizard_auto.html',
        _wizard_context('tool', {'workflow': workflow, 'state': state}),
    )


@login_required
def wizard_process(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')
    upload = _state_upload(request, state)
    tool_key = state.get('tool')
    tool = TOOL_LOOKUP.get(tool_key)
    if not upload or not tool:
        return redirect('processing:wizard_upload')

    task = _state_task(request, state)
    processed = _state_processed(request, state)

    if not task and not processed:
        if tool_key in QUEUED_TOOLS:
            task = _create_wizard_task(request, upload, tool_key, tool, state.get('settings', {}))
            enqueue_processing_task(task)
            state['task_id'] = task.pk
            save_wizard_state(request, state)
            messages.success(request, 'Processing started.')
        else:
            try:
                processed = _run_immediate_wizard_tool(request, upload, tool_key, tool, state.get('settings', {}))
                state['processed_id'] = processed.pk
                save_wizard_state(request, state)
                messages.success(request, 'Your result is ready.')
                return redirect('processing:wizard_result')
            except Exception as exc:
                messages.error(request, f'Processing could not be completed: {exc}')
                if state.get('category') in AUTOMATIC_CATEGORIES:
                    return redirect('processing:wizard_auto')
                return redirect('processing:wizard_config')

    if task and task.status == ProcessingTask.STATUS_SUCCESS and task.processed_image_id:
        state['processed_id'] = task.processed_image_id
        save_wizard_state(request, state)
        return redirect('processing:wizard_result')

    return render(
        request,
        'processing/wizard_processing.html',
        _wizard_context('processing', {'upload': upload, 'tool': tool, 'task': task}),
    )


@login_required
def wizard_result(request):
    state = _require_wizard_upload(request)
    if not state:
        return redirect('processing:wizard_upload')
    processed = _state_processed(request, state)
    if not processed:
        task = _state_task(request, state)
        if task and task.status == ProcessingTask.STATUS_SUCCESS and task.processed_image_id:
            state['processed_id'] = task.processed_image_id
            save_wizard_state(request, state)
            processed = task.processed_image
    if not processed:
        return redirect('processing:wizard_process')
    tool = TOOL_LOOKUP.get(state.get('tool'), {'name': processed.operation_name or processed.get_tool_display()})
    summary = processed.processing_summary or state.get('summary', [])
    return render(
        request,
        'processing/wizard_result.html',
        _wizard_context('result', {'processed': processed, 'tool': tool, 'state': state, 'summary': summary}),
    )


@login_required
def wizard_reset(request):
    clear_wizard_state(request)
    return redirect('processing:wizard_upload')


@login_required
def upload_detail(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    processed = ProcessedImage.objects.filter(uploaded_image=upload, user=request.user)
    return render(
        request,
        'processing/detail.html',
        {
            'upload': upload,
            'processed_images': processed,
            'blur_form': BackgroundBlurForm(),
            'enhancement_form': EnhancementForm(),
            'face_swap_form': FaceSwapForm(),
            'text_removal_form': TextRemovalForm(),
            'object_removal_form': ObjectRemovalForm(
                initial={'x': 0, 'y': 0, 'width': 100, 'height': 100}
            ),
            'tasks': ProcessingTask.objects.filter(uploaded_image=upload, user=request.user).order_by('-created_at'),
        },
    )


@login_required
@require_POST
def run_sketch(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    mode = request.POST.get('mode', 'pencil')
    if mode not in {'pencil', 'color', 'cartoon'}:
        mode = 'pencil'
    try:
        name, content = generate_sketch(upload, mode=mode)
        processed = ProcessedImage.objects.create(
            user=request.user, uploaded_image=upload, tool=ProcessedImage.TOOL_SKETCH
        )
        processed.image.save(name, content, save=True)
        messages.success(request, 'Sketch generated successfully.')
    except Exception as exc:
        messages.error(request, str(exc))
    return redirect('processing:detail', pk=upload.pk)


@login_required
@require_POST
def run_background_removal(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    task = ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=ProcessedImage.TOOL_BACKGROUND_REMOVAL,
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message='Queued for background removal.',
    )
    enqueue_processing_task(task)
    messages.success(request, 'Background removal queued.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
@require_POST
def run_background_blur(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    form = BackgroundBlurForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect('processing:detail', pk=upload.pk)

    task = ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=ProcessedImage.TOOL_BACKGROUND_BLUR,
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message='Queued for background blur.',
        parameters={'blur_intensity': form.cleaned_data['blur_intensity']},
    )
    enqueue_processing_task(task)
    messages.success(request, 'Background blur queued.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
@require_POST
def run_enhancement(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    form = EnhancementForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect('processing:detail', pk=upload.pk)

    try:
        name, content = enhance_image(upload, **form.cleaned_data)
        processed = ProcessedImage.objects.create(
            user=request.user, uploaded_image=upload, tool=ProcessedImage.TOOL_ENHANCEMENT
        )
        processed.image.save(name, content, save=True)
        messages.success(request, 'Image enhancement preview generated.')
    except Exception as exc:
        messages.error(request, str(exc))
    return redirect('processing:detail', pk=upload.pk)


@login_required
@require_POST
def run_face_swap(request, pk):
    target = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    form = FaceSwapForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect('processing:detail', pk=target.pk)

    source_file = form.cleaned_data['source_image']
    source_upload = UploadedImage.objects.create(
        user=request.user,
        image=source_file,
        original_filename=source_file.name,
        content_type=getattr(source_file, 'content_type', ''),
        size=source_file.size,
    )
    task = ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=target,
        tool=ProcessedImage.TOOL_FACE_SWAP,
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message='Queued for face swap.',
        parameters={'source_upload_id': source_upload.pk},
    )
    enqueue_processing_task(task)
    messages.success(request, 'Face swap queued.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
@require_POST
def run_text_removal(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    form = TextRemovalForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect('processing:detail', pk=upload.pk)

    task = ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=ProcessedImage.TOOL_TEXT_REMOVAL,
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message='Queued for text removal.',
        parameters={'confidence_threshold': form.cleaned_data['confidence_threshold']},
    )
    enqueue_processing_task(task)
    messages.success(request, 'Text removal queued.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
@require_POST
def run_object_removal(request, pk):
    upload = get_object_or_404(UploadedImage, pk=pk, user=request.user)
    form = ObjectRemovalForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect('processing:detail', pk=upload.pk)

    task = ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=ProcessedImage.TOOL_OBJECT_REMOVAL,
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message='Queued for object removal.',
        parameters=form.cleaned_data,
    )
    enqueue_processing_task(task)
    messages.success(request, 'Object removal queued.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
def task_detail(request, pk):
    task = get_object_or_404(ProcessingTask, pk=pk, user=request.user)
    return render(request, 'processing/task_detail.html', {'task': task})


@login_required
@require_POST
def cancel_task(request, pk):
    task = get_object_or_404(ProcessingTask, pk=pk, user=request.user)
    cancel_processing_task(task)
    messages.success(request, 'Processing task canceled.')
    return redirect('processing:task_detail', pk=task.pk)


@login_required
def api_task_status(request, pk):
    task = get_object_or_404(ProcessingTask, pk=pk, user=request.user)
    preview_url = ''
    if task.processed_image and task.processed_image.image:
        try:
            preview_url = request.build_absolute_uri(task.processed_image.image.url)
        except Exception:
            preview_url = ''
    return JsonResponse(
        {
            'id': task.pk,
            'tool': task.tool,
            'status': task.status,
            'progress': task.progress,
            'message': task.message,
            'processed_image_id': task.processed_image_id,
            'preview_url': preview_url,
        }
    )


@login_required
def preview_processed(request, pk):
    processed = get_object_or_404(ProcessedImage, pk=pk, user=request.user)
    return render(request, 'processing/preview.html', {'processed': processed})


@login_required
def download_processed(request, pk):
    processed = get_object_or_404(ProcessedImage, pk=pk, user=request.user)
    if not processed.image:
        raise Http404("No image file associated with this record.")
    try:
        file_handle = processed.image.open('rb')
    except (FileNotFoundError, ValueError, OSError):
        raise Http404("Image file could not be found on storage.")
    return FileResponse(
        file_handle,
        as_attachment=True,
        filename=processed.image.name.rsplit('/', 1)[-1],
    )


@login_required
def api_history(request):
    items = ProcessedImage.objects.filter(user=request.user).order_by('-created_at')[:20]
    data = [
        {
            'id': item.pk,
            'tool': item.tool,
            'image_url': item.image.url,
            'created_at': item.created_at.isoformat(),
        }
        for item in items
    ]
    return JsonResponse({'results': data})


def _save_upload_from_form(request, form):
    upload = form.save(commit=False)
    upload.user = request.user
    upload.original_filename = request.FILES['image'].name
    upload.content_type = request.FILES['image'].content_type
    upload.size = request.FILES['image'].size
    upload.save()
    return upload


def _wizard_context(active_step, extra=None):
    context = {'wizard_steps': WIZARD_STEPS, 'active_step': active_step}
    if extra:
        context.update(extra)
    return context


def _require_wizard_upload(request):
    state = get_wizard_state(request)
    return state if _state_upload(request, state) else None


def _state_upload(request, state):
    upload_id = state.get('upload_id')
    if not upload_id:
        return None
    return UploadedImage.objects.filter(pk=upload_id, user=request.user).first()


def _state_task(request, state):
    task_id = state.get('task_id')
    if not task_id:
        return None
    return ProcessingTask.objects.filter(pk=task_id, user=request.user).first()


def _state_processed(request, state):
    processed_id = state.get('processed_id')
    if not processed_id:
        return None
    return ProcessedImage.objects.filter(pk=processed_id, user=request.user).first()


def _wizard_settings_from_request(request, tool_key):
    if tool_key == 'background_blur':
        form = BackgroundBlurForm(request.POST)
        return (form.cleaned_data, None) if form.is_valid() else ({}, form.errors.as_text())
    if tool_key == 'face_swap':
        form = FaceSwapForm(request.POST, request.FILES)
        if not form.is_valid():
            return {}, form.errors.as_text()
        source_file = form.cleaned_data['source_image']
        source_upload = UploadedImage.objects.create(
            user=request.user,
            image=source_file,
            original_filename=source_file.name,
            content_type=getattr(source_file, 'content_type', ''),
            size=source_file.size,
        )
        return {'source_upload_id': source_upload.pk}, None
    if tool_key == 'text_removal':
        form = TextRemovalForm(request.POST)
        return (form.cleaned_data, None) if form.is_valid() else ({}, form.errors.as_text())
    if tool_key == 'object_removal':
        form = ObjectRemovalForm(request.POST)
        return (form.cleaned_data, None) if form.is_valid() else ({}, form.errors.as_text())
    if tool_key == 'super_resolution_2x':
        return {'scale': 2}, None
    if tool_key == 'super_resolution_4x':
        return {'scale': 4}, None
    strength = request.POST.get('strength')
    if strength:
        try:
            return {'strength': max(0.5, min(2.0, float(strength)))}, None
        except ValueError:
            return {}, 'Choose a valid strength value.'
    return {}, None


def _create_wizard_task(request, upload, tool_key, tool, settings):
    return ProcessingTask.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=QUEUED_TOOLS[tool_key],
        operation_name=tool['name'],
        status=ProcessingTask.STATUS_PENDING,
        progress=0,
        message=f'{tool["name"]} queued.',
        parameters=settings,
    )


def _run_immediate_wizard_tool(request, upload, tool_key, tool, settings):
    result = _run_immediate_wizard_service(upload, tool_key, settings)
    if len(result) == 3:
        name, content, summary = result
    else:
        name, content = result
        summary = []
    processed = ProcessedImage.objects.create(
        user=request.user,
        uploaded_image=upload,
        tool=_processed_tool_for_wizard(tool_key),
        operation_name=tool['name'],
        processing_summary=summary,
    )
    processed.image.save(name, content, save=True)
    return processed


def _run_immediate_wizard_service(upload, tool_key, settings):
    strength = settings.get('strength', 1.2)
    if tool_key == 'auto_enhance':
        return auto_enhance_image(upload)
    if tool_key == 'face_fix':
        return face_fix_image(upload)
    if tool_key == 'pencil_sketch':
        return generate_sketch(upload, mode='pencil')
    if tool_key == 'color_sketch':
        return generate_sketch(upload, mode='color')
    if tool_key == 'cartoon':
        return generate_sketch(upload, mode='cartoon')
    if tool_key == 'anime_style':
        return generate_anime_style(upload)
    if tool_key == 'super_resolution_2x':
        return upscale_image(upload, scale=2)
    if tool_key == 'super_resolution_4x':
        return upscale_image(upload, scale=4)
    if tool_key == 'noise_reduction':
        return denoise_image(upload)
    if tool_key == 'low_light':
        return restore_low_light(upload)
    if tool_key == 'deblur':
        return deblur_image(upload)
    if tool_key in {'face_restoration', 'face_enhancement'}:
        return restore_face(upload)
    if tool_key == 'old_photo_restoration':
        return restore_old_photo(upload)
    return enhance_image(upload, brightness=strength, contrast=1.15, sharpness=1.25)


def _processed_tool_for_wizard(tool_key):
    if tool_key in {'pencil_sketch', 'color_sketch', 'cartoon', 'anime_style'}:
        return ProcessedImage.TOOL_SKETCH
    if tool_key == 'face_fix':
        return ProcessedImage.TOOL_ENHANCEMENT
    return ProcessedImage.TOOL_ENHANCEMENT
