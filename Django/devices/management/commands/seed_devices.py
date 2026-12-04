from django.core.management.base import BaseCommand
from django.db import transaction

from devices.models import Device


DEVICES = [
    ('NP-R-001', 'Chennai Core Router', Device.DeviceType.ROUTER, '10.10.1.1', Device.Status.ONLINE, 'Chennai'),
    ('NP-R-002', 'Bengaluru Core Router', Device.DeviceType.ROUTER, '10.20.1.1', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-R-003', 'Hyderabad Core Router', Device.DeviceType.ROUTER, '10.30.1.1', Device.Status.OFFLINE, 'Hyderabad'),
    ('NP-R-004', 'Coimbatore Core Router', Device.DeviceType.ROUTER, '10.40.1.1', Device.Status.ONLINE, 'Coimbatore'),
    ('NP-R-005', 'Mumbai Core Router', Device.DeviceType.ROUTER, '10.50.1.1', Device.Status.OFFLINE, 'Mumbai'),
    ('NP-SW-001', 'Chennai Access Switch', Device.DeviceType.SWITCH, '10.10.2.1', Device.Status.ONLINE, 'Chennai'),
    ('NP-SW-002', 'Bengaluru Access Switch', Device.DeviceType.SWITCH, '10.20.2.1', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-SW-003', 'Hyderabad Access Switch', Device.DeviceType.SWITCH, '10.30.2.1', Device.Status.ONLINE, 'Hyderabad'),
    ('NP-SW-004', 'Coimbatore Access Switch', Device.DeviceType.SWITCH, '10.40.2.1', Device.Status.OFFLINE, 'Coimbatore'),
    ('NP-SW-005', 'Mumbai Access Switch', Device.DeviceType.SWITCH, '10.50.2.1', Device.Status.ONLINE, 'Mumbai'),
    ('NP-SV-001', 'Chennai Monitoring Server', Device.DeviceType.SERVER, '10.10.3.1', Device.Status.ONLINE, 'Chennai'),
    ('NP-SV-002', 'Bengaluru Application Server', Device.DeviceType.SERVER, '10.20.3.1', Device.Status.ONLINE, 'Bengaluru'),
    ('NP-SV-003', 'Hyderabad Database Server', Device.DeviceType.SERVER, '10.30.3.1', Device.Status.ONLINE, 'Hyderabad'),
    ('NP-SV-004', 'Coimbatore Backup Server', Device.DeviceType.SERVER, '10.40.3.1', Device.Status.ONLINE, 'Coimbatore'),
    ('NP-SV-005', 'Mumbai Monitoring Server', Device.DeviceType.SERVER, '10.50.3.1', Device.Status.OFFLINE, 'Mumbai'),
]


class Command(BaseCommand):
    help = 'Create predefined network devices without changing existing records.'

    @transaction.atomic
    def handle(self, *args, **options):
        created_count = 0
        for device_id, name, device_type, ip, status, location in DEVICES:
            _, created = Device.objects.get_or_create(
                device_id=device_id,
                defaults={
                    'device_name': name, 'device_type': device_type, 'ip_address': ip,
                    'status': status, 'location': location,
                },
            )
            created_count += int(created)
        self.stdout.write(
            f'Created: {created_count}; Existing: {len(DEVICES) - created_count}; '
            f'Current total: {Device.objects.count()}'
        )
