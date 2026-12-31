from django.shortcuts import render

from shop.forms import ProductForm
from shop.models import Product


def product_list(request):
    return render(request, "shop/list.html", {"products": Product.objects.all()})


def product_new(request):
    return render(request, "shop/new.html", {"form": ProductForm()})
