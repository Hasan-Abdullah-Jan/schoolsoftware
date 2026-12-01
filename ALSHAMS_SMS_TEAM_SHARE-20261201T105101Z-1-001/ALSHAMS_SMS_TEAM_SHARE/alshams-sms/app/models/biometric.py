from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base


class BiometricDevice(Base):
    """
    Physical fingerprint/face-scan devices installed at each branch.
    Attendance rows reference device_id so you always know which
    physical machine logged an entry (useful for audits and for
    detecting a device that's gone offline via last_sync).

    Integration note: most biometric devices (ZKTeco, eSSL, etc.) expose
    either a local SDK/agent that pushes logs via HTTP, or support pulling
    logs over TCP (e.g. ZKTeco's pyzk library). The attendance router
    will need an endpoint like POST /attendance/device-log that a small
    on-site sync agent calls after pulling from the device.
    """
    __tablename__ = "biometric_devices"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    device_serial = Column(String(100), unique=True, nullable=False)
    location = Column(String(100))  # e.g. "Roza Campus - Main Gate"
    device_type = Column(String(30), default="fingerprint")  # fingerprint / face
    last_sync = Column(DateTime(timezone=True))

    branch = relationship("Branch")
