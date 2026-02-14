
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import BadgeDefinition, UserBadge, EntityType
from .serializers import BadgeDefinitionSerializer, UserBadgeSerializer
from .services.badge_manager import BadgeManagerService
from .services.badge_evaluator import BadgeEvaluatorService
from .services.badge_audit import BadgeAuditService

class BadgeDefinitionListView(APIView):
    def get(self, request):
        category = request.query_params.get('category')
        queryset = BadgeDefinition.objects.filter(is_active=True)
        if category:
            queryset = queryset.filter(category=category)
        serializer = BadgeDefinitionSerializer(queryset, many=True)
        return Response(serializer.data)

class BadgeEvaluationPreviewView(APIView):
    """Corresponds to your test_badge_evaluation_api"""
    def post(self, request, entity_type):
        metrics = request.data.get('metrics', {})
        definitions = BadgeDefinition.objects.filter(entity_type=entity_type, is_active=True)
        
        qualified = []
        not_qualified = []
        
        for defn in definitions:
            is_qualified, evaluation = BadgeEvaluatorService.evaluate_badge(defn, metrics)
            result = {
                "badge_type": defn.badge_type,
                "name": defn.name,
                "evaluation": evaluation
            }
            if is_qualified:
                qualified.append(result)
            else:
                not_qualified.append(result)
                
        return Response({
            "qualified_badges": qualified,
            "not_qualified_badges": not_qualified
        })

class TrustScoreView(APIView):
    """Corresponds to your test_entity_badges_api (Trust Score)"""
    def get(self, request, entity_id):
        badges = UserBadge.objects.filter(entity_id=entity_id, is_active=True)
        # Assuming our calculate_trust_score takes a queryset of badges
        score_data = BadgeEvaluatorService.calculate_trust_score(badges)
        return Response(score_data)
    

class InsuranceReportView(APIView):
    def get(self, request, entity_id):
        # In a real app, you might check if the requester is an authorized Insurance Agent
        report = BadgeAuditService.generate_insurance_report(entity_id, "USER")
        return Response(report)

class BadgeTimelineView(APIView):
    def get(self, request, entity_id):
        timeline = BadgeAuditService.get_entity_timeline(entity_id)
        return Response({"entity_id": entity_id, "timeline": timeline})
    
    

from rest_framework.response import Response
from rest_framework.decorators import api_view
from .models import UserBadge
from .serializers import UserBadgeSerializer

@api_view(['GET'])
def get_my_badges(request):
    print(str(request.user.id))
    my_badges = UserBadge.objects.filter(
        entity_id=str(request.user.id),
        is_active=True
    ) 
    serializer = UserBadgeSerializer(my_badges, many=True)
    return Response(serializer.data)



# badges/views.py
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db.models import Sum, Count, Q
from django.utils import timezone
from datetime import timedelta

from .models import BadgeDefinition, UserBadge, UserActivity, TrustScoreSnapshot, IncidentLog
from .serializers import (
    BadgeDefinitionSerializer,
    UserBadgeSerializer,
    UserActivitySerializer,
    TrustScoreSerializer,
    IncidentSerializer,
    BadgeProgressSerializer,
    TierProgressSerializer
)
from .services.badge_evaluator import BadgeEvaluatorService
from core.utils.custom_responses import success_response, error_response


class AllBadgesView(APIView):
    """Get all available badges in the system"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        badges = BadgeDefinition.objects.filter(is_active=True).order_by('category', 'tier')
        
        # Group by category for frontend
        grouped = {}
        for badge in badges:
            category = badge.get_category_display()
            if category not in grouped:
                grouped[category] = []
            grouped[category].append(BadgeDefinitionSerializer(badge).data)
        
        return success_response(
            message="All badges retrieved",
            data={
                'badges': grouped,
                'total_count': badges.count()
            }
        )


class UserBadgesView(APIView):
    """Get current user's earned badges"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        # Get all user badges - REMOVE select_related
        earned = UserBadge.objects.filter(
            entity_id=str(request.user.id),
            entity_type='user'
        )  # ← NO select_related
        
        # Separate active and inactive
        active = earned.filter(status='ACTIVE')
        inactive = earned.exclude(status='ACTIVE')
        
        # Get recently earned (last 30 days)
        thirty_days_ago = timezone.now() - timedelta(days=30)
        recent = active.filter(earned_at__gte=thirty_days_ago)
        
        serializer = UserBadgeSerializer(active, many=True)
        
        return success_response(
            message="User badges retrieved",
            data={
                'badges': serializer.data,
                'count': active.count(),
                'total_earned': earned.count(),
                'recently_earned': UserBadgeSerializer(recent[:5], many=True).data
            }
        )


