from django.contrib import admin
from apps.orders.models import Order, OrderEvent, OrderItem


@admin.register(OrderEvent)
class OrderEventAdmin(admin.ModelAdmin):
    """Audit log — sirf padhne ke liye. Yahan se edit/delete nahi hona chahiye."""

    list_display = ["order", "item", "from_status", "to_status", "actor", "note", "created_at"]
    list_filter = ["to_status"]
    search_fields = ["order__id", "note"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["product_id", "shop_id", "name", "price", "quantity"]
    
