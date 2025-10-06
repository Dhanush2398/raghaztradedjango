from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Product, Purchase, Wallet, Commission, WithdrawalRequest


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "discounted_price", "created_at")
    search_fields = ("name",)
    list_filter = ("created_at",)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model = User
    list_display = ("username", "full_name", "email", "phone", "is_staff", "is_active", "date_joined")
    search_fields = ("username", "full_name", "email", "phone")
    ordering = ("username",)
