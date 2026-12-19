
from django.conf import settings
from django.db import models
from django.db.models import Q


class Device(models.Model):

    DEVICE_TYPES = [
        ("android", "Android"),
        ("ios", "iOS"),
        ("windows", "Windows"),
        ("macos", "macOS"),
        ("linux", "Linux"),
    ]

    DEVICE_ROLES = [
        ("server", "Storage Server"),
        ("client", "Client Device"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cloud_devices",
    )

    device_name = models.CharField(max_length=150)

    device_type = models.CharField(
        max_length=20,
        choices=DEVICE_TYPES,
    )

    device_role = models.CharField(
        max_length=20,
        choices=DEVICE_ROLES,
        default="client",
    )

    tailscale_device_id = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
    )

    ip_addresses = models.JSONField(default=list, blank=True)

    tags = models.JSONField(default=list, blank=True)

    is_online = models.BooleanField(default=False)

    is_primary_storage = models.BooleanField(default=False)

    last_seen = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["owner"],
                condition=Q(is_primary_storage=True),
                name="one_primary_storage_per_user",
            ),
            models.CheckConstraint(
                condition=(
                    Q(is_primary_storage=False)
                    | Q(device_role="server")
                ),
                name="primary_storage_must_be_server",
            ),
        ]

    def __str__(self):
        return f"{self.device_name} ({self.owner})"
