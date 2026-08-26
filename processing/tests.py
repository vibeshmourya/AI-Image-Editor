import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import BackgroundBlurForm, EnhancementForm, FaceSwapForm, ImageUploadForm, ObjectRemovalForm
from .models import ProcessedImage, ProcessingTask, UploadedImage
from .services.images import auto_enhance_image, enhance_image
from .tasks import run_processing_task
from .wizard import WIZARD_SESSION_KEY

TEST_MEDIA_ROOT = tempfile.mkdtemp()


class ImageUploadFormTests(TestCase):
    def test_rejects_unsupported_extension(self):
        form = ImageUploadForm(
            files={'image': SimpleUploadedFile('notes.txt', b'not an image', content_type='text/plain')}
        )

        self.assertFalse(form.is_valid())


class DashboardAccessTests(TestCase):
    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard:home'))

        self.assertEqual(response.status_code, 302)

    def test_authenticated_dashboard_loads(self):
        user = User.objects.create_user(username='phase1', password='test-pass-123')
        self.client.force_login(user)

        response = self.client.get(reverse('dashboard:home'))

        self.assertEqual(response.status_code, 200)


class PhaseTwoFormTests(TestCase):
    def test_background_blur_form_normalizes_even_kernel_size(self):
        form = BackgroundBlurForm(data={'blur_intensity': '24'})

        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['blur_intensity'], 25)

    def test_enhancement_form_rejects_out_of_range_values(self):
        form = EnhancementForm(data={'brightness': '3', 'contrast': '1', 'sharpness': '1'})

        self.assertFalse(form.is_valid())

    def test_object_removal_form_requires_positive_region(self):
        form = ObjectRemovalForm(data={'x': '0', 'y': '0', 'width': '0', 'height': '10'})

        self.assertFalse(form.is_valid())


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class PhaseTwoProcessingTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user(username='phase2', password='test-pass-123')
        self.upload = UploadedImage.objects.create(
            user=self.user,
            image=SimpleUploadedFile('sample.png', self._image_bytes(), content_type='image/png'),
            original_filename='sample.png',
            content_type='image/png',
            size=128,
        )
        self.client.force_login(self.user)

    def test_enhance_image_returns_png_content(self):
        name, content = enhance_image(self.upload, brightness=1.2, contrast=1.1, sharpness=1.4)

        self.assertTrue(name.startswith('enhanced-'))
        self.assertGreater(content.size, 0)

    @patch('processing.views.enqueue_processing_task')
    def test_background_blur_view_creates_task(self, mocked_enqueue):

        response = self.client.post(
            reverse('processing:background_blur', args=[self.upload.pk]),
            {'blur_intensity': '25'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            self.upload.processingtask_set.filter(
                uploaded_image=self.upload,
                tool=ProcessedImage.TOOL_BACKGROUND_BLUR,
            ).exists()
        )
        mocked_enqueue.assert_called_once()

    @patch('processing.views.enhance_image')
    def test_enhancement_view_creates_preview(self, mocked_enhance):
        mocked_enhance.return_value = ('enhanced.png', ContentFile(self._image_bytes()))

        response = self.client.post(
            reverse('processing:enhancement', args=[self.upload.pk]),
            {'brightness': '1.1', 'contrast': '1.2', 'sharpness': '1.3'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ProcessedImage.objects.filter(
                uploaded_image=self.upload,
                tool=ProcessedImage.TOOL_ENHANCEMENT,
            ).exists()
        )

    def test_preview_page_loads_for_owner(self):
        processed = ProcessedImage.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_ENHANCEMENT,
        )
        processed.image.save('preview.png', ContentFile(self._image_bytes()), save=True)

        response = self.client.get(reverse('processing:preview', args=[processed.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Preview')

    @patch('processing.views.enqueue_processing_task')
    def test_face_swap_view_creates_user_owned_task(self, mocked_enqueue):
        response = self.client.post(
            reverse('processing:face_swap', args=[self.upload.pk]),
            {'source_image': SimpleUploadedFile('source.png', self._image_bytes(), content_type='image/png')},
        )

        self.assertEqual(response.status_code, 302)
        task = ProcessingTask.objects.get(tool=ProcessedImage.TOOL_FACE_SWAP)
        self.assertEqual(task.user, self.user)
        self.assertIn('source_upload_id', task.parameters)
        mocked_enqueue.assert_called_once()

    @patch('processing.views.enqueue_processing_task')
    def test_text_removal_view_creates_task(self, mocked_enqueue):
        response = self.client.post(
            reverse('processing:text_removal', args=[self.upload.pk]),
            {'confidence_threshold': '0.5'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(ProcessingTask.objects.filter(tool=ProcessedImage.TOOL_TEXT_REMOVAL).exists())
        mocked_enqueue.assert_called_once()

    @patch('processing.views.enqueue_processing_task')
    def test_object_removal_view_creates_task_with_region(self, mocked_enqueue):
        response = self.client.post(
            reverse('processing:object_removal', args=[self.upload.pk]),
            {'x': '1', 'y': '2', 'width': '3', 'height': '4'},
        )

        self.assertEqual(response.status_code, 302)
        task = ProcessingTask.objects.get(tool=ProcessedImage.TOOL_OBJECT_REMOVAL)
        self.assertEqual(task.parameters['width'], 3)
        mocked_enqueue.assert_called_once()

    def test_task_status_is_limited_to_owner(self):
        other_user = User.objects.create_user(username='other', password='test-pass-123')
        task = ProcessingTask.objects.create(
            user=other_user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_TEXT_REMOVAL,
        )

        response = self.client.get(reverse('processing:api_task_status', args=[task.pk]))

        self.assertEqual(response.status_code, 404)

    def test_cancel_task_marks_user_owned_task_failed(self):
        task = ProcessingTask.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_TEXT_REMOVAL,
            status=ProcessingTask.STATUS_PENDING,
        )

        response = self.client.post(reverse('processing:cancel_task', args=[task.pk]))
        task.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(task.status, ProcessingTask.STATUS_FAILED)
        self.assertEqual(task.message, 'Processing was canceled.')

    @patch('processing.tasks.remove_text')
    def test_run_processing_task_marks_success_and_saves_output(self, mocked_remove_text):
        mocked_remove_text.return_value = ('text-removed.png', ContentFile(self._image_bytes()))
        task = ProcessingTask.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_TEXT_REMOVAL,
            parameters={'confidence_threshold': 0.4},
        )

        run_processing_task(task.pk)
        task.refresh_from_db()

        self.assertEqual(task.status, ProcessingTask.STATUS_SUCCESS)
        self.assertEqual(task.progress, 100)
        self.assertIsNotNone(task.processed_image)

    @patch('processing.tasks.remove_object')
    def test_run_processing_task_marks_failure_on_error(self, mocked_remove_object):
        mocked_remove_object.side_effect = RuntimeError('missing model')
        task = ProcessingTask.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_OBJECT_REMOVAL,
            parameters={'x': 1, 'y': 1, 'width': 4, 'height': 4},
        )

        run_processing_task(task.pk)
        task.refresh_from_db()

        self.assertEqual(task.status, ProcessingTask.STATUS_FAILED)
        self.assertIn('missing model', task.message)

    def test_wizard_upload_persists_image_in_session(self):
        response = self.client.post(
            reverse('processing:wizard_upload'),
            {'image': SimpleUploadedFile('wizard.png', self._image_bytes(), content_type='image/png')},
        )

        self.assertRedirects(response, reverse('processing:wizard_category'))
        self.assertIn('upload_id', self.client.session[WIZARD_SESSION_KEY])

    def test_wizard_category_and_tool_navigation(self):
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {'upload_id': self.upload.pk}
        session.save()

        response = self.client.post(reverse('processing:wizard_category'), {'category': 'artistic'})
        self.assertRedirects(response, reverse('processing:wizard_tool'))
        response = self.client.post(reverse('processing:wizard_tool'), {'tool': 'pencil_sketch'})
        self.assertRedirects(response, reverse('processing:wizard_config'))

        state = self.client.session[WIZARD_SESSION_KEY]
        self.assertEqual(state['category'], 'artistic')
        self.assertEqual(state['tool'], 'pencil_sketch')

    def test_automatic_category_skips_tool_selection(self):
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {'upload_id': self.upload.pk}
        session.save()

        response = self.client.post(reverse('processing:wizard_category'), {'category': 'enhance'})

        self.assertRedirects(response, reverse('processing:wizard_auto'))
        state = self.client.session[WIZARD_SESSION_KEY]
        self.assertEqual(state['tool'], 'auto_enhance')
        self.assertEqual(state['settings'], {})

    def test_face_fix_category_uses_automatic_screen(self):
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {'upload_id': self.upload.pk}
        session.save()

        response = self.client.post(reverse('processing:wizard_category'), {'category': 'face_fix'})

        self.assertRedirects(response, reverse('processing:wizard_auto'))
        response = self.client.get(reverse('processing:wizard_tool'))
        self.assertRedirects(response, reverse('processing:wizard_auto'))

    @patch('processing.views.generate_sketch')
    def test_wizard_immediate_processing_creates_result(self, mocked_sketch):
        mocked_sketch.return_value = ('sketch.png', ContentFile(self._image_bytes()))
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'artistic',
            'tool': 'pencil_sketch',
            'settings': {},
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_process'))

        self.assertRedirects(response, reverse('processing:wizard_result'))
        processed = ProcessedImage.objects.get(operation_name='Pencil Sketch')
        self.assertEqual(processed.user, self.user)

    @patch('processing.views.auto_enhance_image')
    def test_wizard_automatic_processing_stores_summary(self, mocked_auto):
        mocked_auto.return_value = (
            'auto.png',
            ContentFile(self._image_bytes()),
            ['Noise Reduction', 'Brightness Enhancement'],
        )
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'enhance',
            'tool': 'auto_enhance',
            'settings': {},
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_process'))

        self.assertRedirects(response, reverse('processing:wizard_result'))
        processed = ProcessedImage.objects.get(operation_name='AI Auto Enhance')
        self.assertEqual(processed.processing_summary, ['Noise Reduction', 'Brightness Enhancement'])

    def test_wizard_result_displays_processing_summary(self):
        processed = ProcessedImage.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_ENHANCEMENT,
            operation_name='AI Auto Enhance',
            processing_summary=['Noise Reduction'],
        )
        processed.image.save('summary.png', ContentFile(self._image_bytes()), save=True)
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'enhance',
            'tool': 'auto_enhance',
            'processed_id': processed.pk,
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_result'))

        self.assertContains(response, 'Enhancements Applied')
        self.assertContains(response, 'Noise Reduction')

    @patch('processing.views.enqueue_processing_task')
    def test_wizard_queued_processing_creates_task(self, mocked_enqueue):
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'background',
            'tool': 'background_blur',
            'settings': {'blur_intensity': 25},
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_process'))

        self.assertEqual(response.status_code, 200)
        task = ProcessingTask.objects.get(operation_name='Blur Background')
        self.assertEqual(task.user, self.user)
        mocked_enqueue.assert_called_once()

    def test_wizard_result_can_use_completed_task_from_session(self):
        processed = ProcessedImage.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_ENHANCEMENT,
            operation_name='AI Auto Enhance',
        )
        processed.image.save('wizard-result.png', ContentFile(self._image_bytes()), save=True)
        task = ProcessingTask.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            processed_image=processed,
            tool=ProcessedImage.TOOL_ENHANCEMENT,
            operation_name='AI Auto Enhance',
            status=ProcessingTask.STATUS_SUCCESS,
            progress=100,
        )
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'enhance',
            'tool': 'auto_enhance',
            'task_id': task.pk,
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_result'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your edit is ready.')

    @patch('processing.services.images._detect_faces')
    def test_auto_enhance_handles_numpy_face_array(self, mocked_detect_faces):
        import numpy as np

        mocked_detect_faces.return_value = np.array([[0, 0, 4, 4]])

        name, content, summary = auto_enhance_image(self.upload)

        self.assertTrue(name.startswith('auto-enhanced-'))
        self.assertGreater(content.size, 0)
        self.assertIn('Face Enhancement', summary)

    def test_download_missing_file_returns_404(self):
        processed = ProcessedImage.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_SKETCH,
            image='non_existent_file_path.png',
        )
        response = self.client.get(reverse('processing:download', args=[processed.pk]))
        self.assertEqual(response.status_code, 404)

    @patch('processing.views._run_immediate_wizard_tool')
    def test_wizard_process_handles_exception_gracefully(self, mocked_tool):
        mocked_tool.side_effect = ValueError('Corrupted image buffer')
        session = self.client.session
        session[WIZARD_SESSION_KEY] = {
            'upload_id': self.upload.pk,
            'category': 'artistic',
            'tool': 'pencil_sketch',
            'settings': {},
        }
        session.save()

        response = self.client.get(reverse('processing:wizard_process'))
        self.assertRedirects(response, reverse('processing:wizard_config'))

    def test_celery_task_missing_id_handled_gracefully(self):
        # Should return safely without exception if task ID does not exist
        result = run_processing_task(999999)
        self.assertIsNone(result)

    def test_read_image_helper(self):
        from processing.services.images import _read_image
        img = _read_image(self.upload.image.path)
        self.assertIsNotNone(img)
        self.assertEqual(len(img.shape), 3)

    def test_dashboard_filters_by_operation(self):
        ProcessedImage.objects.create(
            user=self.user,
            uploaded_image=self.upload,
            tool=ProcessedImage.TOOL_SKETCH,
            operation_name='Pencil Sketch',
        ).image.save('filtered.png', ContentFile(self._image_bytes()), save=True)

        response = self.client.get(
            reverse('dashboard:home'),
            {'operation': ProcessedImage.TOOL_SKETCH},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pencil Sketch')

    def test_artistic_sketch_modes(self):
        from processing.services.images import generate_sketch, generate_anime_style
        for mode in ('pencil', 'color', 'cartoon'):
            name, content = generate_sketch(self.upload, mode=mode)
            self.assertTrue(name.startswith('sketch-'))
            self.assertGreater(content.size, 0)

        name, content = generate_anime_style(self.upload)
        self.assertTrue(name.startswith('anime-'))
        self.assertGreater(content.size, 0)

    def test_restoration_and_enhancement_services(self):
        from processing.services.images import (
            deblur_image,
            denoise_image,
            face_fix_image,
            restore_face,
            restore_low_light,
            restore_old_photo,
            upscale_image,
        )
        name, content = restore_low_light(self.upload)
        self.assertTrue(name.startswith('low-light-restored-'))
        self.assertGreater(content.size, 0)

        name, content = deblur_image(self.upload)
        self.assertTrue(name.startswith('deblurred-'))
        self.assertGreater(content.size, 0)

        name, content = restore_old_photo(self.upload)
        self.assertTrue(name.startswith('old-photo-restored-'))
        self.assertGreater(content.size, 0)

        name, content, summary = face_fix_image(self.upload)
        self.assertTrue(name.startswith('face-fix-'))
        self.assertGreater(content.size, 0)
        self.assertTrue(len(summary) > 0)

        name, content, summary = restore_face(self.upload)
        self.assertTrue(name.startswith('face-fix-'))
        self.assertGreater(content.size, 0)

        name, content = upscale_image(self.upload, scale=2)
        self.assertTrue(name.startswith('super-resolution-2x-'))
        self.assertGreater(content.size, 0)

        name, content = denoise_image(self.upload)
        self.assertTrue(name.startswith('noise-reduced-'))
        self.assertGreater(content.size, 0)

    @staticmethod
    def _image_bytes():
        buffer = BytesIO()
        Image.new('RGB', (8, 8), color='white').save(buffer, format='PNG')
        return buffer.getvalue()

