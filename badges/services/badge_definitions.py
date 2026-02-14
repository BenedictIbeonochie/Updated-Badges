from typing import Dict, List
from badges.constants import BadgeType, BadgeCategory, EntityType

def badge(**kwargs) -> dict:
    return kwargs

BADGE_DEFINITIONS: Dict[str, dict] = {
    # =============================================================================
    # USER BADGES
    # =============================================================================
    BadgeType.FOUNDING_MEMBER: badge(
        badge_type=BadgeType.FOUNDING_MEMBER,
        category=BadgeCategory.USER,
        entity_type=EntityType.USER,
        name="Founding Member",
        description="Early adopter who joined during the launch window.",
        icon="🎖️",
        color="#FFD700",
        criteria=[
            {"metric_name": "account_age_days", "operator": "gte", "threshold": 365},
            {"metric_name": "is_founding_member", "operator": "eq", "threshold": 1},
        ],
        criteria_logic="OR",
        insurance_relevance={
            "risk_factor": 0.15,
            "premium_impact": "Eligible for grandfathered rates",
            "underwriting_weight": 3,
            "regulatory_alignment": ["customer_loyalty"],
        },
        authority_signals=["Long-term commitment"],
        tier=3,
    ),

    BadgeType.RESPONSIBLE_KEEPER: badge(
        badge_type=BadgeType.RESPONSIBLE_KEEPER,
        category=BadgeCategory.USER,
        entity_type=EntityType.USER,
        name="Responsible Keeper",
        description="Consistently completes maintenance tasks.",
        icon="🧠",
        color="#4CAF50",
        criteria=[
            {"metric_name": "maintenance_completion_rate", "operator": "gte", "threshold": 0.90, "time_period_days": 90},
            {"metric_name": "critical_tasks_missed", "operator": "eq", "threshold": 0, "time_period_days": 90},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.25,
            "premium_impact": "Lower risk profile - eligible for reduced premiums",
            "underwriting_weight": 8,
            "regulatory_alignment": ["preventative_care", "risk_mitigation"],
        },
        authority_signals=["Discipline", "Predictable behaviour"],
        tier=4,
    ),

    BadgeType.DATA_STEWARD: badge(
        badge_type=BadgeType.DATA_STEWARD,
        category=BadgeCategory.USER,
        entity_type=EntityType.USER,
        name="Data Steward",
        description="Maintains consistent logging of parameters and equipment.",
        icon="📊",
        color="#2196F3",
        criteria=[
            {"metric_name": "logging_consistency_rate", "operator": "gte", "threshold": 0.85, "time_period_days": 180},
            {"metric_name": "total_data_points", "operator": "gte", "threshold": 100},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.30,
            "premium_impact": "Insurable - data-backed underwriting confidence",
            "underwriting_weight": 9,
            "regulatory_alignment": ["data_transparency", "audit_compliance"],
        },
        authority_signals=["Transparency", "Measurability"],
        tier=4,
    ),

    BadgeType.STABLE_HABITAT: badge(
        badge_type=BadgeType.STABLE_HABITAT,
        category=BadgeCategory.USER,
        entity_type=EntityType.USER,
        name="Stable Habitat",
        description="Maintains stable water parameters with no disease flags.",
        icon="🌱",
        color="#8BC34A",
        criteria=[
            {"metric_name": "parameter_stability_score", "operator": "gte", "threshold": 0.85, "time_period_days": 60},
            {"metric_name": "disease_flags", "operator": "eq", "threshold": 0, "time_period_days": 60},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.35,
            "premium_impact": "Proven low-loss environment",
            "underwriting_weight": 10,
            "regulatory_alignment": ["environmental_safety", "biosecurity"],
        },
        authority_signals=["Preventative care", "Environmental control"],
        tier=5,
    ),

    BadgeType.COMMUNITY_CONTRIBUTOR: badge(
        badge_type=BadgeType.COMMUNITY_CONTRIBUTOR,
        category=BadgeCategory.USER,
        entity_type=EntityType.USER,
        name="Community Contributor",
        description="Actively shares knowledge and participates constructively.",
        icon="📣",
        color="#9C27B0",
        criteria=[
            {"metric_name": "knowledge_shares", "operator": "gte", "threshold": 10, "time_period_days": 180},
            {"metric_name": "helpful_answers", "operator": "gte", "threshold": 5, "time_period_days": 180},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.10,
            "premium_impact": "Community trust indicator",
            "underwriting_weight": 4,
            "regulatory_alignment": ["community_standards"],
        },
        authority_signals=["Ecosystem-first behaviour"],
        tier=3,
    ),

    # =============================================================================
    # MARKETPLACE BADGES
    # =============================================================================
    BadgeType.TRUSTED_TRADER: badge(
        badge_type=BadgeType.TRUSTED_TRADER,
        category=BadgeCategory.MARKETPLACE,
        entity_type=EntityType.SELLER,
        name="Trusted Trader",
        description="Completed multiple successful transactions with no disputes.",
        icon="🛒",
        color="#00BCD4",
        criteria=[
            {"metric_name": "successful_transactions", "operator": "gte", "threshold": 10},
            {"metric_name": "dispute_count", "operator": "eq", "threshold": 0, "time_period_days": 365},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.20,
            "premium_impact": "Reduced fraud risk",
            "underwriting_weight": 7,
            "regulatory_alignment": ["transaction_integrity"],
        },
        authority_signals=["Reliability", "Low friction"],
        tier=4,
    ),

    BadgeType.FAST_PAYER: badge(
        badge_type=BadgeType.FAST_PAYER,
        category=BadgeCategory.MARKETPLACE,
        entity_type=EntityType.USER,
        name="Fast Payer",
        description="Consistently makes prompt payments.",
        icon="⏱️",
        color="#FF9800",
        criteria=[
            {"metric_name": "prompt_payment_rate", "operator": "gte", "threshold": 0.95},
            {"metric_name": "total_payments_made", "operator": "gte", "threshold": 5},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.15,
            "premium_impact": "Predictable settlement behaviour",
            "underwriting_weight": 6,
            "regulatory_alignment": ["financial_reliability"],
        },
        authority_signals=["Financial reliability"],
        tier=3,
    ),

    BadgeType.RELIABLE_SELLER: badge(
        badge_type=BadgeType.RELIABLE_SELLER,
        category=BadgeCategory.MARKETPLACE,
        entity_type=EntityType.SELLER,
        name="Reliable Seller",
        description="Maintains consistent order fulfillment.",
        icon="📦",
        color="#795548",
        criteria=[
            {"metric_name": "fulfillment_rate", "operator": "gte", "threshold": 0.95},
            {"metric_name": "cancellation_rate", "operator": "lte", "threshold": 0.02},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.25,
            "premium_impact": "Operational reliability reduces loss exposure",
            "underwriting_weight": 8,
            "regulatory_alignment": ["operational_standards"],
        },
        authority_signals=["Consistent fulfillment"],
        tier=4,
    ),

    BadgeType.FAIR_DEALER: badge(
        badge_type=BadgeType.FAIR_DEALER,
        category=BadgeCategory.MARKETPLACE,
        entity_type=EntityType.SELLER,
        name="Fair Dealer",
        description="Maintains clean transaction history and high ratings.",
        icon="🤝",
        color="#3F51B5",
        criteria=[
            {"metric_name": "dispute_rate", "operator": "eq", "threshold": 0},
            {"metric_name": "total_transactions", "operator": "gte", "threshold": 15},
            {"metric_name": "rating", "operator": "gte", "threshold": 4.5},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.30,
            "premium_impact": "Low claims risk",
            "underwriting_weight": 9,
            "regulatory_alignment": ["ethical_trading"],
        },
        authority_signals=["Ethical behaviour"],
        tier=5,
    ),

    # =============================================================================
    # CONSULTANT BADGES
    # =============================================================================
    BadgeType.VERIFIED_CONSULTANT: badge(
        badge_type=BadgeType.VERIFIED_CONSULTANT,
        category=BadgeCategory.CONSULTANT,
        entity_type=EntityType.CONSULTANT,
        name="Verified Consultant",
        description="Identity and credentials have been verified.",
        icon="🏆",
        color="#E91E63",
        criteria=[
            {"metric_name": "identity_verified", "operator": "eq", "threshold": 1},
            {"metric_name": "credentials_verified", "operator": "eq", "threshold": 1},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.40,
            "premium_impact": "Reduced liability exposure",
            "underwriting_weight": 10,
            "regulatory_alignment": ["professional_standards"],
        },
        authority_signals=["Legitimacy", "Qualification"],
        tier=5,
    ),

    BadgeType.CONSISTENT_PERFORMER: badge(
        badge_type=BadgeType.CONSISTENT_PERFORMER,
        category=BadgeCategory.CONSULTANT,
        entity_type=EntityType.CONSULTANT,
        name="Consistent Performer",
        description="High completion rate with low complaints.",
        icon="⭐",
        color="#FFC107",
        criteria=[
            {"metric_name": "completion_rate", "operator": "gte", "threshold": 0.95},
            {"metric_name": "complaint_rate", "operator": "lte", "threshold": 0.02},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.25,
            "premium_impact": "Reduced service failure risk",
            "underwriting_weight": 8,
            "regulatory_alignment": ["service_quality"],
        },
        authority_signals=["Execution reliability"],
        tier=4,
    ),

    BadgeType.SPECIALIST: badge(
        badge_type=BadgeType.SPECIALIST,
        category=BadgeCategory.CONSULTANT,
        entity_type=EntityType.CONSULTANT,
        name="Specialist",
        description="Demonstrated niche expertise with successful outcomes.",
        icon="🧠",
        color="#673AB7",
        criteria=[
            {"metric_name": "specialization_success_rate", "operator": "gte", "threshold": 0.90},
            {"metric_name": "specialty_bookings", "operator": "gte", "threshold": 20},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.20,
            "premium_impact": "Expert-level service reduces error risk",
            "underwriting_weight": 7,
            "regulatory_alignment": ["domain_expertise"],
        },
        authority_signals=["Domain mastery"],
        tier=4,
    ),

    BadgeType.FAST_RESPONDER: badge(
        badge_type=BadgeType.FAST_RESPONDER,
        category=BadgeCategory.CONSULTANT,
        entity_type=EntityType.CONSULTANT,
        name="Fast Responder",
        description="Consistently responds to inquiries rapidly.",
        icon="⏱️",
        color="#009688",
        criteria=[
            {"metric_name": "fast_response_rate", "operator": "gte", "threshold": 0.90},
            {"metric_name": "total_inquiries", "operator": "gte", "threshold": 20},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.10,
            "premium_impact": "Reduced escalation risk",
            "underwriting_weight": 5,
            "regulatory_alignment": ["communication_standards"],
        },
        authority_signals=["Professional conduct"],
        tier=3,
    ),

    # =============================================================================
    # BREEDER BADGES
    # =============================================================================
    BadgeType.VERIFIED_BREEDER: badge(
        badge_type=BadgeType.VERIFIED_BREEDER,
        category=BadgeCategory.BREEDER,
        entity_type=EntityType.BREEDER,
        name="Verified Breeder",
        description="Identity and location have been verified.",
        icon="🧬",
        color="#00BCD4",
        criteria=[
            {"metric_name": "identity_verified", "operator": "eq", "threshold": 1},
            {"metric_name": "location_verified", "operator": "eq", "threshold": 1},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.35,
            "premium_impact": "Traceable origin reduces provenance risk",
            "underwriting_weight": 9,
            "regulatory_alignment": ["supply_chain_verification"],
        },
        authority_signals=["Authentic supply source"],
        tier=4,
    ),

    BadgeType.HEALTHY_STOCK_SIGNAL: badge(
        badge_type=BadgeType.HEALTHY_STOCK_SIGNAL,
        category=BadgeCategory.BREEDER,
        entity_type=EntityType.BREEDER,
        name="Healthy Stock Signal",
        description="Stock correlated with positive tank outcomes.",
        icon="🐠",
        color="#4CAF50",
        criteria=[
            {"metric_name": "post_sale_disease_rate", "operator": "lte", "threshold": 0.02},
            {"metric_name": "mortality_rate_30d", "operator": "lte", "threshold": 0.05},
            {"metric_name": "total_stock_sold", "operator": "gte", "threshold": 50},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.40,
            "premium_impact": "Lower mortality risk",
            "underwriting_weight": 10,
            "regulatory_alignment": ["animal_welfare", "quality_assurance"],
        },
        authority_signals=["Breeding quality"],
        tier=5,
    ),

    BadgeType.LOCAL_TRUSTED_BREEDER: badge(
        badge_type=BadgeType.LOCAL_TRUSTED_BREEDER,
        category=BadgeCategory.BREEDER,
        entity_type=EntityType.BREEDER,
        name="Local Trusted Breeder",
        description="Achieved community trust through local transactions.",
        icon="📍",
        color="#FF5722",
        criteria=[
            {"metric_name": "local_transactions", "operator": "gte", "threshold": 20},
            {"metric_name": "local_rating", "operator": "gte", "threshold": 4.5},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.20,
            "premium_impact": "Community validated",
            "underwriting_weight": 7,
            "regulatory_alignment": ["local_commerce"],
        },
        authority_signals=["Community trust"],
        tier=4,
    ),

    BadgeType.CERTIFIED_LINEAGE: badge(
        badge_type=BadgeType.CERTIFIED_LINEAGE,
        category=BadgeCategory.BREEDER,
        entity_type=EntityType.BREEDER,
        name="Certified Lineage",
        description="Provides full provenance data with outcome correlation.",
        icon="🧪",
        color="#9C27B0",
        criteria=[
            {"metric_name": "lineage_documentation_rate", "operator": "gte", "threshold": 0.95},
            {"metric_name": "breeding_records_complete", "operator": "eq", "threshold": 1},
            {"metric_name": "positive_outcome_correlation", "operator": "gte", "threshold": 0.80},
        ],
        criteria_logic="AND",
        insurance_relevance={
            "risk_factor": 0.50,
            "premium_impact": "Institutional-grade underwriting alignment",
            "underwriting_weight": 10,
            "regulatory_alignment": ["provenance_certification", "breeding_standards"],
        },
        authority_signals=["Insurable stock"],
        tier=5,
    ),
}