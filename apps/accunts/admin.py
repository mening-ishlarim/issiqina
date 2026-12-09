from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import EmailVerificationCode, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ('email',)
    list_display = (
        'id',
        'email',
        'first_name',
        'last_name',
        'is_restaurant_owner',
        'is_staff',
        'is_active',
    )
    list_filter = ('is_restaurant_owner', 'is_staff', 'is_superuser', 'is_active')
    search_fields = ('email', 'first_name', 'last_name')
    actions = ('grant_restaurant_owner', 'revoke_restaurant_owner')

    @admin.action(description="Tanlangan foydalanuvchilarga restoran qo'shish ruxsatini berish")
    def grant_restaurant_owner(self, request, queryset):
        queryset.update(is_restaurant_owner=True)

    @admin.action(description="Tanlangan foydalanuvchilardan restoran qo'shish ruxsatini olish")
    def revoke_restaurant_owner(self, request, queryset):
        queryset.update(is_restaurant_owner=False)

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Shaxsiy ma\'lumotlar', {'fields': ('first_name', 'last_name', 'bio', 'bothday')}),
        (
            'Ruxsatlar',
            {
                'fields': (
                    'is_active',
                    'is_restaurant_owner',
                    'is_staff',
                    'is_superuser',
                    'groups',
                    'user_permissions',
                ),
            },
        ),
        ('Muhim sanalar', {'fields': ('last_login', 'date_joined')}),
    )

    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': (
                    'email',
                    'first_name',
                    'last_name',
                    'password1',
                    'password2',
                    'is_restaurant_owner',
                    'is_staff',
                    'is_active',
                ),
            },
        ),
    )


@admin.register(EmailVerificationCode)
class EmailVerificationCodeAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'email',
        'purpose',
        'is_verified',
        'is_used',
        'attempts',
        'expires_at',
        'created_at',
    )
    list_filter = ('purpose', 'is_verified', 'is_used')
    search_fields = ('email', 'user__email')
    readonly_fields = ('token', 'created_at')
    exclude = ('code', 'payload')
