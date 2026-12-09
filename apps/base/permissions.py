from rest_framework import permissions


def is_restaurant_admin_user(user) -> bool:
    """Return True when the authenticated user is staff or an admin-approved restaurant owner."""
    return bool(
        user
        and user.is_authenticated
        and (user.is_staff or getattr(user, 'is_restaurant_owner', False))
    )


class IsAdminOrReadOnly(permissions.BasePermission):
    """Allow read access to anyone; write access only to staff/admins."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsApprovedRestaurantOwner(permissions.BasePermission):
    """Allow access only to staff or users granted restaurant-owner permission by an admin."""

    message = "Restoran boshqaruvi uchun admin ruxsati talab qilinadi."

    def has_permission(self, request, view):
        return is_restaurant_admin_user(request.user)


class IsAdminOrRestaurantOwner(permissions.BasePermission):
    """Allow public reads; only admin-approved restaurant owners or staff can mutate restaurant resources."""

    message = "Faqat admin ruxsat bergan restoran egasi ushbu amalni bajara oladi."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_restaurant_admin_user(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not is_restaurant_admin_user(request.user):
            return False
        if request.user.is_staff:
            return True
        if hasattr(obj, 'owner_id'):
            return obj.owner_id == request.user.id
        if hasattr(obj, 'restaurant'):
            return obj.restaurant.owner_id == request.user.id
        return False
