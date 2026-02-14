import logging
import uuid
from typing import Dict, Any, Optional, List
from django.db import transaction
from django.utils import timezone
from badges.models import UserActivity, ActivityType

logger = logging.getLogger(__name__)

class ActivityTrackerService:
    """
    Synchronous Django Service for tracking behavior.
    This serves as the 'Evidence Layer' for future insurance underwriting.
    """

    @staticmethod
    def track_activity(
        user,
        activity_type: str,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
        data: Optional[Dict] = None,
        metrics: Optional[Dict] = None,
        was_successful: bool = True,
        quality_score: Optional[float] = None,
        session_id: Optional[str] = None
    ) -> UserActivity:
        """Core method to persist activity logs to the database."""
        activity = UserActivity.objects.create(
            user=user,
            activity_type=activity_type,
            entity_id=str(entity_id) if entity_id else None,
            entity_type=entity_type,
            data=data or {},
            metrics=metrics or {},
            was_successful=was_successful,
            quality_score=quality_score,
            session_id=session_id
        )
        logger.info(f"Activity Logged: {activity_type} for User {user.id}")
        return activity

    # =========================================================================
    # TANK & CARE ACTIVITIES (User Badges)
    # =========================================================================

    @classmethod
    def track_tank_created(cls, user, tank_id: str, tank_data: Dict):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.TANK_CREATED,
            entity_id=tank_id,
            entity_type="tank",
            data=tank_data,
            metrics={"tanks_count_increment": 1}
        )

    @classmethod
    def track_tank_scan(cls, user, tank_id: str, scan_data: Dict):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.TANK_SCAN,
            entity_id=tank_id,
            entity_type="tank",
            data=scan_data,
            metrics={
                "scans_count_increment": 1,
                "health_score": scan_data.get("overall_health")
            },
            quality_score=scan_data.get("quality_index")
        )

    @classmethod
    def track_water_parameter_logged(cls, user, tank_id: str, parameters: Dict):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.WATER_PARAMETER_LOGGED,
            entity_id=tank_id,
            entity_type="tank",
            data=parameters,
            metrics={
                "data_points_increment": 1,
                "ph": parameters.get("estimated_ph"),
                "temp": parameters.get("temperature"),
                "ammonia": parameters.get("estimated_ammonia_ppm")
            }
        )

    @classmethod
    def track_maintenance_completed(cls, user, task_id: str, task_data: Dict, was_on_time: bool = True):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.MAINTENANCE_COMPLETED,
            entity_id=task_id,
            entity_type="maintenance_task",
            data=task_data,
            metrics={"was_on_time": was_on_time},
            was_successful=True
        )

    @classmethod
    def track_maintenance_missed(cls, user, task_id: str, is_critical: bool = False):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.MAINTENANCE_MISSED,
            entity_id=task_id,
            entity_type="maintenance_task",
            metrics={"is_critical": is_critical},
            was_successful=False
        )

    # =========================================================================
    # MARKETPLACE ACTIVITIES (Marketplace Badges)
    # =========================================================================

    @classmethod
    def track_payment_made(cls, user, transaction_id: str, amount: float, delay_hours: float):
        was_prompt = delay_hours <= 24
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.PAYMENT_MADE,
            entity_id=transaction_id,
            entity_type="transaction",
            data={"amount": amount, "delay_hours": delay_hours},
            metrics={"was_prompt_payment": was_prompt},
            was_successful=True
        )

    @classmethod
    def track_transaction_completed(cls, seller, buyer, transaction_id: str, amount: float):
        # Track for seller (Reliability signal)
        cls.track_activity(
            user=seller,
            activity_type=ActivityType.TRANSACTION_COMPLETED,
            entity_id=transaction_id,
            entity_type="transaction",
            data={"role": "seller", "amount": amount},
            metrics={"successful_sales_increment": 1}
        )
        # Track for buyer (Trust signal)
        return cls.track_activity(
            user=buyer,
            activity_type=ActivityType.TRANSACTION_COMPLETED,
            entity_id=transaction_id,
            entity_type="transaction",
            data={"role": "buyer", "amount": amount},
            metrics={"successful_purchases_increment": 1}
        )

    @classmethod
    def track_dispute_raised(cls, user, transaction_id: str, reason: str):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.DISPUTE_RAISED,
            entity_id=transaction_id,
            entity_type="transaction",
            data={"reason": reason},
            was_successful=False
        )

    # =========================================================================
    # CONSULTANT ACTIVITIES (Service Risk)
    # =========================================================================

    @classmethod
    def track_consultant_responded(cls, consultant, booking_id: str, response_time_hours: float):
        was_fast = response_time_hours <= 2
        return cls.track_activity(
            user=consultant,
            activity_type=ActivityType.CONSULTANT_RESPONDED,
            entity_id=booking_id,
            entity_type="booking",
            metrics={"was_fast_response": was_fast, "response_hours": response_time_hours}
        )

    # =========================================================================
    # BREEDER ACTIVITIES (Biological Risk)
    # =========================================================================

    @classmethod
    def track_lineage_documented(cls, breeder, stock_id: str, depth_level: int):
        return cls.track_activity(
            user=breeder,
            activity_type=ActivityType.LINEAGE_DOCUMENTED,
            entity_id=stock_id,
            entity_type="stock",
            metrics={"lineage_depth": depth_level},
            quality_score=1.0 if depth_level > 2 else 0.5
        )

    @classmethod
    def track_health_report_submitted(cls, user, stock_id: str, has_disease: bool):
        # This is critical for 'Healthy Stock Signal' badge
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.HEALTH_REPORT_SUBMITTED,
            entity_id=stock_id,
            entity_type="stock",
            metrics={"disease_reported": has_disease},
            was_successful=not has_disease
        )

    # =========================================================================
    # COMMUNITY ACTIVITIES
    # =========================================================================

    @classmethod
    def track_knowledge_shared(cls, user, post_id: str):
        return cls.track_activity(
            user=user,
            activity_type=ActivityType.KNOWLEDGE_SHARED,
            entity_id=post_id,
            entity_type="post"
        )