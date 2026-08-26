from io import BytesIO
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Profile


class AccountsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='test-pass-123')

    def test_profile_created_by_signal(self):
        self.assertTrue(Profile.objects.filter(user=self.user).exists())
        self.assertEqual(str(self.user.profile), 'tester')

    def test_register_page_renders(self):
        response = self.client.get(reverse('accounts:register'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create account')

    def test_register_user_success(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'newuser',
                'email': 'newuser@example.com',
                'password1': 'StrongPassword123!',
                'password2': 'StrongPassword123!',
            },
        )
        self.assertRedirects(response, reverse('dashboard:home'))
        self.assertTrue(User.objects.filter(username='newuser').exists())

    def test_register_password_mismatch(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'mismatchuser',
                'email': 'mismatch@example.com',
                'password1': 'StrongPassword123!',
                'password2': 'DifferentPassword456!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatchuser').exists())

    def test_profile_requires_login(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 302)

    def test_profile_view_and_update(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)

        avatar = SimpleUploadedFile('test_avatar.png', self._image_bytes(), content_type='image/png')
        post_response = self.client.post(
            reverse('accounts:profile'),
            {
                'display_name': 'Super Editor',
                'avatar': avatar,
            },
        )
        self.assertRedirects(post_response, reverse('accounts:profile'))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.display_name, 'Super Editor')
        self.assertEqual(str(self.user.profile), 'Super Editor')

    def test_profile_fallback_when_profile_missing(self):
        # Simulate a user record missing a Profile object
        self.user.profile.delete()
        self.assertFalse(Profile.objects.filter(user=self.user).exists())

        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Profile.objects.filter(user=self.user).exists())

    @staticmethod
    def _image_bytes():
        buffer = BytesIO()
        Image.new('RGB', (16, 16), color='blue').save(buffer, format='PNG')
        return buffer.getvalue()
