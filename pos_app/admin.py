from django.contrib import admin
from .models import Product, Sale

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('sku', 'name', 'category', 'price', 'stock')
    list_filter = ('category',)
    search_fields = ('sku', 'name', 'barcode')
    ordering = ('name',)

@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ('sale_id', 'timestamp', 'total', 'payment_method', 'cashier')
    date_hierarchy = 'timestamp'
    ordering = ('-timestamp',)
