from django.urls import path

from . import views as v

urlpatterns = [
    path("marketplace/seller-profile/", v.SellerProfileView.as_view()),
    path("marketplace/sellers/<str:username>/", v.PublicSellerView.as_view()),
    path("marketplace/browse/", v.BrowseView.as_view()),
    path("marketplace/listings/", v.MyListingsView.as_view()),
    path("marketplace/listings/<uuid:pk>/", v.ListingDetailPublicView.as_view()),
    path("marketplace/listings/<uuid:pk>/edit/", v.ListingManageView.as_view()),
    path("marketplace/listings/<uuid:pk>/offers/", v.OfferView.as_view()),
    path("marketplace/listings/<uuid:pk>/buy/", v.BuyNowView.as_view()),
    path("marketplace/listings/<uuid:pk>/report/", v.ListingReportView.as_view()),
    path("marketplace/listings/<uuid:pk>/<str:action>/", v.ListingManageView.as_view()),
    path("marketplace/products/<uuid:pk>/eligibility/", v.EligibilityView.as_view()),
    path("marketplace/offers/", v.OffersListView.as_view()),
    path("marketplace/offers/<uuid:pk>/<str:action>/", v.OfferRespondView.as_view()),
    path("marketplace/orders/", v.OrdersView.as_view()),
    path("marketplace/orders/<uuid:pk>/<str:action>/", v.OrderActionView.as_view()),
    path("marketplace/conversations/", v.ConversationsView.as_view()),
    path("marketplace/conversations/<uuid:pk>/", v.MessagesView.as_view()),
    path("staff/marketplace/", v.ModerationView.as_view()),
    path("staff/marketplace/<str:kind>/<uuid:pk>/", v.ModerationView.as_view()),
]
