
import logging
from typing import Dict, Any, Optional, List
from django.utils import timezone
from django.db import transaction, models
from datetime import timedelta

from badges.models import IncidentLog, UserBadge, BadgeAuditLog, TrustScoreSnapshot
from badges.constants import AuditAction, TIER_THRESHOLDS
from user_auth.models import User

logger = logging.getLogger(__name__)

# Complete Incident configuration per AQUA AI Complete Pack v1.2
INCIDENT_CONFIG = {
    # ============================================================================
    # MAINTENANCE INCIDENTS
    # ============================================================================
    'MAINTENANCE_CRITICAL_MISSED': {
        'severity': 'L3',
        'penalty': 15,
        'description': 'Critical maintenance task missed'
    },
    'MAINTENANCE_MISSED': {
        'severity': 'L2',
        'penalty': 5,
        'description': 'Routine maintenance task missed'
    },
    
    # ============================================================================
    # MARKETPLACE / DISPUTE INCIDENTS
    # ============================================================================
    'DISPUTE_RAISED': {
        'severity': 'L2',
        'penalty': 10,
        'description': 'Transaction dispute raised'
    },
    'DISPUTE_RESOLVED_AGAINST': {
        'severity': 'L3',
        'penalty': 20,
        'description': 'Dispute resolved against seller'
    },
    'DISPUTE_UNRESOLVED': {
        'severity': 'L3',
        'penalty': 25,
        'description': 'Dispute remains unresolved after 30 days'
    },
    'CANCELLATION_AFTER_ACCEPTANCE': {
        'severity': 'L2',
        'penalty': 8,
        'description': 'Order cancelled after acceptance'
    },
    'PAYMENT_FAILED': {
        'severity': 'L2',
        'penalty': 10,
        'description': 'Payment failed or reversed'
    },
    'DELIVERY_FAILED': {
        'severity': 'L2',
        'penalty': 12,
        'description': 'Delivery failed or significantly delayed'
    },
    
    # ============================================================================
    # LIVESTOCK / HEALTH INCIDENTS (S7 compliance)
    # ============================================================================
    'DISEASE_REPORTED': {
        'severity': 'L2',
        'penalty': 10,
        'description': 'Disease reported in sold stock'
    },
    'MORTALITY_REPORTED': {
        'severity': 'L3',
        'penalty': 25,
        'description': 'Mortality reported within 30 days of sale'
    },
    'LIVESTOCK_MORTALITY_S7': {
        'severity': 'L3',
        'penalty': 30,
        'description': 'Livestock mortality violating S7 health standards'
    },
    'LIVESTOCK_DISEASE_S7': {
        'severity': 'L3',
        'penalty': 20,
        'description': 'Livestock disease violating S7 health standards'
    },
    'HEALTH_CERTIFICATION_MISSING': {
        'severity': 'L2',
        'penalty': 15,
        'description': 'Required health certification not provided'
    },
    'LINEAGE_DOCUMENTATION_INVALID': {
        'severity': 'L2',
        'penalty': 10,
        'description': 'Lineage documentation found to be invalid or fraudulent'
    },
    
    # ============================================================================
    # CONSULTANT INCIDENTS
    # ============================================================================
    'CONSULTATION_NO_SHOW': {
        'severity': 'L3',
        'penalty': 20,
        'description': 'Consultant no-show for booking'
    },
    'CONSULTATION_CANCELLED_LATE': {
        'severity': 'L2',
        'penalty': 10,
        'description': 'Consultation cancelled with less than 24h notice'
    },
    'CONSULTATION_INCOMPLETE': {
        'severity': 'L2',
        'penalty': 8,
        'description': 'Consultation ended prematurely or incomplete'
    },
    'ADVICE_COMPLAINT': {
        'severity': 'L2',
        'penalty': 12,
        'description': 'Formal complaint filed about advice quality'
    },
    
    # ============================================================================
    # CRITICAL INCIDENTS (L4 - Immediate Downgrade)
    # ============================================================================
    'FRAUDULENT_ACTIVITY': {
        'severity': 'L4',
        'penalty': 50,
        'description': 'Suspected fraudulent activity detected',
        'immediate_downgrade': True
    },
    'TERMS_VIOLATION': {
        'severity': 'L4',
        'penalty': 40,
        'description': 'Terms of service violation',
        'immediate_downgrade': True
    },
    'REGULATORY_VIOLATION': {
        'severity': 'L4',
        'penalty': 60,
        'description': 'Regulatory compliance violation',
        'immediate_downgrade': True
    },
    'COMPLIANCE_FRAUD': {
        'severity': 'L4',
        'penalty': 75,
        'description': 'Compliance documentation fraud detected',
        'immediate_downgrade': True
    },
    'IDENTITY_FRAUD': {
        'severity': 'L4',
        'penalty': 80,
        'description': 'Identity fraud or misrepresentation',
        'immediate_downgrade': True
    },
    'BIOSECURITY_VIOLATION': {
        'severity': 'L4',
        'penalty': 70,
        'description': 'Serious biosecurity violation',
        'immediate_downgrade': True
    },
    'ANIMAL_WELFARE_VIOLATION': {
        'severity': 'L4',
        'penalty': 65,
        'description': 'Animal welfare standards violation',
        'immediate_downgrade': True
    },
    
    # ============================================================================
    # DATA / INTEGRITY INCIDENTS
    # ============================================================================
    'FALSE_INFORMATION': {
        'severity': 'L3',
        'penalty': 25,
        'description': 'Intentionally false information submitted'
    },
    'DATA_TAMPERING': {
        'severity': 'L4',
        'penalty': 55,
        'description': 'Evidence of data tampering detected',
        'immediate_downgrade': True
    },
    
    # ============================================================================
    # REVIEW / RATING INCIDENTS
    # ============================================================================
    'NEGATIVE_REVIEW_PATTERN': {
        'severity': 'L2',
        'penalty': 8,
        'description': 'Pattern of negative reviews detected'
    },
    'REVIEW_MANIPULATION': {
        'severity': 'L3',
        'penalty': 20,
        'description': 'Review manipulation or fake reviews detected'
    },
}


