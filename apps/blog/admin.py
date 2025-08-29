from django.contrib import admin

from .models import Category, Post, Heading, PostAnalytics, CategoryAnalytics
from apps.media.models import Media

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'title', 'slug', 'parent', 'thumbnail_preview')
    search_fields = ('name', 'title', 'description', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    list_filter = ('parent',)
    ordering = ('name',)
    readonly_fields = ('id',)


@admin.register(CategoryAnalytics)
class CategoryAnalyticsAdmin(admin.ModelAdmin):
    list_display = ('category_name', 'views', 'impressions', 'clicks', 'click_through_rate', 'avg_time_on_page',)
    search_fields = ('category__name',)
    readonly_fields = ('category','views', 'impressions', 'clicks', 'click_through_rate', 'avg_time_on_page')
    ordering = ('-category__name',)

    def category_name(self, obj):
        return obj.category.name
    
    category_name.short_description = 'Category Name'

class HeadingInline(admin.TabularInline):
    model = Heading
    extra = 1
    fields = ('title', 'level', 'order', 'slug')
    ordering = ('order',)
    prepopulated_fields = {'slug': ('title',)}

class MediaInline(admin.TabularInline):
    model = Media
    fields = ('order', 'name', 'size', 'type', 'key', 'media_type',)
    extra = 1

@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'status', 'created_at', 'updated_at', 'thumbnail_preview')
    search_fields = ('title', 'description', 'content', 'keywords', 'slug')
    prepopulated_fields = {'slug': ('title',)}
    list_filter = ('status', 'category', 'updated_at',)
    ordering = ('-created_at',)
    readonly_fields = ('id','created_at', 'updated_at',)
    fieldsets = (
        ('General Information', {
            'fields': ('title', 'description', 'content', 'keywords', 'slug', 'category', 'thumbnail')
        }),
        ('Status & Dates', {
            'fields': ('status','created_at', 'updated_at')
        }),
    )
    inlines = [HeadingInline, MediaInline]

# @admin.register(Heading)
# class HeadingAdmin(admin.ModelAdmin):
#     list_display = ('title', 'post', 'level', 'order')
#     search_fields = ('title', 'post__title')
#     list_filter = ('post', 'order')
#     ordering = ('post', 'order')
#     prepopulated_fields = {'slug': ('title',)}

@admin.register(PostAnalytics)
class PostAnalyticsAdmin(admin.ModelAdmin):
    list_display = ('post_title', 'views', 'impressions', 'clicks', 'click_through_rate', 'avg_time_on_page',)
    search_fields = ('post__title',)
    readonly_fields = ('post','views', 'impressions', 'clicks', 'click_through_rate', 'avg_time_on_page')
    ordering = ('-post__created_at',)

    def post_title(self, obj):
        return obj.post.title
    
    post_title.short_description = 'Post Title'