class UserTrustScoreView(APIView):
    """Get current user's trust score, tier, and progress"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        # Get latest snapshot or calculate if none exists
        latest = TrustScoreSnapshot.objects.filter(
            user=request.user
        ).order_by('-calculated_at').first()
        
        if not latest:
            result = BadgeEvaluatorService.calculate_trust_score(str(request.user.id))
            latest = TrustScoreSnapshot.objects.filter(
                user=request.user
            ).order_by('-calculated_at').first()
        
        # Check at-risk status
        at_risk = BadgeEvaluatorService.check_at_risk_status(str(request.user.id))
        
        # Get progress to next tier
        tier_progress = BadgeEvaluatorService.get_user_tier_progress(str(request.user.id))
        
        # Get active badges count
        active_badges = UserBadge.objects.filter(
            entity_id=str(request.user.id),
            entity_type='user',
            status='ACTIVE'
        ).count()
        
        # Manual serialization to avoid the error
        trust_data = {
            'trust_score': latest.trust_score if latest else 0,
            'regulatory_tier': latest.regulatory_tier if latest else 'BRONZE',
            'tier_color': self._get_tier_color(latest.regulatory_tier if latest else 'BRONZE'),
            'tier_icon': self._get_tier_icon(latest.regulatory_tier if latest else 'BRONZE'),
            'total_badge_points': latest.total_badge_points if latest else 0,
            'total_incident_penalties': latest.total_incident_penalties if latest else 0,
            'calculated_at': latest.calculated_at if latest else None
        }
        
        return success_response(
            message="Trust score retrieved",
            data={
                'trust_score': trust_data,
                'active_badges': active_badges,
                'at_risk': at_risk,
                'tier_progress': tier_progress,
                'next_tier_threshold': tier_progress.get('progress_to_next', {}).get('next_tier'),
                'points_to_next_tier': tier_progress.get('progress_to_next', {}).get('points_needed')
            }
        )
    
    def _get_tier_color(self, tier):
        colors = {
            'BRONZE': '#CD7F32',
            'SILVER': '#C0C0C0',
            'GOLD': '#FFD700',
            'PLATINUM': '#E5E4E2'
        }
        return colors.get(tier, '#808080')
    
    def _get_tier_icon(self, tier):
        icons = {
            'BRONZE': '🥉',
            'SILVER': '🥈',
            'GOLD': '🥇',
            'PLATINUM': '💎'
        }
        return icons.get(tier, '🎖️')



class BadgeProgressView(APIView):
    """Get user's progress towards all badges"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        user = request.user
        
        # Get all active badges
        all_badges = BadgeDefinition.objects.filter(
            entity_type='user',
            is_active=True
        ).order_by('category', 'tier')
        
        # Get user's earned badges
        earned = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type='user'
        ).values_list('badge_type', flat=True)
        
        # Get user metrics for progress calculation
        from badges.services.metrics_calculator import MetricsCalculatorService
        metrics = MetricsCalculatorService().calculate_user_metrics(str(user.id))
        
        progress_data = []
        
        for badge in all_badges:
            # Check if earned
            is_earned = badge.badge_type in earned
            
            # Calculate progress for unearned badges
            progress_percentage = 0
            current_value = None
            required_value = None
            criteria_status = []
            
            if not is_earned:
                # Calculate progress based on badge type
                criteria = badge.get_criteria_objects()
                for criterion in criteria:
                    metric_name = criterion.get('metric_name')
                    threshold = criterion.get('threshold', 0)
                    current = metrics.get(metric_name, 0)
                    
                    if current is not None and threshold > 0:
                        progress = min(100, (current / threshold) * 100)
                        progress_percentage = max(progress_percentage, progress)
                        current_value = current
                        required_value = threshold
                        
                        criteria_status.append({
                            'metric': metric_name,
                            'current': current,
                            'required': threshold,
                            'progress': round(progress, 1)
                        })
            
            progress_data.append({
                'badge_code': badge.badge_type,
                'badge_name': badge.name,
                'badge_description': badge.description,
                'badge_icon': badge.icon,
                'badge_color': badge.color,
                'tier': badge.tier,
                'trust_points': badge.trust_points,
                'is_earned': is_earned,
                'progress_percentage': round(progress_percentage, 1),
                'current_value': current_value,
                'required_value': required_value,
                'criteria_status': criteria_status,
                'next_milestone': f"{current_value}/{required_value}" if current_value and required_value else None
            })
        
        # Group by category
        grouped = {}
        for item in progress_data:
            category = badge.get_category_display()
            if category not in grouped:
                grouped[category] = []
            grouped[category].append(item)
        
        return success_response(
            message="Badge progress retrieved",
            data={
                'progress': grouped,
                'total_badges': len(all_badges),
                'earned_count': len(earned)
            }
        )


