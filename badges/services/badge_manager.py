# badges/services/badge_manager.py
"""
Badge Manager Service - Handles badge assignment and revocation in Django

This service manages the complete lifecycle of badges including:
- Awarding new badges
- Validating existing badges
- Revoking badges when criteria no longer met
- All with full audit trail
"""

import hashlib
import json
import logging
from typing import Dict, Any, Optional, List, Tuple
from django.utils import timezone
from django.db import transaction

from badges.models import (
    BadgeDefinition, UserBadge, BadgeAuditLog, UserActivity,
    BadgeType, EntityType, AuditAction
)
from badges.services.badge_evaluator import BadgeEvaluatorService
from badges.services.metrics_calculator import MetricsCalculatorService
from user_auth.models import User

logger = logging.getLogger(__name__)


class BadgeManagerService:
    """Manages badge lifecycle operations in Django"""
    
    def __init__(self):
        self.badge_evaluator = BadgeEvaluatorService()
        self.metrics_calculator = MetricsCalculatorService()
    
    @transaction.atomic
    def award_badge(
        self,
        entity_id: str,
        entity_type: str,
        badge_type: str,
        evidence: Dict[str, Any],
        triggered_by: str = "system"
    ) -> Tuple[Optional[UserBadge], bool]:
        """
        Award a badge to an entity.
        
        Args:
            entity_id: ID of the entity receiving the badge
            entity_type: Type of entity (user, seller, consultant, breeder)
            badge_type: The badge to award
            evidence: Data supporting the badge award
            triggered_by: Who/what triggered the award
            
        Returns:
            Tuple of (UserBadge instance, created: bool)
        """
        try:
            badge_def = BadgeDefinition.objects.get(badge_type=badge_type, is_active=True)
        except BadgeDefinition.DoesNotExist:
            logger.error(f"Badge definition not found or inactive: {badge_type}")
            return None, False
        
        # Check if badge already exists and is active
        existing_badge = UserBadge.objects.filter(
            entity_id=entity_id,
            entity_type=entity_type,
            badge_type=badge_type,
            is_active=True
        ).first()
        
        if existing_badge:
            logger.info(f"Badge {badge_type} already exists for entity {entity_id}")
            return existing_badge, False
        
        # Check for inactive badge to reactivate
        inactive_badge = UserBadge.objects.filter(
            entity_id=entity_id,
            entity_type=entity_type,
            badge_type=badge_type,
            is_active=False
        ).first()
        
        if inactive_badge:
            # Reactivate the badge
            inactive_badge.is_active = True
            inactive_badge.tier = badge_def.tier
            inactive_badge.evidence = evidence
            inactive_badge.revoked_at = None
            inactive_badge.revocation_reason = None
            inactive_badge.validation_count += 1
            inactive_badge.save()
            
            # Create audit log for reactivation
            self._create_audit_log(
                entity_id=entity_id,
                entity_type=entity_type,
                badge_type=badge_type,
                action=AuditAction.BADGE_AWARDED,
                action_reason="Badge reactivated after meeting criteria",
                new_state=inactive_badge.get_state_dict(),
                evidence_data=evidence,
                triggered_by=triggered_by
            )
            
            logger.info(f"Reactivated badge {badge_type} for entity {entity_id}")
            return inactive_badge, True
        
        # Create new badge
        user_badge = UserBadge.objects.create(
            entity_id=entity_id,
            entity_type=entity_type,
            badge_type=badge_type,
            category=badge_def.category,
            tier=badge_def.tier,
            evidence=evidence,
            is_active=True
        )
        
        # Create audit log
        self._create_audit_log(
            entity_id=entity_id,
            entity_type=entity_type,
            badge_type=badge_type,
            action=AuditAction.BADGE_AWARDED,
            action_reason=f"Badge awarded: {badge_def.name}",
            new_state=user_badge.get_state_dict(),
            evidence_data=evidence,
            triggered_by=triggered_by
        )
        
        logger.info(f"Awarded new badge {badge_type} to entity {entity_id}")
        return user_badge, True
    
    @transaction.atomic
    def revoke_badge(
        self,
        entity_id: str,
        badge_type: str,
        reason: str = "Criteria no longer met",
        triggered_by: str = "system"
    ) -> bool:
        """
        Revoke a badge from an entity.
        
        Args:
            entity_id: ID of the entity
            badge_type: The badge to revoke
            reason: Reason for revocation
            triggered_by: Who/what triggered the revocation
            
        Returns:
            True if badge was revoked, False otherwise
        """
        try:
            user_badge = UserBadge.objects.get(
                entity_id=entity_id,
                badge_type=badge_type,
                is_active=True
            )
        except UserBadge.DoesNotExist:
            logger.info(f"No active badge {badge_type} found for entity {entity_id}")
            return False
        
        # Get previous state for audit log
        previous_state = user_badge.get_state_dict()
        
        # Update badge to revoked
        user_badge.is_active = False
        user_badge.revoked_at = timezone.now()
        user_badge.revocation_reason = reason
        user_badge.save()
        
        # Create audit log
        self._create_audit_log(
            entity_id=entity_id,
            entity_type=user_badge.entity_type,
            badge_type=badge_type,
            action=AuditAction.BADGE_REVOKED,
            action_reason=reason,
            previous_state=previous_state,
            new_state=user_badge.get_state_dict(),
            triggered_by=triggered_by
        )
        
        logger.info(f"Revoked badge {badge_type} from entity {entity_id}: {reason}")
        return True
    
    @transaction.atomic
    def validate_badges(
        self,
        entity_id: str,
        entity_type: str,
        metrics: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate all badges for an entity against current metrics.
        Awards new badges if qualified, revokes existing if no longer qualified.
        
        Args:
            entity_id: ID of the entity
            entity_type: Type of entity
            metrics: Current metrics for the entity
            
        Returns:
            Validation result with awarded, validated, and revoked badges
        """
        results = {
            "entity_id": entity_id,
            "entity_type": entity_type,
            "validated_at": timezone.now().isoformat(),
            "awarded": [],
            "validated": [],
            "revoked": [],
            "not_qualified": [],
            "upgraded": []
        }
        
        # Get current badges
        current_badges = UserBadge.objects.filter(
            entity_id=entity_id,
            entity_type=entity_type,
            is_active=True
        )
        current_badge_types = {b.badge_type for b in current_badges}
        
        # Evaluate all applicable badges
        evaluations = self.badge_evaluator.evaluate_all_badges(entity_type, metrics)
        
        for badge_type, evaluation in evaluations.items():
            badge_def = BadgeDefinition.objects.filter(badge_type=badge_type).first()
            if not badge_def:
                continue
            
            if evaluation.get("qualified"):
                if badge_type in current_badge_types:
                    # Update validation timestamp and check for upgrade
                    user_badge = UserBadge.objects.get(
                        entity_id=entity_id,
                        badge_type=badge_type,
                        is_active=True
                    )
                    
                    # Check for tier upgrade
                    if evaluation.get("tier", 1) > user_badge.tier:
                        # Upgrade badge tier
                        user_badge.tier = evaluation["tier"]
                        user_badge.evidence = evaluation
                        user_badge.save()
                        
                        # Create upgrade audit log
                        self._create_audit_log(
                            entity_id=entity_id,
                            entity_type=entity_type,
                            badge_type=badge_type,
                            action=AuditAction.BADGE_UPGRADED,
                            action_reason="Met higher tier criteria",
                            previous_state={"tier": user_badge.tier - 1},
                            new_state={"tier": user_badge.tier, "evidence": evaluation},
                            evidence_data=evaluation,
                            triggered_by="system"
                        )
                        results["upgraded"].append(badge_type)
                    
                    # Update validation info
                    user_badge.last_validated_at = timezone.now()
                    user_badge.validation_count += 1
                    user_badge.save(update_fields=['last_validated_at', 'validation_count'])
                    
                    results["validated"].append(badge_type)
                else:
                    # Award new badge
                    badge, created = self.award_badge(
                        entity_id=entity_id,
                        entity_type=entity_type,
                        badge_type=badge_type,
                        evidence=evaluation
                    )
                    if created:
                        results["awarded"].append(badge_type)
            else:
                if badge_type in current_badge_types:
                    # Revoke badge
                    revoked = self.revoke_badge(
                        entity_id=entity_id,
                        badge_type=badge_type,
                        reason="Criteria no longer met"
                    )
                    if revoked:
                        results["revoked"].append(badge_type)
                else:
                    results["not_qualified"].append(badge_type)
        
        return results
    
    def get_entity_badges(
        self,
        entity_id: str,
        active_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get all badges for an entity.
        
        Args:
            entity_id: ID of the entity
            active_only: If True, only return active badges
            
        Returns:
            List of badges with definition info
        """
        queryset = UserBadge.objects.filter(entity_id=entity_id)
        if active_only:
            queryset = queryset.filter(is_active=True)
        
        badges = []
        for user_badge in queryset:
            badge_data = self._enrich_badge_data(user_badge)
            badges.append(badge_data)
        
        return badges
    
    def get_entity_trust_score(self, entity_id: str) -> Dict[str, Any]:
        """
        Calculate trust score for an entity based on their badges.
        
        Args:
            entity_id: ID of the entity
            
        Returns:
            Trust score breakdown
        """
        return self.badge_evaluator.calculate_trust_score(entity_id)
    
    def get_audit_log(
        self,
        entity_id: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get audit log for an entity's badges.
        
        Args:
            entity_id: ID of the entity
            limit: Maximum number of records to return
            
        Returns:
            List of audit log entries
        """
        logs = BadgeAuditLog.objects.filter(
            entity_id=entity_id
        ).order_by('-timestamp')[:limit]
        
        return [log.to_dict() for log in logs]
    
    def check_badge_eligibility(
        self,
        entity_id: str,
        entity_type: str,
        badge_type: str
    ) -> Dict[str, Any]:
        """
        Check if an entity is eligible for a specific badge.
        
        Returns:
            Eligibility result with detailed evaluation
        """
        try:
            # Get current metrics
            metrics = self.metrics_calculator.calculate_all_metrics(entity_id, entity_type)
            
            # Get badge definition
            badge_def = BadgeDefinition.objects.get(badge_type=badge_type, is_active=True)
            
            # Evaluate badge
            evaluation = self.badge_evaluator.evaluate_badge_definition(badge_def, metrics)
            
            return {
                "eligible": evaluation.get("qualified", False),
                "badge_type": badge_type,
                "badge_name": badge_def.name,
                "evaluation": evaluation,
                "metrics_used": metrics,
                "missing_requirements": [
                    crit for crit in evaluation.get("criteria_results", [])
                    if not crit.get("passed", False)
                ]
            }
            
        except BadgeDefinition.DoesNotExist:
            return {"error": f"Badge definition not found: {badge_type}", "eligible": False}
        except Exception as e:
            logger.error(f"Error checking badge eligibility: {e}")
            return {"error": str(e), "eligible": False}
    
    def _enrich_badge_data(self, user_badge: UserBadge) -> Dict[str, Any]:
        """Enrich badge data with definition information"""
        badge_data = user_badge.to_dict()
        
        try:
            badge_def = BadgeDefinition.objects.get(badge_type=user_badge.badge_type)
            badge_data.update({
                "name": badge_def.name,
                "description": badge_def.description,
                "icon": badge_def.icon,
                "color": badge_def.color,
                "insurance_relevance": badge_def.insurance_relevance,
                "authority_signals": badge_def.authority_signals,
            })
        except BadgeDefinition.DoesNotExist:
            pass
        
        return badge_data
    
    def _create_audit_log(
        self,
        entity_id: str,
        entity_type: str,
        badge_type: str,
        action: str,
        action_reason: str,
        triggered_by: str = "system",
        previous_state: Optional[Dict] = None,
        new_state: Optional[Dict] = None,
        evidence_data: Optional[Dict] = None
    ):
        """Create an immutable audit log entry"""
        # Create evidence hash for integrity
        evidence_str = json.dumps(evidence_data or {}, sort_keys=True, default=str)
        evidence_hash = hashlib.sha256(evidence_str.encode()).hexdigest()
        
        # Create audit log
        BadgeAuditLog.objects.create(
            entity_id=entity_id,
            entity_type=entity_type,
            badge_type=badge_type,
            action=action,
            action_reason=action_reason,
            previous_state=previous_state,
            new_state=new_state,
            evidence_data=evidence_data or {},
            evidence_hash=evidence_hash,
            triggered_by=triggered_by,
            triggered_by_type="system" if triggered_by == "system" else "user"
        )