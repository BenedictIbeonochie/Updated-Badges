import logging
from typing import Dict, Any, Optional
from django.utils import timezone
from django.db import transaction
from django.core.cache import cache
from badges.constants import EntityType, BadgeType, ActivityType
from badges.models import UserActivity, BadgeDefinition, UserBadge, BadgeAuditLog
from user_auth.models import User
# from tanks.models import Tank
from breeders.models import BreederProfile, BreederStock
from consultant.models import ConsultantProfile, ConsultantBooking
# from marketplace.models import Listing, Bid, Transaction
from .metrics_calculator import MetricsCalculatorService
from .badge_evaluator import BadgeEvaluatorService
from .badge_manager import BadgeManagerService
from .user_metrics_service import UserMetricsService
logger = logging.getLogger(__name__)


class BadgeTriggerService:
    """Django service to trigger badge evaluation based on user activities"""
    
    def __init__(self):
        self.metrics_calculator = MetricsCalculatorService()
        self.badge_evaluator = BadgeEvaluatorService()
        self.badge_manager = BadgeManagerService()  # NEW: Add BadgeManager
        self.notification_service = None  # TODO: Implement NotificationService
    
    @transaction.atomic
    def on_event(
        self,
        event_type: str,
        user_id: str,
        entity_type: str,
        data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Main event handler that triggers badge evaluation.
        """
        logger.info(f"Processing event {event_type} for user {user_id}")
        
        try:
            # Create activity record
            activity = UserActivity.objects.create(
                user_id=user_id,
                activity_type=event_type,
                data=data,
                entity_id=data.get('entity_id'),
                entity_type=data.get('entity_type')
            )
            
            # ====== UPDATE METRICS BASED ON ENTITY TYPE ======
            # Update consultant metrics for consultant events
            if entity_type == EntityType.CONSULTANT:
                UserMetricsService.update_consultant_metrics(user_id, event_type, data)
            # Update user metrics for user events
            elif entity_type == EntityType.USER:
                if event_type in ["maintenance_completed", "maintenance_missed"]:
                    UserMetricsService.update_maintenance_metrics(user_id, event_type, data)
                elif event_type in ["tank_created", "tank_scan"]:
                    UserMetricsService.update_tank_metrics(user_id, event_type, data)
                elif event_type in ["listing_created", "transaction_completed"]:
                    UserMetricsService.update_marketplace_metrics(user_id, event_type, data)
                elif event_type in ["forum_post", "answer_marked_helpful"]:
                    UserMetricsService.update_community_metrics(user_id, event_type, data)
            # Update breeder metrics for breeder events
            elif entity_type == EntityType.BREEDER:
                UserMetricsService(user_id, event_type, data)
            # ================================================
            
            # Calculate current metrics
            metrics = self.metrics_calculator.calculate_all_metrics(user_id, entity_type)
            
            # Validate and update badges using BadgeManager
            validation_result = self.badge_manager.validate_badges(
                entity_id=user_id,
                entity_type=entity_type,
                metrics=metrics
            )
            
            # Update user's overall score
            user = User.objects.get(id=user_id)
            self._update_user_scores(user, validation_result)
            
            
            # ====== VALIDATE AND UPDATE BADGES USING NEW EVALUATOR ======
            from badges.services.badge_evaluator import BadgeEvaluatorService
            
            validation_result = BadgeEvaluatorService.validate_and_update_badges(
                entity_id=user_id,
                entity_type=entity_type,
                metrics=metrics,
                user=user
            )
            # ============================================================
            
            # Update user's overall score and badges count
            if entity_type == EntityType.USER and user:
                user.badges_count = UserBadge.objects.filter(
                    entity_id=str(user.id),
                    entity_type=EntityType.USER,
                    status='ACTIVE'
                ).count()
                
                # Update overall score from trust score
                if validation_result.get('trust_score'):
                    user.overall_score = validation_result['trust_score']['trust_score']
                
                user.save(update_fields=['badges_count', 'overall_score'])

            # ============================================================
                    
            # Mark activity as processed
            activity.processed_for_badges = True
            activity.badge_evaluation_result = validation_result
            activity.save(update_fields=['processed_for_badges', 'badge_evaluation_result'])
            
            # Get current badges
            current_badges = self.badge_manager.get_entity_badges(user_id, active_only=True)
            
            return {
                "success": True,
                "activity_id": str(activity.id),
                "current_badges": [b['badge_type'] for b in current_badges],
                "badge_actions": validation_result,
                "user_score": user.overall_score,
                "trust_score": self.badge_manager.get_entity_trust_score(user_id)
            }
        except Exception as e:
            logger.error(f"Error processing event {event_type} for user {user_id}: {e}")
            return {
                "success": False,
                "error": str(e)
            }
          
     
    def _update_user_scores(self, user: User, validation_result: Dict[str, Any]):
        """Update user scores based on badge validation results"""
        # Update user's badge-related fields
        current_badges = UserBadge.objects.filter(
            entity_id=str(user.id),
            entity_type=EntityType.USER,
            is_active=True
        )
        
        user.badges_count = current_badges.count()
        
        # Calculate overall score based on badges
        if validation_result.get('awarded') or validation_result.get('upgraded'):
            # Awarded new badges or upgraded existing ones
            trust_score = self.badge_manager.get_entity_trust_score(str(user.id))
            user.overall_score = max(user.overall_score, int(trust_score.get('trust_score', 0)))
            user.save(update_fields=['overall_score'])  # Only update existing fields
        
    # =========================================================================
    # Tank & Care Event Handlers
    # =========================================================================
    
    def on_tank_created(self, user_id: str, tank_id: str, tank_data: Dict) -> Dict:
        """Handle tank creation event"""
        data = {
            **tank_data,
            "entity_id": tank_id,
            "entity_type": "tank"
        }
        return self.on_event("tank_created", user_id, EntityType.USER, data)
    
    def on_tank_scanned(self, user_id: str, tank_id: str, scan_data: Dict) -> Dict:
        """Handle tank scan event"""
        data = {
            **scan_data,
            "entity_id": tank_id,
            "entity_type": "tank"
        }
        return self.on_event("tank_scan", user_id, EntityType.USER, data)
    
    def on_water_parameters_logged(
        self, 
        user_id: str, 
        tank_id: str, 
        parameters: Dict
    ) -> Dict:
        """Handle water parameters logged event"""
        data = {
            **parameters,
            "entity_id": tank_id,
            "entity_type": "tank"
        }
        return self.on_event("water_parameter_logged", user_id, EntityType.USER, data)
    
    def on_species_added(self, user_id: str, tank_id: str, species_data: Dict) -> Dict:
        """Handle species added event"""
        data = {
            **species_data,
            "entity_id": tank_id,
            "entity_type": "tank"
        }
        return self.on_event("species_added", user_id, EntityType.USER, data)
    
    def on_maintenance_completed(
        self, 
        user_id: str, 
        task_id: str, 
        task_data: Dict,
        was_on_time: bool = True
    ) -> Dict:
        """Handle maintenance task completion"""
        data = {
            **task_data,
            "entity_id": task_id,
            "entity_type": "maintenance_task",
            "was_on_time": was_on_time
        }
        return self.on_event("maintenance_completed", user_id, EntityType.USER, data)
    
    def on_maintenance_missed(
        self, 
        user_id: str, 
        task_id: str, 
        task_data: Dict,
        is_critical: bool = False
    ) -> Dict:
        """Handle missed maintenance task - may trigger badge revocation"""
        data = {
            **task_data,
            "entity_id": task_id,
            "entity_type": "maintenance_task",
            "is_critical": is_critical
        }
        return self.on_event("maintenance_missed", user_id, EntityType.USER, data)
    
    # =========================================================================
    # Marketplace Event Handlers
    # =========================================================================
    
    def on_listing_created(self, user_id: str, listing_id: str, listing_data: Dict) -> Dict:
        """Handle listing creation"""
        data = {
            **listing_data,
            "entity_id": listing_id,
            "entity_type": "listing"
        }
        return self.on_event("listing_created", user_id, EntityType.SELLER, data)
    
    def on_bid_placed(self, user_id: str, bid_id: str, bid_data: Dict) -> Dict:
        """Handle bid placed"""
        data = {
            **bid_data,
            "entity_id": bid_id,
            "entity_type": "bid"
        }
        return self.on_event("bid_placed", user_id, EntityType.USER, data)
    
    def on_bid_accepted(
        self, 
        seller_id: str, 
        buyer_id: str,
        bid_id: str, 
        listing_id: str,
        amount: float
    ) -> Dict:
        """Handle bid accepted - triggers for both seller and buyer"""
        # Track for seller
        seller_data = {
            "bid_id": bid_id,
            "listing_id": listing_id,
            "amount": amount,
            "entity_id": listing_id,
            "entity_type": "listing"
        }
        seller_result = self.on_event("bid_accepted", seller_id, EntityType.SELLER, seller_data)
        
        # Track for buyer
        buyer_data = {
            "bid_id": bid_id,
            "listing_id": listing_id,
            "amount": amount,
            "entity_id": bid_id,
            "entity_type": "bid"
        }
        buyer_result = self.on_event("bid_accepted", buyer_id, EntityType.USER, buyer_data)
        
        return {
            "seller_result": seller_result,
            "buyer_result": buyer_result,
            "success": seller_result.get("success") and buyer_result.get("success")
        }
    
    def on_payment_made(
        self, 
        user_id: str, 
        transaction_id: str,
        amount: float,
        payment_delay_hours: float = 0
    ) -> Dict:
        """Handle payment made"""
        data = {
            "transaction_id": transaction_id,
            "amount": amount,
            "payment_delay_hours": payment_delay_hours,
            "entity_id": transaction_id,
            "entity_type": "transaction"
        }
        return self.on_event("payment_made", user_id, EntityType.USER, data)
    
    def on_transaction_completed(
        self, 
        seller_id: str,
        buyer_id: str,
        transaction_id: str,
        transaction_data: Dict
    ) -> Dict:
        """Handle transaction completion"""
        # For seller
        seller_data = {
            **transaction_data,
            "entity_id": transaction_id,
            "entity_type": "transaction",
            "role": "seller"
        }
        seller_result = self.on_event("transaction_completed", seller_id, EntityType.SELLER, seller_data)
        
        # For buyer
        buyer_data = {
            **transaction_data,
            "entity_id": transaction_id,
            "entity_type": "transaction",
            "role": "buyer"
        }
        buyer_result = self.on_event("transaction_completed", buyer_id, EntityType.USER, buyer_data)
        
        return {
            "seller_result": seller_result,
            "buyer_result": buyer_result,
            "success": seller_result.get("success") and buyer_result.get("success")
        }
    
    def on_dispute_raised(
        self, 
        user_id: str, 
        other_party_id: str,
        transaction_id: str, 
        dispute_data: Dict
    ) -> Dict:
        """Handle dispute raised - may revoke badges for both parties"""
        # For user who raised dispute
        user_data = {
            **dispute_data,
            "entity_id": transaction_id,
            "entity_type": "dispute",
            "role": "raiser"
        }
        user_result = self.on_event("dispute_raised", user_id, EntityType.SELLER, user_data)
        
        # For other party
        other_data = {
            **dispute_data,
            "entity_id": transaction_id,
            "entity_type": "dispute",
            "role": "respondent"
        }
        other_result = self.on_event("dispute_raised", other_party_id, EntityType.SELLER, other_data)
        
        return {
            "user_result": user_result,
            "other_party_result": other_result,
            "success": user_result.get("success") and other_result.get("success")
        }
    
    def on_review_left(
        self, 
        reviewer_id: str, 
        reviewed_user_id: str,
        review_id: str,
        rating: int,
        entity_type: str = "seller"
    ) -> Dict:
        """Handle review left"""
        # Determine target entity type
        target_entity = EntityType.SELLER
        if entity_type == "consultant":
            target_entity = EntityType.CONSULTANT
        elif entity_type == "breeder":
            target_entity = EntityType.BREEDER
        
        # For reviewed user
        data = {
            "review_id": review_id,
            "rating": rating,
            "entity_id": review_id,
            "entity_type": "review"
        }
        return self.on_event("review_left", reviewed_user_id, target_entity, data)
    
    # =========================================================================
    # Consultant Event Handlers
    # =========================================================================
    
    def on_booking_requested(
        self, 
        client_id: str,
        consultant_id: str,
        booking_id: str, 
        booking_data: Dict
    ) -> Dict:
        """Handle booking request"""
        data = {
            **booking_data,
            "entity_id": booking_id,
            "entity_type": "booking"
        }
        return self.on_event("booking_requested", consultant_id, EntityType.CONSULTANT, data)    
    
    def on_consultant_responded(
        self, 
        consultant_id: str, 
        booking_id: str,
        response_time_hours: float
    ) -> Dict:
        """Handle consultant response"""
        data = {
            "booking_id": booking_id,
            "response_time_hours": response_time_hours,
            "entity_id": booking_id,
            "entity_type": "booking"
        }
        return self.on_event("consultant_responded", consultant_id, EntityType.CONSULTANT, data)
    
    def on_consultation_completed(
        self, 
        consultant_id: str, 
        client_id: str,
        booking_id: str,
        booking_data: Dict,
        was_successful: bool = True
    ) -> Dict:
        """Handle consultation completion"""
        data = {
            **booking_data,
            "booking_id": booking_id,
            "was_successful": was_successful,
            "entity_id": booking_id,
            "entity_type": "booking"
        }
        return self.on_event("consultation_completed", consultant_id, EntityType.CONSULTANT, data)
    
    # =========================================================================
    # Breeder Event Handlers
    # =========================================================================
    
    def on_stock_listed(self, breeder_id: str, stock_id: str, stock_data: Dict) -> Dict:
        """Handle stock listing"""
        data = {
            **stock_data,
            "entity_id": stock_id,
            "entity_type": "stock"
        }
        return self.on_event("stock_listed", breeder_id, EntityType.BREEDER, data)
    
    def on_stock_sold(
        self, 
        breeder_id: str, 
        buyer_id: str,
        stock_id: str,
        stock_data: Dict,
        is_local_sale: bool = False
    ) -> Dict:
        """Handle stock sale"""
        data = {
            **stock_data,
            "stock_id": stock_id,
            "is_local_sale": is_local_sale,
            "entity_id": stock_id,
            "entity_type": "stock"
        }
        return self.on_event("stock_sold", breeder_id, EntityType.BREEDER, data)
    
    def on_lineage_documented(
        self, 
        breeder_id: str, 
        stock_id: str, 
        lineage_data: Dict
    ) -> Dict:
        """Handle lineage documentation"""
        data = {
            **lineage_data,
            "stock_id": stock_id,
            "entity_id": stock_id,
            "entity_type": "stock"
        }
        return self.on_event("lineage_documented", breeder_id, EntityType.BREEDER, data)
    
    def on_health_report_submitted(
        self, 
        reporter_id: str,
        breeder_id: str,
        stock_id: str,
        report_data: Dict,
        has_disease: bool = False,
        has_mortality: bool = False
    ) -> Dict:
        """Handle health report submission - critical for breeder badges"""
        data = {
            **report_data,
            "stock_id": stock_id,
            "has_disease": has_disease,
            "has_mortality": has_mortality,
            "entity_id": stock_id,
            "entity_type": "stock"
        }
        return self.on_event("health_report_submitted", breeder_id, EntityType.BREEDER, data)
    
    # =========================================================================
    # Community Event Handlers
    # =========================================================================
    
    def on_knowledge_shared(self, user_id: str, post_id: str, post_data: Dict) -> Dict:
        """Handle knowledge sharing"""
        data = {
            **post_data,
            "entity_id": post_id,
            "entity_type": "post"
        }
        return self.on_event("forum_post", user_id, EntityType.USER, data)
    
    def on_answer_marked_helpful(self, user_id: str, answer_id: str) -> Dict:
        """Handle helpful answer"""
        data = {
            "answer_id": answer_id,
            "entity_id": answer_id,
            "entity_type": "answer"
        }
        return self.on_event("answer_marked_helpful", user_id, EntityType.USER, data)
    
    # =========================================================================
    # Verification Event Handlers
    # =========================================================================
    
    def on_identity_verified(
        self, 
        user_id: str, 
        entity_type: EntityType,
        verification_data: Dict
    ) -> Dict:
        """Handle identity verification completion"""
        data = {
            **verification_data,
            "entity_id": user_id,
            "entity_type": "verification"
        }
        return self.on_event("verification_completed", user_id, entity_type, data)
    
    def on_credentials_verified(
        self, 
        user_id: str,
        credentials_data: Dict
    ) -> Dict:
        """Handle credentials verification (for consultants)"""
        data = {
            **credentials_data,
            "entity_id": user_id,
            "entity_type": "credentials"
        }
        return self.on_event("verification_completed", user_id, EntityType.CONSULTANT, data)
    
    def on_location_verified(
        self, 
        user_id: str,
        location_data: Dict
    ) -> Dict:
        """Handle location verification (for breeders)"""
        data = {
            **location_data,
            "entity_id": user_id,
            "entity_type": "location"
        }
        return self.on_event("verification_completed", user_id, EntityType.BREEDER, data)
    
    # =========================================================================
    # Additional Django-specific helpers
    # =========================================================================
    
    def on_user_login(self, user_id: str) -> Dict:
        """Handle user login"""
        data = {
            "timestamp": timezone.now().isoformat(),
            "entity_id": user_id,
            "entity_type": "user"
        }
        return self.on_event("login", user_id, EntityType.USER, data)
    
    def on_user_profile_updated(self, user_id: str, profile_data: Dict) -> Dict:
        """Handle user profile update"""
        data = {
            **profile_data,
            "entity_id": user_id,
            "entity_type": "profile"
        }
        return self.on_event("profile_updated", user_id, EntityType.USER, data)
    
    def trigger_all_user_badges(self, user_id: str) -> Dict:
        """
        Trigger badge evaluation for all possible badges for a user.
        Useful for manual re-evaluation or after data migration.
        """
        user = User.objects.get(id=user_id)
        user.evaluate_badges()
        
        badges = UserBadge.objects.filter(
            entity_id=user_id,
            is_active=True
        )
        
        return {
            "success": True,
            "user_id": user_id,
            "badges_count": badges.count(),
            "badges": [
                {
                    "badge_type": badge.badge_type,
                    "category": badge.category,
                    "tier": badge.tier,
                    "earned_at": badge.earned_at
                }
                for badge in badges
            ]
        }
    
    def check_badge_eligibility(self, user_id: str, badge_type: BadgeType) -> Dict:
        """
        Check if a user is eligible for a specific badge.
        """
        try:
            user = User.objects.get(id=user_id)
            badge_def = BadgeDefinition.objects.get(badge_type=badge_type)
            
            # Check criteria
            qualifies, evidence = user._check_badge_criteria(badge_def)
            
            return {
                "eligible": qualifies,
                "badge_type": badge_type,
                "evidence": evidence,
                "missing_criteria": [
                    crit for crit_name, crit_data in evidence.items()
                    if not crit_data.get('meets', False)
                ]
            }
            
        except User.DoesNotExist:
            return {"error": "User not found", "eligible": False}
        except BadgeDefinition.DoesNotExist:
            return {"error": "Badge definition not found", "eligible": False}