class IncidentManagerService:
    """Service for managing negative incidents that affect Trust Score."""
    
    @classmethod
    @transaction.atomic
    def create_incident(
        cls,
        user: User,
        incident_code: str,
        description: Optional[str] = None,
        evidence: Optional[Dict] = None,
        related_entity_type: Optional[str] = None,
        related_entity_id: Optional[str] = None,
        created_by: str = "system"
    ) -> IncidentLog:
        """Create a new incident record."""
        config = INCIDENT_CONFIG.get(incident_code)
        if not config:
            logger.error(f"Unknown incident code: {incident_code}")
            raise ValueError(f"Unknown incident code: {incident_code}")
        
        incident = IncidentLog.objects.create(
            user=user,
            incident_code=incident_code,
            severity_level=config['severity'],
            penalty_points=config['penalty'],
            description=description or config['description'],
            evidence=evidence or {},
            related_entity_type=related_entity_type or '',
            related_entity_id=related_entity_id,
            occurred_at=timezone.now(),
            created_by=created_by
        )
        
        logger.warning(
            f"Incident created for {user.username}: {incident_code} "
            f"({config['severity']}, -{config['penalty']} pts)"
        )
        
        # Check if incident should trigger badge revocation
        cls._check_badge_revocation(user, incident)
        
        # Check for L4 immediate downgrade (bypasses grace period)
        if config.get('immediate_downgrade') or config['severity'] == 'L4':
            cls._handle_l4_immediate_downgrade(user, incident)
        
        return incident
    
    @classmethod
    def _handle_l4_immediate_downgrade(cls, user: User, incident: IncidentLog):
        """
        Handle L4 incidents which bypass the grace period and trigger immediate tier downgrade.
        Per AQUA AI spec: L4 incidents cause immediate downgrade to Bronze tier.
        """
        logger.warning(f"L4 Incident triggered for user {user.username}: {incident.incident_code}")
        
        # Get current tier
        latest_snapshot = TrustScoreSnapshot.objects.filter(user=user).order_by('-calculated_at').first()
        current_tier = latest_snapshot.regulatory_tier if latest_snapshot else 'BRONZE'
        
        if current_tier == 'BRONZE':
            # Already at lowest tier, just log it
            logger.info(f"User {user.username} already at BRONZE tier, L4 incident logged")
            return
        
        # Immediate downgrade to Bronze (bypasses grace period)
        user.current_regulatory_tier = 'BRONZE'
        user.is_at_risk = True
        user.save(update_fields=['current_regulatory_tier', 'is_at_risk'])
        
        # Create audit log for the immediate downgrade
        BadgeAuditLog.objects.create(
            entity_id=str(user.id),
            entity_type='user',
            badge_type='TIER_STATUS',
            action=AuditAction.L4_IMMEDIATE_DOWNGRADE,
            action_reason=f"L4 Incident ({incident.incident_code}) triggered immediate downgrade to Bronze",
            previous_state={
                'tier': current_tier,
                'trust_score': latest_snapshot.trust_score if latest_snapshot else 0
            },
            new_state={
                'tier': 'BRONZE',
                'reason': incident.incident_code,
                'immediate_downgrade': True
            },
            evidence_data={
                'incident_id': str(incident.id),
                'incident_code': incident.incident_code,
                'severity': incident.severity_level,
                'penalty': incident.penalty_points
            },
            triggered_by='system',
            triggered_by_type='system'
        )
        
        # Revoke all non-Bronze tier specific benefits/badges if applicable
        cls._revoke_tier_badges(user, current_tier)
        
        logger.warning(
            f"User {user.username} immediately downgraded from {current_tier} to BRONZE "
            f"due to L4 incident: {incident.incident_code}"
        )
    
    @classmethod
    def _revoke_tier_badges(cls, user: User, previous_tier: str):
        """Revoke badges that are tier-specific after a downgrade."""
        # Platinum invitation should be revoked on downgrade from Platinum
        if previous_tier == 'PLATINUM':
            platinum_badges = UserBadge.objects.filter(
                entity_id=str(user.id),
                entity_type='user',
                badge_type='platinum_invitation',
                is_active=True
            )
            for badge in platinum_badges:
                badge.is_active = False
                badge.status = 'REVOKED'
                badge.revoked_at = timezone.now()
                badge.revocation_reason = 'L4 incident caused tier downgrade'
                badge.save()
                
                BadgeAuditLog.objects.create(
                    entity_id=str(user.id),
                    entity_type='user',
                    badge_type=badge.badge_type,
                    action=AuditAction.BADGE_REVOKED,
                    action_reason='Revoked due to L4 incident tier downgrade',
                    previous_state={'status': 'ACTIVE'},
                    new_state={'status': 'REVOKED'},
                    triggered_by='system',
                    triggered_by_type='system'
                )
    
    @classmethod
    def create_maintenance_missed_incident(cls, user: User, task, is_critical: bool = False):
        """Create incident for missed maintenance task."""
        incident_code = 'MAINTENANCE_CRITICAL_MISSED' if is_critical else 'MAINTENANCE_MISSED'
        
        return cls.create_incident(
            user=user,
            incident_code=incident_code,
            evidence={
                'task_id': str(task.id),
                'task_title': task.title,
                'tank_id': str(task.tank.id),
                'tank_name': task.tank.name,
                'scheduled_date': task.due_date.isoformat() if task.due_date else None,
                'is_critical': is_critical
            },
            related_entity_type='maintenance_task',
            related_entity_id=str(task.id)
        )
    
    @classmethod
    def create_dispute_incident(cls, user: User, dispute_data: Dict, resolved_against: bool = False, unresolved: bool = False):
        """Create incident for dispute."""
        if unresolved:
            incident_code = 'DISPUTE_UNRESOLVED'
        elif resolved_against:
            incident_code = 'DISPUTE_RESOLVED_AGAINST'
        else:
            incident_code = 'DISPUTE_RAISED'
        
        return cls.create_incident(
            user=user,
            incident_code=incident_code,
            evidence=dispute_data,
            related_entity_type='transaction',
            related_entity_id=dispute_data.get('transaction_id')
        )
    
    @classmethod
    def create_health_report_incident(cls, user: User, stock, has_disease: bool, has_mortality: bool, is_s7_violation: bool = False):
        """Create incident for negative health report."""
        if has_mortality:
            incident_code = 'LIVESTOCK_MORTALITY_S7' if is_s7_violation else 'MORTALITY_REPORTED'
        elif has_disease:
            incident_code = 'LIVESTOCK_DISEASE_S7' if is_s7_violation else 'DISEASE_REPORTED'
        else:
            return None
        
        return cls.create_incident(
            user=user,
            incident_code=incident_code,
            evidence={
                'stock_id': str(stock.id),
                'species': stock.species_name,
                'sold_at': stock.sold_at.isoformat() if stock.sold_at else None,
                's7_violation': is_s7_violation
            },
            related_entity_type='breeder_stock',
            related_entity_id=str(stock.id)
        )
    
    @classmethod
    def create_consultant_incident(cls, user: User, incident_type: str, booking_data: Dict):
        """Create incident for consultant-related issues."""
        valid_codes = ['CONSULTATION_NO_SHOW', 'CONSULTATION_CANCELLED_LATE', 
                       'CONSULTATION_INCOMPLETE', 'ADVICE_COMPLAINT']
        
        if incident_type not in valid_codes:
            raise ValueError(f"Invalid consultant incident type: {incident_type}")
        
        return cls.create_incident(
            user=user,
            incident_code=incident_type,
            evidence=booking_data,
            related_entity_type='consultation',
            related_entity_id=booking_data.get('booking_id')
        )
    
    @classmethod
    def create_critical_incident(cls, user: User, incident_code: str, evidence: Dict, created_by: str = "system"):
        """Create a critical (L4) incident with immediate effects."""
        l4_codes = [code for code, config in INCIDENT_CONFIG.items() if config['severity'] == 'L4']
        
        if incident_code not in l4_codes:
            raise ValueError(f"Not a critical (L4) incident code: {incident_code}")
        
        return cls.create_incident(
            user=user,
            incident_code=incident_code,
            evidence=evidence,
            created_by=created_by
        )
    
    @classmethod
    @transaction.atomic
    def clear_incident(cls, incident_id: str, cleared_by: str = "system", reason: str = None):
        """Manually clear an incident."""
        try:
            incident = IncidentLog.objects.get(id=incident_id)
            incident.is_cleared = True
            incident.cleared_at = timezone.now()
            incident.save()
            
            logger.info(f"Incident {incident_id} cleared by {cleared_by}: {reason or 'No reason provided'}")
            return incident
        except IncidentLog.DoesNotExist:
            logger.error(f"Incident not found: {incident_id}")
            return None
    
    @classmethod
    def _check_badge_revocation(cls, user: User, incident: IncidentLog):
        """Check if incident should trigger badge revocation."""
        # Revoke Responsible Keeper for critical maintenance misses
        if incident.incident_code == 'MAINTENANCE_CRITICAL_MISSED':
            recent_misses = IncidentLog.objects.filter(
                user=user,
                incident_code='MAINTENANCE_CRITICAL_MISSED',
                is_cleared=False,
                occurred_at__gte=timezone.now() - timedelta(days=30)
            ).count()
            
            if recent_misses >= 3:  # 3 critical misses in 30 days
                from badges.services.badge_manager import BadgeManagerService
                manager = BadgeManagerService()
                manager.revoke_badge(
                    entity_id=str(user.id),
                    badge_type='responsible_keeper',
                    reason="Multiple critical maintenance tasks missed"
                )
        
        # Revoke Trusted Trader for dispute patterns
        if incident.incident_code in ['DISPUTE_RESOLVED_AGAINST', 'DISPUTE_UNRESOLVED']:
            recent_disputes = IncidentLog.objects.filter(
                user=user,
                incident_code__in=['DISPUTE_RESOLVED_AGAINST', 'DISPUTE_UNRESOLVED'],
                is_cleared=False,
                occurred_at__gte=timezone.now() - timedelta(days=90)
            ).count()
            
            if recent_disputes >= 2:  # 2 dispute losses in 90 days
                from badges.services.badge_manager import BadgeManagerService
                manager = BadgeManagerService()
                manager.revoke_badge(
                    entity_id=str(user.id),
                    badge_type='trusted_trader',
                    reason="Pattern of unresolved disputes"
                )
        
        # Revoke Healthy Stock Signal for livestock incidents
        if incident.incident_code in ['LIVESTOCK_MORTALITY_S7', 'LIVESTOCK_DISEASE_S7']:
            from badges.services.badge_manager import BadgeManagerService
            manager = BadgeManagerService()
            manager.revoke_badge(
                entity_id=str(user.id),
                badge_type='healthy_stock_signal',
                reason=f"S7 compliance violation: {incident.incident_code}"
            )
    
    @classmethod
    def get_user_incident_summary(cls, user) -> Dict[str, Any]:
        """Get summary of user's incidents."""
        incidents = IncidentLog.objects.filter(user=user)
        active_incidents = incidents.filter(is_cleared=False)
        
        total_penalty = 0
        for incident in active_incidents:
            days_old = (timezone.now() - incident.occurred_at).days
            if days_old < 180:
                total_penalty += incident.penalty_points
            elif days_old < 365:
                total_penalty += incident.penalty_points // 2
        
        # Check for any L4 incidents
        l4_incidents = active_incidents.filter(severity_level='L4')
        
        return {
            'total_incidents': incidents.count(),
            'active_incidents': active_incidents.count(),
            'total_penalty_points': total_penalty,
            'has_l4_incidents': l4_incidents.exists(),
            'l4_incident_count': l4_incidents.count(),
            'by_severity': list(incidents.values('severity_level').annotate(
                count=models.Count('id')
            )),
            'by_type': list(active_incidents.values('incident_code').annotate(
                count=models.Count('id'),
                total_penalty=models.Sum('penalty_points')
            ))
        }
    
    @classmethod
    def get_incident_codes(cls) -> Dict[str, Dict]:
        """Return all available incident codes and their configuration."""
        return INCIDENT_CONFIG.copy()
    
    @classmethod
    def get_l4_incident_codes(cls) -> List[str]:
        """Return list of L4 (critical) incident codes."""
        return [code for code, config in INCIDENT_CONFIG.items() if config['severity'] == 'L4']
