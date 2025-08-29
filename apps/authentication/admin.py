from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import UserAccount

# Register your models here.

class UserAccountAdmin(UserAdmin):
    #campos a mostrar en la lista de usuarios
    list_display = (
        'email',
        'username',
        'first_name',
        'last_name',
        'is_staff',
        'is_active',
    )
    list_filter = ('is_staff', 'is_active', 'is_superuser', 'created_at')
    #campos para mostrar en el formulario de edicion
    fieldsets = (
        (None, {'fields': ('email', 'username', 'password')}),
        ('personal info',{'fields':('first_name', 'last_name')}),
        ('permissions', {'fields':('is_active', 'is_staff', 'is_superuser', 'gruops', 'user_permissions')}),
        ('important dates', {'fields':('last_login', 'created_At', 'upadated_at')}),
    )
    #campos a mostrar al crear un nuevo usuario
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'username', 'first_na,e', 'last_name', 'password1', 'password2', 'is_active', 'is_staff', 'is_superuser')
        })
    )

    search_fields = ('email', 'username', 'first_name', 'last_name')
    ordering = ('email',)
    readonly_fields = ('created_at', 'updated_at')

admin.site.register(UserAccount, UserAccountAdmin) #esta es otra forma de registrar el modelo en el admin antes lo haciamos con @admin