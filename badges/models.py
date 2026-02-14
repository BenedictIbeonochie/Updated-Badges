import uuid
from django.db import models
from django.conf import settings
from .constants import *
User = settings.AUTH_USER_MODEL
from typing import Dict, Any
from django.utils import timezone
from datetime import timedelta

class BadgeDefinition(models.Model):
    """Definition of a badge with criteria and insurance relevance"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    badge_type = models.CharField(max_length=100, choices=BadgeType.choices, unique=True)
    category = models.CharField(max_length=50, choices=BadgeCategory.choices)
    entity_type = models.CharField(max_length=50, choices=EntityType.choices)

    # Display
    name = models.CharField(max_length=255)
    description = models.TextField()
    icon = models.CharField(max_length=10, help_text="Icon identifier or emoji")
    color = models.CharField(max_length=10, help_text="Hex color code")
    
    # Criteria
    criteria = models.JSONField(
        default=list,
        help_text="List of criteria objects: [{metric_name, operator, threshold, time_period_days}]"
    )
    criteria_logic = models.CharField(max_length=10, default="AND", help_text="AND or OR logic for criteria")
    
    # Insurance & Regulatory
    insurance_relevance = models.JSONField(
        null=True,
        blank=True,
        help_text="Insurance relevance: {risk_factor, premium_impact, underwriting_weight, regulatory_alignment}"
    )
    authority_signals = models.JSONField(
        default=list,
        help_text="What this badge signals to authorities/regulators"
    )
    
    # Badge Configuration
    tier = models.PositiveSmallIntegerField(default=1, help_text="Badge tier 1-5")
    is_active = models.BooleanField(default=True)
    
    
    # ====== FOR SCORING ======
    trust_points = models.PositiveIntegerField(default=0)
    can_decay = models.BooleanField(default=False)
    decay_days = models.PositiveIntegerField(null=True, blank=True)
    can_revoke = models.BooleanField(default=False)
    revocation_rules = models.JSONField(default=dict, blank=True)
    # ===========================================
    
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self): 
        return f"{self.name} ({self.category})"
    
    class Meta:
        indexes = [
            models.Index(fields=['entity_type', 'is_active']),
            models.Index(fields=['category']),
        ]
        
    def get_criteria_objects(self):
        """Parse criteria JSON into a list of criterion objects"""
        criteria_list = []
        for criterion in self.criteria:
            criteria_list.append({
                'metric_name': criterion.get('metric_name'),
                'operator': criterion.get('operator', 'gte'),
                'threshold': criterion.get('threshold', 0),
                'time_period_days': criterion.get('time_period_days'),
                'description': criterion.get('description', '')
            })
        return criteria_list


class UserBadge(models.Model):
    """Badge instance awarded to a user"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    # Entity reference
    entity_id = models.CharField(max_length=255, help_text="UUID of the entity (user, seller, etc.)")
    entity_type = models.CharField(max_length=50, choices=EntityType.choices)
    
    # Badge info
    badge_type = models.CharField(max_length=100, choices=BadgeType.choices)
    category = models.CharField(max_length=50, choices=BadgeCategory.choices)
    
    # Status
    is_active = models.BooleanField(default=True)
    tier = models.PositiveSmallIntegerField(default=1)
    
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('DECAYED', 'Decayed'),
        ('REVOKED', 'Revoked'),
        ('EXPIRED', 'Expired'),
    ]
    
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='ACTIVE',
        db_index=True
    )
    
    expires_at = models.DateTimeField(null=True, blank=True)
    # Dates
    earned_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.TextField(null=True, blank=True)
    
    # Evidence
    evidence = models.JSONField(
        default=dict,
        help_text="Data that triggered badge award"
    )
    evidence_snapshot_at = models.DateTimeField(auto_now_add=True)
    
    # Validation
    last_validated_at = models.DateTimeField(auto_now=True)
    validation_count = models.PositiveIntegerField(default=1)
    
    # Insurance notification tracking
    insurance_notified_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        unique_together = ("entity_id", "badge_type")
        indexes = [
            models.Index(fields=['entity_id', 'entity_type']),
            models.Index(fields=['badge_type', 'is_active']),
            models.Index(fields=['earned_at']),
        ]
    
    def get_state_dict(self) -> Dict[str, Any]:
        """Get badge state as dictionary for audit logs"""
        return {
            "id": str(self.id),
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "badge_type": self.badge_type,
            "category": self.category,
            "tier": self.tier,
            "is_active": self.is_active,
            "earned_at": self.earned_at.isoformat() if self.earned_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "revocation_reason": self.revocation_reason,
            "evidence": self.evidence,
            "last_validated_at": self.last_validated_at.isoformat() if self.last_validated_at else None,
            "validation_count": self.validation_count
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert badge to dictionary"""
        return self.get_state_dict()
    
    def __str__(self):
        return f"{self.get_badge_type_display()} (Tier {self.tier}) for {self.entity_id}"
    
    @property
    def user(self):
        """Get the user if entity_type is 'user'"""
        if self.entity_type == 'user':
            try:
                return User.objects.get(id=self.entity_id)
            except User.DoesNotExist:
                return None
        return None

    def decay(self):
        """Mark badge as decayed due to inactivity"""
        self.status = 'DECAYED'
        self.is_active = False
        self.save(update_fields=['status', 'is_active'])
        
        BadgeAuditLog.objects.create(
            entity_id=self.entity_id,
            entity_type=self.entity_type,
            badge_type=self.badge_type,
            action='BADGE_DECAYED',
            action_reason='Badge expired due to inactivity',
            previous_state={'status': 'ACTIVE'},
            new_state={'status': 'DECAYED'},
            triggered_by='system'
        )
    
    def renew(self):
        """Renew a decayed badge"""
        self.status = 'ACTIVE'
        self.is_active = True
        self.earned_at = timezone.now()
        self.expires_at = timezone.now() + timedelta(days=self.badge_definition.decay_days) if self.badge_definition else None
        self.save(update_fields=['status', 'is_active', 'earned_at', 'expires_at'])
        
        BadgeAuditLog.objects.create(
            entity_id=self.entity_id,
            entity_type=self.entity_type,
            badge_type=self.badge_type,
            action='BADGE_RENEWED',
            action_reason='Badge renewed',
            previous_state={'status': 'DECAYED'},
            new_state={'status': 'ACTIVE'},
            triggered_by='system'
        )


class BadgeAuditLog(models.Model):
    """Immutable audit log for all badge actions"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    
    # Entity reference
    entity_id = models.CharField(max_length=255)
    entity_type = models.CharField(max_length=50, choices=EntityType.choices)
    badge_type = models.CharField(max_length=100, choices=BadgeType.choices)
    
    # Action
    action = models.CharField(max_length=50, choices=AuditAction.choices)
    action_reason = models.TextField()
    
    # State changes
    previous_state = models.JSONField(null=True, blank=True)
    new_state = models.JSONField(null=True, blank=True)
    
    # Evidence
    evidence_data = models.JSONField(default=dict)
    evidence_hash = models.CharField(max_length=64, null=True, blank=True, help_text="SHA-256 hash for integrity")
    
    # Actor
    triggered_by = models.CharField(max_length=255, help_text="system, user_id, or admin_id")
    triggered_by_type = models.CharField(max_length=50, default="system", help_text="system, user, admin")
    
    # Timestamp
    timestamp = models.DateTimeField(auto_now_add=True)
    
    # Regulatory
    regulatory_reference = models.CharField(max_length=255, null=True, blank=True)
    insurance_notification_sent = models.BooleanField(default=False)
    insurance_notification_id = models.CharField(max_length=255, null=True, blank=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['entity_id', 'entity_type', 'timestamp']),
            models.Index(fields=['badge_type', 'action']),
            models.Index(fields=['timestamp']),
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert audit log to dictionary"""
        return {
            "id": str(self.id),
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "badge_type": self.badge_type,
            "action": self.action,
            "action_reason": self.action_reason,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "evidence_data": self.evidence_data,
            "evidence_hash": self.evidence_hash,
            "triggered_by": self.triggered_by,
            "triggered_by_type": self.triggered_by_type,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "regulatory_reference": self.regulatory_reference,
            "insurance_notification_sent": self.insurance_notification_sent,
            "insurance_notification_id": self.insurance_notification_id
        }

    def __str__(self):
        return f"{self.action} for {self.badge_type} ({self.timestamp})"



class UserActivity(models.Model):
    """Tracks user activities for badge evaluation and scoring"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="activities")
    
    activity_type = models.CharField(max_length=100, choices=ActivityType.choices)
    
    # Related entity for context
    entity_id = models.CharField(max_length=255, null=True, blank=True)
    entity_type = models.CharField(max_length=100, null=True, blank=True)
    
    # Activity data
    data = models.JSONField(default=dict, help_text="Activity-specific data")
    metrics = models.JSONField(default=dict, help_text="Quantified metrics from activity")
    
    # Quality indicators
    was_successful = models.BooleanField(default=True)
    quality_score = models.FloatField(null=True, blank=True)
    
    # Timestamp
    timestamp = models.DateTimeField(auto_now_add=True)
    
    # Additional context for analysis
    session_id = models.CharField(max_length=255, null=True, blank=True)
    device_info = models.TextField(null=True, blank=True)
    location_data = models.JSONField(null=True, blank=True)
    
    # Badge evaluation tracking
    processed_for_badges = models.BooleanField(default=False)
    badge_evaluation_result = models.JSONField(null=True, blank=True)
    
    
    
    # ====== FOR SCORING ======
    IMPORTANCE_CHOICES = [
        ('CRITICAL', 'Critical'),
        ('IMPORTANT', 'Important'),
        ('ROUTINE', 'Routine'),
    ]
    
    CATEGORY_CHOICES = [
        ('TANK_CARE', 'Tank Care'),
        ('MARKETPLACE', 'Marketplace'),
        ('COMMUNITY', 'Community'),
        ('DATA', 'Data Contribution'),
        ('CONSULTANT', 'Consultant'),
        ('BREEDER', 'Breeder'),
    ]
    
    activity_category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        db_index=True,
        null=True,
        blank=True
    )
    importance_level = models.CharField(
        max_length=15,
        choices=IMPORTANCE_CHOICES,
        default='ROUTINE'
    )
    weight_factor = models.IntegerField(default=1)
    base_points = models.IntegerField(default=0)
    earned_points = models.IntegerField(default=0)
    scheduled_for = models.DateField(null=True, blank=True)
    is_on_time = models.BooleanField(default=True)
    # ===========================================
    
    class Meta:
        verbose_name = "User Activity"
        verbose_name_plural = "User Activities"
        indexes = [
            models.Index(fields=["user", "activity_type", "timestamp"]),
            models.Index(fields=["user", "timestamp"]),
            models.Index(fields=["activity_type", "timestamp"]),
            models.Index(fields=["processed_for_badges", "timestamp"]),
        ]
        ordering = ["-timestamp"]
    
    def __str__(self):
        return f"{self.user.username} - {self.get_activity_type_display()} at {self.timestamp}"
    
    
    def calculate_earned_points(self):
        """Calculate earned points based on base points, weight, and on-time bonus"""
        points = self.base_points * self.weight_factor
        if self.is_on_time:
            points = int(points * 1.2)  # 20% bonus for on-time
        else:
            points = int(points * 0.5)  # 50% penalty for late
        return points
    
    def save(self, *args, **kwargs):
        if not self.earned_points:
            self.earned_points = self.calculate_earned_points()
        super().save(*args, **kwargs)
        
    
