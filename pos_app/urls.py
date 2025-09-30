from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(template_name='auth/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    path('settings/', views.settings_page, name='settings'),
    path('settings/users/create/', views.create_user, name='create_user'),
    path('settings/users/<int:user_id>/delete/', views.delete_user, name='delete_user'),

    path('history/', views.history_page, name='history'),
    path('api/history/<str:date>/', views.history_detail, name='history_detail'),
    path('api/export-history/', views.export_history, name='export_history'),
    path('api/print-receipt/<str:sale_id>/', views.print_receipt, name='print_receipt'),

    path('', views.index, name='index'),
    path('api/add_to_cart/', views.api_add_to_cart, name='add_to_cart'),
    path('api/checkout/', views.api_checkout, name='checkout'),
]
