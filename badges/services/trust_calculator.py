# badges/services/trust_calculator.py

import logging
from typing import Dict, Any, List, Tuple, Optional
from datetime import timedelta
from django.utils import timezone
from django.db.models import Sum, Q
from django.contrib.auth import get_user_model
from django.db import transaction

from badges.models import (
    BadgeDefinition,
    UserBadge,
    IncidentLog,
    TrustScoreSnapshot,
    BadgeAuditLog
)
from badges.constants import (
    TIER_THRESHOLDS, 
    INCIDENT_DECAY, 
    AuditAction,
    CATEGORY_BADGE_MAPPING,
    GRACE_PERIOD_DAYS,
    WARNING_THRESHOLD_PERCENT
)

logger = logging.getLogger(__name__)
User = get_user_model()


class TrustScoreCalculatorService:
    """Service for calculating Trust Scores and Regulatory Tiers."""
    
    @classmethod
    def calculate_trust_score(cls, user, create_snapshot: bool = True) -> Dict[str, Any]:
        """
        Calculate the Trust Score for a user.
        
        Trust Score = Σ (Active Badge Trust Points) - Σ (Incident Penalty Points)
        """
        # Calculate badge points
        badge_points, badge_breakdown = cls._calculate_badge_points(user)
        
        # Calculate incident penalties with decay
        incident_penalties, incident_breakdown = cls._calculate_incident_penalties(user)
        
        # Final score
        trust_score = badge_points - incident_penalties
        trust_score = max(0, trust_score)  # Cannot be negative
        
        # Determine regulatory tier
        regulatory_tier = cls._determine_tier(user, trust_score)
        
        result = {
            'trust_score': trust_score,
            'regulatory_tier': regulatory_tier,
            'total_badge_points': badge_points,
            'total_incident_penalties': incident_penalties,
            'contributing_factors': {
                'positive': badge_breakdown,
                'negative': incident_breakdown
            },
            'calculated_at': timezone.now().isoformat()
        }
        
        # Create snapshot for audit
        if create_snapshot:
            cls._create_snapshot(user, result)
        
        # Update user's cached trust score
        user.current_trust_score = trust_score
        user.current_regulatory_tier = regulatory_tier
        user.last_trust_calculation = timezone.now()
        user.save(update_fields=['current_trust_score', 'current_regulatory_tier', 'last_trust_calculation'])
        
        return result
    
    @classmethod
    def _calculate_badge_points(cls, user) -> Tuple[int, List[Dict]]:
        """Sum trust points from all active badges."""
        active_badges = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type='user',
            is_active=True,
            status='ACTIVE'
        )
        
        total_points = 0
        breakdown = []
        
        for user_badge in active_badges:
            try:
                badge_def = BadgeDefinition.objects.get(badge_type=user_badge.badge_type)
                points = badge_def.trust_points
                total_points += points
                breakdown.append({
                    'badge_type': user_badge.badge_type,
                    'badge_name': badge_def.name,
                    'points': points,
                    'tier': user_badge.tier
                })
            except BadgeDefinition.DoesNotExist:
                continue
        
        return total_points, breakdown
    
    @classmethod
    def _calculate_incident_penalties(cls, user) -> Tuple[int, List[Dict]]:
        """Sum penalties from non-cleared incidents with time decay."""
        incidents = IncidentLog.objects.filter(
            user=user,
            is_cleared=False
        )
        
        total_penalty = 0
        breakdown = []
        now = timezone.now()
        
        for incident in incidents:
            days_old = (now - incident.occurred_at).days
            decay_multiplier = cls._get_decay_multiplier(days_old)
            
            # Update decay percentage
            if decay_multiplier != incident.decay_percentage / 100:
                incident.decay_percentage = int(decay_multiplier * 100)
                if decay_multiplier == 0:
                    incident.is_cleared = True
                    incident.cleared_at = now
                incident.save()
            
            if decay_multiplier > 0:
                effective_penalty = abs(incident.penalty_points) * decay_multiplier
                total_penalty += effective_penalty
                breakdown.append({
                    'incident_code': incident.incident_code,
                    'severity': incident.severity_level,
                    'original_penalty': incident.penalty_points,
                    'effective_penalty': int(effective_penalty),
                    'decayed_by': f"{int((1 - decay_multiplier) * 100)}%",
                    'occurred_at': incident.occurred_at.isoformat()
                })
        
        return int(total_penalty), breakdown
    
    @staticmethod
    def _get_decay_multiplier(days_old: int) -> float:
        """Get decay multiplier based on incident age."""
        if days_old >= INCIDENT_DECAY['full_decay_days']:
            return 0.0
        elif days_old >= INCIDENT_DECAY['half_decay_days']:
            return 0.5
        return 1.0
    
    @classmethod
    def _determine_tier(cls, user, trust_score: int) -> str:
        """Determine regulatory tier based on score and hard gates."""
        # Check Platinum gates
        if trust_score >= TIER_THRESHOLDS['PLATINUM']:
            if cls._check_platinum_gates(user):
                return 'PLATINUM'
        
        # Check Gold gates
        if trust_score >= TIER_THRESHOLDS['GOLD']:
            if cls._check_gold_gates(user):
                return 'GOLD'
        
        # Check Silver gates
        if trust_score >= TIER_THRESHOLDS['SILVER']:
            if cls._check_silver_gates(user):
                return 'SILVER'
        
        return 'BRONZE'
    
    @classmethod
    def _check_silver_gates(cls, user) -> bool:
        """
        Silver Gate: Must hold at least two active badges from user's primary category.
        Per AQUA AI spec - badges should be filtered by user's primary operating category.
        """
        # Determine user's primary category based on their role/activity
        primary_category = cls._get_user_primary_category(user)
        
        # Get badge types for user's primary category
        category_badges = CATEGORY_BADGE_MAPPING.get(primary_category, [])
        
        # Also include general 'user' badges that apply to everyone
        all_eligible_badges = category_badges + CATEGORY_BADGE_MAPPING.get('user', [])
        
        # Count active badges in user's category
        active_badges_count = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type='user',
            is_active=True,
            status='ACTIVE',
            badge_type__in=all_eligible_badges
        ).count()
        
        return active_badges_count >= 2
    
    @classmethod
    def _get_user_primary_category(cls, user) -> str:
        """Determine user's primary operating category."""
        # Check if user has consultant profile
        try:
            from consultant.models import ConsultantProfile
            if ConsultantProfile.objects.filter(user=user, is_active=True).exists():
                return 'consultant'
        except Exception:
            pass
        
        # Check if user has breeder profile
        try:
            from breeders.models import BreederProfile
            if BreederProfile.objects.filter(user=user, is_active=True).exists():
                return 'breeder'
        except Exception:
            pass
        
        # Check marketplace activity
        if user.successful_transactions > 0 or user.listings_created > 0:
            return 'marketplace'
        
        # Default to general user
        return 'user'
    
    @classmethod
    def _check_gold_gates(cls, user) -> bool:
        """
        Gold Gates: 
        1. Verified identity (has verification badge)
        2. No L4 incidents in 180 days
        3. Has valid insurance verification (if applicable)
        """
        # Check for verification badge
        has_verification = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type='user',
            badge_type__in=['verified_consultant', 'verified_breeder'],
            is_active=True,
            status='ACTIVE'
        ).exists()
        
        if not has_verification:
            return False
        
        # Check for recent L4 incidents
        cutoff = timezone.now() - timedelta(days=180)
        has_l4 = IncidentLog.objects.filter(
            user=user,
            severity_level='L4',
            occurred_at__gte=cutoff,
            is_cleared=False
        ).exists()
        
        if has_l4:
            return False
        
        # Check compliance verification for breeder/consultant roles
        if hasattr(user, 'compliance_verified') and cls._requires_compliance(user):
            if not user.compliance_verified:
                return False
        
        return True
    
    @classmethod
    def _requires_compliance(cls, user) -> bool:
        """Check if user requires compliance verification for Gold tier."""
        primary_category = cls._get_user_primary_category(user)
        return primary_category in ['breeder', 'consultant']
    
    @classmethod
    def _check_platinum_gates(cls, user) -> bool:
        """
        Platinum Gates: 
        1. All Gold gates met
        2. Has PLATINUM_INVITATION badge
        3. Has completed regulatory audit (if required)
        """
        # Check all Gold gates first
        if not cls._check_gold_gates(user):
            return False
        
        # Check for platinum invitation badge
        has_invitation = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type='user',
            badge_type='platinum_invitation',
            is_active=True,
            status='ACTIVE'
        ).exists()
        
        if not has_invitation:
            return False
        
        # Check for completed audit (if field exists)
        if hasattr(user, 'audit_completed'):
            if not user.audit_completed:
                return False
        
        return True
    
    @staticmethod
    def _create_snapshot(user, result: Dict[str, Any]):
        """Create a trust score snapshot for audit."""
        TrustScoreSnapshot.objects.create(
            user=user,
            trust_score=result['trust_score'],
            regulatory_tier=result['regulatory_tier'],
            total_badge_points=result['total_badge_points'],
            total_incident_penalties=result['total_incident_penalties'],
            contributing_factors=result['contributing_factors'],
            calculated_at=timezone.now()
        )
    
    @classmethod
    def check_at_risk_status(cls, user) -> Dict[str, Any]:
        """
        Check if user is at risk of tier downgrade.
        Implements warning protocol with grace period tracking.
        """
        latest = TrustScoreSnapshot.objects.filter(user=user).first()
        if not latest:
            return {'is_at_risk': False}
        
        current_tier = latest.regulatory_tier
        current_score = latest.trust_score
        
        if current_tier == 'BRONZE':
            return {'is_at_risk': False}
        
        threshold = TIER_THRESHOLDS.get(current_tier, 0)
        at_risk_threshold = threshold * (1 + WARNING_THRESHOLD_PERCENT / 100)
        
        if current_score <= at_risk_threshold:
            # Calculate days until potential downgrade
            grace_period_remaining = cls._calculate_grace_period_remaining(user, current_tier)
            
            return {
                'is_at_risk': True,
                'current_tier': current_tier,
                'current_score': current_score,
                'tier_threshold': threshold,
                'points_needed': int(at_risk_threshold - current_score + 1),
                'warning_level': 'CRITICAL' if current_score <= threshold else 'WARNING',
                'grace_period_days': GRACE_PERIOD_DAYS,
                'grace_period_remaining': grace_period_remaining,
                'message': f"Your trust score is within {WARNING_THRESHOLD_PERCENT}% of the {current_tier} tier minimum. "
                          f"You have {grace_period_remaining} days to improve your score."
            }
        
        return {'is_at_risk': False}
    
    @classmethod
    def _calculate_grace_period_remaining(cls, user, current_tier: str) -> int:
        """Calculate remaining days in grace period."""
        # Check when user first entered at-risk status
        if hasattr(user, 'at_risk_since') and user.at_risk_since:
            days_at_risk = (timezone.now() - user.at_risk_since).days
            remaining = max(0, GRACE_PERIOD_DAYS - days_at_risk)
            return remaining
        
        # If not tracked, assume full grace period
        return GRACE_PERIOD_DAYS
    
    @classmethod
    @transaction.atomic
    def process_grace_period_expiry(cls, user) -> Optional[Dict[str, Any]]:
        """
        Process tier downgrade when grace period expires.
        Note: L4 incidents bypass this - handled in incident_manager.
        """
        at_risk = cls.check_at_risk_status(user)
        
        if not at_risk.get('is_at_risk'):
            return None
        
        if at_risk.get('grace_period_remaining', GRACE_PERIOD_DAYS) <= 0:
            # Grace period expired - execute downgrade
            current_tier = at_risk['current_tier']
            new_tier = cls._get_lower_tier(current_tier)
            
            # Update user tier
            user.current_regulatory_tier = new_tier
            user.is_at_risk = False
            if hasattr(user, 'at_risk_since'):
                user.at_risk_since = None
            user.save()
            
            # Create audit log
            BadgeAuditLog.objects.create(
                entity_id=str(user.id),
                entity_type='user',
                badge_type='TIER_STATUS',
                action=AuditAction.TIER_DOWNGRADE,
                action_reason=f"Grace period expired - downgraded from {current_tier} to {new_tier}",
                previous_state={'tier': current_tier},
                new_state={'tier': new_tier},
                triggered_by='system',
                triggered_by_type='system'
            )
            
            return {
                'downgraded': True,
                'previous_tier': current_tier,
                'new_tier': new_tier,
                'reason': 'grace_period_expired'
            }
        
        return None
    
    @staticmethod
    def _get_lower_tier(current_tier: str) -> str:
        """Get the tier below current tier."""
        tier_order = ['BRONZE', 'SILVER', 'GOLD', 'PLATINUM']
        current_index = tier_order.index(current_tier) if current_tier in tier_order else 0
        new_index = max(0, current_index - 1)
        return tier_order[new_index]
    
    @classmethod
    def recalculate_all_users(cls) -> Dict[str, Any]:
        """Batch recalculate trust scores for all active users."""
        users = User.objects.filter(is_active=True)
        results = {
            'total_users': users.count(),
            'processed': 0,
            'errors': [],
            'tier_distribution': {
                'BRONZE': 0,
                'SILVER': 0,
                'GOLD': 0,
                'PLATINUM': 0
            },
            'at_risk_users': []
        }
        
        for user in users:
            try:
                trust_data = cls.calculate_trust_score(user, create_snapshot=True)
                results['tier_distribution'][trust_data['regulatory_tier']] += 1
                results['processed'] += 1
                
                # Check at-risk status
                at_risk = cls.check_at_risk_status(user)
                if at_risk.get('is_at_risk'):
                    results['at_risk_users'].append({
                        'user_id': str(user.id),
                        'username': user.username,
                        'current_tier': at_risk['current_tier'],
                        'grace_period_remaining': at_risk.get('grace_period_remaining')
                    })
                    
            except Exception as e:
                results['errors'].append({
                    'user_id': str(user.id),
                    'error': str(e)
                })
                logger.error(f"Error recalculating trust for user {user.id}: {e}")
        
        return results
    
    @classmethod
    def get_tier_requirements(cls, tier: str) -> Dict[str, Any]:
        """Get the requirements for a specific tier."""
        requirements = {
            'BRONZE': {
                'min_score': TIER_THRESHOLDS['BRONZE'],
                'gates': ['None - default tier'],
                'benefits': ['Basic marketplace access', 'Standard support']
            },
            'SILVER': {
                'min_score': TIER_THRESHOLDS['SILVER'],
                'gates': [
                    'Minimum 2 active badges from your primary category',
                    'Trust score >= 40'
                ],
                'benefits': ['Reduced fees', 'Priority support', 'Featured listings']
            },
            'GOLD': {
                'min_score': TIER_THRESHOLDS['GOLD'],
                'gates': [
                    'All Silver requirements',
                    'Verified identity badge',
                    'No L4 incidents in 180 days',
                    'Valid insurance (for breeders/consultants)'
                ],
                'benefits': ['Premium features', 'Insurance benefits', 'Top-tier visibility']
            },
            'PLATINUM': {
                'min_score': TIER_THRESHOLDS['PLATINUM'],
                'gates': [
                    'All Gold requirements',
                    'Platinum Invitation badge (by invitation only)',
                    'Completed regulatory audit'
                ],
                'benefits': ['All benefits', 'Exclusive features', 'VIP support', 'Early access']
            }
        }
        
        return requirements.get(tier, requirements['BRONZE'])
