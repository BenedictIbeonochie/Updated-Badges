# services/metrics_calculator.py
"""
Metrics Calculator Service - Calculates badge metrics from user data

This service calculates the metrics needed for badge evaluation by aggregating
data from user activities and the Django backend models.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from django.utils import timezone
from django.db.models import Count, Avg, Sum, Q, F, ExpressionWrapper, DurationField
from django.db.models.functions import TruncDate

from badges.constants import ActivityType, EntityType
from badges.models import UserActivity
from user_auth.models import User
# from tanks.models import Tank
# TankScan, WaterParameter
# , MaintenanceTask
# from marketplace.models import Listing, Transaction, Review
from consultant.models import ConsultantProfile, ConsultantBooking
from breeders.models import BreederProfile, BreederStock

logger = logging.getLogger(__name__)


class MetricsCalculatorService:
    """Calculates metrics for badge evaluation using Django ORM"""
    
    def __init__(self):
        pass  # No database connection needed, using Django ORM
    
    def calculate_user_metrics(
        self,
        user_id: str,
        time_period_days: int = 90
    ) -> Dict[str, Any]:
        """
        Calculate all user metrics for badge evaluation.
        
        Metrics calculated:
        - account_age_days
        - is_founding_member
        - maintenance_completion_rate
        - critical_tasks_missed
        - logging_consistency_rate
        - total_data_points
        - parameter_stability_score
        - disease_flags
        - knowledge_shares
        - helpful_answers
        
        Args:
            user_id: The user ID
            time_period_days: Number of days to look back for metrics
            
        Returns:
            Dictionary of metric name -> value
        """
        metrics = {}
        user = User.objects.filter(id=user_id).first()
        if not user:
            return self._get_default_user_metrics()
        
        # Account age
        account_age = (timezone.now() - user.created_at).days
        metrics["account_age_days"] = account_age
        
        # Founding member
        metrics["is_founding_member"] = 1 if user.is_founding_member else 0
        
        # Maintenance completion rate
        since = timezone.now() - timedelta(days=time_period_days)
        
        maintenance_completed = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.MAINTENANCE_COMPLETED,
            timestamp__gte=since
        ).count()
        
        maintenance_missed = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.MAINTENANCE_MISSED,
            timestamp__gte=since
        ).count()
        
        total_maintenance = maintenance_completed + maintenance_missed
        
        metrics["maintenance_completion_rate"] = (
            maintenance_completed / total_maintenance if total_maintenance > 0 else 1.0
        )
        
        # Critical tasks missed
        critical_missed = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.MAINTENANCE_MISSED,
            timestamp__gte=since,
            metrics__has_key="is_critical"
        ).count()
        metrics["critical_tasks_missed"] = critical_missed
        
        # Total data points (water parameter logs)
        metrics["total_data_points"] = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.WATER_PARAMETER_LOGGED
        ).count()
        
        # Logging consistency rate
        recent_logs = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.WATER_PARAMETER_LOGGED,
            timestamp__gte=since
        ).count()
        expected_logs = time_period_days / 7
        metrics["logging_consistency_rate"] = (
            min(recent_logs / expected_logs, 1.0) if expected_logs > 0 else 0
        )
        
        # Parameter stability score
        metrics["parameter_stability_score"] = self._calculate_parameter_stability(user_id, time_period_days)
        
        # Disease flags
        disease_flags = UserActivity.objects.filter(
            user_id=user_id,
            timestamp__gte=since,
            metrics__disease_detected=True
        ).count()
        metrics["disease_flags"] = disease_flags
        
        # Community metrics (180 days)
        since_180 = timezone.now() - timedelta(days=180)
        metrics["knowledge_shares"] = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.FORUM_POST,
            timestamp__gte=since_180
        ).count()
        
        metrics["helpful_answers"] = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.ANSWER_MARKED_HELPFUL,
            timestamp__gte=since_180
        ).count()
        
        # Additional user-specific metrics from User model
        metrics["tanks_count"] = user.tanks_count
        metrics["total_scans"] = user.total_scans
        metrics["maintenance_tasks_completed"] = user.maintenance_tasks_completed
        metrics["maintenance_tasks_missed"] = user.maintenance_tasks_missed
        metrics["forum_posts_count"] = user.forum_posts_count
        metrics["helpful_answers_count"] = user.helpful_answers_count
        metrics["community_rating"] = float(user.community_rating)
        metrics["listings_created"] = user.listings_created
        metrics["successful_transactions"] = user.successful_transactions
        metrics["consecutive_active_days"] = user.consecutive_active_days
        metrics["responsibility_score"] = user.responsibility_score
        metrics["community_score"] = user.community_score
        metrics["transaction_score"] = user.transaction_score
        
        return metrics
    
    def calculate_seller_metrics(self, user_id: str) -> Dict[str, Any]:
        """
        Calculate seller/marketplace metrics for badge evaluation.
        
        Metrics calculated:
        - successful_transactions
        - dispute_count
        - fulfillment_rate
        - cancellation_rate
        - total_transactions
        - rating
        - prompt_payment_rate
        - total_payments_made
        """
        metrics = {}
        
        # Get user's seller metrics from User model
        user = User.objects.filter(id=user_id).first()
        if user:
            # Using user's transaction metrics
            metrics["successful_transactions"] = user.successful_transactions
            metrics["total_transactions"] = user.successful_transactions  # Approximate
            metrics["rating"] = float(user.average_rating)
            metrics["positive_reviews_count"] = user.positive_reviews_count
            
            # Calculate fulfillment rate (placeholder)
            metrics["fulfillment_rate"] = 0.95  # Default high rate
            metrics["cancellation_rate"] = 0.05  # Default low rate
            
            # Dispute metrics (would need dispute model)
            metrics["dispute_count"] = 0
            metrics["dispute_rate"] = 0
            
            # Payment metrics
            metrics["total_payments_made"] = user.successful_transactions
            metrics["prompt_payment_rate"] = 0.9  # Default high rate
            
        else:
            return self._get_default_seller_metrics()
        
        return metrics
    
    def calculate_consultant_metrics(self, user_id: str) -> Dict[str, Any]:
        """
        Calculate consultant metrics for badge evaluation.
        
        Metrics calculated:
        - identity_verified
        - credentials_verified
        - completion_rate
        - complaint_rate
        - specialization_success_rate
        - specialty_bookings
        - fast_response_rate
        - total_inquiries
        """
        metrics = {}
        
        # Get consultant profile
        consultant = ConsultantProfile.objects.filter(user_id=user_id).first()
        if consultant:
            metrics["identity_verified"] = 1 if consultant.is_verified else 0
            metrics["credentials_verified"] = 1 if consultant.verification_level in ["full", "premium"] else 0
            metrics["completion_rate"] = float(consultant.completion_rate / 100)  # Convert percentage to decimal
            metrics["total_bookings"] = consultant.total_bookings
            metrics["completed_bookings"] = consultant.completed_bookings
            metrics["cancelled_bookings"] = consultant.cancelled_bookings
            
            # Complaint rate (placeholder)
            metrics["complaint_rate"] = (
                consultant.complaint_count / consultant.total_bookings
                if consultant.total_bookings > 0 else 0
            )
            
            # Specialization metrics
            spec_rates = consultant.specialization_success_rates or {}
            if spec_rates:
                metrics["specialization_success_rate"] = max(spec_rates.values())
            else:
                metrics["specialization_success_rate"] = 0
            metrics["specialty_bookings"] = consultant.completed_bookings
            
            # Response time metrics
            metrics["total_inquiries"] = consultant.total_inquiries
            if consultant.total_inquiries > 0:
                metrics["fast_response_rate"] = (
                    consultant.fast_responses_count / consultant.total_inquiries
                )
            else:
                metrics["fast_response_rate"] = 0
            
            # Additional consultant metrics
            metrics["average_response_time_hours"] = consultant.average_response_time_hours
            metrics["rating"] = float(consultant.rating)
            metrics["reviews_count"] = consultant.reviews_count
            metrics["repeated_clients_count"] = consultant.repeated_clients_count
            
            # Computed scores
            metrics["professionalism_score"] = consultant.professionalism_score
            metrics["reliability_score"] = consultant.reliability_score
            metrics["responsiveness_score"] = consultant.responsiveness_score
            metrics["expertise_score"] = consultant.expertise_score
            metrics["overall_score"] = consultant.overall_score
            
        else:
            return self._get_default_consultant_metrics()
        
        return metrics
    
    def calculate_breeder_metrics(self, user_id: str) -> Dict[str, Any]:
        """
        Calculate breeder metrics for badge evaluation.
        
        Metrics calculated:
        - identity_verified
        - location_verified
        - post_sale_disease_rate
        - mortality_rate_30d
        - total_stock_sold
        - local_transactions
        - local_rating
        - lineage_documentation_rate
        - breeding_records_complete
        - positive_outcome_correlation
        """
        metrics = {}
        
        # Get breeder profile
        breeder = BreederProfile.objects.filter(user_id=user_id).first()
        if breeder:
            metrics["identity_verified"] = 1 if breeder.is_verified else 0
            metrics["location_verified"] = 1 if breeder.verification_level in ["full", "certified"] else 0
            
            # Stock quality metrics
            metrics["post_sale_disease_rate"] = breeder.disease_reported_rate / 100  # Convert percentage to decimal
            metrics["mortality_rate_30d"] = breeder.stock_mortality_rate / 100
            metrics["total_stock_sold"] = breeder.total_stock_sold
            
            # Local trust metrics
            metrics["local_transactions"] = breeder.local_sales_count
            metrics["local_rating"] = breeder.local_trust_score
            
            # Lineage metrics
            if breeder.total_stock_sold > 0:
                metrics["lineage_documentation_rate"] = (
                    breeder.lineage_documentation_count / breeder.total_stock_sold
                )
            else:
                metrics["lineage_documentation_rate"] = 0
            
            metrics["breeding_records_complete"] = 1 if breeder.breeding_records_complete else 0
            
            # Outcome correlation
            metrics["positive_outcome_correlation"] = breeder.healthy_stock_rate / 100
            
            # Additional breeder metrics
            metrics["rating"] = float(breeder.rating)
            metrics["reviews_count"] = breeder.reviews_count
            metrics["total_sales"] = breeder.total_sales
            metrics["successful_sales"] = breeder.successful_sales
            metrics["returned_stock_count"] = breeder.returned_stock_count
            metrics["species_count"] = breeder.species_count
            metrics["repeat_local_customers"] = breeder.repeat_local_customers
            
        else:
            return self._get_default_breeder_metrics()
        
        return metrics
    
    def calculate_all_metrics(
        self,
        user_id: str,
        entity_type: EntityType
    ) -> Dict[str, Any]:
        """
        Calculate all relevant metrics for an entity type.
        
        Args:
            user_id: The user ID
            entity_type: The type of entity (user, seller, consultant, breeder)
            
        Returns:
            Dictionary of all metrics for badge evaluation
        """
        print("data",user_id,entity_type)
        if entity_type == EntityType.USER:
            user_metrics = self.calculate_user_metrics(user_id)
            seller_metrics = self.calculate_seller_metrics(user_id)  # For Fast Payer badge
            return {**user_metrics, **seller_metrics}
        elif entity_type == EntityType.SELLER:
            return self.calculate_seller_metrics(user_id)
        elif entity_type == EntityType.CONSULTANT:
            return self.calculate_consultant_metrics(user_id)
        elif entity_type == EntityType.BREEDER:
            return self.calculate_breeder_metrics(user_id)
        else:
            return {}
    
    def _calculate_parameter_stability(
        self,
        user_id: str,
        days: int = 60
    ) -> float:
        """
        Calculate parameter stability score based on water parameter variance.
        
        Lower variance = higher stability score.
        """
        since = timezone.now() - timedelta(days=days)
        
        # Get water parameter activities
        param_activities = UserActivity.objects.filter(
            user_id=user_id,
            activity_type=ActivityType.WATER_PARAMETER_LOGGED,
            timestamp__gte=since
        ).order_by('timestamp')
        
        if param_activities.count() < 5:
            return 0.5  # Not enough data, return neutral score
        
        # Extract parameter values from activity metrics
        ph_values = []
        temp_values = []
        
        for activity in param_activities:
            metrics = activity.metrics or {}
            ph = metrics.get('ph')
            temp = metrics.get('temperature')
            
            if ph is not None:
                ph_values.append(float(ph))
            if temp is not None:
                temp_values.append(float(temp))
        
        def calculate_stability(values, ideal_range):
            if not values or len(values) < 2:
                return 0.5
            mean = sum(values) / len(values)
            variance = sum((x - mean) ** 2 for x in values) / len(values)
            std_dev = variance ** 0.5
            
            # Normalize: lower std_dev = higher stability
            range_size = ideal_range[1] - ideal_range[0]
            normalized_std = std_dev / (range_size * 0.1) if range_size > 0 else 1
            return max(0, min(1, 1 - normalized_std))
        
        ph_stability = calculate_stability(ph_values, (6.5, 8.0))
        temp_stability = calculate_stability(temp_values, (22, 28))
        
        # Average stability score
        if ph_values and temp_values:
            return (ph_stability + temp_stability) / 2
        elif ph_values:
            return ph_stability
        elif temp_values:
            return temp_stability
        else:
            return 0.5
    
    def _get_default_user_metrics(self) -> Dict[str, Any]:
        """Return default metrics for non-existent user"""
        return {
            "account_age_days": 0,
            "is_founding_member": 0,
            "maintenance_completion_rate": 0,
            "critical_tasks_missed": 0,
            "logging_consistency_rate": 0,
            "total_data_points": 0,
            "parameter_stability_score": 0.5,
            "disease_flags": 0,
            "knowledge_shares": 0,
            "helpful_answers": 0,
            "tanks_count": 0,
            "total_scans": 0,
            "maintenance_tasks_completed": 0,
            "maintenance_tasks_missed": 0,
            "forum_posts_count": 0,
            "helpful_answers_count": 0,
            "community_rating": 0.0,
            "listings_created": 0,
            "successful_transactions": 0,
            "consecutive_active_days": 0,
            "responsibility_score": 0,
            "community_score": 0,
            "transaction_score": 0,
        }
    
    def _get_default_seller_metrics(self) -> Dict[str, Any]:
        """Return default metrics for non-existent seller"""
        return {
            "successful_transactions": 0,
            "total_transactions": 0,
            "rating": 0.0,
            "positive_reviews_count": 0,
            "fulfillment_rate": 0,
            "cancellation_rate": 1.0,
            "dispute_count": 0,
            "dispute_rate": 0,
            "total_payments_made": 0,
            "prompt_payment_rate": 0,
        }
    
    def _get_default_consultant_metrics(self) -> Dict[str, Any]:
        """Return default metrics for non-existent consultant"""
        return {
            "identity_verified": 0,
            "credentials_verified": 0,
            "completion_rate": 0,
            "total_bookings": 0,
            "completed_bookings": 0,
            "cancelled_bookings": 0,
            "complaint_rate": 0,
            "specialization_success_rate": 0,
            "specialty_bookings": 0,
            "total_inquiries": 0,
            "fast_response_rate": 0,
            "average_response_time_hours": 0,
            "rating": 0.0,
            "reviews_count": 0,
            "repeated_clients_count": 0,
            "professionalism_score": 0,
            "reliability_score": 0,
            "responsiveness_score": 0,
            "expertise_score": 0,
            "overall_score": 0,
        }
    
    def _get_default_breeder_metrics(self) -> Dict[str, Any]:
        """Return default metrics for non-existent breeder"""
        return {
            "identity_verified": 0,
            "location_verified": 0,
            "post_sale_disease_rate": 1.0,  # Assume worst case
            "mortality_rate_30d": 1.0,
            "total_stock_sold": 0,
            "local_transactions": 0,
            "local_rating": 0,
            "lineage_documentation_rate": 0,
            "breeding_records_complete": 0,
            "positive_outcome_correlation": 0,
            "rating": 0.0,
            "reviews_count": 0,
            "total_sales": 0,
            "successful_sales": 0,
            "returned_stock_count": 0,
            "species_count": 0,
            "repeat_local_customers": 0,
        }
    
    def calculate_real_time_metrics(self, user_id: str) -> Dict[str, Any]:
        """
        Calculate real-time metrics for dashboard display.
        This is more lightweight than the full badge evaluation metrics.
        """
        user = User.objects.filter(id=user_id).first()
        if not user:
            return {}
        
        # Get recent activities (last 7 days)
        week_ago = timezone.now() - timedelta(days=7)
        
        recent_activities = UserActivity.objects.filter(
            user_id=user_id,
            timestamp__gte=week_ago
        ).count()
        
        # Calculate activity streak
        today = timezone.now().date()
        consecutive_days = 0
        for i in range(7):
            check_date = today - timedelta(days=i)
            has_activity = UserActivity.objects.filter(
                user_id=user_id,
                timestamp__date=check_date
            ).exists()
            if has_activity:
                consecutive_days += 1
            else:
                break
        
        return {
            "recent_activities": recent_activities,
            "consecutive_days": consecutive_days,
            "tanks_count": user.tanks_count,
            "total_scans": user.total_scans,
            "maintenance_completion_rate": (
                user.maintenance_tasks_completed / 
                max(user.maintenance_tasks_completed + user.maintenance_tasks_missed, 1)
            ),
            "current_score": user.overall_score,
            "active_badges_count": user.userbadge_set.filter(is_active=True).count(),
        }