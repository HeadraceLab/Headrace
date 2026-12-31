from django.db import models

from shop.views import product_list


class ProductManager(models.Manager):
    def listing_view(self):
        return product_list
