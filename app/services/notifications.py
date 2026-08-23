from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import NotificationDelivery, Order


class MessageSender(Protocol):
    def send_message(self, telegram_user_id: int, text: str) -> None: ...


class NotificationService:
    def __init__(self, db: Session, sender: MessageSender | None = None) -> None:
        self.db = db
        self.sender = sender

    def notify(self, order: Order, notification_type: str, text: str) -> bool:
        recipient = str(order.user.telegram_user_id)
        delivery = self.db.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.order_id == order.id,
                NotificationDelivery.notification_type == notification_type,
                NotificationDelivery.channel == "telegram",
                NotificationDelivery.recipient == recipient,
            )
        )
        if delivery and delivery.status == "SENT":
            return False
        if delivery is None:
            delivery = NotificationDelivery(
                order_id=order.id,
                notification_type=notification_type,
                channel="telegram",
                recipient=recipient,
                status="PENDING",
            )
            self.db.add(delivery)
            try:
                self.db.flush()
            except IntegrityError:
                self.db.rollback()
                delivery = self.db.scalar(
                    select(NotificationDelivery).where(
                        NotificationDelivery.order_id == order.id,
                        NotificationDelivery.notification_type == notification_type,
                        NotificationDelivery.channel == "telegram",
                        NotificationDelivery.recipient == recipient,
                    )
                )
        if delivery is None or self.sender is None:
            self.db.commit()
            return False
        delivery.attempts += 1
        try:
            self.sender.send_message(order.user.telegram_user_id, text)
        except Exception as exc:  # Telegram failures must not change financial state.
            delivery.status = "FAILED"
            delivery.last_error = str(exc)[:1000]
            self.db.commit()
            return False
        delivery.status = "SENT"
        delivery.sent_at = datetime.now(UTC)
        self.db.commit()
        return True

