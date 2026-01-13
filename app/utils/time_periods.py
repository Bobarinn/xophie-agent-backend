"""Time period utilities for analytics."""
from datetime import datetime, timedelta
from typing import Tuple
from enum import Enum


class TimePeriod(str, Enum):
    """Available time periods for analytics."""
    TODAY = "today"
    YESTERDAY = "yesterday"
    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    LAST_3_MONTHS = "last_3_months"
    LAST_6_MONTHS = "last_6_months"
    LAST_12_MONTHS = "last_12_months"


def get_time_period_range(period: TimePeriod) -> Tuple[datetime, datetime]:
    """
    Get start and end datetime for a given time period.
    
    Returns:
        Tuple of (start_datetime, end_datetime) in UTC
        end_datetime is inclusive (end of day)
    """
    now = datetime.utcnow()
    today = now.date()
    
    if period == TimePeriod.TODAY:
        start = datetime.combine(today, datetime.min.time())
        end = now  # Current time for today
        
    elif period == TimePeriod.YESTERDAY:
        yesterday = today - timedelta(days=1)
        start = datetime.combine(yesterday, datetime.min.time())
        end = datetime.combine(yesterday, datetime.max.time())
        
    elif period == TimePeriod.THIS_MONTH:
        start = datetime.combine(today.replace(day=1), datetime.min.time())
        end = now  # Current time for this month
        
    elif period == TimePeriod.LAST_MONTH:
        first_day_this_month = today.replace(day=1)
        last_day_last_month = first_day_this_month - timedelta(days=1)
        first_day_last_month = last_day_last_month.replace(day=1)
        start = datetime.combine(first_day_last_month, datetime.min.time())
        end = datetime.combine(last_day_last_month, datetime.max.time())
        
    elif period == TimePeriod.LAST_3_MONTHS:
        start = (now - timedelta(days=90)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = now
        
    elif period == TimePeriod.LAST_6_MONTHS:
        start = (now - timedelta(days=180)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = now
        
    elif period == TimePeriod.LAST_12_MONTHS:
        start = (now - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = now
        
    else:
        raise ValueError(f"Unknown time period: {period}")
    
    return start, end


def get_previous_period_range(period: TimePeriod) -> Tuple[datetime, datetime]:
    """
    Get start and end datetime for the previous equivalent time period.
    
    Returns:
        Tuple of (start_datetime, end_datetime) in UTC
    """
    now = datetime.utcnow()
    today = now.date()
    
    if period == TimePeriod.TODAY:
        # Previous period is yesterday
        yesterday = today - timedelta(days=1)
        start = datetime.combine(yesterday, datetime.min.time())
        end = datetime.combine(yesterday, datetime.max.time())
        
    elif period == TimePeriod.YESTERDAY:
        # Previous period is day before yesterday
        day_before = today - timedelta(days=2)
        start = datetime.combine(day_before, datetime.min.time())
        end = datetime.combine(day_before, datetime.max.time())
        
    elif period == TimePeriod.THIS_MONTH:
        # Previous period is last month
        first_day_this_month = today.replace(day=1)
        last_day_last_month = first_day_this_month - timedelta(days=1)
        first_day_last_month = last_day_last_month.replace(day=1)
        start = datetime.combine(first_day_last_month, datetime.min.time())
        end = datetime.combine(last_day_last_month, datetime.max.time())
        
    elif period == TimePeriod.LAST_MONTH:
        # Previous period is month before last month
        first_day_this_month = today.replace(day=1)
        last_day_last_month = first_day_this_month - timedelta(days=1)
        first_day_last_month = last_day_last_month.replace(day=1)
        # Month before last month
        last_day_month_before = first_day_last_month - timedelta(days=1)
        first_day_month_before = last_day_month_before.replace(day=1)
        start = datetime.combine(first_day_month_before, datetime.min.time())
        end = datetime.combine(last_day_month_before, datetime.max.time())
        
    elif period == TimePeriod.LAST_3_MONTHS:
        # Previous period is 3 months before that (3-6 months ago)
        start = (now - timedelta(days=180)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = (now - timedelta(days=90)).replace(hour=23, minute=59, second=59, microsecond=999999)
        
    elif period == TimePeriod.LAST_6_MONTHS:
        # Previous period is 6 months before that (6-12 months ago)
        start = (now - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = (now - timedelta(days=180)).replace(hour=23, minute=59, second=59, microsecond=999999)
        
    elif period == TimePeriod.LAST_12_MONTHS:
        # Previous period is 12 months before that (12-24 months ago)
        start = (now - timedelta(days=730)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = (now - timedelta(days=365)).replace(hour=23, minute=59, second=59, microsecond=999999)
        
    else:
        raise ValueError(f"Unknown time period: {period}")
    
    return start, end


def calculate_percent_change(current: float, previous: float) -> float:
    """
    Calculate percent change from previous to current.
    
    Args:
        current: Current value
        previous: Previous value
        
    Returns:
        Percent change (positive for increase, negative for decrease)
        Returns 0.0 if previous is 0 (avoid division by zero)
    """
    if previous == 0:
        return 0.0 if current == 0 else 100.0  # 100% increase if going from 0 to any value
    return ((current - previous) / previous) * 100.0
