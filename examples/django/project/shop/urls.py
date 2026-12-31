from django.urls import path

from shop.views import product_list, product_new

urlpatterns = [
    path("", product_list),
    path("new/", product_new),
]
