
import logging
from typing import Dict, Any, Optional
from django.utils import timezone
from django.db.models import Sum, Count
from datetime import timedelta
from badges.models import UserActivity
from tanks.models import Tank
from monitoring.models import TankWaterParameters, MaintenanceTask
from marketplace.models import MarketplaceListing

logger = logging.getLogger(__name__)

# Activity type configurations based on your existing ActivityType enum
ACTIVITY_CONFIG = {
    # Tank Care Activities
    'water_parameter_logged': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5
    },
    'maintenance_completed': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 8
    },
    'tank_scan': {
        'category': 'DATA',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 5
    },
    'tank_created': {
        'category': 'TANK_CARE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10
    },
    'species_added': {
        'category': 'TANK_CARE',
        'importance': 'ROUTINE',
        'weight': 1,
        'base_points': 3
    },
    
    # Marketplace Activities
    'listing_created': {
        'category': 'MARKETPLACE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10
    },
    'transaction_completed': {
        'category': 'MARKETPLACE',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 15
    },
    'review_left': {
        'category': 'MARKETPLACE',
        'importance': 'ROUTINE',
        'weight': 1,
        'base_points': 5
    },
    
    # Consultant Activities
    'consultation_completed': {
        'category': 'CONSULTANT',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 20
    },
    'consultant_responded': {
        'category': 'CONSULTANT',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10
    },
    
    # Breeder Activities
    'stock_sold': {
        'category': 'BREEDER',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 15
    },
    'lineage_documented': {
        'category': 'BREEDER',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 20
    },
    
    # Community Activities
    'forum_post': {
        'category': 'COMMUNITY',
        'importance': 'ROUTINE',
        'weight': 1,
        'base_points': 5
    },
    'answer_marked_helpful': {
        'category': 'COMMUNITY',
        'importance': 'IMPORTANT',
        'weight': 2,
        'base_points': 10
    },
}


