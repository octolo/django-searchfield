from uuid import UUID

from django.db import models

from searchfield import SearchField, add_searchfield


class Product(models.Model):
    name = models.CharField(max_length=100)
    code = models.IntegerField()
    created_date = models.DateField()

    search_field = SearchField(
        source_fields=["name", "code", "created_date"],
    )

    class Meta:
        verbose_name = "Product"
        verbose_name_plural = "Products"

    def __str__(self) -> str:
        return self.name


@add_searchfield(search_field=["title", "category"])
class Article(models.Model):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=50)
    content = models.TextField()

    class Meta:
        verbose_name = "Article"
        verbose_name_plural = "Articles"

    def __str__(self) -> str:
        return self.title


class Contact(models.Model):
    lastname = models.CharField(max_length=100, blank=True)

    def __str__(self) -> str:
        return self.lastname


class Record(models.Model):
    """Row used to exercise formatting, paths, lookups, and freshness."""

    name = models.CharField(max_length=300, blank=True)
    nickname = models.CharField(max_length=300, blank=True)
    code = models.IntegerField(null=True, blank=True)
    amount = models.FloatField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(null=True)
    created_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    clock = models.TimeField(null=True, blank=True)
    identifier = models.UUIDField(null=True, blank=True)
    contact = models.ForeignKey(
        Contact,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="records",
    )
    payload = models.JSONField(null=True, blank=True)
    items = models.JSONField(null=True, blank=True)
    search = SearchField(
        source_fields=[
            "name",
            "nickname",
            "code",
            "amount",
            "quantity",
            "active",
            "created_date",
            "created_at",
            "clock",
            "identifier",
            "contact.lastname",
            "payload.firstname",
            "items.0",
        ]
    )

    def __str__(self) -> str:
        return self.name


class PolicyText(models.Model):
    title = models.CharField(max_length=300, blank=True)
    extended = SearchField(
        source_fields=["title"],
        separator="-",
        boundary_mode="extend",
        boundary_categories=("Z",),
        replace_chars=["-"],
    )
    replaced = SearchField(
        source_fields=["title"],
        boundary_mode="replace",
        replace_chars=["_", " "],
    )
    folded = SearchField(
        source_fields=["title"],
        accent_insensitive=True,
    )
    narrow = SearchField(
        source_fields=["title"],
        separator="-",
        boundary_categories=("Z", "Pd"),
    )

    def __str__(self) -> str:
        return self.title


class PercentItem(models.Model):
    name = models.CharField(max_length=100, blank=True)
    search = SearchField(source_fields=["name"], separator="%")

    def __str__(self) -> str:
        return self.name


class Slashed(models.Model):
    title = models.CharField(max_length=200, blank=True)
    search = SearchField(
        source_fields=["title"],
        boundary_processor="tests.processors.slash_boundaries",
    )

    def __str__(self) -> str:
        return self.title


SAMPLE_UUID = UUID("550e8400-e29b-41d4-a716-446655440000")


class VisibleManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_visible=True)


class ScopedNote(models.Model):
    """Default manager hides rows. Rebuild must still write those rows."""

    name = models.CharField(max_length=100, blank=True)
    is_visible = models.BooleanField(default=True)
    objects = VisibleManager()
    search = SearchField(source_fields=["name"])

    def __str__(self) -> str:
        return self.name


class RecordProxy(Record):
    """Proxy of Record. Discovery must rebuild the concrete model once."""

    class Meta:
        proxy = True