class IncidentLog(models.Model):
    """ Immutable log of negative events that affect Trust Score"""
    
    SEVERITY_CHOICES = [
        ('L1', 'Minor'),
        ('L2', 'Moderate'),
        ('L3', 'Serious'),
        ('L4', 'Critical'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='incidents'
    )
    
    incident_code = models.CharField(max_length=50, db_index=True)
    severity_level = models.CharField(max_length=5, choices=SEVERITY_CHOICES)
    penalty_points = models.IntegerField()
    description = models.TextField()
    
    evidence = models.JSONField(null=True, blank=True)
    related_entity_type = models.CharField(max_length=50, blank=True)
    related_entity_id = models.CharField(max_length=255, null=True, blank=True)
    
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    is_cleared = models.BooleanField(default=False, db_index=True)
    cleared_at = models.DateTimeField(null=True, blank=True)
    decay_percentage = models.IntegerField(default=0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100, default='system')
    
    class Meta:
        ordering = ['-occurred_at']
        indexes = [
            models.Index(fields=['user', '-occurred_at']),
            models.Index(fields=['user', 'is_cleared']),
        ]
    
    def __str__(self):
        return f"{self.user} - {self.incident_code} ({self.severity_level})"


class TrustScoreSnapshot(models.Model):
    """Periodic snapshots of Trust Score calculations"""
    
    TIER_CHOICES = [
        ('BRONZE', 'Bronze'),
        ('SILVER', 'Silver'),
        ('GOLD', 'Gold'),
        ('PLATINUM', 'Platinum'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='trust_snapshots'
    )
    
    trust_score = models.IntegerField()
    regulatory_tier = models.CharField(max_length=20, choices=TIER_CHOICES)
    
    total_badge_points = models.IntegerField()
    total_incident_penalties = models.IntegerField()
    
    contributing_factors = models.JSONField()
    
    calculated_at = models.DateTimeField(default=timezone.now, db_index=True)
    calculation_version = models.CharField(max_length=10, default='v1.0')
    
    class Meta:
        ordering = ['-calculated_at']
        indexes = [
            models.Index(fields=['user', '-calculated_at']),
        ]
    
    def __str__(self):
        return f"{self.user} - {self.regulatory_tier} ({self.trust_score})"