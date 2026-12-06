"""
Order aur OrderItem — PostgreSQL mein. OrderItem mein price/name ka
"snapshot" save hota hai (checkout ke waqt ka).

OrderItem ka apna status hai, kyunki ek order mein alag shops ke items
ho sakte hain aur har seller sirf apne item ka status badalta hai.
Order.status in items se derive hota hai (recompute_status).
"""

from django.conf import settings
from django.db import models


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "pending"
        CONFIRMED = "confirmed", "confirmed"
        PACKED = "packed", "packed"
        SHIPPED = "shipped", "shipped"
        DELIVERED = "delivered", "delivered"
        CANCELLED = "cancelled", "cancelled"
        REFUNDED = "refunded", "refunded"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orders",
    )

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    address = models.TextField(blank=True, default="")  # delivery address
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def recompute_status(self):
        statuses = set(self.items.values_list("status", flat=True))
        if not statuses:
            return self.status

        active = statuses - {"cancelled", "refunded"}

        if not active:
            new_status = "refunded" if statuses == {"refunded"} else "cancelled"
        elif active == {"delivered"}:
            new_status = "delivered"
        elif active <= {"shipped", "delivered"}:
            new_status = "shipped"
        elif active <= {"packed", "shipped", "delivered"}:
            new_status = "packed"
        elif active <= {"confirmed", "packed", "shipped", "delivered"}:
            new_status = "confirmed"
        else:
            new_status = "pending"

        if new_status != self.status:
            self.status = new_status
            self.save(update_fields=["status", "updated_at"])
        return self.status

    def __str__(self):
        return f"Order #{self.id} - {self.user.username} - {self.status}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product_id = models.CharField(max_length=24)  # MongoDB ObjectId (as string)
    shop_id = models.IntegerField()
    name = models.CharField(max_length=255)  # snapshot — checkout ke waqt ka naam
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    status = models.CharField(
        max_length=20, choices=Order.Status.choices, default=Order.Status.PENDING
    )

    @property
    def line_total(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.name} x{self.quantity} (Order #{self.order_id})"


class OrderEvent(models.Model):
    """
    Har status change ka audit record — kisne, kab, kis status se kis status mein.
    Buyer ki order timeline isi se banti hai. Rows sirf apps/orders/state.py se
    likhi jaati hain, taaki koi status change bina record ke na ho.
    """

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    item = models.ForeignKey(
        OrderItem,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="events",
    )
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20, choices=Order.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_events",
    )
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Order #{self.order_id}: {self.from_status or '-'} -> {self.to_status}"



# from django.contrib.auth import get_user_model
# User = get_user_model()

# # User ki email se dhoondh kar isko admin (superuser/staff) bana do
# user = User.objects.get(email="yahan_user_ki_email_daal")
# user.is_superuser = True
# user.is_staff = True
# user.save()
   
   
 