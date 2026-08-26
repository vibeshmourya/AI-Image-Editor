from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase

from .models import SubscriptionPlan, UserSubscription


class SubscriptionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='subuser', password='test-pass-123')
        self.plan = SubscriptionPlan.objects.create(
            name='Pro Creator',
            slug='pro-creator',
            monthly_price=Decimal('19.99'),
            monthly_image_limit=250,
            allows_heavy_tools=True,
        )

    def test_plan_string_representation(self):
        self.assertEqual(str(self.plan), 'Pro Creator')
        self.assertTrue(self.plan.allows_heavy_tools)
        self.assertEqual(self.plan.monthly_image_limit, 250)

    def test_user_subscription_creation(self):
        subscription = UserSubscription.objects.create(
            user=self.user,
            plan=self.plan,
        )
        self.assertTrue(subscription.is_active)
        self.assertIn('subuser', str(subscription))
        self.assertIn('Pro Creator', str(subscription))
