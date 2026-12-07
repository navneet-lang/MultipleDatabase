"""
Order item ka state machine. Saare status change isi file se hone chahiye,
taaki koi view galat transition (jaise delivered -> pending) na kar sake.
"""
from apps.orders.models import OrderEvent

ALLOWED_TRANSITIONS = {
    "pending":   {"confirmed", "cancelled"},
    "confirmed": {"packed", "cancelled"},
    "packed":    {"shipped"},
    "shipped":   {"delivered"},
    "delivered": set(),
    "cancelled": {"refunded"},
    "refunded":  set(),
}


class InvalidTransition(Exception):
    pass


def can_transition(current, new):
    return new in ALLOWED_TRANSITIONS.get(current, set())


def change_item_status(item, new_status, actor=None, note=""):
    """
    Item ka status badlo + OrderEvent likho. Caller ko transaction.atomic()
    ke andar call karna hai aur item select_for_update se lock hona chahiye.
    """
    old = item.status
    if not can_transition(old, new_status):
        raise InvalidTransition(f"'{old}' se '{new_status}' nahi ja sakte.")

    item.status = new_status
    item.save(update_fields=["status"])
    OrderEvent.objects.create(
        order=item.order, item=item,
        from_status=old, to_status=new_status,
        actor=actor, note=note,
    )