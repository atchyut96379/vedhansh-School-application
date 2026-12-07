from datetime import date, datetime, time, timedelta, timezone
from base64 import b64decode
from binascii import Error as EncodingError
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from hmac import compare_digest, digest as hmac_digest
from io import BytesIO
import os
import re
from secrets import randbelow, token_urlsafe
from typing import Annotated, Literal
from urllib.parse import quote, urlencode, urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo
from zipfile import BadZipFile, ZipFile

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import and_, case, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, defer, undefer

from app.core.database import get_db
from app.schemas.report_cards import ReportCardInput, ReportCardRecord, ReviewInput
from app.models import (
    ATTENDANCE_STATUSES, AcademicYear, Account, AdmissionApplication, AdmissionDocument, Announcement, AnnouncementRead, AttendanceCorrection, Branch,
    ClassPost, ConcernTicket, ConcernUpdate, DailyAttendance, DemoStudentLogin,
    EmployeeAttendance, EmployeeLeave, Enrollment, Exam, ExamMark, FeeAdjustment, FeeCharge, FeePayment, GatePass, GuardianStudent, HomeworkSubmission,
    Institution, LoginSession, Membership, PeriodAttendance, ReportCard, SchoolClass, SchoolEvent, SchoolEventResponse, SchoolFeedback, Section, Student, StudentLeave, StudentPhoto, StudyMaterial, StudyMaterialRead, TeacherSection, TimetableLesson,
)

app = FastAPI(title="Vedhansh Schools API", version="1.0.0")
hasher = PasswordHasher()
dummy_hash = hasher.hash(token_urlsafe())
bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Admission = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
admission_school_code = os.getenv("ADMISSION_SCHOOL_CODE", "VES").strip().upper()
if not re.fullmatch(r"[A-Z]{2,8}", admission_school_code):
    raise ValueError("ADMISSION_SCHOOL_CODE must contain 2 to 8 letters")
admission_timezone = ZoneInfo(os.getenv("SCHOOL_TIMEZONE", "Asia/Kolkata"))


class Credentials(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class Named(BaseModel):
    name: Label


class NamedRecord(Named):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class StudentInput(Named):
    admission_number: Admission | None = None
    mobile: Annotated[str, StringConstraints(strip_whitespace=True, max_length=16)] | None = None
    branch_id: UUID
    year_id: UUID


class StudentCreate(StudentInput):
    photo_data: str | None = None


class StudentRecord(StudentInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    admission_number: Admission
    section_id: UUID | None = None


class ClassInput(Named):
    branch_id: UUID
    year_id: UUID


class ClassRecord(ClassInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class SectionInput(Named):
    class_id: UUID


class SectionRecord(SectionInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class AcademicSetup(BaseModel):
    classes: list[ClassRecord]
    sections: list[SectionRecord]


class EnrollmentInput(BaseModel):
    student_id: UUID
    section_id: UUID


class School(NamedRecord):
    role: str


class Context(BaseModel):
    account_id: UUID
    name: str
    institution: School
    institutions: list[School]
    branches: list[NamedRecord]
    years: list[NamedRecord]
    student_count: int
    class_count: int
    section_count: int


def schools(db: Session, account_id: UUID):
    rows = db.execute(
        select(Institution, Membership.role)
        .join(Membership, Membership.institution_id == Institution.id)
        .where(Membership.account_id == account_id, Institution.active.is_(True))
        .order_by(Institution.name, Institution.id)
    )
    return [School(id=school.id, name=school.name, role=role) for school, role in rows]


def digest(token: str):
    return sha256(token.encode()).hexdigest()


def demo_login_enabled(db: Session, request: Request):
    if os.getenv("ENABLE_ADMISSION_NUMBER_LOGIN") == "1":
        return True
    return (
        os.getenv("ENABLE_LOCAL_DEMO_STUDENT_LOGIN") == "1"
        and db.get_bind().dialect.name == "sqlite"
        and request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
    )


def authenticate(db: DB, request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials:
        record = db.scalar(select(LoginSession).where(
            LoginSession.token_hash == digest(credentials.credentials),
            LoginSession.expires_at > datetime.now(timezone.utc),
        ))
        if record:
            account = db.get(Account, record.account_id)
            school = db.get(Institution, record.institution_id)
            membership = db.get(Membership, (record.account_id, record.institution_id))
            if account and account.active and school and school.active and membership:
                if membership.role != "demo_student" or demo_login_enabled(db, request):
                    return record, account, school, membership
    raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})


StaffSession = tuple[LoginSession, Account, Institution, Membership]
Auth = Annotated[StaffSession, Depends(authenticate)]


def require_admin(auth: Auth):
    if auth[3].role != "school_admin":
        raise HTTPException(403, "School administrator access required")
    return auth[2].id


Admin = Annotated[UUID, Depends(require_admin)]


def save(db: Session):
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "The record conflicts with existing school data") from error


@app.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/v1/session")
def login(body: Credentials, db: DB, request: Request):
    identifier = body.email
    demo_institution = None
    if "@" not in identifier and demo_login_enabled(db, request):
        account, demo_institution = find_demo_student_login(db, identifier, body.password)
    else:
        account = db.scalar(select(Account).where(Account.email == identifier.lower()))
        try:
            hasher.verify(account.password_hash if account else dummy_hash, body.password)
        except VerifyMismatchError:
            raise HTTPException(401, "Invalid sign-in details") from None
    if not account or not account.active:
        raise HTTPException(401, "Invalid sign-in details")
    institutions = schools(db, account.id)
    if demo_institution:
        institutions = [institution for institution in institutions if institution.id == demo_institution]
    if not institutions:
        raise HTTPException(403, "No active school membership")
    token = token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), account_id=account.id,
                        institution_id=institutions[0].id,
                        expires_at=datetime.now(timezone.utc) + timedelta(hours=8)))
    save(db)
    return {"token": token}


def find_demo_student_login(db: Session, identifier: str, password: str):
    matches = list(db.execute(
        select(Account, Student.admission_number, DemoStudentLogin.institution_id)
        .join(DemoStudentLogin, DemoStudentLogin.account_id == Account.id)
        .join(Membership, and_(Membership.account_id == Account.id,
                              Membership.institution_id == DemoStudentLogin.institution_id))
        .join(Student, Student.id == DemoStudentLogin.student_id)
        .join(Institution, Institution.id == DemoStudentLogin.institution_id)
        .where(func.upper(Student.admission_number) == identifier.upper(), Account.active.is_(True),
               Institution.active.is_(True), Membership.role == "demo_student").limit(2)
    ))
    if len(matches) != 1:
        return None, None
    account, number, institution = matches[0]
    return (account, institution) if compare_digest(number.encode(), password.encode()) else (None, None)


@app.delete("/api/v1/session", status_code=204)
def logout(db: DB, auth: Auth):
    db.delete(auth[0])
    save(db)


class SwitchSchool(BaseModel):
    institution_id: UUID


@app.put("/api/v1/session/institution", status_code=204)
def switch_school(body: SwitchSchool, db: DB, auth: Auth):
    if auth[3].role == "demo_student" and body.institution_id != auth[2].id:
        raise HTTPException(403, "Demo account is limited to its school")
    if body.institution_id not in {school.id for school in schools(db, auth[1].id)}:
        raise HTTPException(403, "School membership required")
    auth[0].institution_id = body.institution_id
    save(db)


@app.get("/api/v1/context", response_model=Context)
def context(db: DB, auth: Auth):
    _, account, school, membership = auth
    if membership.role in {"guardian", "demo_student"}:
        current = School(id=school.id, name=school.name, role=membership.role)
        return Context(account_id=account.id, name=account.name, institution=current,
                       institutions=[current] if membership.role == "demo_student" else schools(db, account.id),
                       branches=[], years=[], student_count=0,
                       class_count=0, section_count=0)
    if membership.role not in {"school_admin", "teacher", "coordinator", "principal"}:
        raise HTTPException(403, "School staff access required")
    return Context(
        account_id=account.id, name=account.name, institution=School(id=school.id, name=school.name, role=membership.role),
        institutions=schools(db, account.id),
        branches=list(db.scalars(select(Branch).where(Branch.institution_id == school.id).order_by(Branch.name))),
        years=list(db.scalars(select(AcademicYear).where(AcademicYear.institution_id == school.id).order_by(AcademicYear.name))),
        student_count=db.scalar(select(func.count()).select_from(Student).where(Student.institution_id == school.id)),
        class_count=db.scalar(select(func.count()).select_from(SchoolClass).where(SchoolClass.institution_id == school.id)),
        section_count=db.scalar(select(func.count()).select_from(Section).where(Section.institution_id == school.id)),
    )


@app.post("/api/v1/branches", status_code=201, response_model=NamedRecord)
def create_branch(body: Named, db: DB, institution: Admin):
    branch = Branch(institution_id=institution, name=body.name)
    db.add(branch)
    save(db)
    return branch


@app.post("/api/v1/years", status_code=201, response_model=NamedRecord)
def create_year(body: Named, db: DB, institution: Admin):
    year = AcademicYear(institution_id=institution, name=body.name)
    db.add(year)
    save(db)
    return year


@app.get("/api/v1/students", response_model=list[StudentRecord])
def students(db: DB, institution: Admin, offset: int = 0):
    rows = db.execute(
        select(Student, Enrollment.section_id)
        .outerjoin(Enrollment, (Enrollment.student_id == Student.id) & (Enrollment.institution_id == Student.institution_id))
        .where(Student.institution_id == institution)
        .order_by(Student.name, Student.id).offset(max(0, offset)).limit(50)
    )
    return [StudentRecord.model_validate(student).model_copy(update={"section_id": section_id})
            for student, section_id in rows]


class DirectoryStudent(StudentRecord):
    grade: str | None
    section_name: str | None
    has_photo: bool = False


class FamilyStudent(BaseModel):
    id: UUID
    name: str
    admission_number: str
    grade: str | None = None
    section_name: str | None = None
    has_photo: bool = False


class StudentPhotoInput(BaseModel):
    student_id: UUID
    photo_data: str


class StudentMobileInput(BaseModel):
    student_id: UUID
    mobile: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=16)]


class StudentDirectory(BaseModel):
    items: list[DirectoryStudent]
    total: int


@app.get("/api/v1/student-directory", response_model=StudentDirectory)
def student_directory(
    db: DB, institution: Admin, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 50,
    search: Annotated[str, Query(max_length=160)] = "",
    grade: Annotated[str, Query(max_length=160)] = "",
    branch_id: UUID | None = None, year_id: UUID | None = None, section_id: UUID | None = None,
):
    query = (
        select(Student.id, Student.name, Student.admission_number, Student.mobile, Student.branch_id, Student.year_id,
               Enrollment.section_id, SchoolClass.name.label("grade"), Section.name.label("section_name"),
               StudentPhoto.student_id.is_not(None).label("has_photo"))
        .outerjoin(StudentPhoto, StudentPhoto.student_id == Student.id)
        .outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(Section, Section.id == Enrollment.section_id)
        .outerjoin(SchoolClass, SchoolClass.id == Section.class_id)
        .where(Student.institution_id == institution)
    )
    for column, value in ((Student.branch_id, branch_id), (Student.year_id, year_id),
                          (Section.id, section_id), (SchoolClass.name, grade)):
        if value:
            query = query.where(column == value)
    if term := search.strip():
        query = query.where(or_(Student.name.icontains(term, autoescape=True),
                                Student.admission_number.icontains(term, autoescape=True)))
    grades = ("Nursery", "LKG", "UKG", *(f"Grade {number}" for number in range(1, 13)))
    rank = case({name.lower(): index for index, name in enumerate(grades)},
                value=func.lower(SchoolClass.name), else_=len(grades))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    page = query.order_by(SchoolClass.name.is_(None), rank, SchoolClass.name,
                          Section.name, Student.name, Student.id).offset(offset).limit(limit)
    return StudentDirectory(items=[DirectoryStudent.model_validate(row) for row in db.execute(page).mappings()],
                            total=total)


def validate_scope(db: Session, institution: UUID, branch_id: UUID, year_id: UUID):
    for model, record_id in ((Branch, branch_id), (AcademicYear, year_id)):
        if not db.scalar(select(model.id).where(model.id == record_id, model.institution_id == institution)):
            raise HTTPException(422, "Select a branch and academic year from this school")


def save_student_photo(db: Session, institution: UUID, student_id: UUID, encoded: str):
    contents, media_type = decode_document(encoded)
    if media_type not in {"image/png", "image/jpeg"}:
        raise HTTPException(422, "Choose a PNG or JPEG photograph")
    photo = db.get(StudentPhoto, student_id)
    if photo is None:
        db.add(StudentPhoto(student_id=student_id, institution_id=institution, media_type=media_type, content=contents))
    else:
        photo.media_type = media_type
        photo.content = contents


def stored_mobile(value: str | None):
    try:
        return normalize_mobile(value)
    except HTTPException:
        return None


def normalize_mobile(value: str | None):
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not value:
        return None
    if not re.fullmatch(r"[6-9][0-9]{9}", digits):
        raise HTTPException(422, "Enter a 10-digit mobile number")
    return digits


@app.post("/api/v1/students", status_code=201, response_model=StudentRecord)
def create_student(body: StudentCreate, db: DB, institution: Admin):
    validate_scope(db, institution, body.branch_id, body.year_id)
    lock_school_for_write(db, institution)
    admission_number = body.admission_number or next_admission_number(db, institution)
    student = Student(institution_id=institution, admission_number=admission_number,
                      mobile=normalize_mobile(body.mobile),
                      **body.model_dump(exclude={"admission_number", "photo_data", "mobile"}))
    db.add(student)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "The record conflicts with existing school data") from error
    if body.photo_data:
        save_student_photo(db, institution, student.id, body.photo_data)
    save(db)
    return student


@app.put("/api/v1/student-photo", status_code=204)
def replace_student_photo(body: StudentPhotoInput, db: DB, institution: Admin):
    student = db.scalar(select(Student).where(Student.id == body.student_id, Student.institution_id == institution))
    if student is None:
        raise HTTPException(404, "Student not found")
    save_student_photo(db, institution, student.id, body.photo_data)
    save(db)


@app.put("/api/v1/student-mobile", status_code=204)
def replace_student_mobile(body: StudentMobileInput, db: DB, institution: Admin):
    student = db.scalar(select(Student).where(Student.id == body.student_id, Student.institution_id == institution))
    if student is None:
        raise HTTPException(404, "Student not found")
    student.mobile = normalize_mobile(body.mobile)
    save(db)


@app.get("/api/v1/student-photo")
def student_photo(student_id: UUID, db: DB, auth: Auth):
    role = auth[3].role
    if role == "school_admin":
        allowed = db.scalar(select(Student.id).where(Student.id == student_id, Student.institution_id == auth[2].id))
    elif role in {"guardian", "demo_student"}:
        allowed = db.execute(portal_students(auth).where(Student.id == student_id)).one_or_none()
    else:
        allowed = None
    photo = db.scalar(select(StudentPhoto).where(StudentPhoto.student_id == student_id).options(undefer(StudentPhoto.content))) if allowed is not None else None
    if photo is None or photo.institution_id != auth[2].id:
        raise HTTPException(404, "Photograph not found")
    return Response(content=photo.content, media_type=photo.media_type, headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline",
    })


def next_admission_number(db: Session, institution: UUID):
    prefix = datetime.now(admission_timezone).strftime("%y") + admission_school_code
    existing = db.scalars(select(Student.admission_number).where(
        Student.institution_id == institution, Student.admission_number.startswith(prefix, autoescape=True),
    ))
    sequence = max((int(number[len(prefix):]) for number in existing
                    if re.fullmatch(r"[0-9]+", number[len(prefix):])), default=0)
    return f"{prefix}{sequence + 1:04d}"


@app.get("/api/v1/academic-setup", response_model=AcademicSetup)
def academic_setup(db: DB, institution: Admin):
    return AcademicSetup(
        classes=list(db.scalars(select(SchoolClass).where(SchoolClass.institution_id == institution)
                                .order_by(SchoolClass.name, SchoolClass.id))),
        sections=list(db.scalars(select(Section).where(Section.institution_id == institution)
                                 .order_by(Section.name, Section.id))),
    )


@app.post("/api/v1/classes", status_code=201, response_model=ClassRecord)
def create_class(body: ClassInput, db: DB, institution: Admin):
    validate_scope(db, institution, body.branch_id, body.year_id)
    classroom = SchoolClass(institution_id=institution, **body.model_dump())
    db.add(classroom)
    save(db)
    return classroom


@app.post("/api/v1/sections", status_code=201, response_model=SectionRecord)
def create_section(body: SectionInput, db: DB, institution: Admin):
    classroom = db.scalar(select(SchoolClass).where(SchoolClass.id == body.class_id,
                                                   SchoolClass.institution_id == institution))
    if not classroom:
        raise HTTPException(422, "Select a class from this school")
    section = Section(institution_id=institution, branch_id=classroom.branch_id,
                      year_id=classroom.year_id, **body.model_dump())
    db.add(section)
    save(db)
    return section


@app.put("/api/v1/enrollment", status_code=204)
def place_student(body: EnrollmentInput, db: DB, institution: Admin):
    student = db.scalar(select(Student).where(Student.id == body.student_id,
                                              Student.institution_id == institution).with_for_update())
    if not student:
        raise HTTPException(404, "Student not found")
    section = db.scalar(select(Section).where(Section.id == body.section_id, Section.institution_id == institution,
                                              Section.branch_id == student.branch_id, Section.year_id == student.year_id))
    if not section:
        raise HTTPException(422, "Select a section for this student's branch and academic year")
    enrollment = db.get(Enrollment, student.id)
    if enrollment:
        enrollment.section_id = section.id
    else:
        db.add(Enrollment(student_id=student.id, institution_id=institution, branch_id=student.branch_id,
                          year_id=student.year_id, section_id=section.id))
    save(db)


Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


class SchoolAccountInput(Named):
    email: Email
    password: Annotated[str, StringConstraints(min_length=12, max_length=256)]


class TeacherInput(SchoolAccountInput):
    teaching_subject: Label | None = None


class ReportReviewerInput(SchoolAccountInput):
    role: Literal["coordinator", "principal"]


class SchoolAccountRecord(NamedRecord):
    email: str


class TeacherRecord(SchoolAccountRecord):
    teaching_subject: str | None = None


class AssignmentInput(BaseModel):
    account_id: UUID
    section_id: UUID
    assigned: bool


class StaffSetup(BaseModel):
    teachers: list[TeacherRecord]
    assignments: list[AssignmentInput]


class AttendanceSection(NamedRecord):
    class_id: UUID
    class_name: str
    branch_name: str
    year_name: str


AttendanceStatus = Enum("AttendanceStatus", {status: status for status in ATTENDANCE_STATUSES}, type=str)


class AttendanceRow(NamedRecord):
    admission_number: str
    approved_leave: bool = False
    status: AttendanceStatus | None


class AttendanceInput(BaseModel):
    section_id: UUID
    day: date
    lesson_id: UUID | None = None
    marks: dict[UUID, AttendanceStatus] = Field(min_length=1, max_length=500)


@app.get("/api/v1/staff-setup", response_model=StaffSetup)
def staff_setup(db: DB, institution: Admin):
    teachers = db.execute(
        select(Account.id, Account.name, Account.email, Membership.teaching_subject)
        .join(Membership, Membership.account_id == Account.id)
        .where(Membership.institution_id == institution, Membership.role == "teacher", Account.active.is_(True))
        .order_by(Account.name, Account.email)
    )
    assignments = db.scalars(select(TeacherSection).where(TeacherSection.institution_id == institution))
    return StaffSetup(
        teachers=[TeacherRecord.model_validate(teacher) for teacher in teachers.mappings()],
        assignments=[AssignmentInput(account_id=item.account_id, section_id=item.section_id, assigned=True)
                     for item in assignments],
    )


