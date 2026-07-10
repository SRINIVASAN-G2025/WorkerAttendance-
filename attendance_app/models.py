"""
models.py — Django Models

Since we use MongoDB directly via pymongo for worker/attendance data,
this file only defines Django ORM models for authentication/session management.

MongoDB collections (managed via mongo_client.py):
  - workers         : worker profile documents
  - attendance      : attendance record documents
  - departments     : department documents
  - reports         : generated report metadata
"""

from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    """
    Extends Django's built-in User model to add role-based access.
    Roles: admin | supervisor | worker
    """
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('supervisor', 'Supervisor'),
        ('worker', 'Worker'),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='worker')
    worker_id = models.CharField(max_length=20, blank=True, null=True,
                                  help_text='Link to MongoDB worker document')
    department = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=15, blank=True)

    class Meta:
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f"{self.username} ({self.role})"

    @property
    def is_admin_user(self):
        return self.role == 'admin'

    @property
    def is_supervisor(self):
        return self.role == 'supervisor'

    @property
    def is_worker_user(self):
        return self.role == 'worker'
