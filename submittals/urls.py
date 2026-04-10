from django.urls import path

from . import views

app_name = "submittals"

urlpatterns = [
    path("", views.submit, name="submit"),
    path("submitted/<int:pk>/", views.submit_thanks, name="submit_thanks"),
    path("review/", views.review_list, name="review_list"),
    path("review/<int:pk>/", views.review_detail, name="review_detail"),
]