@app.post("/api/v1/teachers", status_code=201, response_model=TeacherRecord)
def create_teacher(body: TeacherInput, db: DB, institution: Admin):
    account = create_school_account(body, db, institution, "teacher", teaching_subject=body.teaching_subject)
    return TeacherRecord(id=account.id, name=account.name, email=account.email, teaching_subject=body.teaching_subject)


def create_school_account(body: SchoolAccountInput, db: Session, institution: UUID, role: str,
                          *, teaching_subject: str | None = None):
    account = Account(name=body.name, email=body.email.lower(), password_hash=hasher.hash(body.password))
    db.add(account)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "This email is already registered") from error
    db.add(Membership(account_id=account.id, institution_id=institution, role=role, teaching_subject=teaching_subject))
    save(db)
    return account


def find_section(db: Session, institution: UUID, section_id: UUID, *, lock: bool = False):
    query = select(Section).where(Section.institution_id == institution, Section.id == section_id)
    section = db.scalar(query.with_for_update() if lock else query)
    if section is None:
        raise HTTPException(404, "Section not found")
    return section


@app.put("/api/v1/teacher-assignment", status_code=204)
def assign_teacher(body: AssignmentInput, db: DB, institution: Admin):
    section = find_section(db, institution, body.section_id, lock=True)
    member = db.get(Membership, (body.account_id, institution))
    if not member or member.role != "teacher":
        raise HTTPException(404, "Teacher not found")
    existing = db.get(TeacherSection, (body.account_id, section.id))
    if body.assigned and existing is None:
        db.add(TeacherSection(account_id=body.account_id, institution_id=institution,
                              branch_id=section.branch_id, year_id=section.year_id, section_id=section.id))
    elif not body.assigned and existing is not None:
        db.delete(existing)
    save(db)


def staff_role(auth: Auth):
    role = auth[3].role
    if role not in {"school_admin", "teacher"}:
        raise HTTPException(403, "School staff access required")
    return role


def assigned_to(account_id: UUID):
    return select(TeacherSection.section_id).where(
        TeacherSection.account_id == account_id, TeacherSection.institution_id == Section.institution_id,
    )


@app.get("/api/v1/attendance-sections", response_model=list[AttendanceSection])
def attendance_sections(db: DB, auth: Auth):
    role = staff_role(auth)
    query = (
        select(Section.id, Section.name, Section.class_id, SchoolClass.name.label("class_name"),
               Branch.name.label("branch_name"), AcademicYear.name.label("year_name"))
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .join(Branch, Branch.id == Section.branch_id)
        .join(AcademicYear, AcademicYear.id == Section.year_id)
        .where(Section.institution_id == auth[2].id)
        .order_by(AcademicYear.name, Branch.name, SchoolClass.name, Section.name)
    )
    if role == "teacher":
        query = query.where(Section.id.in_(assigned_to(auth[1].id)))
    return list(db.execute(query).mappings())


def attendance_scope(db: Session, auth: StaffSession, section_id: UUID, *, lock: bool = False):
    role = staff_role(auth)
    section = find_section(db, auth[2].id, section_id, lock=lock)
    if role == "teacher" and db.get(TeacherSection, (auth[1].id, section.id)) is None:
        raise HTTPException(403, "You are not assigned to this section")
    return section


def approved_leave_on(institution, student, day):
    return select(StudentLeave.id).where(
        StudentLeave.institution_id == institution, StudentLeave.student_id == student,
        StudentLeave.status.in_(("Approved", "Cancellation requested")),
        StudentLeave.starts_on <= day, StudentLeave.ends_on >= day,
    ).exists()


def attendance_roster(section: Section, day: date, lesson_id: UUID | None = None):
    table = PeriodAttendance if lesson_id else DailyAttendance
    scope = (table.section_id == section.id) & (table.day == day)
    if lesson_id:
        scope &= PeriodAttendance.lesson_id == lesson_id
    leave = (
        and_(table.status.is_(None), Enrollment.section_id == section.id,
             approved_leave_on(section.institution_id, Student.id, day))
        if not lesson_id else False
    )
    status = case((leave, "leave"), else_=table.status).label("status")
    return (
        select(Student.id, Student.name, Student.admission_number, status, case((leave, True), else_=False).label("approved_leave"))
        .outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(table, (table.student_id == Student.id) & scope)
        .where(Student.institution_id == section.institution_id,
               or_(Enrollment.section_id == section.id, table.student_id.is_not(None)))
        .order_by(Student.name, Student.id)
    )


@app.get("/api/v1/attendance", response_model=list[AttendanceRow])
def attendance(section_id: UUID, day: date, db: DB, auth: Auth, lesson_id: UUID | None = None):
    section = attendance_scope(db, auth, section_id)
    lesson = period_scope(db, auth, section, day, lesson_id) if lesson_id else None
    query = attendance_roster(section, day, lesson_id)
    if lesson and lesson.archived:
        query = query.where(PeriodAttendance.student_id.is_not(None))
    return list(db.execute(query).mappings())


@app.put("/api/v1/attendance", status_code=204)
def mark_attendance(body: AttendanceInput, db: DB, auth: Auth):
    role = staff_role(auth)
    lock_school_for_write(db, auth[2].id)
    section = attendance_scope(db, auth, body.section_id, lock=True)
    lesson = period_scope(db, auth, section, body.day, body.lesson_id) if body.lesson_id else None
    if lesson and lesson.archived:
        raise HTTPException(409, "Archived period records are read-only")
    db.scalars(
        select(Student.id).where(Student.institution_id == section.institution_id, Student.id.in_(body.marks))
        .order_by(Student.id).with_for_update()
    ).all()
    student_ids = set(db.scalars(attendance_roster(section, body.day, body.lesson_id).where(Student.id.in_(body.marks))))
    if student_ids != body.marks.keys():
        raise HTTPException(422, "Every student must belong to the selected attendance roster")
    table = PeriodAttendance if lesson else DailyAttendance
    query = select(table).where(table.section_id == section.id, table.day == body.day, table.student_id.in_(body.marks))
    if lesson:
        query = query.where(PeriodAttendance.lesson_id == lesson.id)
    current = {mark.student_id: mark for mark in db.scalars(query)}
    if role == "teacher" and any(student_id in current and current[student_id].status != status.value
                                      for student_id, status in body.marks.items()):
        raise HTTPException(409, "Request a correction to change a saved attendance mark")
    now = datetime.now(timezone.utc)
    for student_id, status in body.marks.items():
        entry = current.get(student_id)
        if entry is None:
            fields = dict(section_id=section.id, student_id=student_id, day=body.day,
                          institution_id=section.institution_id, branch_id=section.branch_id, year_id=section.year_id)
            entry = PeriodAttendance(lesson_id=lesson.id, **fields) if lesson else DailyAttendance(**fields)
            db.add(entry)
        if entry.status != status.value:
            entry.status = status.value
            entry.marked_by = auth[1].id
            entry.updated_at = now
    save(db)

class LessonInput(BaseModel):
    id: UUID | None = None
    section_id: UUID
    teacher_id: UUID
    subject: Label
    room: Label
    weekday: int = Field(ge=1, le=7)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, lt=1440)


