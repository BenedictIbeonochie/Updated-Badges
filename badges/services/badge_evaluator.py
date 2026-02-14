"""
Badge Evaluator Service - Evaluates if entities qualify for badges
Includes scoring system and regulatory tiers (Bronze, Silver, Gold, Platinum)
"""

import logging
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime, timedelta
from django.utils import timezone
from django.db import transaction
from django.db.models import Count, Sum, Avg, Q, F

from badges.models import (
    BadgeDefinition, 
    UserBadge, 
    BadgeAuditLog, 
    UserActivity,
    IncidentLog,
    TrustScoreSnapshot
)
from badges.constants import (
    BadgeType, 
    EntityType, 
    AuditAction,
    TIER_THRESHOLDS,
    INCIDENT_DECAY,
    CATEGORY_BADGE_MAPPING,
    GRACE_PERIOD_DAYS,
    WARNING_THRESHOLD_PERCENT
)
from user_auth.models import User
from consultant.models import ConsultantProfile
from breeders.models import BreederProfile

logger = logging.getLogger("badges")


class BadgeEvaluatorService:
    """Evaluates entities against badge criteria using Django ORM"""
    
    # Registry for specialized badge evaluators
    SPECIALIZED_EVALUATORS = {}
    
    @classmethod
    def register_evaluator(cls, badge_type):
        """Decorator to register specialized badge evaluators."""
        def decorator(func):
            cls.SPECIALIZED_EVALUATORS[badge_type] = func
            return func
        return decorator
    
    @staticmethod
    def get_applicable_badges(entity_type: str) -> List[BadgeDefinition]:
        """Get all badges applicable to an entity type"""
        return BadgeDefinition.objects.filter(
            entity_type=entity_type,
            is_active=True
        )
    
    @staticmethod
    def evaluate_criterion(criterion: Dict, metrics: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """
        Evaluate a single criterion against provided metrics.
        
        Returns:
            Tuple of (passed: bool, evidence: dict)
        """
        metric_name = criterion.get('metric_name')
        operator = criterion.get('operator', 'gte')
        threshold = criterion.get('threshold', 0)
        
        metric_value = metrics.get(metric_name)
        
        if metric_value is None:
            return False, {
                "criterion": metric_name,
                "status": "missing_metric",
                "required": threshold,
                "actual": None,
                "description": criterion.get('description', '')
            }
        
        # Evaluate based on operator
        passed = False
        
        try:
            if operator == "gte":
                passed = float(metric_value) >= float(threshold)
            elif operator == "gt":
                passed = float(metric_value) > float(threshold)
            elif operator == "lte":
                passed = float(metric_value) <= float(threshold)
            elif operator == "lt":
                passed = float(metric_value) < float(threshold)
            elif operator == "eq":
                passed = float(metric_value) == float(threshold)
            elif operator == "neq":
                passed = float(metric_value) != float(threshold)
            else:
                logger.warning(f"Unknown operator: {operator}")
                passed = False
                
        except (ValueError, TypeError) as e:
            logger.error(f"Error evaluating criterion {metric_name}: {e}")
            return False, {
                "criterion": metric_name,
                "status": "evaluation_error",
                "error": str(e)
            }
        
        evidence = {
            "criterion": metric_name,
            "operator": operator,
            "threshold": threshold,
            "actual": metric_value,
            "passed": passed,
            "description": criterion.get('description', ''),
            "time_period_days": criterion.get('time_period_days')
        }
        
        return passed, evidence
    
    @staticmethod
    def evaluate_badge_definition(
        badge_def: BadgeDefinition, 
        metrics: Dict[str, Any],
        user: Optional[User] = None
    ) -> Dict[str, Any]:
        """
        Evaluate if an entity qualifies for a specific badge.
        Uses specialized evaluators if available, otherwise falls back to criteria evaluation.
        
        Returns:
            Evaluation result dictionary
        """
        # Check if there's a specialized evaluator for this badge type
        if badge_def.badge_type in BadgeEvaluatorService.SPECIALIZED_EVALUATORS and user:
            evaluator = BadgeEvaluatorService.SPECIALIZED_EVALUATORS[badge_def.badge_type]
            qualified, evidence = evaluator(user, badge_def, metrics)
            
            evaluation_result = {
                "badge_type": badge_def.badge_type,
                "badge_name": badge_def.name,
                "category": badge_def.category,
                "qualified": qualified,
                "criteria_logic": "SPECIALIZED",
                "criteria_results": [{
                    "criterion": "specialized_evaluation",
                    "passed": qualified,
                    "evidence": evidence
                }],
                "evaluated_at": timezone.now().isoformat(),
                "metrics_snapshot": metrics,
                "tier": badge_def.tier,
                "trust_points": badge_def.trust_points
            }
            return evaluation_result
        
        # Fall back to standard criteria evaluation
        criteria = badge_def.get_criteria_objects()
        criteria_results = []
        
        for criterion in criteria:
            passed, evidence = BadgeEvaluatorService.evaluate_criterion(criterion, metrics)
            criteria_results.append({
                "criterion": criterion.get('metric_name'),
                "passed": passed,
                "evidence": evidence
            })
        
        # Apply criteria logic
        if badge_def.criteria_logic == "AND":
            qualified = all(r["passed"] for r in criteria_results)
        else:  # OR
            qualified = any(r["passed"] for r in criteria_results)
        
        evaluation_result = {
            "badge_type": badge_def.badge_type,
            "badge_name": badge_def.name,
            "category": badge_def.category,
            "qualified": qualified,
            "criteria_logic": badge_def.criteria_logic,
            "criteria_results": criteria_results,
            "evaluated_at": timezone.now().isoformat(),
            "metrics_snapshot": metrics,
            "tier": badge_def.tier,
            "trust_points": badge_def.trust_points
        }
        
        return evaluation_result
    
    @staticmethod
    def evaluate_all_badges(
        entity_type: str, 
        metrics: Dict[str, Any],
        user: Optional[User] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Evaluate all applicable badges for an entity type.
        
        Returns:
            Dictionary of badge_type -> evaluation_result
        """
        applicable_badges = BadgeDefinition.objects.filter(
            entity_type=entity_type,
            is_active=True
        )
        
        results = {}
        for badge_def in applicable_badges:
            result = BadgeEvaluatorService.evaluate_badge_definition(badge_def, metrics, user)
            results[badge_def.badge_type] = result
        
        return results
    
    @staticmethod
    @transaction.atomic
    def award_badge(
        entity_id: str,
        entity_type: str,
        badge_type: str,
        evaluation_result: Dict[str, Any],
        triggered_by: str = "system",
        triggered_by_type: str = "system"
    ) -> Tuple[UserBadge, bool]:
        """
        Award a badge to an entity if not already awarded.
        
        Returns:
            Tuple of (UserBadge instance, created: bool)
        """
        try:
            badge_def = BadgeDefinition.objects.get(badge_type=badge_type, is_active=True)
            
            # Check if badge already exists
            user_badge, created = UserBadge.objects.get_or_create(
                entity_id=entity_id,
                entity_type=entity_type,
                badge_type=badge_type,
                defaults={
                    'category': badge_def.category,
                    'tier': badge_def.tier,
                    'evidence': evaluation_result,
                    'is_active': True,
                    'status': 'ACTIVE'
                }
            )
            
            if not created and user_badge.status != 'ACTIVE':
                # Reactivate inactive badge
                user_badge.status = 'ACTIVE'
                user_badge.is_active = True
                user_badge.tier = badge_def.tier
                user_badge.evidence = evaluation_result
                user_badge.revoked_at = None
                user_badge.revocation_reason = None
                user_badge.save()
                created = True
            
            if created:
                # Set expiration if badge can decay
                if badge_def.can_decay and badge_def.decay_days:
                    user_badge.expires_at = timezone.now() + timedelta(days=badge_def.decay_days)
                    user_badge.save()
                
                # Create audit log for badge award
                BadgeAuditLog.objects.create(
                    entity_id=entity_id,
                    entity_type=entity_type,
                    badge_type=badge_type,
                    action=AuditAction.BADGE_AWARDED,
                    action_reason="Criteria met",
                    new_state={
                        "tier": badge_def.tier,
                        "evidence": evaluation_result,
                        "qualified": True,
                        "trust_points": badge_def.trust_points
                    },
                    evidence_data=evaluation_result,
                    triggered_by=triggered_by,
                    triggered_by_type=triggered_by_type,
                )
                
                logger.info(f"Awarded badge {badge_type} to {entity_type} {entity_id}")
            
            return user_badge, created
            
        except BadgeDefinition.DoesNotExist:
            logger.error(f"Badge definition not found: {badge_type}")
            raise
    
    @staticmethod
    @transaction.atomic
    def revoke_badge(
        entity_id: str,
        entity_type: str,
        badge_type: str,
        reason: str = "Criteria no longer met",
        triggered_by: str = "system",
        triggered_by_type: str = "system"
    ) -> bool:
        """
        Revoke a badge from an entity.
        
        Returns:
            True if badge was revoked, False if not found
        """
        try:
            user_badge = UserBadge.objects.get(
                entity_id=entity_id,
                entity_type=entity_type,
                badge_type=badge_type,
                is_active=True
            )
            
            # Get previous state for audit log
            previous_state = {
                "tier": user_badge.tier,
                "evidence": user_badge.evidence,
                "is_active": user_badge.is_active,
                "status": user_badge.status,
                "earned_at": user_badge.earned_at.isoformat()
            }
            
            # Update badge
            user_badge.is_active = False
            user_badge.status = 'REVOKED'
            user_badge.revoked_at = timezone.now()
            user_badge.revocation_reason = reason
            user_badge.save()
            
            # Create audit log for badge revocation
            BadgeAuditLog.objects.create(
                entity_id=entity_id,
                entity_type=entity_type,
                badge_type=badge_type,
                action=AuditAction.BADGE_REVOKED,
                action_reason=reason,
                previous_state=previous_state,
                new_state={
                    "is_active": False,
                    "status": "REVOKED",
                    "revoked_at": timezone.now().isoformat(),
                    "revocation_reason": reason
                },
                evidence_data={"revocation_reason": reason},
                triggered_by=triggered_by,
                triggered_by_type=triggered_by_type,
            )
            
            logger.info(f"Revoked badge {badge_type} from {entity_type} {entity_id}: {reason}")
            return True
            
        except UserBadge.DoesNotExist:
            logger.warning(f"Active badge not found for revocation: {badge_type} for {entity_id}")
            return False
    
    @staticmethod
    @transaction.atomic
    def decay_badge(user_badge: UserBadge) -> bool:
        """
        Decay an expired badge.
        
        Returns:
            True if badge was decayed, False otherwise
        """
        if user_badge.expires_at and user_badge.expires_at < timezone.now():
            user_badge.status = 'DECAYED'
            user_badge.is_active = False
            user_badge.save()
            
            BadgeAuditLog.objects.create(
                entity_id=user_badge.entity_id,
                entity_type=user_badge.entity_type,
                badge_type=user_badge.badge_type,
                action=AuditAction.BADGE_DECAYED,
                action_reason="Badge expired due to inactivity",
                previous_state={"status": "ACTIVE", "is_active": True},
                new_state={"status": "DECAYED", "is_active": False},
                triggered_by="system",
                triggered_by_type="system"
            )
            
            logger.info(f"Decayed badge {user_badge.badge_type} for {user_badge.entity_id}")
            return True
        return False
    
    # ============================================================================
    # TRUST SCORE & REGULATORY TIER METHODS
    # ============================================================================
    
    @staticmethod
    def calculate_trust_score(user_id: str) -> Dict[str, Any]:
        
        """
        Calculate overall trust score based on earned badges and incidents.
        Trust Score = Σ (Active Badge Trust Points) - Σ (Incident Penalties)
        
        Returns:
            Trust score breakdown with regulatory tier
        """
        user = User.objects.filter(id=user_id).first()
        if not user:
            return {
                "trust_score": 0,
                "regulatory_tier": "BRONZE",
                "total_badge_points": 0,
                "total_incident_penalties": 0,
                "badges_count": 0,
                "incidents_count": 0
            }
            
        # Calculate badge points from active badges
        earned_badges = UserBadge.objects.filter(
            entity_id=user_id,
            entity_type=EntityType.USER,
            status='ACTIVE',
            is_active=True
        )
        
        total_badge_points = 0
        badge_breakdown = []
        
        for user_badge in earned_badges:
            try:
                badge_def = BadgeDefinition.objects.get(badge_type=user_badge.badge_type)
                points = badge_def.trust_points or 0
                total_badge_points += points
                badge_breakdown.append({
                    'badge_type': user_badge.badge_type,
                    'badge_name': badge_def.name,
                    'points': points,
                    'tier': user_badge.tier
                })
            except BadgeDefinition.DoesNotExist:
                continue
        
        # Calculate incident penalties with time decay
        incident_penalties, incident_breakdown = BadgeEvaluatorService._calculate_incident_penalties(user_id)
        
        # Final trust score
        trust_score = max(0, total_badge_points - incident_penalties)
        
        # Determine regulatory tier
        regulatory_tier = BadgeEvaluatorService._determine_tier(user, trust_score)
        
        # Create snapshot for audit
        snapshot = TrustScoreSnapshot.objects.create(
            user_id=user_id,
            trust_score=trust_score,
            regulatory_tier=regulatory_tier,
            total_badge_points=total_badge_points,
            total_incident_penalties=incident_penalties,
            contributing_factors={
                'badges': badge_breakdown,
                'incidents': incident_breakdown
            }
        )
        
        # Update user's current trust score field
        user.current_trust_score = trust_score
        user.current_regulatory_tier = regulatory_tier
        user.last_trust_calculation = timezone.now()
        user.save(update_fields=['current_trust_score', 'current_regulatory_tier', 'last_trust_calculation'])
        
        return {
            "trust_score": trust_score,
            "regulatory_tier": regulatory_tier,
            "total_badge_points": total_badge_points,
            "total_incident_penalties": incident_penalties,
            "badges_count": earned_badges.count(),
            "badge_breakdown": badge_breakdown,
            "incident_breakdown": incident_breakdown,
            "snapshot_id": str(snapshot.id),
            "calculated_at": snapshot.calculated_at.isoformat()
        }
    
    @staticmethod
    def _calculate_incident_penalties(user_id: str) -> Tuple[int, List[Dict]]:
        """
        Calculate incident penalties with time decay.
        - 0-180 days: 100% penalty
        - 180-365 days: 50% penalty
        - 365+ days: 0% penalty (auto-cleared)
        """
        incidents = IncidentLog.objects.filter(
            user_id=user_id,
            is_cleared=False
        )
        
        total_penalty = 0
        breakdown = []
        now = timezone.now()
        
        for incident in incidents:
            days_old = (now - incident.occurred_at).days
            decay_multiplier = BadgeEvaluatorService._get_decay_multiplier(days_old)
            
            # Update decay percentage in DB
            new_decay = int((1 - decay_multiplier) * 100)
            if new_decay != incident.decay_percentage:
                incident.decay_percentage = new_decay
                
                # Auto-clear if fully decayed
                if decay_multiplier == 0:
                    incident.is_cleared = True
                    incident.cleared_at = now
                
                incident.save()
            
            if decay_multiplier > 0:
                effective_penalty = int(abs(incident.penalty_points) * decay_multiplier)
                total_penalty += effective_penalty
                breakdown.append({
                    'incident_code': incident.incident_code,
                    'severity': incident.severity_level,
                    'original_penalty': incident.penalty_points,
                    'effective_penalty': effective_penalty,
                    'decay_percentage': incident.decay_percentage,
                    'occurred_at': incident.occurred_at.isoformat()
                })
        
        return total_penalty, breakdown
    
    @staticmethod
    def _get_decay_multiplier(days_old: int) -> float:
        """Get decay multiplier based on incident age."""
        if days_old >= INCIDENT_DECAY['full_decay_days']:
            return 0.0
        elif days_old >= INCIDENT_DECAY['half_decay_days']:
            return 0.5
        return 1.0
    
    @staticmethod
    def _determine_tier(user: User, trust_score: int) -> str:
        """Determine regulatory tier based on trust score and hard gates."""
        # Check Platinum gates
        if trust_score >= TIER_THRESHOLDS['PLATINUM']:
            if BadgeEvaluatorService._check_platinum_gates(user):
                return 'PLATINUM'
        
        # Check Gold gates
        if trust_score >= TIER_THRESHOLDS['GOLD']:
            if BadgeEvaluatorService._check_gold_gates(user):
                return 'GOLD'
        
        # Check Silver gates
        if trust_score >= TIER_THRESHOLDS['SILVER']:
            if BadgeEvaluatorService._check_silver_gates(user):
                return 'SILVER'
        
        return 'BRONZE'
    
    @staticmethod
    def _get_user_primary_category(user: User) -> str:
        """Determine user's primary operating category."""
        try:
            if ConsultantProfile.objects.filter(user=user, is_active=True).exists():
                return 'consultant'
        except Exception:
            pass
        
        try:
            if BreederProfile.objects.filter(user=user, is_active=True).exists():
                return 'breeder'
        except Exception:
            pass
        
        if user.successful_transactions > 0 or user.listings_created > 0:
            return 'marketplace'
        
        return 'user'
    
    @staticmethod
    def _check_silver_gates(user: User) -> bool:
        """
        Silver gate: Must hold at least two active badges from user's primary category.
        Updated per AQUA AI spec to filter badges by user's primary category.
        """
        # Determine user's primary category
        primary_category = BadgeEvaluatorService._get_user_primary_category(user)
        
        # Get badge types for user's primary category
        category_badges = CATEGORY_BADGE_MAPPING.get(primary_category, [])
        
        # Also include general 'user' badges that apply to everyone
        all_eligible_badges = category_badges + CATEGORY_BADGE_MAPPING.get('user', [])
        
        # Count active badges in user's category
        active_badges = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type=EntityType.USER,
            status='ACTIVE',
            badge_type__in=all_eligible_badges
        ).count()
        
        return active_badges >= 2
    
    @staticmethod
    def _check_gold_gates(user: User) -> bool:
        """
        Gold gates: 
        1. Verified identity badge
        2. No L4 incidents in 180 days
        3. Insurance verification (for breeders/consultants)
        """
        # Check for verification badge
        has_verification = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type=EntityType.USER,
            badge_type__in=[
                BadgeType.VERIFIED_CONSULTANT,
                BadgeType.VERIFIED_BREEDER,
            ],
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
        primary_category = BadgeEvaluatorService._get_user_primary_category(user)
        if primary_category in ['breeder', 'consultant']:
            if hasattr(user, 'compliance_verified') and not user.compliance_verified:
                return False
        
        return True
    
    @staticmethod
    def _check_platinum_gates(user: User) -> bool:
        """
        Platinum gates: 
        1. All Gold gates
        2. PLATINUM_INVITATION badge
        3. Completed regulatory audit (if applicable)
        """
        if not BadgeEvaluatorService._check_gold_gates(user):
            return False
        
        # Check for platinum invitation badge
        has_invitation = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type=EntityType.USER,
            badge_type=BadgeType.PLATINUM_INVITATION,
            status='ACTIVE'
        ).exists()
        
        if not has_invitation:
            return False
        
        # Check for completed audit
        if hasattr(user, 'audit_completed') and not user.audit_completed:
            return False
        
        return True
    
    @staticmethod
    def check_at_risk_status(user_id: str) -> Dict[str, Any]:
        """
        Check if user is "at risk" of tier downgrade.
        At risk = within 10% of minimum threshold for current tier.
        """
        latest = TrustScoreSnapshot.objects.filter(
            user_id=user_id
        ).order_by('-calculated_at').first()
        
        if not latest:
            return {'is_at_risk': False, 'reason': 'No trust score calculated'}
        
        current_tier = latest.regulatory_tier
        current_score = latest.trust_score
        
        if current_tier == 'BRONZE':
            return {'is_at_risk': False, 'reason': 'Already at lowest tier'}
        
        threshold = TIER_THRESHOLDS.get(current_tier, 0)
        at_risk_threshold = threshold * (1 + WARNING_THRESHOLD_PERCENT / 100)
        
        if current_score <= at_risk_threshold:
            return {
                'is_at_risk': True,
                'current_tier': current_tier,
                'current_score': current_score,
                'tier_threshold': threshold,
                'points_to_safety': int(at_risk_threshold - current_score + 1),
                'grace_period_days': GRACE_PERIOD_DAYS,
                'warning': f"Your trust score is close to the {current_tier} tier minimum. "
                          f"Complete more tasks to secure your tier."
            }
        
        return {'is_at_risk': False}
    
    @staticmethod
    def get_user_tier_progress(user_id: str) -> Dict[str, Any]:
        """
        Get user's progress towards next tier.
        """
        latest = TrustScoreSnapshot.objects.filter(
            user_id=user_id
        ).order_by('-calculated_at').first()
        
        if not latest:
            return {'error': 'No trust score calculated'}
        
        current_tier = latest.regulatory_tier
        current_score = latest.trust_score
        
        tiers = ['BRONZE', 'SILVER', 'GOLD', 'PLATINUM']
        current_index = tiers.index(current_tier)
        
        progress = {}
        
        # Progress to next tier
        if current_index < len(tiers) - 1:
            next_tier = tiers[current_index + 1]
            next_threshold = TIER_THRESHOLDS[next_tier]
            points_needed = max(0, next_threshold - current_score)
            
            # Calculate percentage progress
            if current_tier == 'BRONZE':
                percentage = (current_score / next_threshold) * 100
            else:
                current_threshold = TIER_THRESHOLDS[current_tier]
                tier_range = next_threshold - current_threshold
                progress_in_tier = current_score - current_threshold
                percentage = (progress_in_tier / tier_range) * 100
            
            progress['next_tier'] = next_tier
            progress['points_needed'] = points_needed
            progress['percentage_complete'] = round(min(percentage, 100), 1)
        
        return {
            'current_tier': current_tier,
            'current_score': current_score,
            'progress_to_next': progress
        }
    
    # ============================================================================
    # BADGE VALIDATION AND UPDATE
    # ============================================================================
    
    @staticmethod
    @transaction.atomic
    def validate_and_update_badges(
        entity_id: str,
        entity_type: str,
        metrics: Dict[str, Any],
        user: Optional[User] = None
    ) -> Dict[str, Any]:
        """
        Validate all badges for an entity and update as needed.
        Includes tier upgrades, badge decay, and trust score recalculation.
        
        Returns:
            Summary of badge actions taken
        """
        results = {
            "awarded": [],
            "revoked": [],
            "decayed": [],
            "upgraded": [],
            "maintained": [],
            "evaluations": {},
            "trust_score": None
        }
        
        # Get user if not provided
        if not user and entity_type == EntityType.USER:
            try:
                user = User.objects.get(id=entity_id)
            except User.DoesNotExist:
                pass
        
        # Check for expired badges (decay)
        expired_badges = UserBadge.objects.filter(
            entity_id=entity_id,
            entity_type=entity_type,
            status='ACTIVE',
            expires_at__lt=timezone.now()
        )
        
        for badge in expired_badges:
            if BadgeEvaluatorService.decay_badge(badge):
                results["decayed"].append(badge.badge_type)
        
        # Evaluate all badges
        evaluations = BadgeEvaluatorService.evaluate_all_badges(entity_type, metrics, user)
        results["evaluations"] = evaluations
        
        # Check each badge
        for badge_type, evaluation in evaluations.items():
            badge_def = BadgeDefinition.objects.filter(badge_type=badge_type).first()
            if not badge_def:
                continue
            
            # Check if badge already exists
            existing_badge = UserBadge.objects.filter(
                entity_id=entity_id,
                entity_type=entity_type,
                badge_type=badge_type
            ).first()
            
            if evaluation.get("qualified"):
                # Entity qualifies for badge
                if existing_badge:
                    if existing_badge.status == 'ACTIVE':
                        # Already have active badge, check for upgrade
                        if evaluation.get("tier", 1) > existing_badge.tier:
                            # Upgrade badge tier
                            existing_badge.tier = evaluation["tier"]
                            existing_badge.evidence = evaluation
                            existing_badge.save()
                            
                            # Log upgrade
                            BadgeAuditLog.objects.create(
                                entity_id=entity_id,
                                entity_type=entity_type,
                                badge_type=badge_type,
                                action=AuditAction.BADGE_UPGRADED,
                                action_reason=f"Upgraded to tier {evaluation['tier']}",
                                new_state={
                                    "tier": evaluation["tier"],
                                    "evidence": evaluation
                                },
                                evidence_data=evaluation,
                                triggered_by="system",
                                triggered_by_type="system"
                            )
                            results["upgraded"].append(badge_type)
                        else:
                            results["maintained"].append(badge_type)
                    else:
                        # Reactivate inactive badge
                        existing_badge.status = 'ACTIVE'
                        existing_badge.is_active = True
                        existing_badge.tier = evaluation["tier"]
                        existing_badge.evidence = evaluation
                        existing_badge.revoked_at = None
                        existing_badge.revocation_reason = None
                        existing_badge.save()
                        
                        results["awarded"].append(badge_type)
                else:
                    # Award new badge
                    BadgeEvaluatorService.award_badge(
                        entity_id=entity_id,
                        entity_type=entity_type,
                        badge_type=badge_type,
                        evaluation_result=evaluation
                    )
                    results["awarded"].append(badge_type)
            else:
                # Entity doesn't qualify
                if existing_badge and existing_badge.status == 'ACTIVE':
                    # Check if badge can decay first
                    if badge_def.can_decay and existing_badge.expires_at:
                        # Let it expire naturally
                        pass
                    elif badge_def.can_revoke:
                        # Revoke badge if previously awarded
                        BadgeEvaluatorService.revoke_badge(
                            entity_id=entity_id,
                            entity_type=entity_type,
                            badge_type=badge_type,
                            reason="Criteria no longer met"
                        )
                        results["revoked"].append(badge_type)
        
        # Recalculate trust score for users
        if entity_type == EntityType.USER:
            results["trust_score"] = BadgeEvaluatorService.calculate_trust_score(entity_id)
        
        return results


