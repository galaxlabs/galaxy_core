from django.db import models


class PlatformSetting(models.Model):
    key = models.CharField(max_length=120, unique=True)
    value = models.JSONField(default=dict, blank=True)
    modified_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gc_platform_setting"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key

