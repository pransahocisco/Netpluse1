from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import AlertRow, DeviceRow
from app.models import DeviceAlertCount, DeviceAnalytics, DeviceTypeAnalytics, LatestDeviceAlert


def analytics_queries() -> dict[str, Select]:
    online = func.count(case((DeviceRow.status == "online", 1))).label("online_count")
    offline = func.count(case((DeviceRow.status == "offline", 1))).label("offline_count")
    alert_count = func.count(AlertRow.id).label("alert_count")
    device_alert_columns = (
        DeviceRow.device_id,
        DeviceRow.name.label("device_name"),
        alert_count,
    )
    newer = aliased(AlertRow)
    newer_alert_exists = (
        select(newer.id)
        .where(
            and_(
                newer.device_id == AlertRow.device_id,
                or_(
                    newer.timestamp > AlertRow.timestamp,
                    and_(newer.timestamp == AlertRow.timestamp, newer.id > AlertRow.id),
                ),
            )
        )
        .correlate(AlertRow)
        .exists()
    )
    return {
        "device_totals": select(
            func.count(DeviceRow.device_id).label("total_devices"), online, offline
        ),
        "devices_by_type": select(
            DeviceRow.device_type,
            func.count(DeviceRow.device_id).label("total_devices"),
            online,
            offline,
        ).group_by(DeviceRow.device_type).order_by(DeviceRow.device_type),
        "total_alerts": select(func.count(AlertRow.id)),
        "alerts_per_device": select(*device_alert_columns)
        .outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
        .group_by(DeviceRow.device_id, DeviceRow.name)
        .order_by(DeviceRow.device_id),
        "repeated_alert_devices": select(*device_alert_columns)
        .join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
        .group_by(DeviceRow.device_id, DeviceRow.name)
        .having(func.count(AlertRow.id) > 1)
        .order_by(alert_count.desc(), DeviceRow.device_id),
        "latest_alerts": select(
            AlertRow.id.label("alert_id"),
            AlertRow.device_id,
            DeviceRow.name.label("device_name"),
            AlertRow.message,
            AlertRow.timestamp,
        )
        .join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
        .where(~newer_alert_exists)
        .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc()),
    }


class SQLAlchemyAnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_device_analytics(self) -> DeviceAnalytics:
        queries = analytics_queries()
        totals = self._session.execute(queries["device_totals"]).mappings().one()
        repeated = [
            DeviceAlertCount.model_validate(row)
            for row in self._session.execute(queries["repeated_alert_devices"]).mappings()
        ]
        return DeviceAnalytics(
            **totals,
            devices_by_type=[
                DeviceTypeAnalytics.model_validate(row)
                for row in self._session.execute(queries["devices_by_type"]).mappings()
            ],
            total_alerts=self._session.execute(queries["total_alerts"]).scalar_one(),
            alerts_per_device=[
                DeviceAlertCount.model_validate(row)
                for row in self._session.execute(queries["alerts_per_device"]).mappings()
            ],
            repeated_alert_device_count=len(repeated),
            repeated_alert_devices=repeated,
            latest_alerts=[
                LatestDeviceAlert.model_validate(row)
                for row in self._session.execute(queries["latest_alerts"]).mappings()
            ],
        )
