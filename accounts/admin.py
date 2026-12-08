from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, UserDivisionMembership, UserRoleMembership


class UserDivisionMembershipInline(admin.TabularInline):
    model = UserDivisionMembership
    fk_name = 'user'
    extra = 0
    fields = ['division', 'valid_from', 'valid_until', 'notes', 'granted_by', 'granted_at']
    readonly_fields = ['granted_at']


class UserRoleMembershipInline(admin.TabularInline):
    model = UserRoleMembership
    fk_name = 'user'
    extra = 0
    fields = ['role', 'valid_from', 'valid_until', 'notes', 'granted_by', 'granted_at']
    readonly_fields = ['granted_at']


class SentinelUserAdmin(UserAdmin):
    inlines = [UserDivisionMembershipInline, UserRoleMembershipInline]


admin.site.register(User, SentinelUserAdmin)


@admin.register(UserDivisionMembership)
class UserDivisionMembershipAdmin(admin.ModelAdmin):
    list_display = [
        'user', 'division', 'valid_from', 'valid_until', 'granted_by', 'granted_at',
    ]
    list_filter = ['division', 'valid_from', 'valid_until']
    search_fields = ['user__username', 'division__name', 'division__code']
    readonly_fields = ['granted_at']


@admin.register(UserRoleMembership)
class UserRoleMembershipAdmin(admin.ModelAdmin):
    list_display = [
        'user', 'role', 'valid_from', 'valid_until', 'granted_by', 'granted_at',
    ]
    list_filter = ['role', 'valid_from', 'valid_until']
    search_fields = ['user__username', 'role']
    readonly_fields = ['granted_at']
