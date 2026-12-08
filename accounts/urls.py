from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CrewAssignmentViewSet,
    SecureTokenObtainPairView,
    SecureTokenRefreshView,
    ShiftViewSet,
    UserViewSet,
    logout_view,
    me_view,
)

router = DefaultRouter()
router.register(r'users', UserViewSet, basename='user')
router.register(r'shifts', ShiftViewSet, basename='shift')
router.register(r'crew-assignments', CrewAssignmentViewSet, basename='crew-assignment')

urlpatterns = [
    path('login/', SecureTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('refresh/', SecureTokenRefreshView.as_view(), name='token_refresh'),
    path('logout/', logout_view, name='logout'),
    path('me/', me_view, name='me'),
    path('', include(router.urls)),
]
