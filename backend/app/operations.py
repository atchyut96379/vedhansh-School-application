from base64 import b64encode
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from zoneinfo import ZoneInfo
from hmac import compare_digest, new as hmac_new
import json
import os
from typing import Annotated, Literal
from urllib.request import Request as UrlRequest, urlopen
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session, undefer

from app.core.database import get_db
from app.models import (
    Account, AdmissionApplication, AppNotification, AttendanceCorrection, CertificateRequest, CommunicationWindow, DailyAttendance, DemoStudentLogin, EmployeeProfile, Enrollment, EnrollmentHistory, ExamMark, FeatureFlag, GalleryAlbum, GalleryImage,
    FeeAdjustment, FeeCharge, FeePayment, GuardianStudent, HealthProfile, HomeworkSubmission, HostelRoom, HostelStay, InfirmaryVisit, Institution, InventoryItem, InventoryMovement, LibraryBook, LibraryLoan, Membership, OtherCharge, OutboundMessage, PaymentOrder, PaymentWebhook, PayrollSlip, PeriodAttendance, ReportCard,
    OtherPayment, PhotoConsent, SchoolClass, Section, Student, TeacherSection, TransportAllocation, TransportRoute,
    TransportStop, Vehicle, VehiclePing, VisitorEntry, WallMessage,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=32, pattern=r"^[0-9+ ]+$")]
MoneyText = Annotated[str, StringConstraints(pattern=r"^(?:0|[1-9]\d{0,7})(?:\.\d{1,2})?$")]


