from django.db import models

class BadgeCategory(models.TextChoices):
    USER = "user", "User"
    MARKETPLACE = "marketplace", "Marketplace"
    CONSULTANT = "consultant", "Consultant"
    BREEDER = "breeder", "Breeder"


class BadgeType(models.TextChoices):
    # USER BADGES
    FOUNDING_MEMBER = "founding_member", "Founding Member"
    RESPONSIBLE_KEEPER = "responsible_keeper", "Responsible Keeper"
    DATA_STEWARD = "data_steward", "Data Steward"
    STABLE_HABITAT = "stable_habitat", "Stable Habitat"
    COMMUNITY_CONTRIBUTOR = "community_contributor", "Community Contributor"
    
    # MARKETPLACE BADGES
    TRUSTED_TRADER = "trusted_trader", "Trusted Trader"
    FAST_PAYER = "fast_payer", "Fast Payer"
    RELIABLE_SELLER = "reliable_seller", "Reliable Seller"
    FAIR_DEALER = "fair_dealer", "Fair Dealer"
    
    # CONSULTANT BADGES
    VERIFIED_CONSULTANT = "verified_consultant", "Verified Consultant"
    CONSISTENT_PERFORMER = "consistent_performer", "Consistent Performer"
    SPECIALIST = "specialist", "Specialist"
    FAST_RESPONDER = "fast_responder", "Fast Responder"
    
    # BREEDER BADGES
    VERIFIED_BREEDER = "verified_breeder", "Verified Breeder"
    HEALTHY_STOCK_SIGNAL = "healthy_stock_signal", "Healthy Stock Signal"
    LOCAL_TRUSTED_BREEDER = "local_trusted_breeder", "Local Trusted Breeder"
    CERTIFIED_LINEAGE = "certified_lineage", "Certified Lineage"
    
    # PLATINUM TIER BADGE (Required for Platinum gate)
    PLATINUM_INVITATION = "platinum_invitation", "Platinum Invitation"


class EntityType(models.TextChoices):
    USER = "user", "User"
    SELLER = "seller", "Seller"
    CONSULTANT = "consultant", "Consultant"
    BREEDER = "breeder", "Breeder"
    
    
class AuditAction(models.TextChoices):
    BADGE_AWARDED = "badge_awarded", "Badge Awarded"
    BADGE_REVOKED = "badge_revoked", "Badge Revoked"
    BADGE_UPGRADED = "badge_upgraded", "Badge Upgraded"
    BADGE_DOWNGRADED = "badge_downgraded", "Badge Downgraded"
    BADGE_DECAYED = "badge_decayed", "Badge Decayed"
    BADGE_RENEWED = "badge_renewed", "Badge Renewed"
    CRITERIA_MET = "criteria_met", "Criteria Met"
    CRITERIA_FAILED = "criteria_failed", "Criteria Failed"
    MANUAL_REVIEW = "manual_review", "Manual Review"
    TIER_DOWNGRADE = "tier_downgrade", "Tier Downgrade"
    TIER_UPGRADE = "tier_upgrade", "Tier Upgrade"
    L4_IMMEDIATE_DOWNGRADE = "l4_immediate_downgrade", "L4 Immediate Downgrade"


class ActivityType(models.TextChoices):
    TANK_CREATED = "tank_created", "Tank Created"
    TANK_SCAN = "tank_scan", "Tank Scan"
    WATER_PARAMETER_LOGGED = "water_parameter_logged", "Water Logged"
    SPECIES_ADDED = "species_added", "Species Added"
    MAINTENANCE_COMPLETED = "maintenance_completed", "Maintenance Completed"
    MAINTENANCE_MISSED = "maintenance_missed", "Maintenance Missed"

    LISTING_CREATED = "listing_created", "Listing Created"
    BID_PLACED = "bid_placed", "Bid Placed"
    BID_ACCEPTED = "bid_accepted", "Bid Accepted"
    PAYMENT_MADE = "payment_made", "Payment Made"
    TRANSACTION_COMPLETED = "transaction_completed", "Transaction Completed"
    DISPUTE_RAISED = "dispute_raised", "Dispute Raised"
    REVIEW_LEFT = "review_left", "Review Left"

    BOOKING_REQUESTED = "booking_requested", "Booking Requested"
    CONSULTATION_COMPLETED = "consultation_completed", "Consultation Completed"
    CONSULTANT_RESPONDED = "consultant_responded", "Consultant Responded"

    STOCK_LISTED = "stock_listed", "Stock Listed"
    STOCK_SOLD = "stock_sold", "Stock Sold"
    LINEAGE_DOCUMENTED = "lineage_documented", "Lineage Documented"
    HEALTH_REPORT_SUBMITTED = "health_report_submitted", "Health Report Submitted"

    KNOWLEDGE_SHARED = "knowledge_shared", "Knowledge Shared"
    ANSWER_MARKED_HELPFUL = "answer_marked_helpful", "Answer Helpful"

    # Community Activities
    FORUM_POST = "forum_post", "Forum Post"


