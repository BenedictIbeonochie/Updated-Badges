import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from django.db.models import Count, Q
from django.utils import timezone
from badges.models import UserBadge, BadgeAuditLog, BadgeDefinition, EntityType

logger = logging.getLogger(__name__)

class BadgeAuditService:
    """
    Service for generating high-fidelity reports for Insurance Underwriters 
    and Regulatory bodies.
    """

    @staticmethod
    def generate_insurance_report(entity_id: str, entity_type: str) -> Dict[str, Any]:
        """
        Generates a risk assessment report. 
        Underwriters use this to determine premium discounts.
        """
        # 1. Get current active badges
        active_badges = UserBadge.objects.filter(
            entity_id=entity_id, 
            is_active=True
        )
        
        # 2. Get full history for retention analysis
        history = BadgeAuditLog.objects.filter(entity_id=entity_id).order_by('-timestamp')
        
        total_earned = history.filter(action="badge_awarded").count()
        total_revoked = history.filter(action="badge_revoked").count()

        # 3. Calculate Risk Reduction
        total_risk_reduction = 0.0
        underwriting_weight = 0
        alignments = set()

        for badge in active_badges:
            # Fetch definition for insurance metadata
            defn = BadgeDefinition.objects.filter(badge_type=badge.badge_type).first()
            if defn and defn.insurance_relevance:
                ir = defn.insurance_relevance
                total_risk_reduction += ir.get('risk_factor', 0.0)
                underwriting_weight += ir.get('underwriting_weight', 0)
                alignments.update(ir.get('regulatory_alignment', []))

        # 4. Calculate Trust Score (normalized)
        max_possible = sum([
            d.insurance_relevance.get('underwriting_weight', 0) 
            for d in BadgeDefinition.objects.filter(is_active=True) 
            if d.insurance_relevance
        ])
        
        trust_score = (underwriting_weight / max_possible * 100) if max_possible > 0 else 0

        return {
            "generated_at": timezone.now().isoformat(),
            "entity_id": entity_id,
            "risk_assessment": {
                "trust_score": round(trust_score, 2),
                "risk_reduction": round(min(total_risk_reduction, 1.0), 3),
                "insurance_tier": BadgeAuditService._get_tier(trust_score),
                "premium_recommendation": BadgeAuditService._get_adjustment(trust_score)
            },
            "compliance": {
                "regulatory_alignments": list(alignments),
                "integrity_check": all(h.evidence_hash for h in history)
            },
            "history_stats": {
                "badges_held": active_badges.count(),
                "revocation_count": total_revoked,
                "loyalty_rate": round(((total_earned - total_revoked) / total_earned * 100), 2) if total_earned > 0 else 100
            }
        }

    @staticmethod
    def get_entity_timeline(entity_id: str) -> List[Dict[str, Any]]:
        """
        Returns a chronological 'Story' of the user's merit.
        Perfect for a 'History' tab in the UI.
        """
        logs = BadgeAuditLog.objects.filter(entity_id=entity_id).order_by('timestamp')
        timeline = []

        for log in logs:
            timeline.append({
                "date": log.timestamp.isoformat(),
                "event": log.action,
                "badge": log.badge_type,
                "reason": log.action_reason,
                "verified": bool(log.evidence_hash)
            })
        return timeline

    @staticmethod
    def _get_tier(score: float) -> str:
        if score >= 80: return "PREMIUM"
        if score >= 40: return "STANDARD"
        return "BASIC"

    @staticmethod
    def _get_adjustment(score: float) -> str:
        if score >= 80: return "-25% Discount Recommended"
        if score >= 60: return "-15% Discount Recommended"
        return "Standard Market Rates"