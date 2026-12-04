import structlog
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db.database import get_session
from app.models import DeviceAnalytics
from app.repositories.sqlalchemy_analytics_repository import SQLAlchemyAnalyticsRepository

router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)])
logger = structlog.get_logger(__name__)


def get_analytics_repository(
    session: Session = Depends(get_session, scope="function"),
) -> SQLAlchemyAnalyticsRepository:
    return SQLAlchemyAnalyticsRepository(session)


@router.get("/devices", response_model=DeviceAnalytics)
def device_analytics(
    repository: SQLAlchemyAnalyticsRepository = Depends(get_analytics_repository, scope="function"),
) -> DeviceAnalytics:
    analytics = repository.get_device_analytics()
    logger.info(
        "device_analytics_retrieved",
        total_devices=analytics.total_devices,
        total_alerts=analytics.total_alerts,
    )
    return analytics