# Activity type configurations based on your existing ActivityType enum
ACTIVITY_CONFIG = {
    # Tank Care Activities
    'water_parameter_logged': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'WATER_PARAM_LOGGED'
    },
    'maintenance_completed': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'TASK_COMPLETED_ON_TIME'
    },
    'maintenance_missed': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 0,
        'activity_type': 'TASK_MISSED'
    },
    'tank_scan': {
        'category': 'DATA',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'TANK_SCAN_COMPLETED'
    },
    'tank_created': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10,
        'activity_type': 'TANK_CREATED'
    },
    'species_added': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'SPECIES_ADDED'
    },
    
    # Marketplace Activities
    'listing_created': {
        'category': 'MARKETPLACE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'LISTING_CREATED'
    },
    'transaction_completed': {
        'category': 'MARKETPLACE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10,
        'activity_type': 'SALE_COMPLETED'
    },
    'review_left': {
        'category': 'MARKETPLACE',
        'importance': 'ROUTINE',
        'weight': 1,
        'base_points': 3,
        'activity_type': 'REVIEW_LEFT'
    },
    
    # Consultant Activities
    'consultation_completed': {
        'category': 'CONSULTANT',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 15,
        'activity_type': 'CONSULTATION_COMPLETED'
    },
    'consultant_responded': {
        'category': 'CONSULTANT',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'CONSULTANT_RESPONDED'
    },
    
    # Breeder Activities
    'stock_listed': {
        'category': 'BREEDER',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'STOCK_LISTED'
    },
    'stock_sold': {
        'category': 'BREEDER',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10,
        'activity_type': 'STOCK_SOLD'
    },
    'lineage_documented': {
        'category': 'BREEDER',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 15,
        'activity_type': 'LINEAGE_DOCUMENTED'
    },
    
    # Community Activities
    'forum_post': {
        'category': 'COMMUNITY',
        'importance': 'ROUTINE',
        'weight': 1,
        'base_points': 2,
        'activity_type': 'FORUM_POST'
    },
    'answer_marked_helpful': {
        'category': 'COMMUNITY',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5,
        'activity_type': 'ANSWER_MARKED_HELPFUL'
    },
    
    # Verification
    'verification_completed': {
        'category': 'DATA',
        'importance': 'CRITICAL',
        'weight': 3,
        'base_points': 25,
        'activity_type': 'VERIFICATION_COMPLETED'
    },
}

# Trust Score configuration
TIER_THRESHOLDS = {
    'BRONZE': 0,
    'SILVER': 40,
    'GOLD': 80,
    'PLATINUM': 120
}

INCIDENT_DECAY = {
    'half_decay_days': 180,
    'full_decay_days': 365
}

# Badge criteria types
BADGE_CRITERIA_TYPES = [
    'TASK_COMPLETION_RATE',
    'WATER_LOGGING_STREAK',
    'STABLE_PARAMETERS',
    'MARKETPLACE_POSITIVE',
    'CONSULTANT_COMPLETION_RATE',
    'CONSULTANT_FAST_RESPONSE',
    'BREEDER_HEALTHY_STOCK',
    'BREEDER_LOCAL_TRUST',
]

# Category to Badge mapping for Silver Gate filter
CATEGORY_BADGE_MAPPING = {
    'user': [
        'founding_member', 'responsible_keeper', 'data_steward', 
        'stable_habitat', 'community_contributor'
    ],
    'marketplace': [
        'trusted_trader', 'fast_payer', 'reliable_seller', 'fair_dealer'
    ],
    'consultant': [
        'verified_consultant', 'consistent_performer', 'specialist', 'fast_responder'
    ],
    'breeder': [
        'verified_breeder', 'healthy_stock_signal', 'local_trusted_breeder', 'certified_lineage'
    ],
}

# Grace period configuration for tier warnings
GRACE_PERIOD_DAYS = 14  # 14 days grace period before tier downgrade (except L4)

# Warning thresholds (percentage of tier minimum)
WARNING_THRESHOLD_PERCENT = 10  # Warn when within 10% of tier minimum
