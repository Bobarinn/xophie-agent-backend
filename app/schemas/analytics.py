"""Analytics schemas."""
from pydantic import BaseModel
from datetime import datetime, date
from typing import Optional
from uuid import UUID


class MetricValue(BaseModel):
    """Metric value with percent change."""
    value: float | int
    percent_change: float  # Positive for increase, negative for decrease


class DashboardMetrics(BaseModel):
    """Dashboard metrics schema."""
    number_of_calls: MetricValue
    number_of_appointments: MetricValue
    average_call_duration: MetricValue  # In seconds


class AppointmentSummary(BaseModel):
    """Summary of an appointment for latest appointments list."""
    appointment_id: UUID
    location_id: UUID
    patient_name: str
    provider_name: str
    appointment_date: date
    appointment_time: str  # ISO time string
    status: str
    created_at: datetime


class DashboardResponse(BaseModel):
    """Dashboard analytics response schema."""
    metrics: DashboardMetrics
    latest_appointments: list[AppointmentSummary]  # Latest 5 active appointments


class LocationMetrics(BaseModel):
    """Per-location analytics metrics."""
    location_id: UUID
    location_name: str
    metrics: DashboardMetrics


class OrganizationAnalyticsResponse(BaseModel):
    """Organization-wide analytics response schema."""
    metrics: DashboardMetrics
    locations: list[LocationMetrics]
    period: str