class ActivityLoggerService:
    """Service for logging user activities with scoring"""
    
    @classmethod
    def log_activity(
        cls,
        user,
        activity_type: str,
        entity_id: Optional[str] = None,
        entity_type: Optional[str] = None,
        data: Optional[Dict] = None,
        metrics: Optional[Dict] = None,
        scheduled_for: Optional[timezone.datetime] = None,
        is_on_time: bool = True,
        importance_override: Optional[str] = None,
        points_override: Optional[int] = None,
        was_successful: bool = True,
        quality_score: Optional[float] = None,
    ) -> UserActivity:
        """
        Log a user activity with proper scoring.
        """
        config = ACTIVITY_CONFIG.get(activity_type, {
            'category': 'TANK_CARE',
            'importance': 'ROUTINE',
            'weight': 1,
            'base_points': 1
        })
        
        importance = importance_override or config['importance']
        weight = {'CRITICAL': 3, 'IMPORTANT': 2, 'ROUTINE': 1}.get(importance, 1)
        base_points = points_override or config['base_points']
        
        # Calculate earned points with multipliers
        earned_points = base_points * weight
        if is_on_time:
            earned_points = int(earned_points * 1.2)  # 20% bonus for on-time
        else:
            earned_points = int(earned_points * 0.5)  # 50% penalty for late
        
        activity = UserActivity.objects.create(
            user=user,
            activity_type=activity_type,
            entity_id=entity_id,
            entity_type=entity_type,
            data=data or {},
            metrics=metrics or {},
            activity_category=config['category'],
            importance_level=importance,
            weight_factor=weight,
            base_points=base_points,
            earned_points=earned_points,
            scheduled_for=scheduled_for.date() if scheduled_for else None,
            is_on_time=is_on_time,
            was_successful=was_successful,
            quality_score=quality_score,
            timestamp=timezone.now()
        )
        
        logger.info(f"Logged activity: {user.username} - {activity_type} (+{earned_points} points)")
        return activity
    
    @classmethod
    def log_task_completion(cls, user, task: MaintenanceTask, completed_on_time: bool = True):
        """Log completion of a maintenance task."""
        importance = cls._get_task_importance(task)
        
        return cls.log_activity(
            user=user,
            activity_type='maintenance_completed',
            entity_id=str(task.id),
            entity_type='maintenance_task',
            data={
                'task_id': str(task.id),
                'task_title': task.title,
                'tank_id': str(task.tank.id),
                'tank_name': task.tank.name,
            },
            metrics={
                'was_on_time': completed_on_time,
                'task_type': task.task_type.key if task.task_type else None,
            },
            scheduled_for=task.due_date,
            is_on_time=completed_on_time,
            importance_override=importance
        )
    
    @classmethod
    def log_water_parameters(cls, user, tank: Tank, parameters: TankWaterParameters):
        """Log water parameter submission."""
        # Check if parameters are stable/healthy
        is_healthy = cls._check_parameter_health(parameters, tank.tank_type)
        quality_score = 1.0 if is_healthy else 0.5
        
        return cls.log_activity(
            user=user,
            activity_type='water_parameter_logged',
            entity_id=str(tank.id),
            entity_type='tank',
            data={
                'tank_id': str(tank.id),
                'tank_name': tank.name,
                'parameters': {
                    'ph': parameters.estimated_ph,
                    'temperature': parameters.temperature,
                    'ammonia': parameters.estimated_ammonia_ppm,
                    'nitrite': parameters.estimated_nitrite_ppm,
                    'nitrate': parameters.estimated_nitrate_ppm,
                }
            },
            metrics={
                'ph': parameters.estimated_ph,
                'temperature': parameters.temperature,
                'ammonia': parameters.estimated_ammonia_ppm,
            },
            quality_score=quality_score,
            is_on_time=True  # Water params are always "on time"
        )
    
    @classmethod
    def get_user_activity_summary(cls, user, days: int = 30) -> Dict[str, Any]:
        """Get summary of user's recent activities with scoring."""
        cutoff = timezone.now() - timedelta(days=days)
        
        activities = UserActivity.objects.filter(
            user=user,
            timestamp__gte=cutoff
        )
        
        total_points = activities.aggregate(total=Sum('earned_points'))['total'] or 0
        
        # Calculate on-time rate
        scheduled_activities = activities.filter(scheduled_for__isnull=False)
        on_time_rate = 1.0
        if scheduled_activities.exists():
            on_time = scheduled_activities.filter(is_on_time=True).count()
            total = scheduled_activities.count()
            on_time_rate = on_time / total
        
        return {
            'total_activities': activities.count(),
            'total_points': total_points,
            'average_daily_points': total_points / days if days > 0 else 0,
            'on_time_rate': round(on_time_rate * 100, 2),
            'by_category': list(activities.values('activity_category').annotate(
                count=Count('id'),
                points=Sum('earned_points')
            )),
            'by_importance': list(activities.values('importance_level').annotate(
                count=Count('id'),
                points=Sum('earned_points')
            )),
        }
    
    @staticmethod
    def _get_task_importance(task) -> str:
        """Determine task importance based on task type."""
        if task.is_critical:
            return 'CRITICAL'
        
        critical_keywords = ['disease', 'emergency', 'quarantine', 'crisis', 'oxygen']
        task_lower = task.title.lower()
        
        if any(kw in task_lower for kw in critical_keywords):
            return 'CRITICAL'
        
        important_keywords = ['water change', 'filter', 'feeding', 'medication']
        if any(kw in task_lower for kw in important_keywords):
            return 'IMPORTANT'
        
        return 'ROUTINE'
    
    @staticmethod
    def _check_parameter_health(params, tank_type) -> bool:
        """Check if water parameters are within healthy ranges."""
        if tank_type == 'FRESH':
            if params.estimated_ammonia_ppm and params.estimated_ammonia_ppm > 0.5:
                return False
            if params.estimated_nitrite_ppm and params.estimated_nitrite_ppm > 0.5:
                return False
            if params.estimated_ph:
                if params.estimated_ph < 6.0 or params.estimated_ph > 8.5:
                    return False
        elif tank_type == 'SALT':
            if params.estimated_ammonia_ppm and params.estimated_ammonia_ppm > 0.25:
                return False
            if params.estimated_nitrite_ppm and params.estimated_nitrite_ppm > 0.25:
                return False
            if params.estimated_ph:
                if params.estimated_ph < 7.8 or params.estimated_ph > 8.4:
                    return False
        
        return True