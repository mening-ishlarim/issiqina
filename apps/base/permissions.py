from rest_framework import permissions


class IsAdminOrReadOnly(permissions.BasePermission):
    """Allow read access to anyone; write access only to staff/admins."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsAdminOrRestaurantOwner(permissions.BasePermission):
    """Allow public reads; only restaurant owners or admins can mutate restaurant resources."""

    message = "Faqat restoran egasi yoki admin ushbu amalni bajara oladi."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.is_staff:
            return True
        owner_id = getattr(obj, 'owner_id', None)
        if owner_id is not None:
            return owner_id == request.user.id
        restaurant = getattr(obj, 'restaurant', None)
        if restaurant is not None:
            return restaurant.owner_id == request.user.id
        return False
