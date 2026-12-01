from sqlalchemy import Column, Integer, String, Numeric, Date, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base


class Vehicle(Base):
    """School bus / van fleet tracking."""
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    vehicle_number = Column(String(30), unique=True, nullable=False)
    vehicle_model = Column(String(60), nullable=True)  # e.g., Toyota Coaster 2022
    driver_name = Column(String(100), nullable=False)
    driver_phone = Column(String(30), nullable=False)
    capacity = Column(Integer, default=30)
    note = Column(String(200), nullable=True)

    branch = relationship("Branch")
    routes = relationship("TransportRoute", back_populates="vehicle")


class TransportRoute(Base):
    """Bus routes with monthly fare and stops."""
    __tablename__ = "transport_routes"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    route_title = Column(String(120), nullable=False)  # e.g., North Nazimabad to Campus
    start_point = Column(String(100), nullable=True)
    end_point = Column(String(100), nullable=True)
    fare = Column(Numeric(10, 2), nullable=False, default=0)

    branch = relationship("Branch")
    vehicle = relationship("Vehicle", back_populates="routes")
    student_allocations = relationship("StudentTransport", back_populates="route")


class StudentTransport(Base):
    """Assignment of a student to a transport route."""
    __tablename__ = "student_transport_allocations"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), unique=True, nullable=False)
    route_id = Column(Integer, ForeignKey("transport_routes.id"), nullable=False)
    pickup_point = Column(String(120), nullable=True)
    allocated_date = Column(Date, nullable=True)

    student = relationship("Student")
    route = relationship("TransportRoute", back_populates="student_allocations")