# ============================================================================
# REGISTER SPECIALIZED BADGE EVALUATORS
# ============================================================================

@BadgeEvaluatorService.register_evaluator(BadgeType.RESPONSIBLE_KEEPER)
def evaluate_responsible_keeper(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate RESPONSIBLE_KEEPER badge - high task completion rate."""
    completion_rate = metrics.get('maintenance_completion_rate', 0)
    total_tasks = user.maintenance_tasks_completed + user.maintenance_tasks_missed
    
    evidence = {
        'completion_rate': round(completion_rate, 3),
        'required_rate': 0.9,
        'total_tasks': total_tasks,
        'completed_tasks': user.maintenance_tasks_completed,
        'missed_tasks': user.maintenance_tasks_missed
    }
    
    qualified = completion_rate >= 0.9 and total_tasks >= 10
    return qualified, evidence


@BadgeEvaluatorService.register_evaluator(BadgeType.DATA_STEWARD)
def evaluate_data_steward(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate DATA_STEWARD badge - consistent water parameter logging."""
    total_data_points = metrics.get('total_data_points', 0)
    consistency_rate = metrics.get('logging_consistency_rate', 0)
    
    evidence = {
        'total_data_points': total_data_points,
        'required_data_points': 30,
        'consistency_rate': round(consistency_rate, 3),
        'required_consistency': 0.7
    }
    
    qualified = total_data_points >= 30 and consistency_rate >= 0.7
    return qualified, evidence


@BadgeEvaluatorService.register_evaluator(BadgeType.STABLE_HABITAT)
def evaluate_stable_habitat(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate STABLE_HABITAT badge - stable water parameters."""
    stability_score = metrics.get('parameter_stability_score', 0)
    disease_flags = metrics.get('disease_flags', 0)
    
    evidence = {
        'stability_score': round(stability_score, 3),
        'required_stability': 0.8,
        'disease_flags': disease_flags
    }
    
    qualified = stability_score >= 0.8 and disease_flags == 0
    return qualified, evidence


@BadgeEvaluatorService.register_evaluator(BadgeType.TRUSTED_TRADER)
def evaluate_trusted_trader(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate TRUSTED_TRADER badge - positive marketplace history."""
    successful_transactions = metrics.get('successful_transactions', 0)
    avg_rating = metrics.get('average_rating', 0)
    positive_reviews = metrics.get('positive_reviews_count', 0)
    
    evidence = {
        'successful_transactions': successful_transactions,
        'required_sales': 5,
        'average_rating': avg_rating,
        'required_rating': 4.0,
        'positive_reviews': positive_reviews
    }
    
    qualified = (
        successful_transactions >= 5 and 
        avg_rating >= 4.0 and
        positive_reviews >= 3
    )
    return qualified, evidence


@BadgeEvaluatorService.register_evaluator(BadgeType.CONSISTENT_PERFORMER)
def evaluate_consistent_performer(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate CONSISTENT_PERFORMER badge for consultants."""
    try:
        consultant = ConsultantProfile.objects.get(user=user)
        
        evidence = {
            'completion_rate': consultant.completion_rate,
            'required_completion': 90,
            'total_bookings': consultant.total_bookings,
            'required_bookings': 10
        }
        
        qualified = (
            consultant.total_bookings >= 10 and
            consultant.completion_rate >= 90
        )
        return qualified, evidence
    except ConsultantProfile.DoesNotExist:
        return False, {'error': 'Not a consultant'}


@BadgeEvaluatorService.register_evaluator(BadgeType.FAST_RESPONDER)
def evaluate_fast_responder(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate FAST_RESPONDER badge for consultants."""
    try:
        consultant = ConsultantProfile.objects.get(user=user)
        
        fast_rate = (
            consultant.fast_responses_count / consultant.total_inquiries
            if consultant.total_inquiries > 0 else 0
        )
        
        evidence = {
            'fast_response_rate': round(fast_rate, 3),
            'required_rate': 0.8,
            'fast_responses': consultant.fast_responses_count,
            'total_inquiries': consultant.total_inquiries,
            'avg_response_hours': consultant.average_response_time_hours
        }
        
        qualified = (
            consultant.total_inquiries >= 10 and
            fast_rate >= 0.8
        )
        return qualified, evidence
    except ConsultantProfile.DoesNotExist:
        return False, {'error': 'Not a consultant'}


@BadgeEvaluatorService.register_evaluator(BadgeType.HEALTHY_STOCK_SIGNAL)
def evaluate_healthy_stock_signal(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate HEALTHY_STOCK_SIGNAL badge for breeders."""
    try:
        breeder = BreederProfile.objects.get(user=user)
        
        evidence = {
            'healthy_stock_rate': breeder.healthy_stock_rate,
            'required_healthy_rate': 95,
            'total_stock_sold': breeder.total_stock_sold,
            'required_stock_sold': 20,
            'mortality_rate': breeder.stock_mortality_rate,
            'disease_rate': breeder.disease_reported_rate
        }
        
        qualified = (
            breeder.total_stock_sold >= 20 and
            breeder.healthy_stock_rate >= 95
        )
        return qualified, evidence
    except BreederProfile.DoesNotExist:
        return False, {'error': 'Not a breeder'}


@BadgeEvaluatorService.register_evaluator(BadgeType.LOCAL_TRUSTED_BREEDER)
def evaluate_local_trusted_breeder(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate LOCAL_TRUSTED_BREEDER badge."""
    try:
        breeder = BreederProfile.objects.get(user=user)
        
        evidence = {
            'local_trust_score': breeder.local_trust_score,
            'required_trust_score': 300,
            'local_sales_count': breeder.local_sales_count,
            'required_local_sales': 5,
            'repeat_customers': breeder.repeat_local_customers
        }
        
        qualified = (
            breeder.local_sales_count >= 5 and
            breeder.local_trust_score >= 300
        )
        return qualified, evidence
    except BreederProfile.DoesNotExist:
        return False, {'error': 'Not a breeder'}


@BadgeEvaluatorService.register_evaluator(BadgeType.CERTIFIED_LINEAGE)
def evaluate_certified_lineage(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """Evaluate CERTIFIED_LINEAGE badge."""
    try:
        breeder = BreederProfile.objects.get(user=user)
        
        evidence = {
            'lineage_documentation_count': breeder.lineage_documentation_count,
            'required_lineage_count': 10,
            'has_certified_lineage': breeder.has_certified_lineage,
            'breeding_records_complete': breeder.breeding_records_complete
        }
        
        qualified = breeder.lineage_documentation_count >= 10
        return qualified, evidence
    except BreederProfile.DoesNotExist:
        return False, {'error': 'Not a breeder'}


@BadgeEvaluatorService.register_evaluator(BadgeType.PLATINUM_INVITATION)
def evaluate_platinum_invitation(user: User, badge_def: BadgeDefinition, metrics: Dict) -> Tuple[bool, Dict]:
    """
    Evaluate PLATINUM_INVITATION badge.
    This badge is typically awarded manually by admin, not through automatic evaluation.
    """
    # Check if user already has the badge (invitation-only)
    has_invitation = UserBadge.objects.filter(
        entity_id=str(user.id),
        entity_type='user',
        badge_type=BadgeType.PLATINUM_INVITATION,
        status='ACTIVE'
    ).exists()
    
    evidence = {
        'has_existing_invitation': has_invitation,
        'note': 'Platinum Invitation is awarded by admin invitation only'
    }
    
    # Only qualified if already has the badge
    return has_invitation, evidence
