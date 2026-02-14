
from django.db.models import F
from user_auth.models import User
import logging
from typing import Dict, Any
from breeders.models import BreederSpeciesStock
logger = logging.getLogger(__name__)

class UserMetricsService:
    """Service to update user metrics from various events"""
    @staticmethod
    def update_maintenance_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update user's maintenance-related metrics"""
        try:
            user = User.objects.get(id=user_id)
            
            if event_type == "maintenance_completed":
                # Increment completed tasks
                user.maintenance_tasks_completed = F('maintenance_tasks_completed') + 1
                user.save(update_fields=['maintenance_tasks_completed'])
                logger.info(f"Updated maintenance_completed for user {user_id}: +1")
                
            elif event_type == "maintenance_missed":
                # Increment missed tasks
                user.maintenance_tasks_missed = F('maintenance_tasks_missed') + 1
                user.save(update_fields=['maintenance_tasks_missed'])
                
                # Update critical missed tasks if applicable
                is_critical = data.get('is_critical', False)
                if is_critical and hasattr(user, 'critical_tasks_missed'):
                    user.critical_tasks_missed = F('critical_tasks_missed') + 1
                    user.save(update_fields=['critical_tasks_missed'])
                
                logger.info(f"Updated maintenance_missed for user {user_id}: +1")
                
        except User.DoesNotExist:
            logger.error(f"User {user_id} not found")
        except Exception as e:
            logger.error(f"Error updating maintenance metrics: {e}")
        
    @staticmethod
    def update_tank_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update user's tank-related metrics"""
        try:
            user = User.objects.get(id=user_id)
            
            if event_type == "tank_created":
                user.tanks_count = F('tanks_count') + 1
                user.save(update_fields=['tanks_count'])
                
            elif event_type == "tank_scan":
                user.total_scans = F('total_scans') + 1
                user.save(update_fields=['total_scans'])
                
            elif event_type == "water_parameter_logged":
                # This is already tracked via total_data_points in metrics calculator
                pass
                
        except User.DoesNotExist:
            print(f"User {user_id} not found")
        except Exception as e:
            print(f"Error updating tank metrics: {e}")
    
    @staticmethod
    def update_marketplace_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update user's marketplace-related metrics"""
        try:
            user = User.objects.get(id=user_id)
            
            if event_type == "listing_created":
                user.listings_created = F('listings_created') + 1
                user.save(update_fields=['listings_created'])
                
            elif event_type == "transaction_completed":
                user.successful_transactions = F('successful_transactions') + 1
                user.total_transaction_value = F('total_transaction_value') + data.get('amount', 0)
                user.save(update_fields=['successful_transactions', 'total_transaction_value'])
                
            elif event_type == "review_left" and data.get('rating', 0) >= 4:
                user.positive_reviews_count = F('positive_reviews_count') + 1
                user.save(update_fields=['positive_reviews_count'])
                
        except User.DoesNotExist:
            print(f"User {user_id} not found")
        except Exception as e:
            print(f"Error updating marketplace metrics: {e}")
    
    @staticmethod
    def update_community_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update user's community engagement metrics"""
        try:
            user = User.objects.get(id=user_id)
            
            if event_type == "forum_post":
                user.forum_posts_count = F('forum_posts_count') + 1
                user.save(update_fields=['forum_posts_count'])
                
            elif event_type == "answer_marked_helpful":
                user.helpful_answers_count = F('helpful_answers_count') + 1
                user.save(update_fields=['helpful_answers_count'])
                
        except User.DoesNotExist:
            print(f"User {user_id} not found")
        except Exception as e:
            print(f"Error updating community metrics: {e}")
    
    @staticmethod
    def update_consultant_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update consultant-specific metrics"""
        try:
            from consultant.models import ConsultantProfile
            from django.db.models import F
            
            consultant = ConsultantProfile.objects.filter(user_id=user_id).first()
            if not consultant:
                logger.warning(f"Consultant profile not found for user {user_id}")
                return
            
            if event_type == "consultation_completed":
                # ===== UPDATE NEW BADGE FIELDS =====
                # Increment completed and total bookings
                consultant.completed_bookings = F('completed_bookings') + 1
                consultant.total_bookings = F('total_bookings') + 1
                consultant.save(update_fields=['completed_bookings', 'total_bookings'])
                
                # ===== UPDATE OLD STATISTICS FIELDS =====
                consultant.total_completed_bookings = F('total_completed_bookings') + 1
                consultant.save(update_fields=['total_completed_bookings'])
                
                # Refresh to get updated values
                consultant.refresh_from_db()
                
                # Update completion rate (badge field)
                if consultant.total_bookings > 0:
                    consultant.completion_rate = (
                        consultant.completed_bookings / consultant.total_bookings * 100
                    )
                    consultant.save(update_fields=['completion_rate'])
                
                print(f"Updated consultation_completed for consultant {user_id}")
                
            elif event_type == "consultant_responded":
                # Get response time from data
                response_time_hours = data.get('response_time_hours', 0)
                response_time_minutes = response_time_hours * 60
                
                # ===== UPDATE NEW BADGE FIELDS =====
                # Increment total inquiries
                consultant.total_inquiries = F('total_inquiries') + 1
                
                # Check if it was a fast response
                if response_time_hours <= 2:
                    consultant.fast_responses_count = F('fast_responses_count') + 1
                
                consultant.save(update_fields=['total_inquiries', 'fast_responses_count'])
                
                # Refresh to get updated values
                consultant.refresh_from_db()
                
                # Update average response time (badge field - hours)
                if consultant.total_inquiries > 0:
                    current_avg = consultant.average_response_time_hours or 0
                    total_responses = consultant.total_inquiries
                    
                    # Weighted average calculation
                    consultant.average_response_time_hours = (
                        (current_avg * (total_responses - 1) + response_time_hours) / total_responses
                    )
                    consultant.save(update_fields=['average_response_time_hours'])
                
                # ===== UPDATE OLD STATISTICS FIELDS =====
                # Update average response time (old field - minutes)
                if consultant.total_inquiries > 0:
                    current_avg_minutes = consultant.average_response_time or 0
                    consultant.average_response_time = (
                        (current_avg_minutes * (consultant.total_inquiries - 1) + response_time_minutes) 
                        / consultant.total_inquiries
                    )
                    consultant.save(update_fields=['average_response_time'])
                
                print(f"Updated consultant_responded for consultant {user_id}")
                
            elif event_type == "booking_requested":
                # ===== UPDATE NEW BADGE FIELDS =====
                consultant.total_inquiries = F('total_inquiries') + 1
                consultant.save(update_fields=['total_inquiries'])
                
                print(f"Updated booking_requested for consultant {user_id}")
                
            elif event_type == "booking_cancelled":
                # ===== UPDATE NEW BADGE FIELDS =====
                consultant.cancelled_bookings = F('cancelled_bookings') + 1
                consultant.save(update_fields=['cancelled_bookings'])
                
                # Update cancellation rate (badge field)
                consultant.refresh_from_db()
                if consultant.total_bookings > 0:
                    consultant.cancellation_rate = (
                        consultant.cancelled_bookings / consultant.total_bookings * 100
                    )
                    consultant.save(update_fields=['cancellation_rate'])
                
                print(f"Updated booking_cancelled for consultant {user_id}")
                
        except Exception as e:
            print(f"Error updating consultant metrics for user {user_id}: {e}")
            
    @staticmethod
    def update_breeder_metrics(user_id: str, event_type: str, data: Dict[str, Any]):
        """Update breeder-specific metrics"""
        try:
            from breeders.models import BreederProfile, BreederSpeciesStock
            from django.db.models import F
            from django.utils import timezone
            
            breeder = BreederProfile.objects.filter(user_id=user_id).first()
            if not breeder:
                logger.warning(f"Breeder profile not found for user {user_id}")
                return
            
            if event_type == "stock_listed":
                # Update species count - FIX: Use proper queryset
                species_count = BreederSpeciesStock.objects.filter(
                    breeder=breeder,
                    is_active=True
                ).values('species').distinct().count()
                
                breeder.species_count = species_count
                breeder.save(update_fields=['species_count'])
                
                logger.info(f"Updated stock_listed for breeder {user_id}: species_count={species_count}")
                
            elif event_type == "stock_sold":
                # Increment sales metrics - FIX: Use F() expressions properly
                breeder.total_sales = F('total_sales') + 1
                breeder.successful_sales = F('successful_sales') + 1
                breeder.total_stock_sold = F('total_stock_sold') + data.get('quantity', 1)
                breeder.save(update_fields=['total_sales', 'successful_sales', 'total_stock_sold'])
                
                # Refresh to get updated values
                breeder.refresh_from_db()
                
                # Update local sales count
                if data.get('is_local_sale', False):
                    breeder.local_sales_count = F('local_sales_count') + 1
                    breeder.save(update_fields=['local_sales_count'])
                    breeder.refresh_from_db()
                
                logger.info(f"Updated stock_sold for breeder {user_id}: total_sales={breeder.total_sales}, total_stock_sold={breeder.total_stock_sold}")
                
            elif event_type == "lineage_documented":
                # Increment lineage documentation count
                breeder.lineage_documentation_count = F('lineage_documentation_count') + 1
                breeder.save(update_fields=['lineage_documentation_count'])
                breeder.refresh_from_db()
                
                logger.info(f"Updated lineage_documented for breeder {user_id}: count={breeder.lineage_documentation_count}")
                
            elif event_type == "health_report_submitted":
                # Health reports are tracked in the stock model
                # This will trigger recalculation of health metrics
                breeder.update_quality_metrics()
                
                logger.info(f"Updated health_report_submitted for breeder {user_id}")
                
        except Exception as e:
            logger.error(f"Error updating breeder metrics for user {user_id}: {e}")
            import traceback
            traceback.print_exc()
                
            
            
            
            