def register_operations(app, *, Auth, save, lock_school, portal_students, rupees_to_paise, paise_text, decode_document, hasher):
    DB = Annotated[Session, Depends(get_db)]

    def require_admin(auth) -> UUID:
        if auth[3].role != "school_admin":
            raise HTTPException(403, "School administrator access required")
        return auth[2].id

    def require_platform(auth):
        if auth[3].role != "platform_admin":
            raise HTTPException(403, "Platform administrator access required")

    def school_student(db: Session, auth, student_id: UUID) -> Student:
        role = auth[3].role
        if role == "school_admin":
            student = db.scalar(select(Student).where(Student.id == student_id, Student.institution_id == auth[2].id))
        elif role in {"guardian", "demo_student"}:
            linked = db.execute(portal_students(auth).where(Student.id == student_id)).one_or_none()
            student = db.get(Student, student_id) if linked is not None else None
            if student is not None and student.institution_id != auth[2].id:
                student = None
        else:
            raise HTTPException(403, "This record is limited to the family or school administrator")
        if student is None:
            raise HTTPException(404, "Student not found")
        return student

    def student_class(db: Session, student: Student):
        return db.scalar(
            select(Section.class_id).join(Enrollment, Enrollment.section_id == Section.id)
            .where(Enrollment.student_id == student.id, Section.institution_id == student.institution_id)
        )

    def notify(db: Session, institution: UUID, account_id: UUID, title: str, body: str):
        db.add(AppNotification(
            institution_id=institution, account_id=account_id, title=title[:160], body=body[:500],
            created_at=datetime.now(timezone.utc),
        ))

    def adjustment_total(db: Session, institution: UUID, kind: str, student_id: UUID | None = None) -> int:
        query = select(func.coalesce(func.sum(FeeAdjustment.amount_paise), 0)).where(
            FeeAdjustment.institution_id == institution, FeeAdjustment.kind == kind,
        )
        if student_id is not None:
            query = query.where(FeeAdjustment.student_id == student_id)
        return int(db.scalar(query) or 0)

    def coordinate_text(value: int) -> str:
        sign = "-" if value < 0 else ""
        whole, fraction = divmod(abs(value), 1_000_000)
        text = f"{sign}{whole}.{fraction:06d}".rstrip("0").rstrip(".")
        return "0" if text in {"", "-"} else text

    def location_payload(db: Session, vehicle_id: UUID):
        ping = db.scalar(select(VehiclePing).where(VehiclePing.vehicle_id == vehicle_id).order_by(VehiclePing.recorded_at.desc(), VehiclePing.id.desc()))
        if ping is None:
            return None
        return {"latitude": coordinate_text(ping.latitude_micro), "longitude": coordinate_text(ping.longitude_micro), "recorded_at": ping.recorded_at}

    def messaging_open(db: Session, institution: UUID) -> bool:
        window = db.get(CommunicationWindow, institution)
        if window is None:
            return True
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        minute = now.hour * 60 + now.minute
        if window.start_minute <= window.end_minute:
            return window.start_minute <= minute <= window.end_minute
        return minute >= window.start_minute or minute <= window.end_minute

    def microdegrees(text: str, limit: int) -> int:
        try:
            value = int((Decimal(text) * Decimal(1_000_000)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        except Exception as error:
            raise HTTPException(422, "Enter a decimal coordinate") from error
        if abs(value) > limit:
            raise HTTPException(422, "That coordinate is outside the valid range")
        return value

    class InstitutionInput(BaseModel):
        name: Name
        admin_name: Name
        admin_email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
        admin_password: Annotated[str, StringConstraints(min_length=12, max_length=256)]

    class InstitutionUpdate(BaseModel):
        institution_id: UUID
        active: bool

    @app.get("/api/v1/platform/institutions")
    def platform_institutions(db: DB, auth: Auth):
        require_platform(auth)
        rows = db.execute(
            select(Institution.id, Institution.name, Institution.active, func.count(Student.id))
            .outerjoin(Student, Student.institution_id == Institution.id)
            .group_by(Institution.id, Institution.name, Institution.active)
            .order_by(Institution.name, Institution.id)
        )
        return [{"id": row[0], "name": row[1], "active": row[2], "student_count": row[3]} for row in rows]

    @app.post("/api/v1/platform/institutions", status_code=201)
    def create_institution(body: InstitutionInput, db: DB, auth: Auth):
        require_platform(auth)
        school = Institution(name=body.name, active=True)
        db.add(school)
        db.flush()
        email = body.admin_email.lower()
        account = db.scalar(select(Account).where(Account.email == email))
        if account is None:
            account = Account(name=body.admin_name, email=email, password_hash=hasher.hash(body.admin_password), active=True)
            db.add(account)
            db.flush()
        elif db.get(Membership, (account.id, school.id)):
            raise HTTPException(409, "That administrator already belongs to this school")
        db.add(Membership(account_id=account.id, institution_id=school.id, role="school_admin"))
        save(db)
        return {"id": school.id, "name": school.name}

    @app.put("/api/v1/platform/institutions", status_code=204)
    def update_institution(body: InstitutionUpdate, db: DB, auth: Auth):
        require_platform(auth)
        school = db.get(Institution, body.institution_id)
        if school is None:
            raise HTTPException(404, "School not found")
        school.active = body.active
        save(db)

    class VehicleInput(BaseModel):
        number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
        capacity: Annotated[int, Field(ge=1, le=80)]
        driver_name: Name
        driver_contact: Phone

    class RouteInput(BaseModel):
        vehicle_id: UUID
        name: Name

    class StopInput(BaseModel):
        route_id: UUID
        name: Name
        pickup_minute: Annotated[int, Field(ge=0, le=1439)]
        drop_minute: Annotated[int, Field(ge=0, le=1439)]

    class AllocationInput(BaseModel):
        student_id: UUID
        transport_type: Literal["School", "Own", "Private"]
        stop_id: UUID | None = None

    @app.get("/api/v1/transport")
    def transport_setup(db: DB, auth: Auth, student_id: UUID | None = None):
        institution = auth[2].id
        if student_id is not None:
            student = school_student(db, auth, student_id)
            allocation = db.get(TransportAllocation, student.id)
            if allocation is None or allocation.institution_id != institution:
                return {"transport_type": None, "stop": None, "vehicle": None}
            stop = db.get(TransportStop, allocation.stop_id) if allocation.stop_id else None
            route = db.get(TransportRoute, stop.route_id) if stop else None
            vehicle = db.get(Vehicle, route.vehicle_id) if route else None
            return {
                "transport_type": allocation.transport_type,
                "stop": None if stop is None else {
                    "name": stop.name, "pickup_minute": stop.pickup_minute, "drop_minute": stop.drop_minute,
                    "route": route.name if route else "",
                },
                "vehicle": None if vehicle is None or allocation.transport_type != "School" else {
                    "number": vehicle.number, "driver_name": vehicle.driver_name, "driver_contact": vehicle.driver_contact,
                    "location": location_payload(db, vehicle.id),
                },
            }
        if auth[3].role != "school_admin":
            raise HTTPException(403, "School administrator access required")
        vehicles = list(db.scalars(select(Vehicle).where(Vehicle.institution_id == institution).order_by(Vehicle.number)))
        routes = list(db.scalars(select(TransportRoute).where(TransportRoute.institution_id == institution).order_by(TransportRoute.name)))
        stops = list(db.scalars(select(TransportStop).join(TransportRoute, TransportRoute.id == TransportStop.route_id)
                                .where(TransportRoute.institution_id == institution).order_by(TransportStop.name)))
        return {
            "vehicles": [{"id": item.id, "number": item.number, "capacity": item.capacity, "driver_name": item.driver_name, "driver_contact": item.driver_contact, "location": location_payload(db, item.id)} for item in vehicles],
            "routes": [{"id": item.id, "name": item.name, "vehicle_id": item.vehicle_id} for item in routes],
            "stops": [{"id": item.id, "route_id": item.route_id, "name": item.name, "pickup_minute": item.pickup_minute, "drop_minute": item.drop_minute} for item in stops],
        }

    @app.post("/api/v1/vehicles", status_code=201)
    def add_vehicle(body: VehicleInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = Vehicle(institution_id=institution, number=body.number, capacity=body.capacity, driver_name=body.driver_name, driver_contact=body.driver_contact)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/transport-routes", status_code=201)
    def add_route(body: RouteInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        vehicle = db.get(Vehicle, body.vehicle_id)
        if vehicle is None or vehicle.institution_id != institution:
            raise HTTPException(404, "Vehicle not found")
        item = TransportRoute(institution_id=institution, vehicle_id=vehicle.id, name=body.name)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/transport-stops", status_code=201)
    def add_stop(body: StopInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        route = db.get(TransportRoute, body.route_id)
        if route is None or route.institution_id != institution:
            raise HTTPException(404, "Route not found")
        item = TransportStop(route_id=route.id, name=body.name, pickup_minute=body.pickup_minute, drop_minute=body.drop_minute)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.put("/api/v1/transport-allocation", status_code=204)
    def allocate_transport(body: AllocationInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        student = school_student(db, auth, body.student_id)
        stop = None
        if body.transport_type == "School":
            if body.stop_id is None:
                raise HTTPException(422, "Choose a pickup stop for school transport")
            stop = db.get(TransportStop, body.stop_id)
            route = db.get(TransportRoute, stop.route_id) if stop else None
            if route is None or route.institution_id != institution:
                raise HTTPException(404, "Pickup stop not found")
        elif body.stop_id is not None:
            raise HTTPException(422, "Own and private transport do not use a school stop")
        allocation = db.get(TransportAllocation, student.id)
        if allocation is None:
            allocation = TransportAllocation(student_id=student.id, institution_id=institution)
            db.add(allocation)
        allocation.transport_type = body.transport_type
        allocation.stop_id = None if stop is None else stop.id
        guardians = db.scalars(select(GuardianStudent.account_id).where(
            GuardianStudent.student_id == student.id, GuardianStudent.institution_id == institution,
        ))
        for account_id in guardians:
            notify(db, institution, account_id, "Transport updated", f"{student.name}'s transport assignment was updated.")
        save(db)

    class BookInput(BaseModel):
        title: Name
        author: Name
        isbn: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = ""
        category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
        copies: Annotated[int, Field(ge=1, le=500)]
        shelf: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""

    class LoanInput(BaseModel):
        book_id: UUID
        student_id: UUID
        due_on: date

    class LoanAction(BaseModel):
        loan_id: UUID
        action: Literal["return", "renew"]
        due_on: date | None = None

    @app.get("/api/v1/library")
    def library(db: DB, auth: Auth, student_id: UUID | None = None):
        institution = auth[2].id
        if auth[3].role not in {"school_admin", "guardian", "demo_student"}:
            raise HTTPException(403, "Library access required")
        books = list(db.scalars(select(LibraryBook).where(LibraryBook.institution_id == institution).order_by(LibraryBook.title, LibraryBook.id)))
        loans = []
        if student_id is not None:
            student = school_student(db, auth, student_id)
            loans = list(db.execute(
                select(LibraryLoan, LibraryBook.title).join(LibraryBook, LibraryBook.id == LibraryLoan.book_id)
                .where(LibraryLoan.institution_id == institution, LibraryLoan.student_id == student.id)
                .order_by(LibraryLoan.issued_on.desc(), LibraryLoan.id)
            ))
        return {
            "books": [{"id": item.id, "title": item.title, "author": item.author, "isbn": item.isbn, "category": item.category, "copies": item.copies, "available": item.available, "shelf": item.shelf} for item in books],
            "loans": [{"id": loan.id, "book_id": loan.book_id, "title": title, "issued_on": loan.issued_on, "due_on": loan.due_on, "returned_on": loan.returned_on} for loan, title in loans],
        }

    @app.post("/api/v1/library-books", status_code=201)
    def add_book(body: BookInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = LibraryBook(institution_id=institution, title=body.title, author=body.author, isbn=body.isbn, category=body.category, copies=body.copies, available=body.copies, shelf=body.shelf)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/library-loans", status_code=201)
    def issue_book(body: LoanInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        student = school_student(db, auth, body.student_id)
        book = db.scalar(select(LibraryBook).where(LibraryBook.id == body.book_id, LibraryBook.institution_id == institution).with_for_update())
        if book is None:
            raise HTTPException(404, "Book not found")
        if book.available < 1:
            raise HTTPException(409, "No copies are available")
        if body.due_on < date.today():
            raise HTTPException(422, "The due date must be today or later")
        open_loan = db.scalar(select(LibraryLoan).where(
            LibraryLoan.book_id == book.id, LibraryLoan.student_id == student.id, LibraryLoan.returned_on.is_(None),
        ))
        if open_loan is not None:
            raise HTTPException(409, "This student already has this book")
        book.available -= 1
        loan = LibraryLoan(institution_id=institution, book_id=book.id, student_id=student.id, issued_on=date.today(), due_on=body.due_on)
        db.add(loan)
        save(db)
        return {"id": loan.id}

    @app.put("/api/v1/library-loans", status_code=204)
    def update_loan(body: LoanAction, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        loan = db.scalar(select(LibraryLoan).where(LibraryLoan.id == body.loan_id, LibraryLoan.institution_id == institution).with_for_update())
        if loan is None:
            raise HTTPException(404, "Loan not found")
        book = db.scalar(select(LibraryBook).where(LibraryBook.id == loan.book_id).with_for_update())
        if loan.returned_on is not None:
            raise HTTPException(409, "This book has already been returned")
        if body.action == "return":
            loan.returned_on = date.today()
            book.available += 1
        else:
            if body.due_on is None or body.due_on <= loan.due_on:
                raise HTTPException(422, "Choose a later due date")
            loan.due_on = body.due_on
        save(db)

    class AlbumInput(BaseModel):
        title: Name
        description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
        class_id: UUID | None = None
        requires_consent: bool = True
        published: bool = False

    class AlbumImageInput(BaseModel):
        album_id: UUID
        filename: Name
        image_data: Annotated[str, StringConstraints(min_length=1, max_length=4 * ((2 * 1024 * 1024 + 2) // 3))]

    class ConsentInput(BaseModel):
        student_id: UUID
        granted: bool

    def visible_album(db: Session, auth, album: GalleryAlbum, student: Student | None):
        if album.institution_id != auth[2].id:
            return False
        if auth[3].role == "school_admin":
            return True
        if not album.published or student is None:
            return False
        class_id = student_class(db, student)
        if album.class_id is not None and album.class_id != class_id:
            return False
        if album.requires_consent and db.get(PhotoConsent, student.id) is None:
            return False
        return True

    @app.get("/api/v1/gallery")
    def gallery(db: DB, auth: Auth, student_id: UUID | None = None):
        institution = auth[2].id
        student = school_student(db, auth, student_id) if student_id is not None else None
        if student is None and auth[3].role != "school_admin":
            raise HTTPException(403, "School administrator access required")
        albums = list(db.scalars(select(GalleryAlbum).where(GalleryAlbum.institution_id == institution).order_by(GalleryAlbum.created_at.desc(), GalleryAlbum.id)))
        visible = [item for item in albums if visible_album(db, auth, item, student)]
        images = db.execute(select(GalleryImage.id, GalleryImage.album_id, GalleryImage.filename).where(GalleryImage.album_id.in_([item.id for item in visible] or [UUID(int=0)])))
        grouped: dict = {}
        for image_id, album_id, filename in images:
            grouped.setdefault(album_id, []).append({"id": image_id, "filename": filename})
        return [{"id": item.id, "title": item.title, "description": item.description, "class_id": item.class_id, "requires_consent": item.requires_consent, "published": item.published, "images": grouped.get(item.id, [])} for item in visible]

    @app.post("/api/v1/gallery-albums", status_code=201)
    def add_album(body: AlbumInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        if body.class_id is not None and db.scalar(select(SchoolClass).where(SchoolClass.id == body.class_id, SchoolClass.institution_id == institution)) is None:
            raise HTTPException(404, "Class not found")
        item = GalleryAlbum(institution_id=institution, class_id=body.class_id, title=body.title, description=body.description, requires_consent=body.requires_consent, published=body.published, created_at=datetime.now(timezone.utc))
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/gallery-images", status_code=201)
    def add_gallery_image(body: AlbumImageInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        album = db.get(GalleryAlbum, body.album_id)
        if album is None or album.institution_id != institution:
            raise HTTPException(404, "Album not found")
        count = db.scalar(select(func.count()).select_from(GalleryImage).where(GalleryImage.album_id == album.id))
        if count >= 12:
            raise HTTPException(409, "This album already has 12 photographs")
        contents, media_type = decode_document(body.image_data)
        if media_type not in {"image/png", "image/jpeg"}:
            raise HTTPException(422, "Choose a PNG or JPEG photograph")
        image = GalleryImage(album_id=album.id, filename=body.filename, media_type=media_type, content=contents)
        db.add(image)
        save(db)
        return {"id": image.id}

    @app.get("/api/v1/gallery-image")
    def gallery_image(image_id: UUID, db: DB, auth: Auth, student_id: UUID | None = None):
        image = db.scalar(select(GalleryImage).where(GalleryImage.id == image_id).options(undefer(GalleryImage.content)))
        album = db.get(GalleryAlbum, image.album_id) if image else None
        student = school_student(db, auth, student_id) if student_id is not None else None
        if album is None or not visible_album(db, auth, album, student):
            raise HTTPException(404, "Photograph not found")
        return Response(content=image.content, media_type=image.media_type, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @app.put("/api/v1/photo-consent", status_code=204)
    def photo_consent(body: ConsentInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        student = school_student(db, auth, body.student_id)
        existing = db.get(PhotoConsent, student.id)
        if body.granted and existing is None:
            db.add(PhotoConsent(student_id=student.id, institution_id=institution, granted_by=auth[1].id, granted_at=datetime.now(timezone.utc)))
        elif not body.granted and existing is not None:
            db.delete(existing)
        save(db)

    class HealthInput(BaseModel):
        student_id: UUID
        blood_group: Annotated[str, StringConstraints(strip_whitespace=True, max_length=8)] = ""
        allergies: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
        conditions: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
        emergency_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
        emergency_phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = ""

    class VisitInput(BaseModel):
        student_id: UUID
        visited_on: date
        notes: Note

    @app.get("/api/v1/health")
    def health_record(student_id: UUID, db: DB, auth: Auth):
        student = school_student(db, auth, student_id)
        profile = db.get(HealthProfile, student.id)
        visits = list(db.scalars(select(InfirmaryVisit).where(InfirmaryVisit.institution_id == auth[2].id, InfirmaryVisit.student_id == student.id).order_by(InfirmaryVisit.visited_on.desc(), InfirmaryVisit.id)))
        return {
            "blood_group": "" if profile is None else profile.blood_group,
            "allergies": "" if profile is None else profile.allergies,
            "conditions": "" if profile is None else profile.conditions,
            "emergency_name": "" if profile is None else profile.emergency_name,
            "emergency_phone": "" if profile is None else profile.emergency_phone,
            "visits": [{"id": item.id, "visited_on": item.visited_on, "notes": item.notes} for item in visits],
        }

    @app.put("/api/v1/health", status_code=204)
    def save_health(body: HealthInput, db: DB, auth: Auth):
        require_admin(auth)
        student = school_student(db, auth, body.student_id)
        profile = db.get(HealthProfile, student.id)
        if profile is None:
            profile = HealthProfile(student_id=student.id, institution_id=auth[2].id)
            db.add(profile)
        profile.blood_group = body.blood_group
        profile.allergies = body.allergies
        profile.conditions = body.conditions
        profile.emergency_name = body.emergency_name
        profile.emergency_phone = body.emergency_phone
        save(db)

    @app.post("/api/v1/infirmary-visits", status_code=201)
    def add_visit(body: VisitInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        student = school_student(db, auth, body.student_id)
        visit = InfirmaryVisit(institution_id=institution, student_id=student.id, visited_on=body.visited_on, notes=body.notes, recorded_by=auth[1].id)
        db.add(visit)
        for account_id in db.scalars(select(GuardianStudent.account_id).where(GuardianStudent.student_id == student.id, GuardianStudent.institution_id == institution)):
            notify(db, institution, account_id, "Infirmary visit", f"The school recorded a health visit for {student.name}.")
        save(db)
        return {"id": visit.id}

    class OtherChargeInput(BaseModel):
        title: Name
        subtype: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
        amount: MoneyText
        tax: MoneyText = "0"

    class OtherPaymentInput(BaseModel):
        student_id: UUID
        charge_id: UUID

    @app.get("/api/v1/other-payments")
    def other_payments(student_id: UUID, db: DB, auth: Auth):
        student = school_student(db, auth, student_id)
        charges = list(db.scalars(select(OtherCharge).where(OtherCharge.institution_id == auth[2].id, OtherCharge.active.is_(True)).order_by(OtherCharge.title)))
        paid = {item.charge_id: item for item in db.scalars(select(OtherPayment).where(OtherPayment.institution_id == auth[2].id, OtherPayment.student_id == student.id))}
        return [{
            "id": item.id, "title": item.title, "subtype": item.subtype,
            "amount": paise_text(item.amount_paise), "tax": paise_text(item.tax_paise),
            "total": paise_text(item.amount_paise + item.tax_paise),
            "receipt_number": None if item.id not in paid else f"OTH-{paid[item.id].receipt_number:04d}",
        } for item in charges]

    @app.post("/api/v1/other-charges", status_code=201)
    def add_other_charge(body: OtherChargeInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        tax = rupees_to_paise(body.tax) if body.tax != "0" else 0
        if body.tax == "0":
            tax = 0
        else:
            tax = rupees_to_paise(body.tax)
        item = OtherCharge(institution_id=institution, title=body.title, subtype=body.subtype, amount_paise=rupees_to_paise(body.amount), tax_paise=tax, active=True)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/other-payments", status_code=201)
    def pay_other_charge(body: OtherPaymentInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        student = school_student(db, auth, body.student_id)
        charge = db.scalar(select(OtherCharge).where(OtherCharge.id == body.charge_id, OtherCharge.institution_id == institution, OtherCharge.active.is_(True)))
        if charge is None:
            raise HTTPException(404, "Payable item not found")
        if db.scalar(select(OtherPayment).where(OtherPayment.student_id == student.id, OtherPayment.charge_id == charge.id)) is not None:
            raise HTTPException(409, "This item has already been paid")
        receipt = int(db.scalar(select(func.max(OtherPayment.receipt_number)).where(OtherPayment.institution_id == institution)) or 0) + 1
        item = OtherPayment(institution_id=institution, student_id=student.id, charge_id=charge.id, amount_paise=charge.amount_paise + charge.tax_paise, receipt_number=receipt, recorded_by=auth[1].id, created_at=datetime.now(timezone.utc))
        db.add(item)
        for account_id in db.scalars(select(GuardianStudent.account_id).where(GuardianStudent.student_id == student.id, GuardianStudent.institution_id == institution)):
            notify(db, institution, account_id, "Payment recorded", f"The school recorded {charge.title} for {student.name}.")
        save(db)
        return {"receipt_number": f"OTH-{receipt:04d}", "total": paise_text(item.amount_paise)}

    class NoticeInput(BaseModel):
        title: Name
        body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
        role: Literal["guardian", "teacher", "school_admin", "all"]

    @app.get("/api/v1/notifications")
    def notifications(db: DB, auth: Auth):
        rows = list(db.scalars(select(AppNotification).where(
            AppNotification.institution_id == auth[2].id, AppNotification.account_id == auth[1].id,
        ).order_by(AppNotification.created_at.desc(), AppNotification.id).limit(100)))
        return [{"id": item.id, "title": item.title, "body": item.body, "created_at": item.created_at, "read": item.read_at is not None} for item in rows]

    @app.post("/api/v1/notifications", status_code=201)
    def send_notification(body: NoticeInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        query = select(Membership.account_id).where(Membership.institution_id == institution)
        if body.role != "all":
            query = query.where(Membership.role == body.role)
        accounts = list(db.scalars(query))
        if not accounts:
            raise HTTPException(422, "No accounts match this audience")
        now = datetime.now(timezone.utc)
        for account_id in accounts:
            db.add(AppNotification(institution_id=institution, account_id=account_id, title=body.title, body=body.body, created_at=now))
        save(db)
        return {"delivered": len(accounts)}

    @app.put("/api/v1/notifications", status_code=204)
    def read_notifications(db: DB, auth: Auth, notification_id: UUID | None = None):
        query = update(AppNotification).where(
            AppNotification.institution_id == auth[2].id, AppNotification.account_id == auth[1].id, AppNotification.read_at.is_(None),
        )
        if notification_id is not None:
            query = query.where(AppNotification.id == notification_id)
        db.execute(query.values(read_at=datetime.now(timezone.utc)))
        save(db)

    def assigned_teacher(db: Session, institution: UUID, student: Student, teacher_id: UUID) -> bool:
        section_id = db.scalar(select(Enrollment.section_id).where(Enrollment.student_id == student.id))
        if section_id is None:
            return False
        return db.get(TeacherSection, (teacher_id, section_id)) is not None and db.scalar(select(Membership).where(
            Membership.account_id == teacher_id, Membership.institution_id == institution, Membership.role == "teacher",
        )) is not None

    @app.get("/api/v1/wall-contacts")
    def wall_contacts(student_id: UUID, db: DB, auth: Auth):
        student = school_student(db, auth, student_id) if auth[3].role != "teacher" else db.scalar(select(Student).where(Student.id == student_id, Student.institution_id == auth[2].id))
        if student is None:
            raise HTTPException(404, "Student not found")
        if auth[3].role == "teacher" and not assigned_teacher(db, auth[2].id, student, auth[1].id):
            raise HTTPException(403, "This conversation is limited to the student's teachers")
        if auth[3].role not in {"school_admin", "guardian", "demo_student", "teacher"}:
            raise HTTPException(403, "Student wall access required")
        section_id = db.scalar(select(Enrollment.section_id).where(Enrollment.student_id == student.id))
        if section_id is None:
            return []
        rows = db.execute(
            select(Account.id, Account.name, Membership.teaching_subject)
            .join(TeacherSection, TeacherSection.account_id == Account.id)
            .join(Membership, and_(Membership.account_id == Account.id, Membership.institution_id == auth[2].id))
            .where(TeacherSection.section_id == section_id, TeacherSection.institution_id == auth[2].id)
            .order_by(Account.name, Account.id)
        )
        return [{"id": row[0], "name": row[1], "subject": row[2] or "Class teacher"} for row in rows]

    class WallInput(BaseModel):
        student_id: UUID
        teacher_id: UUID
        body: Note

    @app.get("/api/v1/wall-messages")
    def wall_messages(student_id: UUID, teacher_id: UUID, db: DB, auth: Auth):
        student = db.scalar(select(Student).where(Student.id == student_id, Student.institution_id == auth[2].id))
        if student is None or not assigned_teacher(db, auth[2].id, student, teacher_id):
            raise HTTPException(404, "Conversation not found")
        if auth[3].role == "teacher" and auth[1].id != teacher_id:
            raise HTTPException(403, "You can read your own conversations")
        if auth[3].role in {"guardian", "demo_student"}:
            school_student(db, auth, student_id)
        elif auth[3].role not in {"school_admin", "teacher"}:
            raise HTTPException(403, "Student wall access required")
        rows = list(db.scalars(select(WallMessage).where(
            WallMessage.institution_id == auth[2].id, WallMessage.student_id == student.id, WallMessage.teacher_id == teacher_id,
        ).order_by(WallMessage.created_at, WallMessage.id)))
        return [{"id": item.id, "sender_id": item.sender_id, "body": item.body, "created_at": item.created_at, "own": item.sender_id == auth[1].id} for item in rows]

    @app.post("/api/v1/wall-messages", status_code=201)
    def send_wall_message(body: WallInput, db: DB, auth: Auth):
        student = db.scalar(select(Student).where(Student.id == body.student_id, Student.institution_id == auth[2].id))
        if student is None or not assigned_teacher(db, auth[2].id, student, body.teacher_id):
            raise HTTPException(404, "Conversation not found")
        if not messaging_open(db, auth[2].id):
            raise HTTPException(403, "Messages are closed outside the school's communication hours")
        if auth[3].role in {"guardian", "demo_student"}:
            school_student(db, auth, student.id)
        elif auth[3].role == "teacher":
            if auth[1].id != body.teacher_id:
                raise HTTPException(403, "You can message families for your own classes")
        else:
            raise HTTPException(403, "Only a linked family or the assigned teacher can send a message")
        item = WallMessage(institution_id=auth[2].id, student_id=student.id, teacher_id=body.teacher_id, sender_id=auth[1].id, body=body.body, created_at=datetime.now(timezone.utc))
        db.add(item)
        if auth[3].role == "teacher":
            for account_id in db.scalars(select(GuardianStudent.account_id).where(GuardianStudent.student_id == student.id, GuardianStudent.institution_id == auth[2].id)):
                notify(db, auth[2].id, account_id, "New school message", f"A teacher sent a message about {student.name}.")
        else:
            notify(db, auth[2].id, body.teacher_id, "New family message", f"A family sent a message about {student.name}.")
        save(db)
        return {"id": item.id}

    class EmployeeInput(BaseModel):
        account_id: UUID
        department: Name
        designation: Name
        joined_on: date
        status: Literal["Active", "On leave", "Resigned"]

    @app.get("/api/v1/employees")
    def employees(db: DB, auth: Auth):
        institution = require_admin(auth)
        rows = db.execute(
            select(Account.id, Account.name, Account.email, Membership.role, EmployeeProfile.department, EmployeeProfile.designation, EmployeeProfile.joined_on, EmployeeProfile.status)
            .join(Membership, and_(Membership.account_id == Account.id, Membership.institution_id == institution))
            .outerjoin(EmployeeProfile, and_(EmployeeProfile.account_id == Account.id, EmployeeProfile.institution_id == institution))
            .where(Membership.role != "guardian", Membership.role != "demo_student")
            .order_by(Account.name, Account.id)
        )
        return [{"id": row[0], "name": row[1], "email": row[2], "role": row[3], "department": row[4], "designation": row[5], "joined_on": row[6], "status": row[7]} for row in rows]

    @app.put("/api/v1/employees", status_code=204)
    def save_employee(body: EmployeeInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        member = db.get(Membership, (body.account_id, institution))
        if member is None or member.role in {"guardian", "demo_student"}:
            raise HTTPException(404, "Employee not found")
        profile = db.get(EmployeeProfile, (body.account_id, institution))
        if profile is None:
            profile = EmployeeProfile(account_id=body.account_id, institution_id=institution)
            db.add(profile)
        profile.department = body.department
        profile.designation = body.designation
        profile.joined_on = body.joined_on
        profile.status = body.status
        save(db)

    class VisitorInput(BaseModel):
        visitor_name: Name
        purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
        host_name: Name

    @app.get("/api/v1/visitors")
    def visitors(db: DB, auth: Auth):
        institution = require_admin(auth)
        rows = list(db.scalars(select(VisitorEntry).where(VisitorEntry.institution_id == institution).order_by(VisitorEntry.arrived_at.desc(), VisitorEntry.id).limit(100)))
        return [{"id": item.id, "visitor_name": item.visitor_name, "purpose": item.purpose, "host_name": item.host_name, "arrived_at": item.arrived_at, "departed_at": item.departed_at} for item in rows]

    @app.post("/api/v1/visitors", status_code=201)
    def add_visitor(body: VisitorInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = VisitorEntry(institution_id=institution, visitor_name=body.visitor_name, purpose=body.purpose, host_name=body.host_name, arrived_at=datetime.now(timezone.utc))
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.put("/api/v1/visitors", status_code=204)
    def depart_visitor(visitor_id: UUID, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = db.scalar(select(VisitorEntry).where(VisitorEntry.id == visitor_id, VisitorEntry.institution_id == institution))
        if item is None:
            raise HTTPException(404, "Visitor entry not found")
        if item.departed_at is not None:
            raise HTTPException(409, "This visitor has already left")
        item.departed_at = datetime.now(timezone.utc)
        save(db)

    class CertificateInput(BaseModel):
        student_id: UUID
        kind: Literal["Bonafide", "Transfer"]
        purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    class CertificateDecision(BaseModel):
        request_id: UUID
        action: Literal["approve", "reject"]
        note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""

    @app.get("/api/v1/certificates")
    def certificates(db: DB, auth: Auth, student_id: UUID | None = None):
        query = select(CertificateRequest, Student.name).join(Student, Student.id == CertificateRequest.student_id).where(CertificateRequest.institution_id == auth[2].id)
        if auth[3].role == "school_admin" and student_id is None:
            pass
        else:
            if student_id is None:
                raise HTTPException(422, "Choose a student")
            student = school_student(db, auth, student_id)
            query = query.where(CertificateRequest.student_id == student.id)
        rows = db.execute(query.order_by(CertificateRequest.created_at.desc(), CertificateRequest.id))
        return [{"id": item.id, "student_id": item.student_id, "student_name": name, "kind": item.kind, "purpose": item.purpose, "status": item.status, "decision_note": item.decision_note} for item, name in rows]

    @app.post("/api/v1/certificates", status_code=201)
    def request_certificate(body: CertificateInput, db: DB, auth: Auth):
        if auth[3].role != "guardian":
            raise HTTPException(403, "A linked guardian requests certificates")
        student = school_student(db, auth, body.student_id)
        item = CertificateRequest(institution_id=auth[2].id, student_id=student.id, requested_by=auth[1].id, kind=body.kind, purpose=body.purpose, status="Pending", decision_note="", created_at=datetime.now(timezone.utc))
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.put("/api/v1/certificates", status_code=204)
    def decide_certificate(body: CertificateDecision, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = db.scalar(select(CertificateRequest).where(CertificateRequest.id == body.request_id, CertificateRequest.institution_id == institution))
        if item is None:
            raise HTTPException(404, "Certificate request not found")
        if item.status != "Pending":
            raise HTTPException(409, "This request has already been decided")
        item.status = "Approved" if body.action == "approve" else "Rejected"
        item.decision_note = body.note
        notify(db, institution, item.requested_by, "Certificate update", f"Your {item.kind.lower()} certificate request is {item.status.lower()}.")
        save(db)

    @app.get("/api/v1/reports/enrollment")
    def enrollment_report(db: DB, auth: Auth):
        institution = require_admin(auth)
        rows = db.execute(
            select(SchoolClass.name, Section.name, func.count(Enrollment.student_id))
            .join(Section, Section.class_id == SchoolClass.id)
            .outerjoin(Enrollment, Enrollment.section_id == Section.id)
            .where(SchoolClass.institution_id == institution)
            .group_by(SchoolClass.name, Section.name, SchoolClass.id, Section.id)
            .order_by(SchoolClass.name, Section.name)
        )
        return [{"class_name": row[0], "section_name": row[1], "students": row[2]} for row in rows]

    @app.get("/api/v1/reports/attendance")
    def attendance_report(day: date, db: DB, auth: Auth):
        from app.models import DailyAttendance
        institution = require_admin(auth)
        rows = db.execute(
            select(DailyAttendance.status, func.count()).where(DailyAttendance.institution_id == institution, DailyAttendance.day == day).group_by(DailyAttendance.status)
        )
        return [{"status": row[0], "count": row[1]} for row in rows]

    @app.get("/api/v1/reports/fees")
    def fees_report(db: DB, auth: Auth):
        from app.models import FeeCharge, FeePayment
        institution = require_admin(auth)
        charged = int(db.scalar(select(func.coalesce(func.sum(FeeCharge.amount_paise), 0)).where(FeeCharge.institution_id == institution)) or 0)
        paid = int(db.scalar(select(func.coalesce(func.sum(FeePayment.amount_paise), 0)).where(FeePayment.institution_id == institution)) or 0)
        return {"charged": paise_text(charged), "paid": paise_text(paid), "outstanding": paise_text(charged + adjustment_total(db, institution, "penalty") - adjustment_total(db, institution, "discount") - paid + adjustment_total(db, institution, "refund"))}

    class FeeAdjustmentInput(BaseModel):
        student_id: UUID
        kind: Literal["discount", "penalty", "refund"]
        amount: MoneyText
        reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    class VehicleLocationInput(BaseModel):
        vehicle_id: UUID
        latitude: Annotated[str, StringConstraints(pattern=r"^-?(?:0|[1-9]\d{0,2})(?:\.\d{1,6})?$")]
        longitude: Annotated[str, StringConstraints(pattern=r"^-?(?:0|[1-9]\d{0,2})(?:\.\d{1,6})?$")]

    class PromotionInput(BaseModel):
        student_id: UUID
        section_id: UUID

    class CommunicationInput(BaseModel):
        start_minute: Annotated[int, Field(ge=0, le=1439)]
        end_minute: Annotated[int, Field(ge=0, le=1439)]

    class OutboundInput(BaseModel):
        channel: Literal["email", "sms", "push"]
        destination: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
        title: Name
        body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    class PayrollInput(BaseModel):
        account_id: UUID
        period: Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
        basic: MoneyText
        deduction: MoneyText = "0"

    class HostelRoomInput(BaseModel):
        name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
        capacity: Annotated[int, Field(ge=1, le=200)]

    class HostelStayInput(BaseModel):
        student_id: UUID
        room_id: UUID

    class InventoryItemInput(BaseModel):
        name: Name
        sku: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]

    class InventoryMoveInput(BaseModel):
        item_id: UUID
        delta: Annotated[int, Field(ge=-100000, le=100000)]
        note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

    class FeatureFlagInput(BaseModel):
        key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")]
        enabled: bool

    @app.post("/api/v1/fee-adjustments", status_code=201)
    def record_fee_adjustment(body: FeeAdjustmentInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        student = school_student(db, auth, body.student_id)
        amount = rupees_to_paise(body.amount)
        outstanding = fee_outstanding(db, institution, student.id)
        paid = int(db.scalar(select(func.coalesce(func.sum(FeePayment.amount_paise), 0)).where(
            FeePayment.institution_id == institution, FeePayment.student_id == student.id)) or 0)
        refunded = adjustment_total(db, institution, "refund", student.id)
        if body.kind == "discount" and amount > outstanding:
            raise HTTPException(422, "A discount cannot exceed the outstanding balance")
        if body.kind == "refund" and amount > paid - refunded:
            raise HTTPException(422, "A refund cannot exceed the amount already paid")
        item = FeeAdjustment(
            institution_id=institution, student_id=student.id, year_id=student.year_id, kind=body.kind,
            amount_paise=amount, reason=body.reason, recorded_by=auth[1].id, created_at=datetime.now(timezone.utc),
        )
        db.add(item)
        save(db)
        return {"id": item.id, "outstanding": paise_text(fee_outstanding(db, institution, student.id))}

    @app.post("/api/v1/vehicle-location", status_code=201)
    def record_vehicle_location(body: VehicleLocationInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        vehicle = db.get(Vehicle, body.vehicle_id)
        if vehicle is None or vehicle.institution_id != institution:
            raise HTTPException(404, "Vehicle not found")
        ping = VehiclePing(
            institution_id=institution, vehicle_id=vehicle.id,
            latitude_micro=microdegrees(body.latitude, 90_000_000), longitude_micro=microdegrees(body.longitude, 180_000_000),
            recorded_by=auth[1].id, recorded_at=datetime.now(timezone.utc),
        )
        db.add(ping)
        save(db)
        return location_payload(db, vehicle.id)

    @app.post("/api/v1/promotions", status_code=201)
    def promote_student(body: PromotionInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        student = school_student(db, auth, body.student_id)
        section = db.get(Section, body.section_id)
        if section is None or section.institution_id != institution or section.branch_id != student.branch_id:
            raise HTTPException(404, "Section not found")
        current = db.get(Enrollment, student.id)
        if current is not None and current.section_id == section.id and current.year_id == section.year_id:
            raise HTTPException(409, "This student is already in that section")
        if section.year_id != student.year_id:
            locked = [
                (DailyAttendance, "attendance"), (PeriodAttendance, "period attendance"), (AttendanceCorrection, "attendance corrections"),
                (HomeworkSubmission, "homework"), (ExamMark, "exam marks"), (ReportCard, "report cards"), (AdmissionApplication, "an admission record"),
            ]
            blocking = [label for model, label in locked if db.scalar(select(func.count()).select_from(model).where(model.student_id == student.id))]
            if blocking:
                raise HTTPException(409, "This year already has " + ", ".join(blocking) + ". Keep that history and add the next year before those records exist.")
            links = list(db.scalars(select(GuardianStudent).where(GuardianStudent.student_id == student.id)))
            logins = list(db.scalars(select(DemoStudentLogin).where(DemoStudentLogin.student_id == student.id)))
            link_rows = [(item.account_id, item.institution_id, item.branch_id) for item in links]
            login_rows = [(item.account_id, item.institution_id, item.branch_id) for item in logins]
            for item in links + logins:
                db.delete(item)
            if current is not None:
                db.add(EnrollmentHistory(
                    institution_id=institution, student_id=student.id, year_id=current.year_id, section_id=current.section_id,
                    recorded_by=auth[1].id, promoted_on=date.today(),
                ))
                db.delete(current)
            db.flush()
            student.year_id = section.year_id
            db.flush()
            for account_id, school_id, branch_id in link_rows:
                db.add(GuardianStudent(account_id=account_id, student_id=student.id, institution_id=school_id, branch_id=branch_id, year_id=section.year_id))
            for account_id, school_id, branch_id in login_rows:
                db.add(DemoStudentLogin(account_id=account_id, student_id=student.id, institution_id=school_id, branch_id=branch_id, year_id=section.year_id))
        elif current is not None:
            db.add(EnrollmentHistory(
                institution_id=institution, student_id=student.id, year_id=current.year_id, section_id=current.section_id,
                recorded_by=auth[1].id, promoted_on=date.today(),
            ))
            db.delete(current)
            db.flush()
        db.add(Enrollment(
            student_id=student.id, institution_id=institution, branch_id=student.branch_id,
            year_id=section.year_id, section_id=section.id,
        ))
        save(db)
        return {"student_id": student.id, "year_id": student.year_id, "section_id": section.id}

    @app.put("/api/v1/communication-hours", status_code=204)
    def set_communication_hours(body: CommunicationInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        window = db.get(CommunicationWindow, institution)
        if window is None:
            window = CommunicationWindow(institution_id=institution, start_minute=body.start_minute, end_minute=body.end_minute)
            db.add(window)
        window.start_minute = body.start_minute
        window.end_minute = body.end_minute
        save(db)

    @app.post("/api/v1/outbound-messages", status_code=201)
    def queue_outbound_message(body: OutboundInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = OutboundMessage(
            institution_id=institution, channel=body.channel, destination=body.destination, title=body.title,
            body=body.body, status="queued", created_at=datetime.now(timezone.utc),
        )
        db.add(item)
        save(db)
        return {"id": item.id, "status": item.status}

    @app.post("/api/v1/payroll", status_code=201)
    def record_payroll(body: PayrollInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        membership = db.scalar(select(Membership).where(
            Membership.account_id == body.account_id, Membership.institution_id == institution, Membership.role.notin_(["guardian", "demo_student", "platform_admin"]),
        ))
        if membership is None:
            raise HTTPException(404, "Employee not found")
        basic = rupees_to_paise(body.basic)
        deduction = 0 if Decimal(body.deduction) == 0 else rupees_to_paise(body.deduction)
        if deduction > basic:
            raise HTTPException(422, "Deductions cannot exceed basic pay")
        item = PayrollSlip(
            institution_id=institution, account_id=body.account_id, period=body.period,
            basic_paise=basic, deduction_paise=deduction, created_at=datetime.now(timezone.utc),
        )
        db.add(item)
        save(db)
        return {"id": item.id, "net": paise_text(basic - deduction)}

    @app.post("/api/v1/hostel-rooms", status_code=201)
    def add_hostel_room(body: HostelRoomInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = HostelRoom(institution_id=institution, name=body.name, capacity=body.capacity)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.put("/api/v1/hostel-stays", status_code=204)
    def assign_hostel_stay(body: HostelStayInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        student = school_student(db, auth, body.student_id)
        room = db.get(HostelRoom, body.room_id)
        if room is None or room.institution_id != institution:
            raise HTTPException(404, "Hostel room not found")
        occupied = int(db.scalar(select(func.count()).select_from(HostelStay).where(HostelStay.room_id == room.id, HostelStay.student_id != student.id)) or 0)
        if occupied >= room.capacity:
            raise HTTPException(409, "This room is full")
        stay = db.get(HostelStay, student.id)
        if stay is None:
            stay = HostelStay(student_id=student.id, institution_id=institution, room_id=room.id)
            db.add(stay)
        stay.room_id = room.id
        save(db)

    @app.post("/api/v1/inventory-items", status_code=201)
    def add_inventory_item(body: InventoryItemInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        item = InventoryItem(institution_id=institution, name=body.name, sku=body.sku, quantity=0)
        db.add(item)
        save(db)
        return {"id": item.id}

    @app.post("/api/v1/inventory-movements", status_code=201)
    def move_inventory(body: InventoryMoveInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        lock_school(db, institution)
        if body.delta == 0:
            raise HTTPException(422, "Enter a stock change other than zero")
        item = db.get(InventoryItem, body.item_id)
        if item is None or item.institution_id != institution:
            raise HTTPException(404, "Inventory item not found")
        if item.quantity + body.delta < 0:
            raise HTTPException(409, "Stock cannot fall below zero")
        item.quantity += body.delta
        db.add(InventoryMovement(
            institution_id=institution, item_id=item.id, delta=body.delta, note=body.note,
            recorded_by=auth[1].id, created_at=datetime.now(timezone.utc),
        ))
        save(db)
        return {"quantity": item.quantity}

    @app.put("/api/v1/feature-flags", status_code=204)
    def set_feature_flag(body: FeatureFlagInput, db: DB, auth: Auth):
        institution = require_admin(auth)
        flag = db.get(FeatureFlag, (institution, body.key))
        if flag is None:
            flag = FeatureFlag(institution_id=institution, key=body.key, enabled=body.enabled)
            db.add(flag)
        flag.enabled = body.enabled
        save(db)

    @app.get("/api/v1/office")
    def office_snapshot(db: DB, auth: Auth):
        institution = require_admin(auth)
        rooms = list(db.scalars(select(HostelRoom).where(HostelRoom.institution_id == institution).order_by(HostelRoom.name)))
        stays = list(db.scalars(select(HostelStay).where(HostelStay.institution_id == institution)))
        items = list(db.scalars(select(InventoryItem).where(InventoryItem.institution_id == institution).order_by(InventoryItem.name)))
        slips = list(db.scalars(select(PayrollSlip).where(PayrollSlip.institution_id == institution).order_by(PayrollSlip.period.desc())))
        flags = list(db.scalars(select(FeatureFlag).where(FeatureFlag.institution_id == institution).order_by(FeatureFlag.key)))
        queued = list(db.scalars(select(OutboundMessage).where(OutboundMessage.institution_id == institution).order_by(OutboundMessage.created_at.desc()).limit(20)))
        history = list(db.scalars(select(EnrollmentHistory).where(EnrollmentHistory.institution_id == institution).order_by(EnrollmentHistory.promoted_on.desc()).limit(20)))
        window = db.get(CommunicationWindow, institution)
        return {
            "rooms": [{"id": item.id, "name": item.name, "capacity": item.capacity, "occupied": sum(1 for stay in stays if stay.room_id == item.id)} for item in rooms],
            "stays": [{"student_id": item.student_id, "room_id": item.room_id} for item in stays],
            "inventory": [{"id": item.id, "name": item.name, "sku": item.sku, "quantity": item.quantity} for item in items],
            "payroll": [{"id": item.id, "account_id": item.account_id, "period": item.period, "basic": paise_text(item.basic_paise), "deduction": paise_text(item.deduction_paise), "net": paise_text(item.basic_paise - item.deduction_paise)} for item in slips],
            "flags": [{"key": item.key, "enabled": item.enabled} for item in flags],
            "outbound": [{"id": item.id, "channel": item.channel, "destination": item.destination, "title": item.title, "status": item.status} for item in queued],
            "promotions": [{"student_id": item.student_id, "year_id": item.year_id, "section_id": item.section_id, "promoted_on": item.promoted_on} for item in history],
            "communication": None if window is None else {"start_minute": window.start_minute, "end_minute": window.end_minute},
        }

    @app.get("/api/v1/reports/fees.csv")
    def fees_csv(db: DB, auth: Auth):
        institution = require_admin(auth)
        students = list(db.scalars(select(Student).where(Student.institution_id == institution).order_by(Student.admission_number)))
        lines = ["admission_number,name,outstanding"]
        for student in students:
            outstanding = fee_outstanding(db, institution, student.id)
            if outstanding == 0 and db.scalar(select(FeeCharge.id).where(FeeCharge.student_id == student.id)) is None:
                continue
            name = '"' + student.name.replace('"', '""') + '"'
            lines.append(f"{student.admission_number},{name},{paise_text(outstanding)}")
        return Response(content="\n".join(lines) + "\n", media_type="text/csv")

    def payment_keys():
        key = os.getenv("RAZORPAY_KEY_ID", "").strip()
        secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        return (key, secret) if key and secret else ("", "")

    def signature(secret: str, payload: bytes) -> str:
        return hmac_new(secret.encode(), payload, sha256).hexdigest()

    def fee_outstanding(db: Session, institution: UUID, student_id: UUID) -> int:
        charged = int(db.scalar(select(func.coalesce(func.sum(FeeCharge.amount_paise), 0)).where(
            FeeCharge.institution_id == institution, FeeCharge.student_id == student_id)) or 0)
        paid = int(db.scalar(select(func.coalesce(func.sum(FeePayment.amount_paise), 0)).where(
            FeePayment.institution_id == institution, FeePayment.student_id == student_id)) or 0)
        return charged + adjustment_total(db, institution, "penalty", student_id) - adjustment_total(db, institution, "discount", student_id) - paid + adjustment_total(db, institution, "refund", student_id)

    def order_receipt(db: Session, order: PaymentOrder) -> str | None:
        if order.fee_payment_id is not None:
            payment = db.get(FeePayment, order.fee_payment_id)
            return None if payment is None else f"RCP-{payment.receipt_number:04d}"
        if order.other_payment_id is not None:
            payment = db.get(OtherPayment, order.other_payment_id)
            return None if payment is None else f"OTH-{payment.receipt_number:04d}"
        return None

    def order_payload(db: Session, order: PaymentOrder):
        key, _secret = payment_keys()
        return {
            "id": order.id, "provider": order.provider, "provider_order_id": order.provider_order_id,
            "key_id": key if order.provider == "razorpay" else None, "amount": paise_text(order.amount_paise),
            "amount_paise": order.amount_paise, "status": order.status, "receipt_number": order_receipt(db, order),
        }

    def settle_order(db: Session, order: PaymentOrder, paid: bool, reference: str):
        if order.status == "paid":
            return order_payload(db, order)
        if order.status != "pending":
            raise HTTPException(409, "This payment can no longer be completed")
        if not paid:
            order.status = "failed"
            save(db)
            return order_payload(db, order)
        if order.purpose == "fee":
            outstanding = fee_outstanding(db, order.institution_id, order.student_id)
            if order.amount_paise > outstanding:
                order.status = "failed"
                save(db)
                raise HTTPException(409, "The fee balance changed before this payment completed")
            receipt = int(db.scalar(select(func.max(FeePayment.receipt_number)).where(FeePayment.institution_id == order.institution_id)) or 0) + 1
            student = db.get(Student, order.student_id)
            payment = FeePayment(
                institution_id=order.institution_id, student_id=order.student_id, year_id=student.year_id,
                amount_paise=order.amount_paise, method="Online", reference=reference[:160], receipt_number=receipt,
                note="Online checkout", recorded_by=order.account_id, created_at=datetime.now(timezone.utc),
            )
        else:
            charge = db.get(OtherCharge, order.charge_id)
            if charge is None or not charge.active or db.scalar(select(OtherPayment).where(OtherPayment.student_id == order.student_id, OtherPayment.charge_id == charge.id)) is not None:
                order.status = "failed"
                save(db)
                raise HTTPException(409, "This item can no longer be paid")
            receipt = int(db.scalar(select(func.max(OtherPayment.receipt_number)).where(OtherPayment.institution_id == order.institution_id)) or 0) + 1
            payment = OtherPayment(
                institution_id=order.institution_id, student_id=order.student_id, charge_id=charge.id,
                amount_paise=order.amount_paise, receipt_number=receipt, recorded_by=order.account_id,
                created_at=datetime.now(timezone.utc),
            )
        db.add(payment)
        db.flush()
        order.status = "paid"
        if order.purpose == "fee":
            order.fee_payment_id = payment.id
        else:
            order.other_payment_id = payment.id
        save(db)
        return order_payload(db, order)

    class PaymentOrderInput(BaseModel):
        student_id: UUID
        purpose: Literal["fee", "other"]
        amount: MoneyText | None = None
        charge_id: UUID | None = None
        idempotency_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=80)]

    class SandboxPayment(BaseModel):
        order_id: UUID
        outcome: Literal["paid", "failed"]

    class RazorpayVerification(BaseModel):
        order_id: UUID
        provider_payment_id: Annotated[str, StringConstraints(min_length=4, max_length=64)]
        signature: Annotated[str, StringConstraints(min_length=16, max_length=128)]

    @app.post("/api/v1/payment-orders", status_code=201)
    def create_payment_order(body: PaymentOrderInput, db: DB, auth: Auth):
        if auth[3].role != "guardian":
            raise HTTPException(403, "A linked guardian starts an online payment")
        student = school_student(db, auth, body.student_id)
        lock_school(db, auth[2].id)
        existing = db.scalar(select(PaymentOrder).where(
            PaymentOrder.institution_id == auth[2].id, PaymentOrder.idempotency_key == body.idempotency_key,
        ))
        if existing is not None:
            return order_payload(db, existing)
        if body.purpose == "fee":
            if body.amount is None:
                raise HTTPException(422, "Enter the fee amount")
            amount = rupees_to_paise(body.amount)
            if amount > fee_outstanding(db, auth[2].id, student.id):
                raise HTTPException(422, "Payment cannot exceed the outstanding balance")
            charge_id = None
        else:
            charge = db.scalar(select(OtherCharge).where(OtherCharge.id == body.charge_id, OtherCharge.institution_id == auth[2].id, OtherCharge.active.is_(True)))
            if charge is None:
                raise HTTPException(404, "Payable item not found")
            if db.scalar(select(OtherPayment).where(OtherPayment.student_id == student.id, OtherPayment.charge_id == charge.id)) is not None:
                raise HTTPException(409, "This item has already been paid")
            amount = charge.amount_paise + charge.tax_paise
            charge_id = charge.id
        key, secret = payment_keys()
        provider = "razorpay" if key else "sandbox"
        provider_order_id = "sandbox-" + uuid4().hex
        if provider == "razorpay":
            payload = json.dumps({"amount": amount, "currency": "INR", "receipt": body.idempotency_key[:40]}).encode()
            token = b64encode(f"{key}:{secret}".encode()).decode()
            request = UrlRequest("https://api.razorpay.com/v1/orders", data=payload, headers={"Authorization": "Basic " + token, "Content-Type": "application/json"})
            try:
                with urlopen(request, timeout=20) as response:
                    provider_order_id = json.load(response)["id"]
            except Exception as error:
                raise HTTPException(503, "The payment gateway did not create an order") from error
        order = PaymentOrder(
            institution_id=auth[2].id, student_id=student.id, account_id=auth[1].id, purpose=body.purpose, charge_id=charge_id,
            amount_paise=amount, status="pending", provider=provider, provider_order_id=provider_order_id,
            idempotency_key=body.idempotency_key, created_at=datetime.now(timezone.utc),
        )
        db.add(order)
        save(db)
        return order_payload(db, order)

    @app.post("/api/v1/payment-orders/sandbox")
    def confirm_sandbox_payment(body: SandboxPayment, db: DB, auth: Auth):
        if auth[3].role != "guardian":
            raise HTTPException(403, "A linked guardian completes the test checkout")
        lock_school(db, auth[2].id)
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.id == body.order_id, PaymentOrder.institution_id == auth[2].id).with_for_update())
        if order is None:
            raise HTTPException(404, "Payment order not found")
        school_student(db, auth, order.student_id)
        if order.provider != "sandbox":
            raise HTTPException(409, "This order must be completed through Razorpay")
        return settle_order(db, order, body.outcome == "paid", order.provider_order_id)

    @app.post("/api/v1/payment-orders/verify")
    def verify_razorpay_payment(body: RazorpayVerification, db: DB, auth: Auth):
        if auth[3].role != "guardian":
            raise HTTPException(403, "A linked guardian confirms the gateway payment")
        key, secret = payment_keys()
        if not secret:
            raise HTTPException(503, "Razorpay keys are not configured")
        lock_school(db, auth[2].id)
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.id == body.order_id, PaymentOrder.institution_id == auth[2].id).with_for_update())
        if order is None or order.provider != "razorpay":
            raise HTTPException(404, "Payment order not found")
        school_student(db, auth, order.student_id)
        expected = signature(secret, f"{order.provider_order_id}|{body.provider_payment_id}".encode())
        if len(body.signature) != len(expected) or not compare_digest(expected, body.signature):
            raise HTTPException(400, "Payment signature was not valid")
        return settle_order(db, order, True, body.provider_payment_id)

    @app.post("/api/v1/payment-webhooks/razorpay")
    async def razorpay_webhook(request: Request, db: DB):
        secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip() or os.getenv("PAYMENT_WEBHOOK_SECRET", "").strip() or os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        if not secret:
            raise HTTPException(503, "Payment webhook secret is not configured")
        raw = await request.body()
        supplied = request.headers.get("X-Razorpay-Signature", "")
        expected = signature(secret, raw)
        if len(supplied) != len(expected) or not compare_digest(expected, supplied):
            raise HTTPException(400, "Payment signature was not valid")
        try:
            event = json.loads(raw)
            if "event_id" in event:
                event_id = str(event["event_id"])
                provider_order_id = str(event["order_id"])
                status = str(event["status"])
                reference = provider_order_id
            else:
                payment = event["payload"]["payment"]["entity"]
                event_id = request.headers.get("X-Razorpay-Event-Id", "")
                provider_order_id = str(payment["order_id"])
                captured = event.get("event") == "payment.captured" or payment.get("status") == "captured"
                status = "paid" if captured else "failed" if event.get("event") == "payment.failed" else str(payment.get("status") or "")
                reference = str(payment.get("id") or provider_order_id)
            if not event_id or not provider_order_id:
                raise KeyError("event")
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(422, "Payment event was not readable") from error
        if db.scalar(select(PaymentWebhook).where(PaymentWebhook.event_id == event_id)) is not None:
            return {"status": "duplicate"}
        order = db.scalar(select(PaymentOrder).where(PaymentOrder.provider_order_id == provider_order_id).with_for_update())
        db.add(PaymentWebhook(event_id=event_id, order_id=None if order is None else order.id, created_at=datetime.now(timezone.utc)))
        if order is None:
            save(db)
            return {"status": "ignored"}
        if order.status == "pending" and status in {"paid", "failed"}:
            if status == "paid":
                lock_school(db, order.institution_id)
            settle_order(db, order, status == "paid", reference)
        else:
            save(db)
        return {"status": "accepted"}
