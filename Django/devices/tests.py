from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Device


class DeviceModelAdminTests(TestCase):
    def setUp(self):
        self.device = Device.objects.create(
            device_id='DEV-001', device_name='Core Router', device_type=Device.DeviceType.ROUTER,
            ip_address='10.0.0.1', location='Chennai',
        )

    def test_default_and_string(self):
        self.assertEqual(self.device.status, Device.Status.ONLINE)
        self.assertEqual(str(self.device), 'DEV-001 - Core Router')

    def test_device_id_is_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Device.objects.create(
                device_id='DEV-001', device_name='Duplicate', device_type=Device.DeviceType.SWITCH,
                ip_address='10.0.0.2', location='Mumbai',
            )

    def test_admin_registration(self):
        self.assertTrue(admin.site.is_registered(Device))


class DashboardInventoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Device.objects.create(
            device_id='R-001', device_name='Core Router', device_type=Device.DeviceType.ROUTER,
            ip_address='10.1.1.1', location='Chennai',
        )
        Device.objects.create(
            device_id='S-002', device_name='Edge Switch', device_type=Device.DeviceType.SWITCH,
            ip_address='10.1.1.2', status=Device.Status.OFFLINE, location='Mumbai',
        )
        Device.objects.create(
            device_id='S-003', device_name='Local Server', device_type=Device.DeviceType.SERVER,
            ip_address='10.1.1.3', location='Chennai',
        )

    def test_dashboard_counts_and_add_link(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['counts'], {'total': 3, 'online': 2, 'offline': 1, 'locations': 2})
        self.assertContains(response, reverse('admin:devices_device_add'))

    def test_inventory_and_search_fields(self):
        response = self.client.get(reverse('device_list'))
        for name in ('Core Router', 'Edge Switch', 'Local Server'):
            self.assertContains(response, name)
        for query in ('Core', 'R-001', '10.1.1.1', 'Chennai'):
            response = self.client.get(reverse('device_list'), {'q': query})
            self.assertContains(response, 'Core Router')
            self.assertNotContains(response, 'Edge Switch')

    def test_combined_filters_and_empty_state(self):
        response = self.client.get(reverse('device_list'), {'device_type': 'Switch', 'status': 'Offline'})
        self.assertContains(response, 'Edge Switch')
        self.assertNotContains(response, 'Core Router')
        response = self.client.get(reverse('device_list'), {'device_type': 'Router', 'status': 'Offline'})
        self.assertContains(response, 'No devices found')

    def test_no_devices(self):
        Device.objects.all().delete()
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['counts'], {'total': 0, 'online': 0, 'offline': 0, 'locations': 0})
        self.assertContains(self.client.get(reverse('device_list')), 'No devices found')

    def test_admin_search_filter_and_add_page(self):
        user = get_user_model().objects.create_superuser(username='test-admin', password=None)
        self.client.force_login(user)
        url = reverse('admin:devices_device_changelist')
        response = self.client.get(url, {'q': 'Core'})
        self.assertContains(response, 'Core Router')
        self.assertNotContains(response, 'Edge Switch')
        response = self.client.get(url, {'device_type__exact': 'Switch', 'status__exact': 'Offline'})
        self.assertContains(response, 'Edge Switch')
        self.assertNotContains(response, 'Core Router')
        self.assertEqual(self.client.get(reverse('admin:devices_device_add')).status_code, 200)


class SeedDevicesTests(TestCase):
    def test_counts_filters_and_idempotency(self):
        first = StringIO()
        second = StringIO()
        call_command('seed_devices', stdout=first)
        call_command('seed_devices', stdout=second)
        self.assertIn('Created: 15; Existing: 0; Current total: 15', first.getvalue())
        self.assertIn('Created: 0; Existing: 15; Current total: 15', second.getvalue())
        self.assertEqual(Device.objects.count(), 15)
        self.assertEqual(Device.objects.filter(status=Device.Status.ONLINE).count(), 11)
        self.assertEqual(Device.objects.filter(status=Device.Status.OFFLINE).count(), 4)
        self.assertEqual(Device.objects.values('location').distinct().count(), 5)
        for device_type in Device.DeviceType.values:
            self.assertEqual(Device.objects.filter(device_type=device_type).count(), 5)
        self.assertEqual(Device.objects.filter(location='Chennai').count(), 3)
        self.assertEqual(Device.objects.filter(device_name__icontains='monitoring').count(), 2)

    def test_existing_seed_id_and_learner_record_are_preserved(self):
        Device.objects.create(
            device_id='NP-R-001', device_name='Learner Router', device_type=Device.DeviceType.SERVER,
            ip_address='192.168.10.9', status=Device.Status.OFFLINE, location='Pune',
        )
        Device.objects.create(
            device_id='LEARNER-1', device_name='Learner Device', device_type=Device.DeviceType.SWITCH,
            ip_address='192.168.10.10', location='Pune',
        )
        output = StringIO()
        call_command('seed_devices', stdout=output)
        device = Device.objects.get(device_id='NP-R-001')
        self.assertEqual(
            (device.device_name, device.device_type, device.ip_address, device.status, device.location),
            ('Learner Router', Device.DeviceType.SERVER, '192.168.10.9', Device.Status.OFFLINE, 'Pune'),
        )
        self.assertTrue(Device.objects.filter(device_id='LEARNER-1').exists())
        self.assertIn('Created: 14; Existing: 1; Current total: 16', output.getvalue())