class LessonRecord(LessonInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    teacher_name: str


class AttendancePeriod(LessonRecord):
    archived: bool


def period_query(section: Section, day: date, auth: StaffSession):
    marked = select(PeriodAttendance.lesson_id).where(
        PeriodAttendance.lesson_id == TimetableLesson.id, PeriodAttendance.day == day,
    ).exists()
    query = select(TimetableLesson).where(
        TimetableLesson.section_id == section.id, TimetableLesson.institution_id == section.institution_id,
        TimetableLesson.weekday == day.isoweekday(), or_(TimetableLesson.archived.is_(False), marked),
    )
    if auth[3].role == "teacher":
        query = query.where(TimetableLesson.teacher_id == auth[1].id)
    return query


def period_scope(db: Session, auth: StaffSession, section: Section, day: date, lesson_id: UUID):
    lesson = db.scalar(period_query(section, day, auth).where(TimetableLesson.id == lesson_id))
    if lesson is None:
        raise HTTPException(404, "No accessible period was scheduled for this date")
    return lesson


@app.get("/api/v1/attendance-periods", response_model=list[AttendancePeriod])
def attendance_periods(section_id: UUID, day: date, db: DB, auth: Auth):
    section = attendance_scope(db, auth, section_id)
    query = (period_query(section, day, auth)
             .with_only_columns(TimetableLesson.id, TimetableLesson.section_id, TimetableLesson.teacher_id,
                                TimetableLesson.subject, TimetableLesson.room, TimetableLesson.weekday,
                                TimetableLesson.start_minute, TimetableLesson.end_minute, TimetableLesson.archived,
                                Account.name.label("teacher_name"))
             .join(Account, Account.id == TimetableLesson.teacher_id)
             .order_by(TimetableLesson.start_minute, TimetableLesson.id))
    return list(db.execute(query).mappings())


@app.get("/api/v1/timetable", response_model=list[LessonRecord])
def timetable(section_id: UUID, db: DB, auth: Auth):
    section = attendance_scope(db, auth, section_id)
    return section_lessons(db, section.institution_id, section.id)


def section_lessons(db: Session, institution_id: UUID, section_id: UUID):
    lessons = db.execute(
        select(TimetableLesson.id, TimetableLesson.section_id, TimetableLesson.teacher_id,
               TimetableLesson.subject, TimetableLesson.room, TimetableLesson.weekday,
               TimetableLesson.start_minute, TimetableLesson.end_minute, Account.name.label("teacher_name"))
        .join(Account, Account.id == TimetableLesson.teacher_id)
        .where(TimetableLesson.institution_id == institution_id, TimetableLesson.section_id == section_id,
               TimetableLesson.archived.is_(False))
        .order_by(TimetableLesson.weekday, TimetableLesson.start_minute)
    )
    return list(lessons.mappings())


def lock_school_for_write(db: Session, institution: UUID):
    # Serialize school-level allocations before querying on either supported database.
    db.execute(update(Institution).where(Institution.id == institution).values(name=Institution.name))


@app.put("/api/v1/timetable", status_code=204)
def save_lesson(body: LessonInput, db: DB, institution: Admin):
    if body.start_minute >= body.end_minute:
        raise HTTPException(422, "End time must be after start time")
    lock_school_for_write(db, institution)
    section = find_section(db, institution, body.section_id, lock=True)
    teacher = db.get(Account, body.teacher_id)
    member = db.get(Membership, (body.teacher_id, institution))
    if not teacher or not teacher.active or not member or member.role != "teacher" or not db.get(
        TeacherSection, (body.teacher_id, section.id)
    ):
        raise HTTPException(422, "Select an active teacher assigned to this section")

    lesson = None
    if body.id:
        lesson = db.scalar(select(TimetableLesson).where(TimetableLesson.id == body.id,
                                                         TimetableLesson.institution_id == institution,
                                                         TimetableLesson.section_id == section.id,
                                                         TimetableLesson.archived.is_(False)))
        if lesson is None:
            raise HTTPException(404, "Lesson not found")
        if has_period_history(db, lesson.id):
            raise HTTPException(409, "This lesson has recorded attendance. Remove it from the timetable and add a replacement.")

    room_key = " ".join(body.room.split()).casefold()
    conflicts = select(TimetableLesson.id).where(
        TimetableLesson.institution_id == institution, TimetableLesson.weekday == body.weekday,
        TimetableLesson.archived.is_(False),
        TimetableLesson.year_id == section.year_id,
        TimetableLesson.start_minute < body.end_minute, TimetableLesson.end_minute > body.start_minute,
        or_(TimetableLesson.section_id == section.id, TimetableLesson.teacher_id == body.teacher_id,
            and_(TimetableLesson.branch_id == section.branch_id, TimetableLesson.room_key == room_key)),
    )
    if lesson:
        conflicts = conflicts.where(TimetableLesson.id != lesson.id)
    if db.scalar(conflicts.limit(1)):
        raise HTTPException(409, "The section, teacher, or room already has a lesson during this time")

    values = body.model_dump(exclude={"id"})
    if lesson is None:
        db.add(TimetableLesson(institution_id=institution, branch_id=section.branch_id,
                               year_id=section.year_id, room_key=room_key, **values))
    else:
        for field, value in values.items():
            setattr(lesson, field, value)
        lesson.room_key = room_key
    save(db)


@app.delete("/api/v1/timetable", status_code=204)
def remove_lesson(lesson_id: UUID, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    lesson = db.scalar(select(TimetableLesson).where(TimetableLesson.id == lesson_id,
                                                     TimetableLesson.institution_id == institution,
                                                     TimetableLesson.archived.is_(False)))
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    if has_period_history(db, lesson.id):
        lesson.archived = True
    else:
        db.delete(lesson)
    save(db)


def has_period_history(db: Session, lesson_id: UUID):
    return db.scalar(select(PeriodAttendance.lesson_id).where(PeriodAttendance.lesson_id == lesson_id).limit(1)) is not None



class GuardianLink(BaseModel):
    account_id: UUID
    admission_number: Admission
    linked: bool


class GuardianSetup(BaseModel):
    accounts: list[SchoolAccountRecord]
    links: list[GuardianLink]


class AttendanceHistory(BaseModel):
    day: date
    status: AttendanceStatus


class PeriodHistory(AttendanceHistory):
    lesson_id: UUID
    subject: str
    start_minute: int
    end_minute: int


MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
EncodedDocument = Annotated[str, StringConstraints(min_length=1, max_length=4 * ((MAX_DOCUMENT_BYTES + 2) // 3))]
MAX_STUDY_VIDEO_BYTES = 10 * 1024 * 1024
EncodedStudyFile = Annotated[str, StringConstraints(min_length=1, max_length=4 * ((MAX_STUDY_VIDEO_BYTES + 2) // 3))]


class ClassPostInput(BaseModel):
    section_id: UUID
    id: UUID | None = None
    kind: Literal["diary", "homework"]
    title: Label
    subject: Label
    details: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    due_on: date | None = None
    published: bool = False
    submission_mode: Literal["none", "online", "offline"] = "none"
    maximum_marks: Annotated[Decimal, Field(gt=0, max_digits=7, decimal_places=2)] | None = None


class ClassPostWrite(ClassPostInput):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None
    remove_attachment: bool = False


class ClassPostRecord(ClassPostInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    can_edit: bool = False
    maximum_marks: float | None = None
    attachment_name: str | None = None


AnnouncementCategory = Literal["General", "Academic", "Fee Related", "Examination", "Attendance", "Transport",
                               "Holiday", "Emergency", "School Events", "Administrative"]


class AnnouncementInput(BaseModel):
    id: UUID | None = None
    section_id: UUID | None = None
    target_branch_id: UUID | None = None
    target_class_id: UUID | None = None
    target_group: Literal["parents", "teachers", "employees"] | None = None
    target_admission_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] | None = None
    circular_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40,
                                                     pattern=r"^[A-Za-z0-9][A-Za-z0-9/._-]*$")] | None = None
    title: Label
    details: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    publish_time: time | None = None
    publish_on: date | None = None
    expires_on: date | None = None
    category: AnnouncementCategory = "General"
    priority: Literal["Normal", "High", "Urgent"] = "Normal"


class AnnouncementWrite(AnnouncementInput):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None
    remove_attachment: bool = False


class AnnouncementRecord(AnnouncementInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    publication_timezone: str = admission_timezone.key
    is_read: bool = False
    target_branch_name: str | None = None
    target_class_name: str | None = None
    publisher_name: str | None = None
    academic_year_id: UUID | None = None
    academic_year: str | None = None
    attachment_name: str | None = None


class ExamResult(BaseModel):
    id: UUID
    title: str
    subject: str
    day: date
    max_marks: float
    marks: float


class HomeworkRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    post_id: UUID
    student_id: UUID
    response: str
    file_name: str | None
    submitted_at: datetime
    late: bool
    marks: float | None
    grade: str
    feedback: str
    reviewed_at: datetime | None


class HomeworkReminder(BaseModel):
    post_id: UUID
    title: str
    subject: str
    due_on: date
    days_remaining: int


def pending_homework_reminders(posts: list[ClassPost], submissions: list[HomeworkSubmission], today: date):
    handed_in = {item.post_id for item in submissions}
    reminders = [
        HomeworkReminder(post_id=post.id, title=post.title, subject=post.subject, due_on=post.due_on,
                         days_remaining=(post.due_on - today).days)
        for post in posts
        if post.kind == "homework" and post.published and post.submission_mode != "none"
        and post.id not in handed_in and post.due_on and post.due_on <= today + timedelta(days=3)
    ]
    return sorted(reminders, key=lambda item: (abs(item.days_remaining), item.days_remaining, item.title, item.post_id))


class ChildOverview(BaseModel):
    attendance: list[AttendanceHistory]
    period_attendance: list[PeriodHistory]
    timetable: list[LessonRecord]
    class_posts: list[ClassPostRecord]
    homework_submissions: list[HomeworkRecord]
    homework_reminders: list[HomeworkReminder]
    announcements: list[AnnouncementRecord]
    circulars: list[AnnouncementRecord]
    exam_results: list[ExamResult]
    report_cards: list[ReportCardRecord]


def class_posts_query(section: UUID, institution: UUID):
    return select(ClassPost).where(ClassPost.section_id == section, ClassPost.institution_id == institution)


@app.post("/api/v1/guardians", status_code=201, response_model=SchoolAccountRecord)
def create_guardian(body: SchoolAccountInput, db: DB, institution: Admin):
    return create_school_account(body, db, institution, "guardian")


@app.get("/api/v1/guardian-setup", response_model=GuardianSetup)
def guardian_setup(db: DB, institution: Admin):
    accounts = db.scalars(select(Account).join(Membership, Membership.account_id == Account.id)
                         .where(Membership.institution_id == institution, Membership.role == "guardian")
                         .order_by(Account.name, Account.id))
    links = db.execute(select(GuardianStudent.account_id, Student.admission_number)
                       .join(Student, Student.id == GuardianStudent.student_id)
                       .where(GuardianStudent.institution_id == institution))
    return GuardianSetup(
        accounts=[SchoolAccountRecord.model_validate(account) for account in accounts],
        links=[GuardianLink(account_id=account_id, admission_number=number, linked=True)
               for account_id, number in links],
    )


@app.put("/api/v1/guardian-link", status_code=204)
def change_guardian_link(body: GuardianLink, db: DB, institution: Admin):
    member = db.get(Membership, (body.account_id, institution))
    if not member or member.role != "guardian":
        raise HTTPException(404, "Guardian account not found")
    student = db.scalar(select(Student).where(Student.institution_id == institution,
                                              Student.admission_number == body.admission_number).with_for_update())
    if not student:
        raise HTTPException(404, "Student admission number not found")
    link = db.get(GuardianStudent, (body.account_id, student.id))
    if body.linked and link is None:
        db.add(GuardianStudent(account_id=body.account_id, student_id=student.id, institution_id=institution,
                               branch_id=student.branch_id, year_id=student.year_id))
    elif not body.linked and link is not None:
        db.delete(link)
    save(db)


def portal_students(auth: StaffSession):
    if auth[3].role == "demo_student":
        signed_in = select(DemoStudentLogin.student_id).where(
            DemoStudentLogin.account_id == auth[1].id, DemoStudentLogin.institution_id == auth[2].id,
        )
        shared_mobile = select(Student.mobile).where(Student.id.in_(signed_in), Student.mobile.is_not(None)).limit(1).scalar_subquery()
        return select(Student.id, Student.name).where(
            Student.institution_id == auth[2].id,
            or_(Student.id.in_(signed_in), and_(shared_mobile.is_not(None), Student.mobile == shared_mobile)),
        )
    if auth[3].role != "guardian":
        raise HTTPException(403, "Family or student access required")
    return (
        select(Student.id, Student.name).join(GuardianStudent, GuardianStudent.student_id == Student.id)
        .where(GuardianStudent.account_id == auth[1].id, GuardianStudent.institution_id == auth[2].id)
    )


@app.get("/api/v1/family", response_model=list[FamilyStudent])
def family(db: DB, auth: Auth):
    linked = portal_students(auth).subquery()
    rows = db.execute(
        select(linked.c.id, linked.c.name, Student.admission_number, SchoolClass.name.label("grade"),
               Section.name.label("section_name"), StudentPhoto.student_id.is_not(None).label("has_photo"))
        .join(Student, Student.id == linked.c.id)
        .outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(Section, Section.id == Enrollment.section_id)
        .outerjoin(SchoolClass, SchoolClass.id == Section.class_id)
        .outerjoin(StudentPhoto, StudentPhoto.student_id == Student.id)
        .order_by(Student.name, Student.id)
    ).mappings()
    return [FamilyStudent.model_validate(row) for row in rows]


def approved_leave_register_days(institution: UUID, section_id: UUID, student_id: UUID):
    register = aliased(DailyAttendance)
    mark_exists = select(DailyAttendance.day).where(
        DailyAttendance.institution_id == institution, DailyAttendance.student_id == student_id,
        DailyAttendance.day == register.day,
    ).exists()
    enrolled = select(Enrollment.student_id).where(
        Enrollment.section_id == section_id, Enrollment.student_id == student_id,
    ).exists()
    return select(register.day).where(
        register.institution_id == institution, register.section_id == section_id, enrolled,
        ~mark_exists, approved_leave_on(institution, student_id, register.day),
    ).distinct()


@app.get("/api/v1/family/child", response_model=ChildOverview)
def family_child(student_id: UUID, db: DB, auth: Auth):
    student = db.execute(portal_students(auth).add_columns(Student.branch_id).where(Student.id == student_id)).one_or_none()
    if student is None:
        raise HTTPException(404, "Linked student not found")
    enrollment = db.get(Enrollment, student_id)
    attendance = list(db.execute(
        select(DailyAttendance.day, DailyAttendance.status)
        .where(DailyAttendance.student_id == student_id, DailyAttendance.institution_id == auth[2].id)
        .order_by(DailyAttendance.day.desc(), DailyAttendance.updated_at.desc()).limit(90)
    ))
    if enrollment:
        days = approved_leave_register_days(auth[2].id, enrollment.section_id, student_id).subquery()
        attendance.extend((day, "leave") for day in db.scalars(select(days.c.day).order_by(days.c.day.desc()).limit(90)))
        attendance.sort(key=lambda record: record[0], reverse=True)
        attendance = attendance[:90]
    periods = db.execute(
        select(PeriodAttendance.day, PeriodAttendance.status, PeriodAttendance.lesson_id,
               TimetableLesson.subject, TimetableLesson.start_minute, TimetableLesson.end_minute)
        .join(TimetableLesson, TimetableLesson.id == PeriodAttendance.lesson_id)
        .where(PeriodAttendance.student_id == student_id, PeriodAttendance.institution_id == auth[2].id)
        .order_by(PeriodAttendance.day.desc(), TimetableLesson.start_minute, PeriodAttendance.lesson_id).limit(90)
    ).mappings()
    posts = []
    if enrollment:
        query = class_posts_query(enrollment.section_id, auth[2].id).where(ClassPost.published.is_(True))
        posts = list(db.scalars(query.order_by(ClassPost.created_at.desc(), ClassPost.id).limit(100)))
    submissions = student_homework(db, auth[2].id, student_id, posts)
    reminders = pending_homework_reminders(posts, submissions, datetime.now(admission_timezone).date())
    return ChildOverview(attendance=[AttendanceHistory(day=day, status=status) for day, status in attendance],
                         period_attendance=[PeriodHistory.model_validate(row) for row in periods],
                         timetable=section_lessons(db, auth[2].id, enrollment.section_id) if enrollment else [],
                         class_posts=posts,
                         homework_submissions=submissions, homework_reminders=reminders,
                         announcements=read_announcements(
                             db, auth, [enrollment.section_id] if enrollment else [], [student.branch_id], [student_id],
                         ),
                         circulars=read_announcements(
                             db, auth, [enrollment.section_id] if enrollment else [], [student.branch_id], [student_id],
                             circulars=True,
                         ),
                         exam_results=student_exam_results(db, auth[2].id, student_id),
                         report_cards=published_report_cards(db, auth[2].id, student_id))


@app.get("/api/v1/class-posts", response_model=list[ClassPostRecord])
def class_posts(section_id: UUID, db: DB, auth: Auth):
    section = attendance_scope(db, auth, section_id)
    admin = auth[3].role == "school_admin"
    query = class_posts_query(section.id, section.institution_id)
    if not admin:
        query = query.where(or_(ClassPost.published.is_(True), ClassPost.author_id == auth[1].id))
    rows = db.scalars(query.order_by(ClassPost.created_at.desc(), ClassPost.id).limit(100))
    return [ClassPostRecord.model_validate(post).model_copy(update={"can_edit": admin or post.author_id == auth[1].id})
            for post in rows]


@app.put("/api/v1/class-posts", status_code=204)
def save_class_post(body: ClassPostWrite, db: DB, auth: Auth):
    section = attendance_scope(db, auth, body.section_id, lock=True)
    if body.kind == "homework" and body.due_on is None:
        raise HTTPException(422, "Homework needs a due date")
    values = body.model_dump(exclude={"id", "section_id", "attachment_name", "attachment_data", "remove_attachment"})
    if bool(body.attachment_name) != bool(body.attachment_data) or (body.remove_attachment and body.attachment_data):
        raise HTTPException(422, "Choose one attachment action")
    if body.attachment_data:
        contents, media_type = decode_document(body.attachment_data)
        values.update(attachment_name=body.attachment_name, attachment_type=media_type, attachment_content=contents)
    elif body.remove_attachment:
        values.update(attachment_name=None, attachment_type=None, attachment_content=None)
    if body.kind == "diary":
        values["due_on"] = None
        values["submission_mode"] = "none"
    if values["submission_mode"] == "none":
        values["maximum_marks"] = None
    if body.id is None:
        db.add(ClassPost(section_id=section.id, institution_id=section.institution_id, branch_id=section.branch_id,
                         year_id=section.year_id, author_id=auth[1].id, created_at=datetime.now(timezone.utc), **values))
    else:
        post = db.scalar(class_posts_query(section.id, section.institution_id).where(ClassPost.id == body.id))
        if post is None or (auth[3].role != "school_admin" and post.author_id != auth[1].id):
            raise HTTPException(404, "Class post not found")
        if (post.submission_mode != values["submission_mode"] or post.maximum_marks != values["maximum_marks"]) and db.scalar(
            select(HomeworkSubmission.student_id).where(HomeworkSubmission.post_id == post.id).limit(1)
        ):
            raise HTTPException(409, "Submission type and maximum marks cannot change after work is handed in")
        for field, value in values.items():
            setattr(post, field, value)
    save(db)



@app.get("/api/v1/class-post-attachment")
def class_post_attachment(post_id: UUID, db: DB, auth: Auth):
    post = db.scalar(select(ClassPost).where(
        ClassPost.id == post_id, ClassPost.institution_id == auth[2].id,
    ).options(undefer(ClassPost.attachment_content)))
    if not post or not post.attachment_name:
        raise HTTPException(404, "Attachment not found")
    role = auth[3].role
    if role in {"school_admin", "teacher"}:
        attendance_scope(db, auth, post.section_id)
        if not post.published and role == "teacher" and post.author_id != auth[1].id:
            raise HTTPException(404, "Attachment not found")
    else:
        linked = portal_students(auth).join(Enrollment, Enrollment.student_id == Student.id).where(
            Enrollment.section_id == post.section_id,
        ).limit(1)
        if not post.published or not db.execute(linked).first():
            raise HTTPException(404, "Attachment not found")
    return Response(post.attachment_content, media_type=post.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(post.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


def announcement_clock():
    return datetime.now(timezone.utc)


def published_announcements(query, auth: StaffSession, section_ids, branch_ids, student_ids):
    now = announcement_clock()
    today = now.astimezone(admission_timezone).date()
    class_ids = select(Section.class_id).where(Section.id.in_(section_ids))
    groups = {
        "guardian": ("parents",),
        "teacher": ("teachers", "employees"),
        "coordinator": ("employees",),
        "principal": ("employees",),
    }.get(auth[3].role, ())
    return query.where(
        Announcement.publish_on <= today,
        or_(Announcement.publish_at.is_(None), Announcement.publish_at <= now),
        or_(Announcement.expires_on.is_(None), Announcement.expires_on >= today),
        or_(
            and_(Announcement.section_id.is_(None), Announcement.target_branch_id.is_(None),
                 Announcement.target_class_id.is_(None), Announcement.target_student_id.is_(None),
                 Announcement.target_group.is_(None)),
            Announcement.section_id.in_(section_ids),
            Announcement.target_class_id.in_(class_ids),
            Announcement.target_branch_id.in_(branch_ids),
            Announcement.target_student_id.in_(student_ids),
            Announcement.target_group.in_(groups),
        ),
    )


def announcement_audience(auth: StaffSession, student_id: UUID | None = None):
    if auth[3].role == "teacher":
        sections = select(TeacherSection.section_id).where(
            TeacherSection.institution_id == auth[2].id, TeacherSection.account_id == auth[1].id,
        )
        return sections, select(Section.branch_id).where(Section.id.in_(sections)), ()
    if auth[3].role in {"coordinator", "principal"}:
        return (), (), ()
    students = portal_students(auth)
    if student_id is not None:
        students = students.where(Student.id == student_id)
    sections = select(Enrollment.section_id).where(Enrollment.student_id.in_(students.with_only_columns(Student.id)))
    return sections, students.with_only_columns(Student.branch_id), students.with_only_columns(Student.id)


def publication_time(publish_at: datetime | None):
    if publish_at is None:
        return None
    # SQLite returns naive timestamps for UTC values written to this column.
    instant = publish_at if publish_at.tzinfo else publish_at.replace(tzinfo=timezone.utc)
    return instant.astimezone(admission_timezone).time()


def read_announcements(db: Session, auth: StaffSession, section_ids=(), branch_ids=(), student_ids=(), *, include_unpublished: bool = False, circulars: bool = False):
    read = select(AnnouncementRead.announcement_id).where(
        AnnouncementRead.announcement_id == Announcement.id, AnnouncementRead.account_id == auth[1].id,
    ).exists()
    query = (
        select(Announcement, read, Account.name, AcademicYear.id, AcademicYear.name, Branch.name, SchoolClass.name, Student.admission_number)
        .outerjoin(Account, Account.id == Announcement.publisher_id)
        .outerjoin(Student, Student.id == Announcement.target_student_id)
        .outerjoin(SchoolClass, SchoolClass.id == Announcement.target_class_id)
        .outerjoin(Branch, Branch.id == func.coalesce(Announcement.target_branch_id, SchoolClass.branch_id))
        .outerjoin(AcademicYear, AcademicYear.id == func.coalesce(Announcement.year_id, SchoolClass.year_id, Student.year_id))
        .where(Announcement.institution_id == auth[2].id)
    )
    if not include_unpublished:
        query = published_announcements(query, auth, section_ids, branch_ids, student_ids)
    if circulars:
        query = query.where(Announcement.circular_number.is_not(None)).order_by(
            Announcement.publish_on.desc().nulls_last(), Announcement.created_at.desc(), Announcement.id,
        )
    else:
        query = query.where(Announcement.circular_number.is_(None)).order_by(
            Announcement.created_at.desc(), Announcement.id,
        ).limit(100)
    rows = db.execute(query)
    return [
        AnnouncementRecord.model_validate(row).model_copy(update={
            "is_read": seen, "publisher_name": publisher, "academic_year_id": year_id, "academic_year": year,
            "publish_time": publication_time(row.publish_at),
            "target_branch_name": branch, "target_class_name": grade,
            "target_admission_number": admission if include_unpublished else None,
        })
        for row, seen, publisher, year_id, year, branch, grade, admission in rows
    ]


@app.get("/api/v1/announcements", response_model=list[AnnouncementRecord])
def announcements(db: DB, auth: Auth, kind: Literal["announcement", "circular"] = "announcement"):
    role = auth[3].role
    if role not in REPORT_ROLES:
        raise HTTPException(403, "School staff access required")
    if role == "school_admin":
        return read_announcements(db, auth, include_unpublished=True, circulars=kind == "circular")
    return read_announcements(db, auth, *announcement_audience(auth), circulars=kind == "circular")


class AnnouncementAcknowledgement(BaseModel):
    announcement_id: UUID


@app.put("/api/v1/announcement-read", status_code=204)
def acknowledge_announcement(body: AnnouncementAcknowledgement, db: DB, auth: Auth):
    query = select(Announcement.id).where(
        Announcement.id == body.announcement_id, Announcement.institution_id == auth[2].id,
    )
    if auth[3].role != "school_admin":
        query = published_announcements(query, auth, *announcement_audience(auth))
    lock_school_for_write(db, auth[2].id)
    if db.scalar(query.with_for_update()) is None:
        raise HTTPException(404, "Announcement not found")
    key = (body.announcement_id, auth[1].id)
    if db.get(AnnouncementRead, key) is None:
        db.add(AnnouncementRead(announcement_id=key[0], account_id=key[1], read_at=datetime.now(timezone.utc)))
        save(db)


@app.put("/api/v1/announcements", status_code=204)
def save_announcement(body: AnnouncementWrite, db: DB, institution: Admin, auth: Auth):
    if body.circular_number:
        lock_school_for_write(db, institution)
        duplicate = select(Announcement.id).where(
            Announcement.institution_id == institution, Announcement.circular_number == body.circular_number.upper(),
        )
        if body.id:
            duplicate = duplicate.where(Announcement.id != body.id)
        if db.scalar(duplicate):
            raise HTTPException(409, "This circular number is already in use")
    if body.expires_on and body.publish_on and body.expires_on < body.publish_on:
        raise HTTPException(422, "Expiry must be on or after the publish date")
    targets = (body.section_id, body.target_class_id, body.target_branch_id, body.target_group, body.target_admission_number)
    if sum(target is not None for target in targets) > 1:
        raise HTTPException(422, "Choose one audience")
    if body.target_branch_id and db.scalar(select(Branch.id).where(
        Branch.id == body.target_branch_id, Branch.institution_id == institution,
    )) is None:
        raise HTTPException(404, "Branch not found")
    if body.target_class_id and db.scalar(select(SchoolClass.id).where(
        SchoolClass.id == body.target_class_id, SchoolClass.institution_id == institution,
    )) is None:
        raise HTTPException(404, "Class not found")
    student_id = None
    if body.target_admission_number:
        student_id = db.scalar(select(Student.id).where(
            Student.institution_id == institution, Student.admission_number == body.target_admission_number,
        ))
        if student_id is None:
            raise HTTPException(404, "Student admission number not found")
    publish_at = None
    if body.publish_time is not None:
        if body.publish_on is None:
            raise HTTPException(422, "Choose a publish date before setting a time")
        if body.publish_time.tzinfo is not None or body.publish_time.second or body.publish_time.microsecond:
            raise HTTPException(422, "Enter a school-local publish time in hours and minutes")
        local = datetime.combine(body.publish_on, body.publish_time, tzinfo=admission_timezone)
        publish_at = local.astimezone(timezone.utc)
        if publish_at.astimezone(admission_timezone).replace(tzinfo=None) != local.replace(tzinfo=None):
            raise HTTPException(422, "This publish time does not exist in the school time zone")
    section = find_section(db, institution, body.section_id) if body.section_id else None
    supplied = body.model_fields_set
    values = body.model_dump(exclude={"id", "attachment_name", "attachment_data", "remove_attachment", "publish_time", "target_admission_number"})
    if body.circular_number:
        values["circular_number"] = body.circular_number.upper()
    values["target_student_id"] = student_id
    values["publish_at"] = publish_at
    values.update(branch_id=section.branch_id if section else None, year_id=section.year_id if section else None)
    if bool(body.attachment_name) != bool(body.attachment_data) or (body.remove_attachment and body.attachment_data):
        raise HTTPException(422, "Choose one attachment action")
    if body.attachment_data:
        contents, media_type = decode_document(body.attachment_data, allow_docx=body.circular_number is not None)
        values.update(attachment_name=body.attachment_name, attachment_type=media_type, attachment_content=contents)
    elif body.remove_attachment:
        values.update(attachment_name=None, attachment_type=None, attachment_content=None)
    if body.id is None:
        db.add(Announcement(institution_id=institution, created_at=datetime.now(timezone.utc),
                            publisher_id=auth[1].id if body.publish_on else None, **values))
    else:
        record = db.scalar(select(Announcement).where(Announcement.id == body.id,
                                                        Announcement.institution_id == institution).with_for_update())
        if record is None:
            raise HTTPException(404, "Announcement not found")
        if bool(record.circular_number) != bool(body.circular_number):
            raise HTTPException(422, "The record type cannot change")
        if body.publish_on and (record.publish_on is None or record.publisher_id is None):
            record.publisher_id = auth[1].id
        if "publish_time" not in supplied and body.publish_on == record.publish_on:
            values.pop("publish_at")
        for field, value in values.items():
            setattr(record, field, value)
    save(db)



@app.get("/api/v1/announcement-attachment")
def announcement_attachment(announcement_id: UUID, db: DB, auth: Auth):
    query = select(Announcement).where(
        Announcement.id == announcement_id, Announcement.institution_id == auth[2].id,
        Announcement.attachment_name.is_not(None),
    ).options(undefer(Announcement.attachment_content))
    if auth[3].role != "school_admin":
        query = published_announcements(query, auth, *announcement_audience(auth))
    item = db.scalar(query)
    if not item:
        raise HTTPException(404, "Attachment not found")
    return Response(item.attachment_content, media_type=item.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


Score = Annotated[Decimal, Field(ge=0, max_digits=7, decimal_places=2)]


class ExamInput(BaseModel):
    id: UUID | None = None
    section_id: UUID
    title: Label
    subject: Label
    day: date
    max_marks: Annotated[Decimal, Field(gt=0, max_digits=7, decimal_places=2)]


class ExamRecord(ExamInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    max_marks: float
    published: bool


class MarksInput(BaseModel):
    exam_id: UUID
    marks: dict[UUID, Score | None] = Field(min_length=1, max_length=500)


class MarkRow(NamedRecord):
    admission_number: str
    marks: float | None


class ExamPublication(BaseModel):
    exam_id: UUID
    published: bool


def find_exam(db: Session, institution: UUID, exam_id: UUID):
    exam = db.scalar(select(Exam).where(Exam.id == exam_id, Exam.institution_id == institution))
    if exam is None:
        raise HTTPException(404, "Exam not found")
    return exam


def unlocked_exam(exam: Exam):
    if exam.published:
        raise HTTPException(409, "Unpublish the results before making changes")


@app.get("/api/v1/exams", response_model=list[ExamRecord])
def exams(section_id: UUID, db: DB, auth: Auth):
    section = attendance_scope(db, auth, section_id)
    return list(db.scalars(select(Exam).where(Exam.section_id == section.id)
                           .order_by(Exam.day.desc(), Exam.title, Exam.id).limit(200)))


@app.put("/api/v1/exams", status_code=204)
def save_exam(body: ExamInput, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    section = find_section(db, institution, body.section_id)
    exam = find_exam(db, institution, body.id) if body.id else None
    values = body.model_dump(exclude={"id", "section_id"})
    if exam is None:
        db.add(Exam(section_id=section.id, institution_id=institution, branch_id=section.branch_id,
                    year_id=section.year_id, **values))
    else:
        if exam.section_id != section.id:
            raise HTTPException(422, "The exam belongs to another section")
        unlocked_exam(exam)
        largest = db.scalar(select(func.max(ExamMark.marks)).where(ExamMark.exam_id == exam.id))
        if largest is not None and largest > body.max_marks:
            raise HTTPException(422, "Maximum marks cannot be below a recorded score")
        for field, value in values.items():
            setattr(exam, field, value)
    save(db)


def exam_roster(exam: Exam):
    return (select(Student.id, Student.name, Student.admission_number, ExamMark.marks)
            .outerjoin(Enrollment, Enrollment.student_id == Student.id)
            .outerjoin(ExamMark, and_(ExamMark.student_id == Student.id, ExamMark.exam_id == exam.id))
            .where(Student.institution_id == exam.institution_id,
                   or_(Enrollment.section_id == exam.section_id, ExamMark.student_id.is_not(None)))
            .order_by(Student.name, Student.id))


@app.get("/api/v1/exam-marks", response_model=list[MarkRow])
def exam_marks(exam_id: UUID, db: DB, auth: Auth):
    staff_role(auth)
    exam = find_exam(db, auth[2].id, exam_id)
    attendance_scope(db, auth, exam.section_id)
    return list(db.execute(exam_roster(exam)).mappings())


@app.put("/api/v1/exam-marks", status_code=204)
def save_exam_marks(body: MarksInput, db: DB, auth: Auth):
    staff_role(auth)
    lock_school_for_write(db, auth[2].id)
    exam = find_exam(db, auth[2].id, body.exam_id)
    attendance_scope(db, auth, exam.section_id, lock=True)
    unlocked_exam(exam)
    if any(mark is not None and mark > exam.max_marks for mark in body.marks.values()):
        raise HTTPException(422, "A score exceeds the maximum marks")
    db.scalars(select(Student.id).where(Student.institution_id == exam.institution_id,
               Student.id.in_(body.marks)).order_by(Student.id).with_for_update()).all()
    permitted = set(db.scalars(exam_roster(exam).where(Student.id.in_(body.marks))))
    if permitted != body.marks.keys():
        raise HTTPException(422, "Every student must belong to this exam roster")

    existing = {mark.student_id: mark for mark in db.scalars(select(ExamMark).where(
        ExamMark.exam_id == exam.id, ExamMark.student_id.in_(body.marks),
    ))}
    for student_id, mark in body.marks.items():
        record = existing.get(student_id)
        if mark is None:
            if record is not None:
                db.delete(record)
        elif record is None:
            db.add(ExamMark(exam_id=exam.id, student_id=student_id, institution_id=exam.institution_id,
                            branch_id=exam.branch_id, year_id=exam.year_id, marks=mark, marked_by=auth[1].id))
        elif mark != record.marks:
            record.marks = mark
            record.marked_by = auth[1].id
    save(db)


@app.put("/api/v1/exam-publication", status_code=204)
def publish_exam(body: ExamPublication, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    exam = find_exam(db, institution, body.exam_id)
    exam.published = body.published
    save(db)


def student_exam_results(db: Session, institution: UUID, student_id: UUID):
    rows = db.execute(
        select(Exam.id, Exam.title, Exam.subject, Exam.day, Exam.max_marks, ExamMark.marks)
        .join(ExamMark, ExamMark.exam_id == Exam.id)
        .where(Exam.institution_id == institution, Exam.published.is_(True), ExamMark.student_id == student_id)
        .order_by(Exam.day.desc(), Exam.title, Exam.id).limit(100)
    ).mappings()
    return [ExamResult.model_validate(row) for row in rows]



REPORT_ROLES = {"school_admin", "teacher", "coordinator", "principal"}
REPORT_ADVANCE = {
    "draft": ("verified", {"teacher", "school_admin"}),
    "verified": ("coordinator_approved", {"coordinator"}),
    "coordinator_approved": ("principal_approved", {"principal"}),
    "principal_approved": ("published", {"school_admin"}),
}


def report_role(auth: StaffSession):
    role = auth[3].role
    if role not in REPORT_ROLES:
        raise HTTPException(403, "Report card staff access required")
    return role


def report_section(db: Session, auth: StaffSession, section_id: UUID):
    role = report_role(auth)
    return attendance_scope(db, auth, section_id) if role == "teacher" else find_section(db, auth[2].id, section_id)


@app.get("/api/v1/report-sections", response_model=list[AttendanceSection])
def report_sections(db: DB, auth: Auth):
    role = report_role(auth)
    if role in {"school_admin", "teacher"}:
        return attendance_sections(db, auth)
    query = (select(Section.id, Section.name, SchoolClass.name.label("class_name"),
                    Branch.name.label("branch_name"), AcademicYear.name.label("year_name"))
             .join(SchoolClass, SchoolClass.id == Section.class_id)
             .join(Branch, Branch.id == Section.branch_id).join(AcademicYear, AcademicYear.id == Section.year_id)
             .where(Section.institution_id == auth[2].id)
             .order_by(AcademicYear.name, Branch.name, SchoolClass.name, Section.name))
    return list(db.execute(query).mappings())


@app.post("/api/v1/report-reviewers", status_code=201, response_model=SchoolAccountRecord)
def add_report_reviewer(body: ReportReviewerInput, db: DB, institution: Admin):
    return create_school_account(body, db, institution, body.role)


@app.get("/api/v1/report-roster", response_model=list[NamedRecord])
def report_roster(section_id: UUID, db: DB, auth: Auth):
    section = report_section(db, auth, section_id)
    return list(db.execute(select(Student.id, Student.name).join(Enrollment, Enrollment.student_id == Student.id)
                           .where(Enrollment.section_id == section.id).order_by(Student.name, Student.id)).mappings())


@app.get("/api/v1/report-cards", response_model=list[ReportCardRecord])
def report_cards(section_id: UUID, db: DB, auth: Auth):
    section = report_section(db, auth, section_id)
    return list(db.scalars(select(ReportCard).where(ReportCard.section_id == section.id)
                           .order_by(ReportCard.ends_on.desc(), ReportCard.term, ReportCard.id).limit(200)))


def report_snapshot(db: Session, body: ReportCardInput, student: Student, section: Section, institution: Institution):
    bands = sorted(body.grade_bands, key=lambda item: item.minimum, reverse=True)
    if bands and (bands[-1].minimum != 0 or len({item.minimum for item in bands}) != len(bands)):
        raise HTTPException(422, "Grade bands must have unique minimum scores and include 0%")
    scores = list(db.execute(
        select(Exam.subject, Exam.title, ExamMark.marks, Exam.max_marks)
        .join(ExamMark, ExamMark.exam_id == Exam.id)
        .where(Exam.section_id == section.id, Exam.published.is_(True), ExamMark.student_id == student.id,
               Exam.day.between(body.starts_on, body.ends_on))
        .order_by(Exam.day, Exam.title, Exam.id)
    ))
    if not scores:
        raise HTTPException(422, "Publish at least one scored exam for this student within the term dates")
    totals = {}
    for subject, _, marks, maximum in scores:
        current_marks, current_maximum = totals.get(subject, (Decimal(0), Decimal(0)))
        totals[subject] = (current_marks + marks, current_maximum + maximum)
    subjects = []
    for subject, (marks, maximum) in sorted(totals.items()):
        percentage = marks / maximum * 100
        grade = next((item.label for item in bands if percentage >= Decimal(str(item.minimum))), None)
        subjects.append({"name": subject, "marks": float(marks), "maximum": float(maximum), "grade": grade})
    marks = sum(item[0] for item in totals.values())
    maximum = sum(item[1] for item in totals.values())
    attendance = dict(db.execute(select(DailyAttendance.status, func.count())
                      .where(DailyAttendance.student_id == student.id, DailyAttendance.section_id == section.id,
                             DailyAttendance.day.between(body.starts_on, body.ends_on))
                      .group_by(DailyAttendance.status)).all())
    leave_days = approved_leave_register_days(institution.id, section.id, student.id).subquery()
    excused = db.scalar(select(func.count()).select_from(leave_days).where(
        leave_days.c.day.between(body.starts_on, body.ends_on),
    ))
    if excused:
        attendance["leave"] = attendance.get("leave", 0) + excused
    return {
        "institution": institution.name, "name": student.name, "admission_number": student.admission_number,
        "roll_number": body.roll_number, "academic_year": db.get(AcademicYear, section.year_id).name,
        "classroom": db.get(SchoolClass, section.class_id).name, "section": section.name,
        "teacher_remarks": body.teacher_remarks, "promotion_status": body.promotion_status,
        "grade_bands": [band.model_dump() for band in bands], "subjects": subjects,
        "exams": list(dict.fromkeys(title for _, title, _, _ in scores)), "attendance": attendance,
        "marks": float(marks), "maximum": float(maximum), "percentage": float(round(marks / maximum * 100, 2)),
    }


def find_report(db: Session, institution_id: UUID, card_id: UUID):
    card = db.scalar(select(ReportCard).where(ReportCard.id == card_id, ReportCard.institution_id == institution_id))
    if card is None:
        raise HTTPException(404, "Report card not found")
    return card


@app.put("/api/v1/report-cards", status_code=204)
def save_report_card(body: ReportCardInput, db: DB, auth: Auth):
    if report_role(auth) not in {"teacher", "school_admin"}:
        raise HTTPException(403, "Teacher or school administrator access required")
    if body.starts_on > body.ends_on:
        raise HTTPException(422, "Term end must be on or after its start")
    lock_school_for_write(db, auth[2].id)
    section = report_section(db, auth, body.section_id)
    card = find_report(db, auth[2].id, body.id) if body.id else None
    if card and (card.status != "draft" or card.section_id != section.id or card.student_id != body.student_id):
        raise HTTPException(409, "Only drafts for the same student and section can be edited")
    student = db.scalar(select(Student).join(Enrollment, Enrollment.student_id == Student.id).where(
        Student.id == body.student_id, Enrollment.section_id == section.id,
    ))
    if student is None:
        raise HTTPException(422, "Select a student enrolled in this section")
    values = body.model_dump(include={"term", "starts_on", "ends_on", "publish_on", "family_access"})
    values["snapshot"] = report_snapshot(db, body, student, section, auth[2])
    if card is None:
        db.add(ReportCard(student_id=student.id, section_id=section.id, institution_id=auth[2].id,
                          branch_id=section.branch_id, year_id=section.year_id, **values))
    else:
        for field, value in values.items():
            setattr(card, field, value)
    save(db)


@app.put("/api/v1/report-review", status_code=204)
def review_report_card(body: ReviewInput, db: DB, auth: Auth):
    role = report_role(auth)
    lock_school_for_write(db, auth[2].id)
    card = find_report(db, auth[2].id, body.card_id)
    report_section(db, auth, card.section_id)
    if body.expected_stage != card.status:
        raise HTTPException(409, "Refresh the report card before reviewing it")
    if body.action == "return":
        if card.status == "draft" or role not in {"school_admin", "coordinator", "principal"}:
            raise HTTPException(403, "This report cannot be returned to draft")
        if card.status == "published" and role != "school_admin":
            raise HTTPException(403, "Only the school administrator can withdraw a published report")
        next_stage = "draft"
    else:
        step = REPORT_ADVANCE.get(card.status)
        if step is None or role not in step[1]:
            raise HTTPException(403, "Your role cannot approve this stage")
        next_stage = step[0]
    card.status = next_stage
    card.approvals = [*card.approvals, {"stage": next_stage, "by": auth[1].name,
                      "at": datetime.now(timezone.utc).isoformat(), "remarks": body.remarks}]
    save(db)


def family_report_query(institution: UUID):
    today = datetime.now(admission_timezone).date()
    return select(ReportCard).where(
        ReportCard.institution_id == institution, ReportCard.status == "published",
        ReportCard.family_access.is_(True), or_(ReportCard.publish_on.is_(None), ReportCard.publish_on <= today),
    )


def published_report_cards(db: Session, institution: UUID, student: UUID):
    return list(db.scalars(family_report_query(institution).where(ReportCard.student_id == student)
                           .order_by(ReportCard.ends_on.desc(), ReportCard.id).limit(50)))


@app.get("/api/v1/report-card-pdf")
def report_card_pdf(card_id: UUID, db: DB, auth: Auth):
    if auth[3].role in REPORT_ROLES:
        card = find_report(db, auth[2].id, card_id)
        report_section(db, auth, card.section_id)
    else:
        card = db.scalar(family_report_query(auth[2].id).where(
            ReportCard.id == card_id, ReportCard.student_id.in_(portal_students(auth).with_only_columns(Student.id)),
        ))
        if card is None:
            raise HTTPException(404, "Report card not found")
    from app.services.report_pdf import render_report_card

    content = render_report_card(ReportCardRecord.model_validate(card))
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="report-card-{card.id}.pdf"',
        "Cache-Control": "no-store",
    })



AdmissionStatus = Literal["enquiry", "submitted", "waitlisted", "approved", "rejected", "enrolled"]
AdmissionText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
AdmissionNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
AdmissionReference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{32}$")]


class IntakeOptions(BaseModel):
    school: NamedRecord
    branches: list[NamedRecord]
    years: list[NamedRecord]


class ApplicationInput(BaseModel):
    institution_id: UUID
    branch_id: UUID
    year_id: UUID
    kind: Literal["enquiry", "application"]
    name: Label
    guardian_name: Label
    email: Email
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=32)]
    requested_grade: Label
    birth_date: date | None = None
    previous_school: AdmissionText = ""


class ApplicationTracking(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reference: AdmissionReference
    status: AdmissionStatus
    appointment_kind: Literal["interview", "entrance_test"] | None
    appointment_on: datetime | None
    appointment_location: str


class ApplicationRecord(ApplicationTracking):
    id: UUID
    name: str
    branch_id: UUID
    year_id: UUID
    birth_date: date | None
    guardian_name: str
    email: str
    phone: str
    requested_grade: str
    previous_school: str
    review_notes: str
    fee_amount: float | None
    fee_reference: str
    created_at: datetime
    admission_number: str | None = None
    section_id: UUID | None = None


class AdmissionsPage(BaseModel):
    items: list[ApplicationRecord]
    total: int


class AdmissionCount(BaseModel):
    status: AdmissionStatus
    count: int


class TrackingInput(BaseModel):
    institution_id: UUID
    reference: AdmissionReference


class ApplicationReview(BaseModel):
    id: UUID
    expected_status: AdmissionStatus
    action: Literal["submit", "waitlist", "approve", "reject", "schedule", "record_fee"]
    notes: AdmissionNote = ""
    birth_date: date | None = None
    appointment_kind: Literal["interview", "entrance_test"] | None = None
    appointment_on: datetime | None = None
    appointment_location: AdmissionText = ""
    fee_amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] | None = None
    fee_reference: AdmissionText = ""


class ApplicationEnrollment(BaseModel):
    id: UUID
    section_id: UUID


@app.get("/api/v1/admissions-options", response_model=IntakeOptions)
def admissions_options(institution_id: UUID, db: DB):
    school = db.get(Institution, institution_id)
    if school is None or not school.active:
        raise HTTPException(404, "School not found")
    return IntakeOptions(
        school=NamedRecord.model_validate(school),
        branches=list(db.scalars(select(Branch).where(Branch.institution_id == school.id).order_by(Branch.name))),
        years=list(db.scalars(select(AcademicYear).where(AcademicYear.institution_id == school.id).order_by(AcademicYear.name))),
    )


def validate_birth_date(db: Session, institution: UUID, year: UUID, name_key: str, birth_date: date | None, exclude=None):
    if birth_date is None or birth_date >= datetime.now(admission_timezone).date():
        raise HTTPException(422, "Enter a date of birth before today")
    existing = select(AdmissionApplication.id).where(
        AdmissionApplication.institution_id == institution, AdmissionApplication.year_id == year,
        AdmissionApplication.name_key == name_key, AdmissionApplication.birth_date == birth_date,
        AdmissionApplication.status.in_(("submitted", "waitlisted", "approved", "enrolled")),
    )
    if exclude:
        existing = existing.where(AdmissionApplication.id != exclude)
    if db.scalar(existing.limit(1)):
        raise HTTPException(409, "A matching application already exists for this academic year")


@app.post("/api/v1/admission-applications", status_code=201, response_model=ApplicationTracking)
def apply_for_admission(body: ApplicationInput, db: DB):
    school = db.get(Institution, body.institution_id)
    if school is None or not school.active:
        raise HTTPException(404, "School not found")
    validate_scope(db, school.id, body.branch_id, body.year_id)
    lock_school_for_write(db, school.id)
    name_key = " ".join(body.name.split()).casefold()
    if body.kind == "application":
        validate_birth_date(db, school.id, body.year_id, name_key, body.birth_date)
    application = AdmissionApplication(
        reference=token_urlsafe(24), name_key=name_key, created_at=datetime.now(timezone.utc),
        status="submitted" if body.kind == "application" else "enquiry",
        **body.model_dump(exclude={"kind"}),
    )
    db.add(application)
    save(db)
    return application


@app.post("/api/v1/admission-tracking", response_model=ApplicationTracking)
def track_application(body: TrackingInput, db: DB):
    application = db.scalar(select(AdmissionApplication).join(Institution, Institution.id == AdmissionApplication.institution_id)
                            .where(AdmissionApplication.institution_id == body.institution_id,
                                   AdmissionApplication.reference == body.reference, Institution.active.is_(True)))
    if application is None:
        raise HTTPException(404, "Application reference not found")
    return application


@app.get("/api/v1/admissions", response_model=AdmissionsPage)
def admissions(db: DB, institution: Admin, status: AdmissionStatus | None = None,
               search: Annotated[str, Query(max_length=160)] = "", offset: Annotated[int, Query(ge=0)] = 0):
    query = (select(AdmissionApplication, Student.admission_number, Enrollment.section_id)
             .outerjoin(Student, Student.id == AdmissionApplication.student_id)
             .outerjoin(Enrollment, Enrollment.student_id == Student.id)
             .where(AdmissionApplication.institution_id == institution))
    if status:
        query = query.where(AdmissionApplication.status == status)
    if term := search.strip():
        query = query.where(or_(AdmissionApplication.name.icontains(term, autoescape=True),
                                AdmissionApplication.guardian_name.icontains(term, autoescape=True),
                                AdmissionApplication.reference == term))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(AdmissionApplication.created_at.desc(), AdmissionApplication.id).offset(offset).limit(10))
    return AdmissionsPage(items=[ApplicationRecord.model_validate(row).model_copy(
        update={"admission_number": number, "section_id": section_id},
    ) for row, number, section_id in rows], total=total)


@app.get("/api/v1/admission-summary", response_model=list[AdmissionCount])
def admission_summary(db: DB, institution: Admin, branch_id: UUID | None = None, year_id: UUID | None = None):
    query = (select(AdmissionApplication.status, func.count().label("count"))
             .where(AdmissionApplication.institution_id == institution))
    if branch_id:
        query = query.where(AdmissionApplication.branch_id == branch_id)
    if year_id:
        query = query.where(AdmissionApplication.year_id == year_id)
    return list(db.execute(query.group_by(AdmissionApplication.status)).mappings())


def find_application(db: Session, institution: UUID, application_id: UUID):
    application = db.scalar(select(AdmissionApplication).where(AdmissionApplication.id == application_id,
                                                               AdmissionApplication.institution_id == institution))
    if application is None:
        raise HTTPException(404, "Application not found")
    return application


@app.put("/api/v1/admission-review", status_code=204)
def review_application(body: ApplicationReview, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    application = find_application(db, institution, body.id)
    if application.status != body.expected_status:
        raise HTTPException(409, "Refresh the application before making changes")
    state = application.status
    if body.action == "submit" and state == "enquiry":
        birth_date = body.birth_date or application.birth_date
        validate_birth_date(db, institution, application.year_id, application.name_key, birth_date, application.id)
        application.birth_date = birth_date
        application.status = "submitted"
    elif body.action in {"approve", "waitlist", "reject"} and state in {"submitted", "waitlisted"}:
        application.status = {"approve": "approved", "waitlist": "waitlisted", "reject": "rejected"}[body.action]
    elif body.action == "schedule" and state in {"submitted", "waitlisted"}:
        if not (body.appointment_kind and body.appointment_on and body.appointment_location):
            raise HTTPException(422, "Enter an appointment type, date, time and location")
        if body.appointment_on.tzinfo is not None:
            raise HTTPException(422, "Enter the appointment in school local time")
        application.appointment_kind = body.appointment_kind
        application.appointment_on = body.appointment_on
        application.appointment_location = body.appointment_location
    elif body.action == "record_fee" and state == "approved":
        if body.fee_amount is None or not body.fee_reference:
            raise HTTPException(422, "Enter a fee amount and offline receipt reference")
        application.fee_amount = body.fee_amount
        application.fee_reference = body.fee_reference
    else:
        raise HTTPException(409, "This action is unavailable at the current stage")
    if body.notes:
        application.review_notes = body.notes
    save(db)


@app.post("/api/v1/admission-enrollment", response_model=StudentRecord)
def enroll_application(body: ApplicationEnrollment, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    application = find_application(db, institution, body.id)
    section = find_section(db, institution, body.section_id)
    if application.status == "enrolled":
        student = db.get(Student, application.student_id)
        placement = db.get(Enrollment, student.id)
        if placement and placement.section_id == section.id:
            return StudentRecord.model_validate(student).model_copy(update={"section_id": section.id})
        raise HTTPException(409, "This application is already enrolled")
    if application.status != "approved":
        raise HTTPException(409, "Approve the application before enrollment")
    if (section.branch_id, section.year_id) != (application.branch_id, application.year_id):
        raise HTTPException(422, "Select a section from the application’s branch and academic year")
    student = Student(institution_id=institution, name=application.name, admission_number=next_admission_number(db, institution),
                      mobile=stored_mobile(application.phone), branch_id=section.branch_id, year_id=section.year_id)
    db.add(student)
    db.flush()
    db.add(Enrollment(student_id=student.id, institution_id=institution, branch_id=section.branch_id,
                      year_id=section.year_id, section_id=section.id))
    application.status = "enrolled"
    application.student_id = student.id
    save(db)
    return StudentRecord.model_validate(student).model_copy(update={"section_id": section.id})





class AdmissionDocumentInput(TrackingInput):
    filename: Label
    base64_data: EncodedDocument


class AdmissionDocumentRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    size: int
    media_type: str


@app.post("/api/v1/admission-documents", status_code=201, response_model=AdmissionDocumentRecord)
def upload_application_document(body: AdmissionDocumentInput, db: DB):
    contents, media_type = decode_document(body.base64_data)
    school = db.get(Institution, body.institution_id)
    if school is None or not school.active:
        raise HTTPException(404, "Application reference not found")
    lock_school_for_write(db, school.id)
    application = track_application(body, db)
    if application.status in {"enrolled", "rejected"}:
        raise HTTPException(409, "This application is closed to new documents")
    count = db.scalar(select(func.count()).select_from(AdmissionDocument)
                      .where(AdmissionDocument.application_id == application.id))
    if count >= 3:
        raise HTTPException(409, "This application already has three documents")
    document = AdmissionDocument(application_id=application.id, filename=body.filename,
                                 contents=contents, size=len(contents), media_type=media_type)
    db.add(document)
    save(db)
    return document


def decode_document(encoded: str, *, allow_docx: bool = False, allow_pptx: bool = False):
    try:
        contents = b64decode(encoded, validate=True)
    except (EncodingError, ValueError) as error:
        raise HTTPException(422, "Unreadable file") from error
    if not contents or len(contents) > MAX_DOCUMENT_BYTES:
        raise HTTPException(422, "Choose a file under 2 MB")
    signatures = ((b"%PDF-", "application/pdf"), (b"\x89PNG\r\n\x1a\n", "image/png"),
                  (b"\xff\xd8\xff", "image/jpeg"))
    media_type = next((kind for signature, kind in signatures if contents.startswith(signature)), None)
    if not media_type and (allow_docx or allow_pptx) and contents.startswith(b"PK\x03\x04"):
        try:
            with ZipFile(BytesIO(contents)) as archive:
                manifest = archive.getinfo("[Content_Types].xml")
                if manifest.file_size <= 64 * 1024 and not any(
                    name.lower().endswith("vbaproject.bin") for name in archive.namelist()
                ):
                    content_types = archive.read(manifest)
                    if (allow_docx and "word/document.xml" in archive.namelist()
                            and b"wordprocessingml.document.main+xml" in content_types):
                        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    if (allow_pptx and "ppt/presentation.xml" in archive.namelist()
                            and b"presentationml.presentation.main+xml" in content_types):
                        media_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        except (BadZipFile, KeyError, RuntimeError, ValueError, NotImplementedError):
            pass
    if not media_type:
        formats = "PDF, JPEG, PNG, DOCX or PPTX" if allow_pptx else "PDF, JPEG, PNG or DOCX" if allow_docx else "PDF, JPEG or PNG"
        raise HTTPException(422, f"Choose a {formats} file")
    return contents, media_type


@app.get("/api/v1/admission-documents", response_model=list[AdmissionDocumentRecord])
def application_documents(application_id: UUID, db: DB, institution: Admin):
    application = find_application(db, institution, application_id)
    records = db.execute(select(AdmissionDocument.id, AdmissionDocument.filename, AdmissionDocument.size,
                                AdmissionDocument.media_type)
                         .where(AdmissionDocument.application_id == application.id)
                         .order_by(AdmissionDocument.filename, AdmissionDocument.id)).mappings()
    return list(records)


@app.get("/api/v1/admission-document")
def download_application_document(document_id: UUID, db: DB, institution: Admin):
    document = db.scalar(select(AdmissionDocument).join(AdmissionApplication)
                         .where(AdmissionApplication.institution_id == institution, AdmissionDocument.id == document_id))
    if document is None:
        raise HTTPException(404, "Document not found")
    return Response(document.contents, media_type=document.media_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(document.filename, safe=""),
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
    })



CorrectionState = Literal["pending", "approved", "rejected"]
CorrectionNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class AttendanceCorrectionInput(BaseModel):
    section_id: UUID
    student_id: UUID
    lesson_id: UUID | None = None
    day: date
    expected_status: AttendanceStatus
    proposed_status: AttendanceStatus
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AttendanceCorrectionReview(BaseModel):
    id: UUID
    decision: Literal["approved", "rejected"]
    note: CorrectionNote = ""


class AttendanceCorrectionRecord(BaseModel):
    id: UUID
    student_name: str
    admission_number: str
    grade: str
    section_name: str
    branch_name: str
    year_name: str
    subject: str | None
    day: date
    previous_status: AttendanceStatus
    proposed_status: AttendanceStatus
    reason: str
    state: CorrectionState
    requester_name: str
    requested_at: datetime
    reviewer_name: str | None
    reviewed_at: datetime | None
    review_note: str


class AttendanceCorrectionPage(BaseModel):
    items: list[AttendanceCorrectionRecord]
    total: int


def saved_attendance(db: Session, section_id: UUID, lesson_id: UUID | None, day: date, student_id: UUID):
    if lesson_id:
        return db.get(PeriodAttendance, (lesson_id, day, student_id))
    return db.get(DailyAttendance, (section_id, day, student_id))


@app.post("/api/v1/attendance-corrections", status_code=204)
def request_attendance_correction(body: AttendanceCorrectionInput, db: DB, auth: Auth):
    if staff_role(auth) != "teacher":
        raise HTTPException(403, "Teacher access required to request a correction")
    lock_school_for_write(db, auth[2].id)
    section = attendance_scope(db, auth, body.section_id, lock=True)
    if body.lesson_id and period_scope(db, auth, section, body.day, body.lesson_id).archived:
        raise HTTPException(409, "Archived period records are read-only")
    mark = saved_attendance(db, section.id, body.lesson_id, body.day, body.student_id)
    if not mark:
        raise HTTPException(404, "No saved attendance mark was found")
    if mark.status != body.expected_status.value:
        raise HTTPException(409, "The attendance changed. Refresh the roster and try again.")
    if mark.status == body.proposed_status.value:
        raise HTTPException(422, "Choose a different attendance status")
    pending = db.scalar(select(AttendanceCorrection.id).where(
        AttendanceCorrection.institution_id == section.institution_id,
        AttendanceCorrection.section_id == section.id, AttendanceCorrection.lesson_id == body.lesson_id,
        AttendanceCorrection.day == body.day, AttendanceCorrection.student_id == body.student_id,
        AttendanceCorrection.state == "pending",
    ).limit(1))
    if pending:
        raise HTTPException(409, "A correction is already pending for this mark")
    db.add(AttendanceCorrection(
        institution_id=section.institution_id, branch_id=section.branch_id, year_id=section.year_id,
        section_id=section.id, student_id=body.student_id, lesson_id=body.lesson_id, day=body.day,
        previous_status=mark.status, proposed_status=body.proposed_status.value, previous_updated_at=mark.updated_at,
        reason=body.reason, requested_by=auth[1].id, requested_at=datetime.now(timezone.utc),
    ))
    save(db)


@app.get("/api/v1/attendance-corrections", response_model=AttendanceCorrectionPage)
def attendance_corrections(db: DB, auth: Auth, state: CorrectionState = "pending",
                           offset: Annotated[int, Query(ge=0)] = 0):
    role = staff_role(auth)
    requester = aliased(Account)
    reviewer = aliased(Account)
    query = (
        select(AttendanceCorrection.id, Student.name.label("student_name"), Student.admission_number,
               SchoolClass.name.label("grade"), Section.name.label("section_name"), Branch.name.label("branch_name"),
               AcademicYear.name.label("year_name"), TimetableLesson.subject, AttendanceCorrection.day,
               AttendanceCorrection.previous_status, AttendanceCorrection.proposed_status, AttendanceCorrection.reason,
               AttendanceCorrection.state, requester.name.label("requester_name"), AttendanceCorrection.requested_at,
               reviewer.name.label("reviewer_name"), AttendanceCorrection.reviewed_at, AttendanceCorrection.review_note)
        .select_from(AttendanceCorrection)
        .join(Student, Student.id == AttendanceCorrection.student_id)
        .join(Section, Section.id == AttendanceCorrection.section_id)
        .join(SchoolClass, SchoolClass.id == Section.class_id)
        .join(Branch, Branch.id == Section.branch_id)
        .join(AcademicYear, AcademicYear.id == Section.year_id)
        .join(requester, requester.id == AttendanceCorrection.requested_by)
        .outerjoin(reviewer, reviewer.id == AttendanceCorrection.reviewed_by)
        .outerjoin(TimetableLesson, TimetableLesson.id == AttendanceCorrection.lesson_id)
        .where(AttendanceCorrection.institution_id == auth[2].id, AttendanceCorrection.state == state)
    )
    if role == "teacher":
        query = query.where(AttendanceCorrection.requested_by == auth[1].id, Section.id.in_(assigned_to(auth[1].id)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(AttendanceCorrection.requested_at.desc(), AttendanceCorrection.id)
                      .offset(offset).limit(10)).mappings()
    return AttendanceCorrectionPage(items=[AttendanceCorrectionRecord.model_validate(row) for row in rows], total=total)


@app.put("/api/v1/attendance-corrections", status_code=204)
def review_attendance_correction(body: AttendanceCorrectionReview, db: DB, auth: Auth, institution: Admin):
    lock_school_for_write(db, institution)
    correction = db.scalar(select(AttendanceCorrection).where(AttendanceCorrection.id == body.id,
                                                               AttendanceCorrection.institution_id == institution))
    if not correction:
        raise HTTPException(404, "Correction request not found")
    if correction.state != "pending":
        raise HTTPException(409, "This correction request was already reviewed")
    now = datetime.now(timezone.utc)
    if body.decision == "approved":
        if correction.lesson_id and db.get(TimetableLesson, correction.lesson_id).archived:
            raise HTTPException(409, "Archived period records are read-only")
        mark = saved_attendance(db, correction.section_id, correction.lesson_id, correction.day, correction.student_id)
        if (not mark or mark.status != correction.previous_status
                or mark.updated_at != correction.previous_updated_at):
            raise HTTPException(409, "The attendance changed after this request. Review the latest mark before proceeding.")
        mark.status = correction.proposed_status
        mark.marked_by = auth[1].id
        mark.updated_at = now
    correction.state = body.decision
    correction.reviewed_by = auth[1].id
    correction.reviewed_at = now
    correction.review_note = body.note
    save(db)



class HomeworkInput(BaseModel):
    post_id: UUID
    student_id: UUID
    response: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""
    file_name: Label | None = None
    base64_data: EncodedDocument | None = None


class HomeworkReview(BaseModel):
    post_id: UUID
    student_id: UUID
    marks: Score | None = None
    grade: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class HomeworkRosterRow(NamedRecord):
    admission_number: str
    submission: HomeworkRecord | None


def find_homework(db: Session, institution: UUID, post_id: UUID):
    post = db.scalar(select(ClassPost).where(ClassPost.institution_id == institution, ClassPost.id == post_id,
                                              ClassPost.kind == "homework"))
    if post is None:
        raise HTTPException(404, "Homework not found")
    return post


def homework_staff_scope(db: Session, auth: StaffSession, post_id: UUID, *, lock: bool = False):
    role = staff_role(auth)
    if lock:
        lock_school_for_write(db, auth[2].id)
    post = find_homework(db, auth[2].id, post_id)
    section = attendance_scope(db, auth, post.section_id, lock=lock)
    if lock:
        db.refresh(post)
    if post.submission_mode == "none" or (role == "teacher" and post.author_id != auth[1].id):
        raise HTTPException(404, "Homework submissions not available")
    return post, section


def enrolled_for_homework(db: Session, post: ClassPost, student_id: UUID):
    db.scalar(select(Student.id).where(Student.id == student_id, Student.institution_id == post.institution_id)
              .with_for_update())
    return db.scalar(select(Enrollment.student_id).where(Enrollment.student_id == student_id,
                                                         Enrollment.section_id == post.section_id))


def new_submission(post: ClassPost, student_id: UUID):
    now = datetime.now(timezone.utc)
    return HomeworkSubmission(post_id=post.id, student_id=student_id, institution_id=post.institution_id,
                              branch_id=post.branch_id, year_id=post.year_id, section_id=post.section_id,
                              submitted_at=now, late=now.astimezone(admission_timezone).date() > post.due_on)


@app.put("/api/v1/homework-submission", status_code=204)
def submit_homework(body: HomeworkInput, db: DB, auth: Auth):
    if auth[3].role != "demo_student":
        raise HTTPException(403, "Student access required to submit homework")
    if not db.execute(portal_students(auth).where(Student.id == body.student_id)).first():
        raise HTTPException(404, "Student not found")
    if bool(body.file_name) != bool(body.base64_data) or not (body.response or body.base64_data):
        raise HTTPException(422, "Enter a response or upload a document")
    contents, media_type = decode_document(body.base64_data) if body.base64_data else (None, None)
    lock_school_for_write(db, auth[2].id)
    post = find_homework(db, auth[2].id, body.post_id)
    find_section(db, auth[2].id, post.section_id, lock=True)
    db.refresh(post)
    if not post.published or post.submission_mode != "online" or not enrolled_for_homework(db, post, body.student_id):
        raise HTTPException(404, "Homework is not open for online submission")
    submission = db.get(HomeworkSubmission, (post.id, body.student_id))
    if submission and submission.reviewed_at:
        raise HTTPException(409, "This submission has already been reviewed")
    if submission is None:
        submission = new_submission(post, body.student_id)
        db.add(submission)
    else:
        now = datetime.now(timezone.utc)
        submission.submitted_at = now
        submission.late = now.astimezone(admission_timezone).date() > post.due_on
    submission.response = body.response
    if contents is not None:
        submission.file_name = body.file_name
        submission.file_type = media_type
        submission.file_content = contents
    save(db)


@app.get("/api/v1/homework-submissions", response_model=list[HomeworkRosterRow])
def homework_submissions(post_id: UUID, db: DB, auth: Auth):
    post, _ = homework_staff_scope(db, auth, post_id)
    roster = db.execute(
        select(Student, HomeworkSubmission).outerjoin(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(HomeworkSubmission, and_(HomeworkSubmission.student_id == Student.id, HomeworkSubmission.post_id == post.id))
        .where(Student.institution_id == post.institution_id,
               or_(Enrollment.section_id == post.section_id, HomeworkSubmission.student_id.is_not(None)))
        .options(defer(HomeworkSubmission.file_content))
        .order_by(Student.name, Student.id)
    )
    return [HomeworkRosterRow(id=student.id, name=student.name, admission_number=student.admission_number,
                              submission=HomeworkRecord.model_validate(row) if row else None) for student, row in roster]


@app.put("/api/v1/homework-review", status_code=204)
def review_homework(body: HomeworkReview, db: DB, auth: Auth):
    post, _ = homework_staff_scope(db, auth, body.post_id, lock=True)
    if not post.published:
        raise HTTPException(409, "Publish the homework before recording a submission or review")
    if body.marks is not None and (post.maximum_marks is None or body.marks > post.maximum_marks):
        raise HTTPException(422, "Marks must be within the homework maximum")
    submission = db.get(HomeworkSubmission, (post.id, body.student_id))
    if submission is None:
        if post.submission_mode != "offline" or not enrolled_for_homework(db, post, body.student_id):
            raise HTTPException(404, "No homework submission found")
        submission = new_submission(post, body.student_id)
        db.add(submission)
    has_review = body.marks is not None or body.grade or body.feedback
    submission.marks = body.marks
    submission.grade = body.grade
    submission.feedback = body.feedback
    submission.reviewed_by = auth[1].id if has_review else None
    submission.reviewed_at = datetime.now(timezone.utc) if has_review else None
    save(db)


def student_homework(db: Session, institution: UUID, student_id: UUID, posts: list[ClassPost]):
    post_ids = [post.id for post in posts if post.kind == "homework" and post.submission_mode != "none"]
    if not post_ids:
        return []
    return list(db.scalars(select(HomeworkSubmission).where(
        HomeworkSubmission.institution_id == institution, HomeworkSubmission.student_id == student_id,
        HomeworkSubmission.post_id.in_(post_ids),
    ).options(defer(HomeworkSubmission.file_content))))


@app.get("/api/v1/homework-file")
def homework_file(post_id: UUID, student_id: UUID, db: DB, auth: Auth):
    role = auth[3].role
    if role in {"school_admin", "teacher"}:
        homework_staff_scope(db, auth, post_id)
    else:
        if not db.execute(portal_students(auth).where(Student.id == student_id)).first():
            raise HTTPException(404, "Homework file not found")
        post = find_homework(db, auth[2].id, post_id)
        enrollment = db.get(Enrollment, student_id)
        if not post.published or not enrollment or enrollment.section_id != post.section_id:
            raise HTTPException(404, "Homework file not found")
    item = db.get(HomeworkSubmission, (post_id, student_id))
    if item is None or not item.file_content:
        raise HTTPException(404, "Homework file not found")
    return Response(item.file_content, media_type=item.file_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.file_name or "homework", safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })

MaterialKind = Literal["document", "presentation", "image", "video", "link", "worksheet", "question_bank"]


class MaterialDetails(BaseModel):
    class_id: UUID
    section_id: UUID | None = None
    title: Label
    subject: Label
    chapter: Label
    kind: MaterialKind
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048)] | None = None
    published: bool = False


class MaterialWrite(MaterialDetails):
    id: UUID | None = None
    attachment_name: Label | None = None
    attachment_data: EncodedStudyFile | None = None
    remove_attachment: bool = False


class MaterialRecord(MaterialDetails):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    attachment_name: str | None
    published_at: datetime | None = None
    is_new: bool = False
    can_edit: bool = False


def accessible_materials(auth: StaffSession, student_id: UUID | None = None):
    query = select(StudyMaterial).where(StudyMaterial.institution_id == auth[2].id)
    role = auth[3].role
    if role == "school_admin":
        return query
    if role == "teacher":
        sections, _, _ = announcement_audience(auth)
        classes = select(Section.class_id).where(Section.id.in_(sections))
        return query.where(
            or_(StudyMaterial.section_id.in_(sections),
                and_(StudyMaterial.section_id.is_(None), StudyMaterial.class_id.in_(classes))),
            or_(StudyMaterial.published.is_(True), StudyMaterial.author_id == auth[1].id),
        )
    students = portal_students(auth).with_only_columns(Student.id)
    if student_id is not None:
        students = students.where(Student.id == student_id)
    sections = select(Enrollment.section_id).where(Enrollment.student_id.in_(students))
    classes = select(Section.class_id).where(Section.id.in_(sections))
    return query.where(StudyMaterial.published.is_(True),
                       or_(StudyMaterial.section_id.in_(sections),
                           and_(StudyMaterial.section_id.is_(None), StudyMaterial.class_id.in_(classes))))


@app.get("/api/v1/study-materials", response_model=list[MaterialRecord])
def study_materials(db: DB, auth: Auth, student_id: UUID | None = None):
    learner = auth[3].role in {"guardian", "demo_student"}
    seen = select(StudyMaterialRead.material_id).where(
        StudyMaterialRead.material_id == StudyMaterial.id, StudyMaterialRead.account_id == auth[1].id,
        StudyMaterialRead.read_at >= StudyMaterial.published_at,
    ).exists()
    rows = db.execute(accessible_materials(auth, student_id).add_columns(seen).order_by(
        StudyMaterial.subject, StudyMaterial.chapter, StudyMaterial.title, StudyMaterial.id,
    ))
    return [MaterialRecord.model_validate(row).model_copy(update={
        "can_edit": auth[3].role == "school_admin" or (auth[3].role == "teacher" and row.author_id == auth[1].id),
        "is_new": learner and row.published_at is not None and not already_seen,
        "published_at": (row.published_at.astimezone(timezone.utc) if row.published_at.tzinfo
                         else row.published_at.replace(tzinfo=timezone.utc)) if row.published_at else None,
    }) for row, already_seen in rows]


class MaterialReadInput(BaseModel):
    material_id: UUID
    student_id: UUID | None = None


@app.put("/api/v1/study-material-read", status_code=204)
def mark_study_material_read(body: MaterialReadInput, db: DB, auth: Auth):
    if auth[3].role not in {"guardian", "demo_student"}:
        raise HTTPException(403, "Family or student access required")
    lock_school_for_write(db, auth[2].id)
    material = db.scalar(accessible_materials(auth, body.student_id).where(
        StudyMaterial.id == body.material_id, StudyMaterial.published_at.is_not(None),
    ).with_for_update())
    if material is None:
        raise HTTPException(404, "Study material not found")
    receipt = db.get(StudyMaterialRead, (material.id, auth[1].id))
    now = datetime.now(timezone.utc)
    if receipt:
        receipt.read_at = now
    else:
        db.add(StudyMaterialRead(material_id=material.id, account_id=auth[1].id, read_at=now))
    save(db)


def decode_study_video(encoded: str):
    try:
        contents = b64decode(encoded, validate=True)
    except (EncodingError, ValueError) as error:
        raise HTTPException(422, "Unreadable video") from error
    if len(contents) > MAX_STUDY_VIDEO_BYTES:
        raise HTTPException(422, "Choose an MP4 video up to 10 MB")
    box_size = int.from_bytes(contents[:4], "big")
    if (contents[4:8] != b"ftyp" or not 16 <= box_size <= min(len(contents), 4096) or box_size % 4):
        raise HTTPException(422, "Choose an MP4 video")
    brands = [contents[8:12], *(contents[index:index + 4] for index in range(16, box_size, 4))]
    if not any(brand in {b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"dash", b"M4V "} for brand in brands):
        raise HTTPException(422, "Choose an MP4 video")
    required = {b"mdat", b"moov"}
    offset = box_size
    while offset + 8 <= len(contents):
        length = int.from_bytes(contents[offset:offset + 4], "big")
        kind = contents[offset + 4:offset + 8]
        header = 8
        if length == 1:
            header = 16
            length = int.from_bytes(contents[offset + 8:offset + header], "big")
        elif length == 0:
            length = len(contents) - offset
        if length < header or offset + length > len(contents):
            break
        if length > header:
            required.discard(kind)
        offset += length
    if required or offset != len(contents):
        raise HTTPException(422, "The MP4 file is incomplete or unsupported")
    return contents, "video/mp4"


@app.put("/api/v1/study-materials", status_code=204)
def save_study_material(body: MaterialWrite, db: DB, auth: Auth):
    role = staff_role(auth)
    institution = auth[2].id
    lock_school_for_write(db, institution)
    if body.section_id:
        section = attendance_scope(db, auth, body.section_id, lock=True)
        if section.class_id != body.class_id:
            raise HTTPException(422, "The section must belong to the selected class")
    elif role != "school_admin":
        raise HTTPException(403, "Only administrators can publish to a whole class")
    grade = db.scalar(select(SchoolClass).where(SchoolClass.id == body.class_id, SchoolClass.institution_id == institution))
    if grade is None:
        raise HTTPException(404, "Class not found")
    existing = None
    if body.id:
        existing = db.scalar(accessible_materials(auth).where(StudyMaterial.id == body.id).with_for_update())
        if existing is None or (role == "teacher" and existing.author_id != auth[1].id):
            raise HTTPException(404, "Study material not found")
    if body.url:
        try:
            url = urlsplit(body.url)
            valid_url = url.scheme == "https" and url.hostname and not url.username and not url.password
        except ValueError:
            valid_url = False
        if not valid_url or any(character.isspace() or ord(character) < 32 for character in body.url):
            raise HTTPException(422, "Enter a valid HTTPS link")
    if bool(body.attachment_name) != bool(body.attachment_data) or (body.remove_attachment and body.attachment_data):
        raise HTTPException(422, "Choose one attachment action")
    values = body.model_dump(exclude={"id", "attachment_name", "attachment_data", "remove_attachment"})
    values.update(branch_id=grade.branch_id, year_id=grade.year_id)
    if body.attachment_data:
        if body.kind == "video":
            contents, media_type = decode_study_video(body.attachment_data)
            if not body.attachment_name.lower().endswith(".mp4"):
                raise HTTPException(422, "The video filename must end in .mp4")
        else:
            contents, media_type = decode_document(body.attachment_data, allow_docx=True, allow_pptx=True)
        values.update(attachment_name=body.attachment_name, attachment_type=media_type, attachment_content=contents)
    elif body.remove_attachment:
        values.update(attachment_name=None, attachment_type=None, attachment_content=None)
    if (existing and existing.attachment_type == "video/mp4" and body.kind != "video"
            and not body.attachment_data and not body.remove_attachment):
        raise HTTPException(422, "Remove or replace the video before changing the material type")
    has_attachment = body.attachment_data or (existing and existing.attachment_name and not body.remove_attachment)
    if not body.url and not has_attachment:
        raise HTTPException(422, "Add a file or a learning link")
    if body.published and (not existing or not existing.published or
                           (existing.class_id, existing.section_id) != (body.class_id, body.section_id)):
        values["published_at"] = datetime.now(timezone.utc)
    elif not body.published:
        values["published_at"] = None
    if existing:
        for field, value in values.items():
            setattr(existing, field, value)
    else:
        db.add(StudyMaterial(institution_id=institution, author_id=auth[1].id, created_at=datetime.now(timezone.utc), **values))
    save(db)


MATERIAL_DOWNLOAD_TTL = timedelta(minutes=5)


class MaterialDownload(BaseModel):
    path: str
    expires_at: datetime


def material_download_signature(auth: StaffSession, material_id: UUID, expires: int):
    payload = f"study-material-file:{auth[2].id}:{material_id}:{expires}"
    return hmac_digest(bytes.fromhex(auth[0].token_hash), payload.encode(), "sha256").hex()


@app.get("/api/v1/study-material-download", response_model=MaterialDownload)
def study_material_download(material_id: UUID, db: DB, auth: Auth):
    item = db.scalar(accessible_materials(auth).with_only_columns(StudyMaterial.id).where(
        StudyMaterial.id == material_id, StudyMaterial.attachment_name.is_not(None),
    ))
    if item is None:
        raise HTTPException(404, "File not found")
    now = datetime.now(timezone.utc)
    session_expiry = auth[0].expires_at
    # SQLite returns naive UTC timestamps while PostgreSQL returns zoned timestamps.
    if not session_expiry.tzinfo:
        session_expiry = session_expiry.replace(tzinfo=timezone.utc)
    expires = int(min(now + MATERIAL_DOWNLOAD_TTL, session_expiry).timestamp())
    if expires <= now.timestamp():
        raise HTTPException(401, "Sign in to continue")
    query = urlencode({
        "material_id": str(material_id), "expires": expires,
        "signature": material_download_signature(auth, material_id, expires),
    })
    return MaterialDownload(path="/study-material-file?" + query, expires_at=datetime.fromtimestamp(expires, timezone.utc))


@app.get("/api/v1/study-material-file")
def study_material_file(
    material_id: UUID, db: DB, auth: Auth, expires: int = 0,
    signature: Annotated[str, Query(max_length=64, pattern=r"^[a-f0-9]*$")] = "",
):
    now = datetime.now(timezone.utc).timestamp()
    if expires <= now or expires > now + MATERIAL_DOWNLOAD_TTL.total_seconds() or not compare_digest(
        signature, material_download_signature(auth, material_id, expires),
    ):
        raise HTTPException(403, "The download link is invalid or expired")
    row = db.scalar(accessible_materials(auth).where(
        StudyMaterial.id == material_id, StudyMaterial.attachment_name.is_not(None),
    ).options(undefer(StudyMaterial.attachment_content)))
    if row is None:
        raise HTTPException(404, "File not found")
    return Response(row.attachment_content, media_type=row.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })

EventCategory = Literal["General", "Circular", "School Celebrations", "Holiday", "Public Holiday", "Vacation Holiday"]


class EventInput(BaseModel):
    id: UUID | None = None
    class_id: UUID | None = None
    section_id: UUID | None = None
    title: Label
    category: EventCategory
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    allow_rsvp: bool = False
    show_reminder: bool = True
    requires_acknowledgement: bool = False
    start_on: date
    end_on: date
    start_minute: Annotated[int, Field(ge=0, lt=1440)] | None = None
    end_minute: Annotated[int, Field(ge=0, lt=1440)] | None = None


class EventWrite(EventInput):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None
    remove_attachment: bool = False


RSVP = Literal["attending", "declined"]


class EventResponseSummary(BaseModel):
    attending: int = 0
    declined: int = 0
    acknowledged: int = 0


class EventRecord(EventInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    attachment_name: str | None = None
    revision: int
    can_respond: bool = False
    attendance: RSVP | None = None
    acknowledged: bool = False
    response_summary: EventResponseSummary | None = None


def event_clock():
    return datetime.now(admission_timezone)


def event_is_open(event: SchoolEvent, now: datetime):
    end_minute = event.end_minute if event.end_minute is not None else 1439
    return (now.date(), now.hour * 60 + now.minute) <= (event.end_on, end_minute)


def event_scope(auth: StaffSession, student_id: UUID | None = None):
    query = select(SchoolEvent).where(SchoolEvent.institution_id == auth[2].id)
    if auth[3].role == "school_admin":
        return query
    sections, _, _ = announcement_audience(auth, student_id)
    classes = select(Section.class_id).where(Section.id.in_(sections))
    return query.where(or_(and_(SchoolEvent.class_id.is_(None), SchoolEvent.section_id.is_(None)),
                           SchoolEvent.class_id.in_(classes), SchoolEvent.section_id.in_(sections)))


def require_event_child(db: Session, auth: StaffSession, student_id: UUID):
    if db.scalar(portal_students(auth).with_only_columns(Student.id).where(Student.id == student_id)) is None:
        raise HTTPException(404, "Linked student not found")


@app.get("/api/v1/school-events", response_model=list[EventRecord])
def school_events(
    db: DB, auth: Auth, year: Annotated[int, Query(ge=1900, le=9998)],
    month: Annotated[int, Query(ge=1, le=12)], student_id: UUID | None = None,
):
    role = auth[3].role
    if student_id is not None and role in {"guardian", "demo_student"}:
        require_event_child(db, auth, student_id)
    first = date(year, month, 1)
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    query = event_scope(auth, student_id).where(SchoolEvent.start_on < next_month, SchoolEvent.end_on >= first)
    rows = list(db.scalars(query.order_by(SchoolEvent.start_on, SchoolEvent.start_minute, SchoolEvent.title, SchoolEvent.id)))
    event_ids = query.with_only_columns(SchoolEvent.id)
    response_scope = select(SchoolEventResponse).join(
        SchoolEvent, and_(SchoolEvent.id == SchoolEventResponse.event_id,
                          SchoolEvent.revision == SchoolEventResponse.event_revision),
    ).where(SchoolEventResponse.event_id.in_(event_ids))
    summaries = {}
    receipts = {}
    if rows and role == "school_admin":
        totals = response_scope.with_only_columns(
            SchoolEventResponse.event_id,
            func.sum(case((SchoolEventResponse.attendance == "attending", 1), else_=0)),
            func.sum(case((SchoolEventResponse.attendance == "declined", 1), else_=0)),
            func.sum(case((SchoolEventResponse.acknowledged_at.is_not(None), 1), else_=0)),
        ).group_by(SchoolEventResponse.event_id)
        summaries = {event_id: EventResponseSummary(attending=going, declined=declined, acknowledged=ack)
                     for event_id, going, declined, ack in db.execute(totals)}
    elif rows and student_id is not None and role in {"guardian", "demo_student"}:
        receipts = {item.event_id: item for item in db.scalars(
            response_scope.where(SchoolEventResponse.student_id == student_id),
        )}
    now = event_clock()
    records = []
    for event in rows:
        receipt = receipts.get(event.id)
        records.append(EventRecord.model_validate(event).model_copy(update={
            "can_respond": role == "guardian" and student_id is not None and event_is_open(event, now),
            "attendance": receipt.attendance if receipt and event.allow_rsvp else None,
            "acknowledged": bool(receipt and receipt.acknowledged_at and event.requires_acknowledgement),
            "response_summary": summaries.get(event.id, EventResponseSummary()) if role == "school_admin" else None,
        }))
    return records


class EventResponseInput(BaseModel):
    event_id: UUID
    student_id: UUID
    revision: Annotated[int, Field(ge=1)]
    attendance: RSVP | None = None
    acknowledge: bool = False


@app.put("/api/v1/school-event-response", status_code=204)
def respond_to_school_event(body: EventResponseInput, db: DB, auth: Auth):
    if auth[3].role != "guardian":
        raise HTTPException(403, "Only linked guardians can respond")
    lock_school_for_write(db, auth[2].id)
    require_event_child(db, auth, body.student_id)
    event = db.scalar(event_scope(auth, body.student_id).where(SchoolEvent.id == body.event_id).with_for_update())
    if event is None:
        raise HTTPException(404, "Event not found")
    if event.revision != body.revision:
        raise HTTPException(409, "The event changed. Reload before responding.")
    if not event_is_open(event, event_clock()):
        raise HTTPException(409, "Responses are closed for this event")
    if ((not body.attendance and not body.acknowledge) or (body.attendance and not event.allow_rsvp)
            or (body.acknowledge and not event.requires_acknowledgement)):
        raise HTTPException(422, "This response is not requested for the event")
    receipt = db.get(SchoolEventResponse, (event.id, body.student_id, event.revision))
    if receipt is None:
        receipt = SchoolEventResponse(event_id=event.id, student_id=body.student_id, event_revision=event.revision,
                                      guardian_id=auth[1].id)
        db.add(receipt)
    if body.attendance:
        receipt.attendance = body.attendance
    if body.acknowledge and receipt.acknowledged_at is None:
        receipt.acknowledged_at = datetime.now(timezone.utc)
    receipt.guardian_id = auth[1].id
    save(db)


class EventReminder(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    start_on: date
    start_minute: int | None
    location: str
    days_remaining: int


@app.get("/api/v1/school-event-reminders", response_model=list[EventReminder])
def school_event_reminders(db: DB, auth: Auth, student_id: UUID | None = None):
    if student_id is not None and auth[3].role in {"guardian", "demo_student"}:
        require_event_child(db, auth, student_id)
    now = event_clock()
    today = now.date()
    minute = now.hour * 60 + now.minute
    query = event_scope(auth, student_id).where(
        SchoolEvent.show_reminder.is_(True), SchoolEvent.start_on >= today,
        SchoolEvent.start_on <= today + timedelta(days=3),
        or_(SchoolEvent.end_on > today, SchoolEvent.end_minute.is_(None), SchoolEvent.end_minute >= minute),
    ).order_by(SchoolEvent.start_on, SchoolEvent.start_minute, SchoolEvent.title, SchoolEvent.id)
    return [EventReminder(id=item.id, title=item.title, start_on=item.start_on, start_minute=item.start_minute,
                          location=item.location, days_remaining=(item.start_on - today).days)
            for item in db.scalars(query)]


@app.get("/api/v1/school-event-attachment")
def school_event_attachment(event_id: UUID, db: DB, auth: Auth):
    item = db.scalar(event_scope(auth).where(
        SchoolEvent.id == event_id, SchoolEvent.attachment_name.is_not(None),
    ).options(undefer(SchoolEvent.attachment_content)))
    if item is None:
        raise HTTPException(404, "Attachment not found")
    return Response(item.attachment_content, media_type=item.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@app.put("/api/v1/school-events", status_code=204)
def save_school_event(body: EventWrite, db: DB, institution: Admin):
    lock_school_for_write(db, institution)
    if body.section_id and body.class_id:
        raise HTTPException(422, "Choose one audience")
    if body.section_id:
        find_section(db, institution, body.section_id)
    if body.class_id and db.scalar(select(SchoolClass.id).where(
        SchoolClass.id == body.class_id, SchoolClass.institution_id == institution,
    )) is None:
        raise HTTPException(404, "Class not found")
    if (body.end_on < body.start_on or (body.start_minute is None) != (body.end_minute is None)
            or (body.start_on == body.end_on and body.start_minute is not None and body.end_minute <= body.start_minute)):
        raise HTTPException(422, "Enter an end date and time after the start")
    values = body.model_dump(exclude={"id", "attachment_name", "attachment_data", "remove_attachment"})
    if "show_reminder" not in body.model_fields_set:
        values.pop("show_reminder")
    if bool(body.attachment_name) != bool(body.attachment_data) or (body.remove_attachment and body.attachment_data):
        raise HTTPException(422, "Choose one attachment action")
    if body.attachment_data:
        contents, media_type = decode_document(body.attachment_data, allow_docx=True)
        values.update(attachment_name=body.attachment_name, attachment_type=media_type, attachment_content=contents)
    elif body.remove_attachment:
        values.update(attachment_name=None, attachment_type=None, attachment_content=None)
    if body.id:
        event = db.scalar(select(SchoolEvent).where(
            SchoolEvent.id == body.id, SchoolEvent.institution_id == institution,
        ).with_for_update())
        if event is None:
            raise HTTPException(404, "Event not found")
        if any(getattr(event, field) != value for field, value in values.items() if field != "show_reminder"):
            event.revision += 1
        for field, value in values.items():
            setattr(event, field, value)
    else:
        db.add(SchoolEvent(institution_id=institution, **values))
    save(db)

ConcernCategory = Literal["Academics", "School fees", "Transport", "Attendance", "Teachers", "Infrastructure", "Library", "Administration", "Application issues", "General concerns"]
ConcernStatus = Literal["Open", "Assigned", "In Progress", "Waiting for Response", "Resolved", "Closed", "Reopened"]
ConcernMessage = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class ConcernInput(BaseModel):
    category: ConcernCategory
    subject: Label
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    priority: Literal["Normal", "High", "Urgent"] = "Normal"


class ConcernWrite(ConcernInput):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None


class ConcernRecord(ConcernInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    ticket_number: int
    status: ConcernStatus
    attachment_name: str | None = None
    escalation_level: int = 0
    resolution_rating: int | None = None
    department: str
    created_at: datetime
    updated_at: datetime


class ConcernHistory(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    message: str
    escalated: bool = False
    rating: int | None = None
    actor: Literal["School", "Family"]
    status: ConcernStatus
    department: str
    created_at: datetime


class ConcernDetail(ConcernRecord):
    history: list[ConcernHistory]


class ConcernAction(BaseModel):
    ticket_id: UUID
    message: ConcernMessage = ""
    status: ConcernStatus | None = None
    department: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None = None
    escalate: bool = False
    reopen: bool = False


def concern_scope(auth: StaffSession):
    query = select(ConcernTicket).where(ConcernTicket.institution_id == auth[2].id)
    if auth[3].role == "school_admin":
        return query
    if auth[3].role not in {"guardian", "demo_student"}:
        raise HTTPException(403, "Concern access required")
    return query.where(ConcernTicket.account_id == auth[1].id)


@app.get("/api/v1/concerns", response_model=list[ConcernRecord])
def concerns(db: DB, auth: Auth):
    return list(db.scalars(concern_scope(auth).order_by(ConcernTicket.updated_at.desc(), ConcernTicket.ticket_number.desc())))


@app.post("/api/v1/concerns", status_code=201, response_model=ConcernRecord)
def create_concern(body: ConcernWrite, db: DB, auth: Auth):
    if auth[3].role not in {"guardian", "demo_student"}:
        raise HTTPException(403, "Family or student access required")
    if bool(body.attachment_name) != bool(body.attachment_data):
        raise HTTPException(422, "Provide a filename and attachment together")
    values = body.model_dump(exclude={"attachment_data"})
    if body.attachment_data:
        contents, media_type = decode_document(body.attachment_data, allow_docx=True)
        values.update(attachment_type=media_type, attachment_content=contents)
    school = auth[2].id
    lock_school_for_write(db, school)
    number = db.scalar(select(func.max(ConcernTicket.ticket_number)).where(ConcernTicket.institution_id == school)) or 0
    now = datetime.now(timezone.utc)
    ticket = ConcernTicket(institution_id=school, account_id=auth[1].id, ticket_number=number + 1, status="Open",
                           department="", created_at=now, updated_at=now, **values)
    db.add(ticket)
    save(db)
    return ticket


@app.get("/api/v1/concern-attachment")
def concern_attachment(ticket_id: UUID, db: DB, auth: Auth):
    item = db.scalar(concern_scope(auth).where(
        ConcernTicket.id == ticket_id, ConcernTicket.attachment_name.is_not(None),
    ).options(undefer(ConcernTicket.attachment_content)))
    if item is None:
        raise HTTPException(404, "Attachment not found")
    return Response(item.attachment_content, media_type=item.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@app.get("/api/v1/concern", response_model=ConcernDetail)
def concern_detail(ticket_id: UUID, db: DB, auth: Auth):
    ticket = db.scalar(concern_scope(auth).where(ConcernTicket.id == ticket_id))
    if ticket is None:
        raise HTTPException(404, "Concern not found")
    history = db.scalars(select(ConcernUpdate).where(ConcernUpdate.ticket_id == ticket.id)
                         .order_by(ConcernUpdate.created_at, ConcernUpdate.id))
    return ConcernDetail(**ConcernRecord.model_validate(ticket).model_dump(),
                         history=[ConcernHistory.model_validate(row) for row in history])


def concern_update_time(ticket: ConcernTicket):
    previous = ticket.updated_at
    if previous.tzinfo is None:
        previous = previous.replace(tzinfo=timezone.utc)
    return max(datetime.now(timezone.utc), previous + timedelta(microseconds=1))


@app.put("/api/v1/concern", status_code=204)
def update_concern(body: ConcernAction, db: DB, auth: Auth):
    lock_school_for_write(db, auth[2].id)
    ticket = db.scalar(concern_scope(auth).where(ConcernTicket.id == body.ticket_id).with_for_update())
    if ticket is None:
        raise HTTPException(404, "Concern not found")
    admin = auth[3].role == "school_admin"
    if body.escalate:
        if not admin:
            raise HTTPException(403, "Only the school can escalate a concern")
        if ticket.status in {"Resolved", "Closed"} or body.status in {"Resolved", "Closed"}:
            raise HTTPException(409, "Only active concerns can be escalated")
        if not body.message or not (body.department if body.department is not None else ticket.department):
            raise HTTPException(422, "Choose a department and enter an escalation note")
    status = ticket.status
    department = ticket.department
    if admin:
        status = body.status or status
        if body.department is not None:
            department = body.department
        if status == "Assigned" and not department:
            raise HTTPException(422, "Choose a department before assigning the concern")
        if status in {"Resolved", "Closed"} and status != ticket.status and not body.message:
            raise HTTPException(422, "Enter a resolution or closure note")
    else:
        if body.status is not None or body.department is not None:
            raise HTTPException(403, "Only the school can assign or change the ticket status")
        if ticket.status in {"Resolved", "Closed"}:
            if not body.reopen or not body.message:
                raise HTTPException(409, "Provide a message to reopen this concern")
            status = "Reopened"
        elif body.reopen:
            raise HTTPException(409, "This concern is already active")
        elif ticket.status == "Waiting for Response" and body.message:
            status = "In Progress"
    if not body.message and status == ticket.status and department == ticket.department:
        raise HTTPException(422, "Provide a message or change the concern status")
    now = concern_update_time(ticket)
    if status not in {"Resolved", "Closed"}:
        ticket.resolution_rating = None
    if body.escalate:
        ticket.escalation_level += 1
        ticket.priority = "Urgent"
    ticket.status = status
    ticket.department = department
    ticket.updated_at = now
    db.add(ConcernUpdate(ticket_id=ticket.id, message=body.message, status=status,
                         department=department, escalated=body.escalate, actor="School" if admin else "Family", created_at=now))
    save(db)

class ConcernRatingInput(BaseModel):
    ticket_id: UUID
    rating: Annotated[int, Field(strict=True, ge=1, le=5)]
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


@app.put("/api/v1/concern-rating", status_code=204)
def rate_concern(body: ConcernRatingInput, db: DB, auth: Auth):
    if auth[3].role not in {"guardian", "demo_student"}:
        raise HTTPException(403, "Only the person who raised the concern can rate its resolution")
    lock_school_for_write(db, auth[2].id)
    ticket = db.scalar(concern_scope(auth).where(ConcernTicket.id == body.ticket_id).with_for_update())
    if ticket is None:
        raise HTTPException(404, "Concern not found")
    if ticket.status not in {"Resolved", "Closed"}:
        raise HTTPException(409, "Wait until the concern is resolved or closed")
    if ticket.resolution_rating is not None:
        last = db.scalar(select(ConcernUpdate).where(
            ConcernUpdate.ticket_id == ticket.id, ConcernUpdate.rating.is_not(None),
        ).order_by(ConcernUpdate.created_at.desc(), ConcernUpdate.id.desc()).limit(1))
        if last and last.rating == body.rating and last.message == body.comment:
            return
        raise HTTPException(409, "This resolution has already been rated")
    now = concern_update_time(ticket)
    ticket.resolution_rating = body.rating
    ticket.updated_at = now
    db.add(ConcernUpdate(ticket_id=ticket.id, rating=body.rating, message=body.comment, actor="Family",
                         status=ticket.status, department=ticket.department, created_at=now))
    save(db)

class FeedbackInput(BaseModel):
    kind: Literal["Suggestion", "Feedback"]
    subject: Label
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class FeedbackRecord(FeedbackInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    reviewed_at: datetime | None


@app.get("/api/v1/school-feedback", response_model=list[FeedbackRecord])
def list_school_feedback(db: DB, auth: Auth):
    role = auth[3].role
    query = select(SchoolFeedback).where(SchoolFeedback.institution_id == auth[2].id)
    if role in {"guardian", "demo_student"}:
        query = query.where(SchoolFeedback.account_id == auth[1].id)
    elif role != "school_admin":
        raise HTTPException(403, "Feedback access required")
    return list(db.scalars(query.order_by(SchoolFeedback.created_at.desc(), SchoolFeedback.id)))


@app.post("/api/v1/school-feedback", status_code=201, response_model=FeedbackRecord)
def create_school_feedback(body: FeedbackInput, db: DB, auth: Auth):
    if auth[3].role not in {"guardian", "demo_student"}:
        raise HTTPException(403, "Family or student access required")
    record = SchoolFeedback(institution_id=auth[2].id, account_id=auth[1].id,
                            created_at=datetime.now(timezone.utc), **body.model_dump())
    db.add(record)
    save(db)
    return record


class FeedbackReview(BaseModel):
    feedback_id: UUID


@app.put("/api/v1/school-feedback", status_code=204)
def review_school_feedback(body: FeedbackReview, db: DB, institution: Admin, auth: Auth):
    lock_school_for_write(db, institution)
    item = db.scalar(select(SchoolFeedback).where(
        SchoolFeedback.id == body.feedback_id, SchoolFeedback.institution_id == institution,
    ).with_for_update())
    if item is None:
        raise HTTPException(404, "Feedback not found")
    if item.reviewed_at is None:
        item.reviewed_at = datetime.now(timezone.utc)
        item.reviewed_by = auth[1].id
        save(db)

class LeaveRequest(BaseModel):
    kind: Literal["Sick", "Personal", "Family", "Other"]
    starts_on: date
    ends_on: date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class StudentLeaveInput(LeaveRequest):
    student_id: UUID


class StudentLeaveWrite(StudentLeaveInput):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None


class LeaveDecisionNotice(BaseModel):
    unread_decision: Literal["approve", "reject", "approve_cancellation", "decline_cancellation"] | None = None
    unread_decision_version: int | None = None


def leave_notice(item: StudentLeave | EmployeeLeave, owner: bool):
    if owner and item.read_version < item.decision_version:
        return {"unread_decision": item.last_decision, "unread_decision_version": item.decision_version}
    return {}


def mark_leave_notice_read(db: Session, item: StudentLeave | EmployeeLeave, owner: bool, version: int | None):
    if not owner or not item.decision_version:
        raise HTTPException(404, "Leave notice not found")
    if version != item.decision_version:
        raise HTTPException(409, "The decision has changed. Reload to see the latest notice.")
    if item.read_version < item.decision_version:
        item.read_version = item.decision_version
        save(db)


class StudentLeaveRecord(StudentLeaveInput, LeaveDecisionNotice):
    attachment_name: str | None = None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    student_name: str
    status: Literal["Pending", "Approved", "Rejected", "Cancellation requested", "Cancelled"]
    decision_note: str


def leave_scope(auth: StaffSession):
    query = select(StudentLeave).where(StudentLeave.institution_id == auth[2].id)
    if auth[3].role == "school_admin":
        return query
    students = portal_students(auth).with_only_columns(Student.id)
    return query.where(StudentLeave.student_id.in_(students))


@app.get("/api/v1/student-leave", response_model=list[StudentLeaveRecord])
def list_student_leave(db: DB, auth: Auth, student_id: UUID | None = None):
    query = leave_scope(auth).add_columns(Student.name).join(Student, Student.id == StudentLeave.student_id)
    if student_id is not None:
        query = query.where(StudentLeave.student_id == student_id)
    records = []
    for item, name in db.execute(query.order_by(StudentLeave.created_at.desc(), StudentLeave.id)):
        requester = item.requested_by == auth[1].id and auth[3].role == "guardian"
        records.append(StudentLeaveRecord(
            **StudentLeaveInput.model_validate(item, from_attributes=True).model_dump(), id=item.id,
            student_name=name, status=item.status, decision_note=item.decision_note,
            attachment_name=item.attachment_name if auth[3].role == "school_admin" or requester else None,
            **leave_notice(item, requester),
        ))
    return records


@app.post("/api/v1/student-leave", status_code=204)
def request_student_leave(body: StudentLeaveWrite, db: DB, auth: Auth):
    if auth[3].role != "guardian":
        raise HTTPException(403, "Only linked guardians can request student leave")
    if body.ends_on < body.starts_on:
        raise HTTPException(422, "The end date must be on or after the start date")
    lock_school_for_write(db, auth[2].id)
    if db.scalar(portal_students(auth).with_only_columns(Student.id).where(Student.id == body.student_id)) is None:
        raise HTTPException(404, "Linked student not found")
    overlap = db.scalar(select(StudentLeave.id).where(
        StudentLeave.institution_id == auth[2].id, StudentLeave.student_id == body.student_id,
        StudentLeave.status.in_(["Pending", "Approved", "Cancellation requested"]),
        StudentLeave.starts_on <= body.ends_on, StudentLeave.ends_on >= body.starts_on,
    ).limit(1))
    if overlap:
        raise HTTPException(409, "An active request already overlaps these dates")
    values = body.model_dump(exclude={"attachment_data", "attachment_name"})
    values.update(leave_attachment_values(body.attachment_name, body.attachment_data))
    db.add(StudentLeave(institution_id=auth[2].id, requested_by=auth[1].id, status="Pending",
                        decision_note="", created_at=datetime.now(timezone.utc), **values))
    save(db)


@app.get("/api/v1/student-leave-attachment")
def student_leave_attachment(leave_id: UUID, db: DB, auth: Auth):
    query = leave_scope(auth).where(StudentLeave.id == leave_id, StudentLeave.attachment_name.is_not(None))
    if auth[3].role != "school_admin":
        query = query.where(StudentLeave.requested_by == auth[1].id)
    item = db.scalar(query.options(undefer(StudentLeave.attachment_content)))
    if item is None:
        raise HTTPException(404, "Attachment not found")
    return Response(item.attachment_content, media_type=item.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


class StudentLeaveDecision(BaseModel):
    leave_id: UUID
    action: Literal["approve", "reject", "cancel", "approve_cancellation", "decline_cancellation", "mark_read"]
    decision_version: Annotated[int, Field(ge=1)] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


@app.put("/api/v1/student-leave", status_code=204)
def decide_student_leave(body: StudentLeaveDecision, db: DB, auth: Auth):
    role = auth[3].role
    lock_school_for_write(db, auth[2].id)
    item = db.scalar(leave_scope(auth).where(StudentLeave.id == body.leave_id).with_for_update())
    if item is None:
        raise HTTPException(404, "Leave request not found")
    if body.action == "mark_read":
        mark_leave_notice_read(db, item, role == "guardian" and item.requested_by == auth[1].id, body.decision_version)
        return
    if role == "guardian" and body.action == "cancel":
        status = leave_next_status(item.status, body.action)
    elif role == "school_admin" and body.action != "cancel":
        status = leave_next_status(item.status, body.action)
        if status:
            item.decision_note = body.note
            item.last_decision = body.action
            item.decision_version += 1
    else:
        raise HTTPException(403, "You cannot perform this leave action")
    if not status:
        raise HTTPException(409, "This action is unavailable for the current leave status")
    item.status = status
    save(db)

def leave_next_status(status: str, action: str):
    return {
        ("Pending", "approve"): "Approved",
        ("Pending", "reject"): "Rejected",
        ("Pending", "cancel"): "Cancelled",
        ("Approved", "cancel"): "Cancellation requested",
        ("Cancellation requested", "approve_cancellation"): "Cancelled",
        ("Cancellation requested", "decline_cancellation"): "Approved",
    }.get((status, action))


def leave_attachment_values(name: str | None, data: str | None):
    if bool(name) != bool(data):
        raise HTTPException(422, "Provide a filename and attachment together")
    if not data:
        return {}
    contents, media_type = decode_document(data, allow_docx=True)
    return {"attachment_name": name, "attachment_type": media_type, "attachment_content": contents}


class EmployeeLeaveWrite(LeaveRequest):
    attachment_name: Label | None = None
    attachment_data: EncodedDocument | None = None


class EmployeeLeaveRecord(LeaveRequest, LeaveDecisionNotice):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    employee_name: str
    status: str
    decision_note: str
    own_request: bool
    attachment_name: str | None


def employee_leave_scope(auth: StaffSession):
    if auth[3].role not in REPORT_ROLES:
        raise HTTPException(403, "School employee access required")
    query = select(EmployeeLeave).where(EmployeeLeave.institution_id == auth[2].id)
    if auth[3].role != "school_admin":
        query = query.where(EmployeeLeave.account_id == auth[1].id)
    return query


@app.get("/api/v1/employee-leave", response_model=list[EmployeeLeaveRecord])
def list_employee_leave(db: DB, auth: Auth):
    query = employee_leave_scope(auth).add_columns(Account.name).join(Account, Account.id == EmployeeLeave.account_id)
    return [EmployeeLeaveRecord(
        **LeaveRequest.model_validate(item, from_attributes=True).model_dump(),
        id=item.id, employee_name=name, status=item.status, decision_note=item.decision_note,
        own_request=item.account_id == auth[1].id, attachment_name=item.attachment_name,
        **leave_notice(item, item.account_id == auth[1].id),
    ) for item, name in db.execute(query.order_by(EmployeeLeave.created_at.desc(), EmployeeLeave.id))]


@app.post("/api/v1/employee-leave", status_code=204)
def request_employee_leave(body: EmployeeLeaveWrite, db: DB, auth: Auth):
    if auth[3].role not in REPORT_ROLES:
        raise HTTPException(403, "School employee access required")
    if body.ends_on < body.starts_on:
        raise HTTPException(422, "The end date must be on or after the start date")
    lock_school_for_write(db, auth[2].id)
    overlap = db.scalar(select(EmployeeLeave.id).where(
        EmployeeLeave.institution_id == auth[2].id, EmployeeLeave.account_id == auth[1].id,
        EmployeeLeave.status.in_(["Pending", "Approved", "Cancellation requested"]),
        EmployeeLeave.starts_on <= body.ends_on, EmployeeLeave.ends_on >= body.starts_on,
    ).limit(1))
    if overlap:
        raise HTTPException(409, "An active request already overlaps these dates")
    values = body.model_dump(exclude={"attachment_data", "attachment_name"})
    values.update(leave_attachment_values(body.attachment_name, body.attachment_data))
    db.add(EmployeeLeave(institution_id=auth[2].id, account_id=auth[1].id, status="Pending",
                          decision_note="", created_at=datetime.now(timezone.utc), **values))
    save(db)


@app.get("/api/v1/employee-leave-attachment")
def employee_leave_attachment(leave_id: UUID, db: DB, auth: Auth):
    item = db.scalar(employee_leave_scope(auth).where(
        EmployeeLeave.id == leave_id, EmployeeLeave.attachment_name.is_not(None),
    ).options(undefer(EmployeeLeave.attachment_content)))
    if item is None:
        raise HTTPException(404, "Attachment not found")
    return Response(item.attachment_content, media_type=item.attachment_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item.attachment_name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@app.put("/api/v1/employee-leave", status_code=204)
def decide_employee_leave(body: StudentLeaveDecision, db: DB, auth: Auth):
    lock_school_for_write(db, auth[2].id)
    item = db.scalar(employee_leave_scope(auth).where(EmployeeLeave.id == body.leave_id).with_for_update())
    if item is None:
        raise HTTPException(404, "Leave request not found")
    owner = item.account_id == auth[1].id
    if body.action == "mark_read":
        mark_leave_notice_read(db, item, owner, body.decision_version)
        return
    if (body.action == "cancel" and not owner) or (
        body.action != "cancel" and (owner or auth[3].role != "school_admin")
    ):
        raise HTTPException(403, "You cannot perform this leave action")
    status = leave_next_status(item.status, body.action)
    if not status:
        raise HTTPException(409, "This action is unavailable for the current leave status")
    if body.action != "cancel":
        item.decision_note = body.note
        item.last_decision = body.action
        item.decision_version += 1
    item.status = status
    save(db)

class EmployeeAttendanceRow(NamedRecord):
    status: AttendanceStatus | None
    approved_leave: bool


def employee_register(institution: UUID):
    return select(Account.id, Account.name).join(
        Membership, and_(Membership.account_id == Account.id, Membership.institution_id == institution),
    ).where(Account.active.is_(True), Membership.role.in_(REPORT_ROLES))


@app.get("/api/v1/employee-attendance", response_model=list[EmployeeAttendanceRow])
def employee_attendance(day: date, db: DB, auth: Auth):
    role = auth[3].role
    if role not in REPORT_ROLES:
        raise HTTPException(403, "School employee access required")
    institution = auth[2].id
    approved = select(EmployeeLeave.id).where(
        EmployeeLeave.institution_id == institution, EmployeeLeave.account_id == Account.id,
        EmployeeLeave.status.in_(("Approved", "Cancellation requested")),
        EmployeeLeave.starts_on <= day, EmployeeLeave.ends_on >= day,
    ).exists()
    derived = and_(EmployeeAttendance.status.is_(None), approved)
    query = employee_register(institution).outerjoin(
        EmployeeAttendance, and_(EmployeeAttendance.institution_id == institution,
                                 EmployeeAttendance.day == day, EmployeeAttendance.account_id == Account.id),
    ).add_columns(case((derived, "leave"), else_=EmployeeAttendance.status).label("status"),
                  case((derived, True), else_=False).label("approved_leave"))
    if role != "school_admin":
        query = query.where(Account.id == auth[1].id)
    return list(db.execute(query.order_by(Account.name, Account.id)).mappings())


class EmployeeAttendanceInput(BaseModel):
    day: date
    marks: dict[UUID, AttendanceStatus] = Field(min_length=1, max_length=500)


@app.put("/api/v1/employee-attendance", status_code=204)
def mark_employee_attendance(body: EmployeeAttendanceInput, db: DB, institution: Admin, auth: Auth):
    lock_school_for_write(db, institution)
    accounts = set(db.scalars(employee_register(institution).where(Account.id.in_(body.marks))))
    if accounts != body.marks.keys():
        raise HTTPException(422, "Every employee must belong to the school register")
    current = {row.account_id: row for row in db.scalars(select(EmployeeAttendance).where(
        EmployeeAttendance.institution_id == institution, EmployeeAttendance.day == body.day,
        EmployeeAttendance.account_id.in_(body.marks),
    ))}
    now = datetime.now(timezone.utc)
    for account_id, status in body.marks.items():
        row = current.get(account_id)
        if row is None:
            row = EmployeeAttendance(institution_id=institution, day=body.day, account_id=account_id)
            db.add(row)
        row.status = status.value
        row.marked_by = auth[1].id
        row.updated_at = now
    save(db)


class GatePassInput(BaseModel):
    student_id: UUID
    request_type: Literal["Pickup", "Early departure"]
    person_name: Label
    relationship: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    contact: Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=32, pattern=r"^[0-9+ ]+$")]
    pickup_on: date
    pickup_minute: Annotated[int, Field(ge=0, le=1439)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class GatePassAction(BaseModel):
    pass_id: UUID
    action: Literal["approve", "reject", "cancel", "complete"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    otp: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None


class GatePassRecord(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    request_type: Literal["Pickup", "Early departure"]
    person_name: str
    relationship: str
    contact: str
    pickup_on: date
    pickup_minute: int
    reason: str
    status: Literal["Pending", "Approved", "Rejected", "Cancelled", "Expired", "Completed"]
    decision_note: str
    otp: str | None
    expires_at: datetime | None
    created_at: datetime


def gate_passes_query(auth: StaffSession):
    query = (
        select(GatePass, Student.name)
        .join(Student, and_(Student.id == GatePass.student_id, Student.institution_id == GatePass.institution_id))
        .where(GatePass.institution_id == auth[2].id)
    )
    if auth[3].role == "school_admin":
        return query
    if auth[3].role == "guardian":
        return query.where(GatePass.requested_by == auth[1].id)
    raise HTTPException(403, "Gate pass access required")


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def settle_gate_passes(db: Session, rows: list[tuple[GatePass, str]]):
    now = datetime.now(timezone.utc)
    changed = False
    for item, _name in rows:
        if item.status == "Approved" and item.expires_at is not None and aware(item.expires_at) <= now:
            item.status = "Expired"
            item.credential = None
            changed = True
    if changed:
        save(db)
    return rows


def gate_record(item: GatePass, student_name: str, viewer: UUID) -> GatePassRecord:
    visible = item.credential if item.status == "Approved" and item.requested_by == viewer else None
    return GatePassRecord(
        id=item.id, student_id=item.student_id, student_name=student_name, request_type=item.request_type,
        person_name=item.person_name, relationship=item.relationship, contact=item.contact,
        pickup_on=item.pickup_on, pickup_minute=item.pickup_minute, reason=item.reason, status=item.status,
        decision_note=item.decision_note, otp=visible, expires_at=item.expires_at, created_at=item.created_at,
    )


def load_gate_pass(db: Session, auth: StaffSession, pass_id: UUID):
    row = db.execute(gate_passes_query(auth).where(GatePass.id == pass_id).with_for_update()).one_or_none()
    if row is None:
        raise HTTPException(404, "Gate pass not found")
    item, student_name = row
    settle_gate_passes(db, [(item, student_name)])
    return item, student_name


@app.get("/api/v1/gate-passes", response_model=list[GatePassRecord])
def gate_passes(db: DB, auth: Auth, student_id: UUID | None = None):
    query = gate_passes_query(auth)
    if student_id is not None:
        query = query.where(GatePass.student_id == student_id)
    rows = list(db.execute(query.order_by(GatePass.pickup_on.desc(), GatePass.created_at.desc(), GatePass.id)))
    settle_gate_passes(db, rows)
    return [gate_record(item, name, auth[1].id) for item, name in rows]


@app.post("/api/v1/gate-passes", status_code=201, response_model=GatePassRecord)
def request_gate_pass(body: GatePassInput, db: DB, auth: Auth):
    if auth[3].role != "guardian":
        raise HTTPException(403, "A linked guardian submits pickup requests")
    student = db.execute(portal_students(auth).where(Student.id == body.student_id)).one_or_none()
    if student is None:
        raise HTTPException(404, "Linked student not found")
    item = GatePass(
        institution_id=auth[2].id, student_id=body.student_id, requested_by=auth[1].id,
        request_type=body.request_type, person_name=body.person_name, relationship=body.relationship,
        contact=body.contact, pickup_on=body.pickup_on, pickup_minute=body.pickup_minute, reason=body.reason,
        status="Pending", decision_note="", credential_attempts=0, created_at=datetime.now(timezone.utc),
    )
    db.add(item)
    save(db)
    return gate_record(item, student.name, auth[1].id)


@app.put("/api/v1/gate-passes", response_model=GatePassRecord)
def update_gate_pass(body: GatePassAction, db: DB, auth: Auth):
    lock_school_for_write(db, auth[2].id)
    item, student_name = load_gate_pass(db, auth, body.pass_id)
    admin = auth[3].role == "school_admin"
    owner = item.requested_by == auth[1].id
    if body.action == "cancel":
        if not admin and not owner:
            raise HTTPException(403, "You cannot cancel this gate pass")
        if item.status not in ("Pending", "Approved"):
            raise HTTPException(409, "This action is unavailable for the current gate pass status")
        item.status = "Cancelled"
        item.credential = None
    elif not admin:
        raise HTTPException(403, "School administrator access required")
    elif body.action == "approve" and item.status == "Pending":
        pickup = datetime.combine(
            item.pickup_on, time(item.pickup_minute // 60, item.pickup_minute % 60), admission_timezone,
        )
        item.status = "Approved"
        item.credential = f"{randbelow(1_000_000):06d}"
        item.credential_attempts = 0
        item.expires_at = pickup.astimezone(timezone.utc) + timedelta(hours=2)
        item.decided_by = auth[1].id
        item.decision_note = body.note
    elif body.action == "reject" and item.status == "Pending":
        item.status = "Rejected"
        item.credential = None
        item.decided_by = auth[1].id
        item.decision_note = body.note
    elif body.action == "complete" and item.status == "Approved":
        if body.otp is None:
            raise HTTPException(422, "Enter the six-digit pickup code")
        if item.credential is None or not compare_digest(item.credential, body.otp):
            item.credential_attempts += 1
            if item.credential_attempts >= 5:
                item.status = "Expired"
                item.credential = None
                item.decision_note = "Verification stopped after repeated incorrect codes."
            save(db)
            raise HTTPException(422, "The pickup code does not match this request")
        item.status = "Completed"
        item.credential = None
        item.completed_at = datetime.now(timezone.utc)
        item.decided_by = auth[1].id
        if body.note:
            item.decision_note = body.note
    else:
        raise HTTPException(409, "This action is unavailable for the current gate pass status")
    save(db)
    return gate_record(item, student_name, auth[1].id)


MoneyText = Annotated[str, StringConstraints(pattern=r"^(?:0|[1-9]\d{0,7})(?:\.\d{1,2})?$")]


def rupees_to_paise(text: str) -> int:
    amount = Decimal(text)
    if amount <= 0:
        raise HTTPException(422, "Amount must be greater than zero")
    return int((amount * 100).to_integral_value())


def paise_text(value: int) -> str:
    sign = "-" if value < 0 else ""
    value = abs(value)
    return f"{sign}{value // 100}.{value % 100:02d}"


class FeeChargeInput(BaseModel):
    class_id: UUID
    category: Literal["Admission", "Tuition", "Term", "Examination", "Transport", "Library", "Activity", "Hostel", "Uniform", "Books", "Other"]
    label: Label
    amount: MoneyText
    due_on: date


class FeePaymentInput(BaseModel):
    student_id: UUID
    amount: MoneyText
    method: Literal["Cash", "Bank transfer", "Cheque"]
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class FeeChargeRecord(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    year_id: UUID
    category: str
    label: str
    amount: str
    due_on: date


class FeePaymentRecord(BaseModel):
    id: UUID
    student_id: UUID
    student_name: str
    year_id: UUID
    amount: str
    method: str
    reference: str
    receipt_number: str
    note: str
    created_at: datetime


class FeeAdjustmentRecord(BaseModel):
    id: UUID
    kind: str
    amount: str
    reason: str
    created_at: datetime


class FeeLedger(BaseModel):
    charges: list[FeeChargeRecord]
    payments: list[FeePaymentRecord]
    adjustments: list[FeeAdjustmentRecord]
    charged: str
    paid: str
    outstanding: str


class FeeSummary(BaseModel):
    charged: str
    paid: str
    outstanding: str
    student_count: int


def fee_kind_total(db: Session, institution: UUID, kind: str, student_id: UUID | None = None) -> int:
    query = select(func.coalesce(func.sum(FeeAdjustment.amount_paise), 0)).where(
        FeeAdjustment.institution_id == institution, FeeAdjustment.kind == kind,
    )
    if student_id is not None:
        query = query.where(FeeAdjustment.student_id == student_id)
    return int(db.scalar(query) or 0)


def fee_totals(db: Session, institution: UUID, student_id: UUID | None = None):
    charge_query = select(func.coalesce(func.sum(FeeCharge.amount_paise), 0)).where(FeeCharge.institution_id == institution)
    payment_query = select(func.coalesce(func.sum(FeePayment.amount_paise), 0)).where(FeePayment.institution_id == institution)
    if student_id is not None:
        charge_query = charge_query.where(FeeCharge.student_id == student_id)
        payment_query = payment_query.where(FeePayment.student_id == student_id)
    charged = int(db.scalar(charge_query) or 0)
    paid = int(db.scalar(payment_query) or 0)
    discount = fee_kind_total(db, institution, "discount", student_id)
    penalty = fee_kind_total(db, institution, "penalty", student_id)
    refund = fee_kind_total(db, institution, "refund", student_id)
    return charged, paid, charged + penalty - discount - paid + refund


def fee_student(db: Session, auth: StaffSession, student_id: UUID) -> Student:
    if auth[3].role == "school_admin":
        student = db.scalar(select(Student).where(Student.id == student_id, Student.institution_id == auth[2].id))
    elif auth[3].role == "guardian":
        linked = db.execute(portal_students(auth).where(Student.id == student_id)).one_or_none()
        student = db.get(Student, student_id) if linked is not None else None
        if student is not None and student.institution_id != auth[2].id:
            student = None
    else:
        raise HTTPException(403, "Fee access required")
    if student is None:
        raise HTTPException(404, "Student not found")
    return student


def charge_record(item: FeeCharge, student_name: str) -> FeeChargeRecord:
    return FeeChargeRecord(
        id=item.id, student_id=item.student_id, student_name=student_name, year_id=item.year_id,
        category=item.category, label=item.label, amount=paise_text(item.amount_paise), due_on=item.due_on,
    )


def payment_record(item: FeePayment, student_name: str) -> FeePaymentRecord:
    return FeePaymentRecord(
        id=item.id, student_id=item.student_id, student_name=student_name, year_id=item.year_id,
        amount=paise_text(item.amount_paise), method=item.method, reference=item.reference,
        receipt_number=f"RCP-{item.receipt_number:04d}", note=item.note, created_at=item.created_at,
    )


@app.get("/api/v1/fee-summary", response_model=FeeSummary)
def fee_summary(db: DB, institution: Admin):
    charged, paid, outstanding = fee_totals(db, institution)
    students_with_fees = db.scalar(select(func.count(func.distinct(FeeCharge.student_id))).where(FeeCharge.institution_id == institution))
    return FeeSummary(charged=paise_text(charged), paid=paise_text(paid), outstanding=paise_text(outstanding), student_count=int(students_with_fees or 0))


@app.get("/api/v1/fee-ledger", response_model=FeeLedger)
def fee_ledger(student_id: UUID, db: DB, auth: Auth):
    student = fee_student(db, auth, student_id)
    charges = list(db.scalars(select(FeeCharge).where(
        FeeCharge.institution_id == auth[2].id, FeeCharge.student_id == student.id,
    ).order_by(FeeCharge.due_on, FeeCharge.created_at, FeeCharge.id)))
    payments = list(db.scalars(select(FeePayment).where(
        FeePayment.institution_id == auth[2].id, FeePayment.student_id == student.id,
    ).order_by(FeePayment.created_at.desc(), FeePayment.receipt_number.desc())))
    adjustments = list(db.scalars(select(FeeAdjustment).where(
        FeeAdjustment.institution_id == auth[2].id, FeeAdjustment.student_id == student.id,
    ).order_by(FeeAdjustment.created_at.desc(), FeeAdjustment.id)))
    charged, paid, outstanding = fee_totals(db, auth[2].id, student.id)
    return FeeLedger(
        charges=[charge_record(item, student.name) for item in charges],
        payments=[payment_record(item, student.name) for item in payments],
        adjustments=[FeeAdjustmentRecord(id=item.id, kind=item.kind, amount=paise_text(item.amount_paise), reason=item.reason, created_at=item.created_at) for item in adjustments],
        charged=paise_text(charged), paid=paise_text(paid), outstanding=paise_text(outstanding),
    )


@app.post("/api/v1/fee-charges", status_code=201)
def assign_fee_charge(body: FeeChargeInput, db: DB, institution: Admin):
    classroom = db.scalar(select(SchoolClass).where(SchoolClass.id == body.class_id, SchoolClass.institution_id == institution))
    if classroom is None:
        raise HTTPException(404, "Class not found")
    enrolled = list(db.execute(
        select(Student.id).join(Enrollment, Enrollment.student_id == Student.id)
        .join(Section, and_(Section.id == Enrollment.section_id, Section.institution_id == institution))
        .where(Section.class_id == classroom.id, Student.institution_id == institution)
    ).scalars())
    if not enrolled:
        raise HTTPException(422, "Place students in this class before assigning the fee")
    amount = rupees_to_paise(body.amount)
    now = datetime.now(timezone.utc)
    for student_id in enrolled:
        db.add(FeeCharge(
            institution_id=institution, student_id=student_id, year_id=classroom.year_id,
            category=body.category, label=body.label, amount_paise=amount, due_on=body.due_on, created_at=now,
        ))
    save(db)
    return {"assigned": len(enrolled)}


@app.post("/api/v1/fee-payments", status_code=201, response_model=FeePaymentRecord)
def record_fee_payment(body: FeePaymentInput, db: DB, institution: Admin, auth: Auth):
    if body.method != "Cash" and not body.reference:
        raise HTTPException(422, "Enter the cheque or transfer reference")
    lock_school_for_write(db, institution)
    student = fee_student(db, auth, body.student_id)
    amount = rupees_to_paise(body.amount)
    _charged, _paid, outstanding = fee_totals(db, institution, student.id)
    if amount > outstanding:
        raise HTTPException(422, "Payment cannot exceed the outstanding balance")
    receipt = int(db.scalar(select(func.max(FeePayment.receipt_number)).where(FeePayment.institution_id == institution)) or 0) + 1
    item = FeePayment(
        institution_id=institution, student_id=student.id, year_id=student.year_id, amount_paise=amount,
        method=body.method, reference=body.reference, receipt_number=receipt, note=body.note,
        recorded_by=auth[1].id, created_at=datetime.now(timezone.utc),
    )
    db.add(item)
    save(db)
    return payment_record(item, student.name)


from app.operations import register_operations

register_operations(
    app, Auth=Auth, save=save, lock_school=lock_school_for_write, portal_students=portal_students,
    rupees_to_paise=rupees_to_paise, paise_text=paise_text, decode_document=decode_document, hasher=hasher,
)
