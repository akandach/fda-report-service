"""
Pydantic schemas for API request/response models
"""

from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, ConfigDict


# ============================================================================
# Base Schemas
# ============================================================================

class MessageResponse(BaseModel):
    """Generic message response"""
    message: str
    detail: Optional[str] = None


class PaginationParams(BaseModel):
    """Pagination parameters"""
    page: int = Field(default=1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(default=100, ge=1, le=1000, description="Items per page")


# ============================================================================
# Device Events Schemas
# ============================================================================

class DeviceEventQuery(BaseModel):
    """Query parameters for device events"""
    event_type: Optional[str] = Field(None, description="Event type: Injury, Malfunction, Death, Other")
    date_received_start: Optional[str] = Field(None, description="Start date (YYYYMMDD)")
    date_received_end: Optional[str] = Field(None, description="End date (YYYYMMDD)")
    event_location: Optional[str] = Field(None, description="Event location")
    manufacturer_name: Optional[str] = Field(None, description="Manufacturer name (partial match)")
    device_name: Optional[str] = Field(None, description="Device name (partial match)")
    report_number: Optional[str] = Field(None, description="Specific report number")
    limit: int = Field(default=100, ge=1, le=10000, description="Maximum results")
    offset: int = Field(default=0, ge=0, description="Results offset")


class DeviceEventSummary(BaseModel):
    """Summary of a device event"""
    model_config = ConfigDict(from_attributes=True)
    
    report_number: Optional[str]
    date_received: Optional[str]
    event_type: Optional[str]
    event_location: Optional[str]
    manufacturer_name: Optional[str] = None
    device_name: Optional[str] = None
    device_problem: Optional[str] = None


class DeviceEventsResponse(BaseModel):
    """Response with device events"""
    total: int
    page: int
    page_size: int
    results: List[Dict[str, Any]]


class DeviceEventStats(BaseModel):
    """Device event statistics"""
    total_reports: int
    event_types: Dict[str, int]
    top_manufacturers: List[Dict[str, Any]]
    top_locations: List[Dict[str, Any]]
    recent_reports: List[Dict[str, Any]]
    date_range: Dict[str, Optional[str]]


# ============================================================================
# Analytics / FAERS Schemas
# ============================================================================

class DrugEventQuery(BaseModel):
    """Query for drug-event signal detection"""
    medicinal_product: str = Field(..., description="Drug/medicinal product name")
    case_sensitive: bool = Field(default=False, description="Case-sensitive search")
    limit: int = Field(default=100, ge=1, le=10000)


class ReactionQuery(BaseModel):
    """Query for specific reactions"""
    medicinal_product: str = Field(..., description="Drug name")
    reaction_term: Optional[str] = Field(None, description="Specific reaction/event term")
    limit: int = Field(default=100, ge=1, le=10000)


class SignalDetectionQuery(BaseModel):
    """Advanced signal detection query"""
    medicinal_product: str = Field(..., description="Drug name")
    min_report_count: int = Field(default=3, ge=1, description="Minimum report count threshold")
    sort_by: Literal["count", "reaction"] = Field(default="count", description="Sort results by")
    limit: int = Field(default=100, ge=1, le=1000)


class DrugReportCount(BaseModel):
    """Drug report count response"""
    medicinal_product: str
    total_reports: int
    unique_safety_reports: int


class ReactionSignal(BaseModel):
    """Reaction signal for a drug"""
    reaction_term: str
    report_count: int
    percentage: float


class SignalDetectionResponse(BaseModel):
    """Signal detection analysis response"""
    medicinal_product: str
    total_reports: int
    unique_reactions: int
    signals: List[ReactionSignal]
    analysis_timestamp: datetime


class DrugReactionDetail(BaseModel):
    """Detailed drug-reaction information"""
    safety_report_id: str
    medicinal_product: str
    reaction_term: str
    serious: Optional[str] = None
    outcome: Optional[str] = None
    report_date: Optional[str] = None


class DrugReactionsResponse(BaseModel):
    """Response with drug-reaction details"""
    total: int
    medicinal_product: str
    reaction_term: Optional[str]
    results: List[DrugReactionDetail]


# ============================================================================
# Export Schemas
# ============================================================================

class ExportFormat(str):
    """Supported export formats"""
    CSV = "csv"
    JSON = "json"
    PARQUET = "parquet"


class ExportRequest(BaseModel):
    """Export data request"""
    query: str = Field(..., description="SQL query to execute")
    format: Literal["csv", "json", "parquet"] = Field(default="csv", description="Export format")
    filename: Optional[str] = Field(None, description="Output filename (auto-generated if not provided)")


# ============================================================================
# Health Check Schemas
# ============================================================================

class HealthStatus(BaseModel):
    """Health check response"""
    status: str
    database_connected: bool
    database_path: Optional[str] = None
    total_tables: int
    config_loaded: bool
    version: str = "1.0.0"
    timestamp: datetime


class TableInfo(BaseModel):
    """Table information"""
    name: str
    row_count: int
    columns: int
    size_mb: Optional[float] = None
