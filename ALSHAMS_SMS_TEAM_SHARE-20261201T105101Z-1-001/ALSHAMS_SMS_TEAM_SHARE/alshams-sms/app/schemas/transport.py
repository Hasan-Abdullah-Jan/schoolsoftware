from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class VehicleCreate(BaseModel):
    branch_id: int = 1
    vehicle_number: str
    vehicle_model: str | None = None
    driver_name: str
    driver_phone: str
    capacity: int = 30
    note: str | None = None


class VehicleOut(BaseModel):
    id: int
    branch_id: int
    vehicle_number: str
    vehicle_model: str | None = None
    driver_name: str
    driver_phone: str
    capacity: int
    note: str | None = None

    class Config:
        from_attributes = True


class RouteCreate(BaseModel):
    branch_id: int = 1
    vehicle_id: int | None = None
    route_title: str
    start_point: str | None = None
    end_point: str | None = None
    fare: Decimal = Decimal("0.00")


class RouteOut(BaseModel):
    id: int
    branch_id: int
    vehicle_id: int | None = None
    vehicle_number: str | None = None
    route_title: str
    start_point: str | None = None
    end_point: str | None = None
    fare: Decimal

    class Config:
        from_attributes = True


class AllocationCreate(BaseModel):
    student_id: int
    route_id: int
    pickup_point: str | None = None
    allocated_date: date | None = None


class AllocationOut(BaseModel):
    id: int
    student_id: int
    student_name: str | None = None
    route_id: int
    route_title: str | None = None
    pickup_point: str | None = None
    allocated_date: date | None = None

    class Config:
        from_attributes = True
