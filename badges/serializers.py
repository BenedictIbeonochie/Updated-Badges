# serializers.py
from rest_framework import serializers
from rest_framework import serializers
from .models import BadgeDefinition, UserBadge, UserActivity, TrustScoreSnapshot, IncidentLog, BadgeAuditLog
from badges.constants import BadgeType, EntityType




class BadgeDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BadgeDefinition
        fields = '__all__'



class BadgeAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = BadgeAuditLog
        fields = '__all__'



class BadgeDefinitionSerializer(serializers.ModelSerializer):
    badge_code = serializers.CharField(source='badge_type')
    
    class Meta:
        model = BadgeDefinition
        fields = [
            'badge_code', 'name', 'description', 'category', 'tier',
            'trust_points', 'icon', 'color', 'can_decay', 'decay_days'
        ]

class UserBadgeSerializer(serializers.ModelSerializer):
    badge_code = serializers.CharField(source='badge_type')
    badge_name = serializers.SerializerMethodField()
    earned_at_display = serializers.SerializerMethodField()
    
    class Meta:
        model = UserBadge
        fields = [
            'badge_code', 'badge_name', 'tier', 'status', 
            'earned_at', 'earned_at_display', 'expires_at'
        ]
    
    def get_badge_name(self, obj):
        try:
            # Direct query instead of select_related
            badge_def = BadgeDefinition.objects.get(badge_type=obj.badge_type)
            return badge_def.name
        except BadgeDefinition.DoesNotExist:
            return obj.badge_type
    
    def get_earned_at_display(self, obj):
        if obj.earned_at:
            return obj.earned_at.strftime('%b %d, %Y')
        return None

class UserActivitySerializer(serializers.ModelSerializer):
    activity_display = serializers.SerializerMethodField()
    points_display = serializers.SerializerMethodField()
    
    class Meta:
        model = UserActivity
        fields = [
            'id', 'activity_type', 'activity_category', 'importance_level',
            'earned_points', 'points_display', 'was_successful', 'is_on_time',
            'timestamp', 'activity_display'
        ]
    
    def get_activity_display(self, obj):
        # Human readable activity name
        activity_map = {
            'water_parameter_logged': 'Water Parameters Logged',
            'maintenance_completed': 'Task Completed',
            'maintenance_missed': 'Task Missed',
            'tank_scan': 'Tank Scanned',
            'tank_created': 'Tank Created',
            'stock_listed': 'Stock Listed',
            'stock_sold': 'Stock Sold',
            'consultation_completed': 'Consultation Completed',
            'consultant_responded': 'Quick Response',
        }
        return activity_map.get(obj.activity_type, obj.activity_type.replace('_', ' ').title())
    
    def get_points_display(self, obj):
        if obj.earned_points > 0:
            return f"+{obj.earned_points}"
        return str(obj.earned_points)


class TrustScoreSerializer(serializers.ModelSerializer):
    tier_color = serializers.SerializerMethodField()
    tier_icon = serializers.SerializerMethodField()
    
    class Meta:
        model = TrustScoreSnapshot
        fields = [
            'trust_score', 'regulatory_tier', 'tier_color', 'tier_icon',
            'total_badge_points', 'total_incident_penalties',
            'calculated_at'
        ]
    
    def get_tier_color(self, obj):
        colors = {
            'BRONZE': '#CD7F32',
            'SILVER': '#C0C0C0',
            'GOLD': '#FFD700',
            'PLATINUM': '#E5E4E2'
        }
        return colors.get(obj.regulatory_tier, '#808080')
    
    def get_tier_icon(self, obj):
        icons = {
            'BRONZE': '🥉',
            'SILVER': '🥈',
            'GOLD': '🥇',
            'PLATINUM': '💎'
        }
        return icons.get(obj.regulatory_tier, '🎖️')


class IncidentSerializer(serializers.ModelSerializer):
    severity_display = serializers.SerializerMethodField()
    severity_color = serializers.SerializerMethodField()
    
    class Meta:
        model = IncidentLog
        fields = [
            'incident_code', 'severity_level', 'severity_display', 
            'severity_color', 'penalty_points', 'decay_percentage',
            'description', 'occurred_at', 'is_cleared'
        ]
    
    def get_severity_display(self, obj):
        return obj.get_severity_level_display()
    
    def get_severity_color(self, obj):
        colors = {
            'L1': '#FFA500',  # Orange
            'L2': '#FF8C00',  # Dark Orange
            'L3': '#FF4500',  # Orange Red
            'L4': '#FF0000',  # Red
        }
        return colors.get(obj.severity_level, '#808080')


class BadgeProgressSerializer(serializers.Serializer):
    """Progress towards earning a badge"""
    badge_code = serializers.CharField()
    badge_name = serializers.CharField()
    badge_description = serializers.CharField()
    badge_icon = serializers.CharField()
    badge_color = serializers.CharField()
    tier = serializers.IntegerField()
    trust_points = serializers.IntegerField()
    
    is_earned = serializers.BooleanField()
    progress_percentage = serializers.FloatField()
    current_value = serializers.FloatField(allow_null=True)
    required_value = serializers.FloatField(allow_null=True)
    
    criteria_status = serializers.ListField()
    next_milestone = serializers.CharField(allow_null=True)


class TierProgressSerializer(serializers.Serializer):
    """Progress towards next regulatory tier"""
    current_tier = serializers.CharField()
    current_score = serializers.IntegerField()
    next_tier = serializers.CharField(allow_null=True)
    points_needed = serializers.IntegerField(allow_null=True)
    percentage_complete = serializers.FloatField(allow_null=True)