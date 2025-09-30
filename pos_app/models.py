import uuid
from django.db import models

class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    icon = models.CharField(max_length=50, null=True, blank=True)  # optional icon name/emoji

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

# --- Django Models (Database Schema) ---
class Product(models.Model):
    sku = models.CharField(max_length=200, unique=True)
    name = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.CharField(max_length=100)
    stock = models.IntegerField(default=0)
    barcode = models.CharField(max_length=200, unique=True, null=True, blank=True)

    def __str__(self):
        return self.name

class Sale(models.Model):
    sale_id = models.UUIDField(default=uuid.uuid4, editable=False)
    timestamp = models.DateTimeField(auto_now_add=True)
    items_json = models.TextField() # Stores the cart as a JSON string
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    tax = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=50)
    cashier = models.CharField(max_length=100)

    def __str__(self):
        return f"Sale #{self.sale_id}"
# Create your models here.
