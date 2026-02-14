from django.urls import path
from . import views

from .views import (
    AllBadgesView,
    UserBadgesView,
    UserTrustScoreView,
    BadgeProgressView,
    RecentActivityView,
    UserIncidentsView,
    # BadgeLeaderboardView
    )


urlpatterns = [
    path('definitions/', views.BadgeDefinitionListView.as_view()),
    # path('badges/definitions/<str:badge_type>', views.BadgeDefinitionDetailView.as_view()),
    path('evaluate-preview/<str:entity_type>/', views.BadgeEvaluationPreviewView.as_view()),
    # path('badges/entity/<str:entity_id>', views.EntityBadgesView.as_view()),
    path('entity/<str:entity_id>/trust-score/', views.TrustScoreView.as_view()),
    
    path("entity/", views.get_my_badges, name="get_my_badges"),
    
    
    
    # Badge definitions
    path('badges/', AllBadgesView.as_view(), name='all-badges'),
    
    # User badges & progress
    path('badges/me/', UserBadgesView.as_view(), name='user-badges'),
    path('badges/progress/', BadgeProgressView.as_view(), name='badge-progress'),
    
    # Trust score & tier
    path('trust-score/me/', UserTrustScoreView.as_view(), name='user-trust-score'),
    
    # Activity feed
    path('activity/recent/', RecentActivityView.as_view(), name='recent-activity'),
    
    # Incidents (negative events)
    path('incidents/me/', UserIncidentsView.as_view(), name='user-incidents'),
    
]