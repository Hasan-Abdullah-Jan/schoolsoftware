from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.transport import Vehicle, TransportRoute, StudentTransport
from app.models.student import Student
from app.models.user import User
from app.schemas.transport import (
    VehicleCreate,
    VehicleOut,
    RouteCreate,
    RouteOut,
    AllocationCreate,
    AllocationOut,
)

router = APIRouter(prefix="/transport", tags=["transport"])

TRANSPORT_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in TRANSPORT_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage transport")


def _route_to_out(route: TransportRoute) -> RouteOut:
    return RouteOut(
        id=route.id,
        branch_id=route.branch_id,
        vehicle_id=route.vehicle_id,
        vehicle_number=route.vehicle.vehicle_number if route.vehicle else None,
        route_title=route.route_title,
        start_point=route.start_point,
        end_point=route.end_point,
        fare=route.fare,
    )


def _allocation_to_out(a: StudentTransport) -> AllocationOut:
    return AllocationOut(
        id=a.id,
        student_id=a.student_id,
        student_name=f"{a.student.first_name} {a.student.last_name or ''}".strip() if a.student else None,
        route_id=a.route_id,
        route_title=a.route.route_title if a.route else None,
        pickup_point=a.pickup_point,
        allocated_date=a.allocated_date,
    )


@router.get("/vehicles", response_model=list[VehicleOut])
def list_vehicles(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(Vehicle)
    if branch_id is not None:
        query = query.filter(Vehicle.branch_id == branch_id)
    return query.order_by(Vehicle.id.asc()).all()


@router.post("/vehicles", response_model=VehicleOut)
def create_vehicle(
    payload: VehicleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot add a vehicle outside your branch")

    existing = db.query(Vehicle).filter(Vehicle.vehicle_number == payload.vehicle_number.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Vehicle number already registered")

    vehicle = Vehicle(**{**payload.model_dump(), "vehicle_number": payload.vehicle_number.strip()})
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


@router.delete("/vehicles/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if branch_id is not None and vehicle.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    has_routes = db.query(TransportRoute).filter(TransportRoute.vehicle_id == vehicle_id).first()
    if has_routes:
        raise HTTPException(status_code=400, detail="Cannot delete a vehicle assigned to a route. Reassign routes first.")

    db.delete(vehicle)
    db.commit()
    return {"ok": True, "message": "Vehicle deleted successfully"}


@router.get("/routes", response_model=list[RouteOut])
def list_routes(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(TransportRoute)
    if branch_id is not None:
        query = query.filter(TransportRoute.branch_id == branch_id)
    return [_route_to_out(r) for r in query.order_by(TransportRoute.id.asc()).all()]


@router.post("/routes", response_model=RouteOut)
def create_route(
    payload: RouteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot add a route outside your branch")

    if payload.vehicle_id is not None:
        vehicle = db.query(Vehicle).filter(Vehicle.id == payload.vehicle_id).first()
        if not vehicle or vehicle.branch_id != payload.branch_id:
            raise HTTPException(status_code=400, detail="Vehicle not found in this branch")

    route = TransportRoute(**payload.model_dump())
    db.add(route)
    db.commit()
    db.refresh(route)
    return _route_to_out(route)


@router.delete("/routes/{route_id}")
def delete_route(
    route_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    route = db.query(TransportRoute).filter(TransportRoute.id == route_id).first()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    if branch_id is not None and route.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    has_allocations = db.query(StudentTransport).filter(StudentTransport.route_id == route_id).first()
    if has_allocations:
        raise HTTPException(status_code=400, detail="Cannot delete a route with students assigned. Reassign students first.")

    db.delete(route)
    db.commit()
    return {"ok": True, "message": "Route deleted successfully"}


@router.get("/allocations", response_model=list[AllocationOut])
def list_allocations(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(StudentTransport).join(TransportRoute)
    if branch_id is not None:
        query = query.filter(TransportRoute.branch_id == branch_id)
    return [_allocation_to_out(a) for a in query.all()]


@router.post("/allocations", response_model=AllocationOut)
def create_allocation(
    payload: AllocationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    route = db.query(TransportRoute).filter(TransportRoute.id == payload.route_id).first()
    if not route or route.branch_id != student.branch_id:
        raise HTTPException(status_code=400, detail="Route not found in this student's branch")

    existing = db.query(StudentTransport).filter(StudentTransport.student_id == payload.student_id).first()
    if existing:
        existing.route_id = payload.route_id
        existing.pickup_point = payload.pickup_point
        existing.allocated_date = payload.allocated_date
        db.commit()
        db.refresh(existing)
        return _allocation_to_out(existing)

    allocation = StudentTransport(**payload.model_dump())
    db.add(allocation)
    db.commit()
    db.refresh(allocation)
    return _allocation_to_out(allocation)


@router.delete("/allocations/{allocation_id}")
def delete_allocation(
    allocation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    allocation = db.query(StudentTransport).filter(StudentTransport.id == allocation_id).first()
    if not allocation:
        raise HTTPException(status_code=404, detail="Allocation not found")
    if branch_id is not None and allocation.route.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    db.delete(allocation)
    db.commit()
    return {"ok": True, "message": "Transport allocation removed"}