class RecentActivityView(APIView):
    """Get user's recent activity feed"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        limit = int(request.query_params.get('limit', 20))
        
        activities = UserActivity.objects.filter(
            user=request.user
        ).order_by('-timestamp')[:limit]
        
        # Calculate summary stats
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        weekly_activities = UserActivity.objects.filter(
            user=request.user,
            timestamp__date__gte=week_ago
        )
        
        total_points_week = weekly_activities.aggregate(
            total=Sum('earned_points')
        )['total'] or 0
        
        serializer = UserActivitySerializer(activities, many=True)
        
        return success_response(
            message="Recent activities retrieved",
            data={
                'activities': serializer.data,
                'summary': {
                    'total_this_week': weekly_activities.count(),
                    'points_this_week': total_points_week,
                    'streak_days': request.user.consecutive_active_days or 0
                }
            }
        )


class UserIncidentsView(APIView):
    """Get user's incidents/negative events"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        active_only = request.query_params.get('active_only', 'true').lower() == 'true'
        
        incidents = IncidentLog.objects.filter(
            user=request.user
        )
        
        if active_only:
            incidents = incidents.filter(is_cleared=False)
        
        incidents = incidents.order_by('-occurred_at')
        
        # Calculate total active penalty
        total_penalty = 0
        for incident in incidents:
            days_old = (timezone.now() - incident.occurred_at).days
            if days_old < 365:
                multiplier = 0.5 if days_old >= 180 else 1.0
                total_penalty += abs(incident.penalty_points) * multiplier
        
        serializer = IncidentSerializer(incidents, many=True)
        
        return success_response(
            message="User incidents retrieved",
            data={
                'incidents': serializer.data,
                'count': incidents.count(),
                'total_active_penalty': int(total_penalty),
                'has_uncleared_incidents': incidents.filter(is_cleared=False).exists()
            }
        )


class UserProfileBadgesView(APIView):
    """Lightweight endpoint for user profile badge display"""
    permission_classes = [IsAuthenticated]
    
    def get(self, request, user_id=None):
        # For viewing other users' profiles
        target_user_id = user_id or str(request.user.id)
        
        # Get active badges (limit to most recent 3 for profile display)
        badges = UserBadge.objects.filter(
            entity_id=target_user_id,
            entity_type='user',
            status='ACTIVE'
        ).order_by('-earned_at')[:3]
        
        # Get latest trust score
        trust = TrustScoreSnapshot.objects.filter(
            user_id=target_user_id
        ).order_by('-calculated_at').first()
        
        badge_data = []
        for badge in badges:
            try:
                defn = BadgeDefinition.objects.get(badge_type=badge.badge_type)
                badge_data.append({
                    'badge_code': badge.badge_type,
                    'badge_name': defn.name,
                    'icon': defn.icon,
                    'color': defn.color,
                    'tier': badge.tier
                })
            except BadgeDefinition.DoesNotExist:
                pass
        
        return success_response(
            message="Profile badges retrieved",
            data={
                'badges': badge_data,
                'badge_count': UserBadge.objects.filter(
                    entity_id=target_user_id,
                    entity_type='user',
                    status='ACTIVE'
                ).count(),
                'tier': trust.regulatory_tier if trust else 'BRONZE',
                'tier_score': trust.trust_score if trust else 0
            }
        )