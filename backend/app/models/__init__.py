from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, LargeBinary, Numeric, String, UniqueConstraint, Uuid, false, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from uuid import UUID, uuid4


class Base(DeclarativeBase):
    pass


class Institution(Base):
    __tablename__ = "institutions"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Membership(Base):
    __tablename__ = "memberships"
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(32))
    teaching_subject: Mapped[str | None] = mapped_column(String(160))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    __table_args__ = (ForeignKeyConstraint(
        ["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]
    ),)
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("institution_id", "name"), UniqueConstraint("institution_id", "id"))
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    name: Mapped[str] = mapped_column(String(160))


class AcademicYear(Base):
    __tablename__ = "academic_years"
    __table_args__ = (UniqueConstraint("institution_id", "name"), UniqueConstraint("institution_id", "id"))
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    name: Mapped[str] = mapped_column(String(160))


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("institution_id", "admission_number"),
        Index("ix_students_scope_id", "institution_id", "branch_id", "year_id", "id", unique=True),
        Index("ix_students_institution_mobile", "institution_id", "mobile"),
        ForeignKeyConstraint(["institution_id", "branch_id"], ["branches.institution_id", "branches.id"]),
        ForeignKeyConstraint(["institution_id", "year_id"], ["academic_years.institution_id", "academic_years.id"]),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    name: Mapped[str] = mapped_column(String(160))
    admission_number: Mapped[str] = mapped_column(String(40))
    mobile: Mapped[str | None] = mapped_column(String(10))
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)


class SchoolClass(Base):
    __tablename__ = "school_classes"
    __table_args__ = (
        UniqueConstraint("institution_id", "branch_id", "year_id", "name"),
        UniqueConstraint("institution_id", "branch_id", "year_id", "id"),
        ForeignKeyConstraint(["institution_id", "branch_id"], ["branches.institution_id", "branches.id"]),
        ForeignKeyConstraint(["institution_id", "year_id"], ["academic_years.institution_id", "academic_years.id"]),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(160))


class Section(Base):
    __tablename__ = "sections"
    __table_args__ = (
        UniqueConstraint("class_id", "name"),
        UniqueConstraint("institution_id", "branch_id", "year_id", "id"),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "class_id"],
            ["school_classes.institution_id", "school_classes.branch_id", "school_classes.year_id", "school_classes.id"],
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    class_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(160))


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        Index("ix_enrollments_section_id", "section_id"),
    )
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)


ATTENDANCE_STATUSES = ("present", "absent", "late", "half_day", "leave")


class TeacherSection(Base):
    __tablename__ = "teacher_sections"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
    )
    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    section_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)


class DailyAttendance(Base):
    __tablename__ = "daily_attendance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        ForeignKeyConstraint(["marked_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("status IN " + str(ATTENDANCE_STATUSES), name="ck_daily_attendance_status"),
    )
    section_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(16))
    marked_by: Mapped[UUID] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TimetableLesson(Base):
    __tablename__ = "timetable_lessons"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        ForeignKeyConstraint(["teacher_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("weekday BETWEEN 1 AND 7 AND start_minute >= 0 AND end_minute <= 1440 AND start_minute < end_minute",
                        name="ck_timetable_lesson_slot"),
        Index("ix_timetable_school_day", "institution_id", "weekday", "start_minute"),
        Index("ix_timetable_lesson_scope", "institution_id", "branch_id", "year_id", "section_id", "id", unique=True),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    teacher_id: Mapped[UUID] = mapped_column(Uuid)
    subject: Mapped[str] = mapped_column(String(160))
    room: Mapped[str] = mapped_column(String(160))
    room_key: Mapped[str] = mapped_column(String(480))
    weekday: Mapped[int]
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class PeriodAttendance(Base):
    __tablename__ = "period_attendance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id", "lesson_id"],
            ["timetable_lessons.institution_id", "timetable_lessons.branch_id", "timetable_lessons.year_id",
             "timetable_lessons.section_id", "timetable_lessons.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(["marked_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("status IN " + str(ATTENDANCE_STATUSES), name="ck_period_attendance_status"),
    )
    lesson_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(String(16))
    marked_by: Mapped[UUID] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AttendanceCorrection(Base):
    __tablename__ = "attendance_corrections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id", "lesson_id"],
            ["timetable_lessons.institution_id", "timetable_lessons.branch_id", "timetable_lessons.year_id",
             "timetable_lessons.section_id", "timetable_lessons.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(["requested_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(["reviewed_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("state IN ('pending', 'approved', 'rejected')", name="ck_attendance_correction_state"),
        Index("ix_attendance_corrections_queue", "institution_id", "state", "requested_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    student_id: Mapped[UUID] = mapped_column(Uuid)
    lesson_id: Mapped[UUID | None] = mapped_column(Uuid)
    day: Mapped[date] = mapped_column(Date)
    previous_status: Mapped[str] = mapped_column(String(16))
    proposed_status: Mapped[str] = mapped_column(String(16))
    previous_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(1000))
    state: Mapped[str] = mapped_column(String(12), default="pending")
    requested_by: Mapped[UUID] = mapped_column(Uuid)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(String(1000), default="")


class GuardianStudent(Base):
    __tablename__ = "guardian_students"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
    )
    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)


class ClassPost(Base):
    __tablename__ = "class_posts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        ForeignKeyConstraint(["author_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("kind IN ('diary', 'homework')", name="ck_class_posts_kind"),
        Index("ix_class_posts_section_created", "section_id", "created_at"),
        Index("ix_class_posts_scope", "institution_id", "branch_id", "year_id", "section_id", "id", unique=True),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    author_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(160))
    details: Mapped[str] = mapped_column(String(5000))
    due_on: Mapped[date | None] = mapped_column(Date)
    published: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submission_mode: Mapped[str] = mapped_column(String(12), default="none", server_default="none")
    maximum_marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(32))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class HomeworkSubmission(Base):
    __tablename__ = "homework_submissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id", "post_id"],
            ["class_posts.institution_id", "class_posts.branch_id", "class_posts.year_id", "class_posts.section_id", "class_posts.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(["reviewed_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
    )
    post_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    response: Mapped[str] = mapped_column(String(5000), default="")
    file_name: Mapped[str | None] = mapped_column(String(160))
    file_type: Mapped[str | None] = mapped_column(String(32))
    file_content: Mapped[bytes | None] = mapped_column(LargeBinary)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    late: Mapped[bool] = mapped_column(Boolean)
    marks: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    grade: Mapped[str] = mapped_column(String(40), default="")
    feedback: Mapped[str] = mapped_column(String(2000), default="")
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SchoolFeedback(Base):
    __tablename__ = "school_feedback"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(["reviewed_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        Index("ix_school_feedback_institution_created", "institution_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(16))
    subject: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(String(5000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid)


class EmployeeAttendance(Base):
    __tablename__ = "employee_attendance"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(["marked_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("status IN " + str(ATTENDANCE_STATUSES), name="ck_employee_attendance_status"),
    )
    institution_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    status: Mapped[str] = mapped_column(String(16))
    marked_by: Mapped[UUID] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmployeeLeave(Base):
    __tablename__ = "employee_leave"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        Index("ix_employee_leave_school_account", "institution_id", "account_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(16))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(24))
    last_decision: Mapped[str | None] = mapped_column(String(24))
    decision_version: Mapped[int] = mapped_column(server_default="0")
    read_version: Mapped[int] = mapped_column(server_default="0")
    decision_note: Mapped[str] = mapped_column(String(1000))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(100))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


GATE_PASS_TYPES = ("Pickup", "Early departure")
GATE_PASS_STATUSES = ("Pending", "Approved", "Rejected", "Cancelled", "Expired", "Completed")


class GatePass(Base):
    __tablename__ = "gate_passes"
    __table_args__ = (
        Index("ix_gate_passes_school_student", "institution_id", "student_id", "pickup_on"),
        CheckConstraint("request_type IN " + str(GATE_PASS_TYPES), name="ck_gate_pass_type"),
        CheckConstraint("status IN " + str(GATE_PASS_STATUSES), name="ck_gate_pass_status"),
        CheckConstraint("pickup_minute BETWEEN 0 AND 1439", name="ck_gate_pass_minute"),
        CheckConstraint("credential_attempts >= 0", name="ck_gate_pass_attempts"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    request_type: Mapped[str] = mapped_column(String(24))
    person_name: Mapped[str] = mapped_column(String(160))
    relationship: Mapped[str] = mapped_column(String(80))
    contact: Mapped[str] = mapped_column(String(32))
    pickup_on: Mapped[date] = mapped_column(Date)
    pickup_minute: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(24))
    decision_note: Mapped[str] = mapped_column(String(1000), default="")
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    credential: Mapped[str | None] = mapped_column(String(6))
    credential_attempts: Mapped[int] = mapped_column(server_default="0")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


FEE_CATEGORIES = (
    "Admission", "Tuition", "Term", "Examination", "Transport", "Library",
    "Activity", "Hostel", "Uniform", "Books", "Other",
)
FEE_METHODS = ("Cash", "Bank transfer", "Cheque", "Online")


class FeeCharge(Base):
    __tablename__ = "fee_charges"
    __table_args__ = (
        Index("ix_fee_charges_student", "institution_id", "student_id", "due_on"),
        CheckConstraint("category IN " + str(FEE_CATEGORIES), name="ck_fee_charge_category"),
        CheckConstraint("amount_paise > 0", name="ck_fee_charge_amount"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    year_id: Mapped[UUID] = mapped_column(Uuid)
    category: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(String(160))
    amount_paise: Mapped[int] = mapped_column()
    due_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FeePayment(Base):
    __tablename__ = "fee_payments"
    __table_args__ = (
        UniqueConstraint("institution_id", "receipt_number", name="uq_fee_receipt_number"),
        Index("ix_fee_payments_student", "institution_id", "student_id"),
        CheckConstraint("method IN " + str(FEE_METHODS), name="ck_fee_payment_method"),
        CheckConstraint("amount_paise > 0", name="ck_fee_payment_amount"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    year_id: Mapped[UUID] = mapped_column(Uuid)
    amount_paise: Mapped[int] = mapped_column()
    method: Mapped[str] = mapped_column(String(24))
    reference: Mapped[str] = mapped_column(String(160), default="")
    receipt_number: Mapped[int] = mapped_column()
    note: Mapped[str] = mapped_column(String(1000), default="")
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaymentOrder(Base):
    __tablename__ = "payment_orders"
    __table_args__ = (
        UniqueConstraint("institution_id", "idempotency_key", name="uq_payment_idempotency"),
        UniqueConstraint("provider_order_id", name="uq_provider_order"),
        CheckConstraint("purpose IN ('fee', 'other')", name="ck_payment_purpose"),
        CheckConstraint("status IN ('pending', 'paid', 'failed')", name="ck_payment_status"),
        CheckConstraint("provider IN ('sandbox', 'razorpay')", name="ck_payment_provider"),
        CheckConstraint("amount_paise > 0", name="ck_payment_order_amount"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    purpose: Mapped[str] = mapped_column(String(8))
    charge_id: Mapped[UUID | None] = mapped_column(ForeignKey("other_charges.id"))
    amount_paise: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(16))
    provider_order_id: Mapped[str] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(80))
    fee_payment_id: Mapped[UUID | None] = mapped_column(ForeignKey("fee_payments.id"))
    other_payment_id: Mapped[UUID | None] = mapped_column(ForeignKey("other_payments.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaymentWebhook(Base):
    __tablename__ = "payment_webhooks"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    event_id: Mapped[str] = mapped_column(String(80), unique=True)
    order_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment_orders.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


TRANSPORT_TYPES = ("School", "Own", "Private")
EMPLOYEE_STATUSES = ("Active", "On leave", "Resigned")
CERTIFICATE_KINDS = ("Bonafide", "Transfer")
CERTIFICATE_STATUSES = ("Pending", "Approved", "Rejected")


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("institution_id", "number", name="uq_vehicle_number"),
        CheckConstraint("capacity > 0", name="ck_vehicle_capacity"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    number: Mapped[str] = mapped_column(String(32))
    capacity: Mapped[int] = mapped_column()
    driver_name: Mapped[str] = mapped_column(String(160))
    driver_contact: Mapped[str] = mapped_column(String(32))


class TransportRoute(Base):
    __tablename__ = "transport_routes"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"))
    name: Mapped[str] = mapped_column(String(160))


class TransportStop(Base):
    __tablename__ = "transport_stops"
    __table_args__ = (
        CheckConstraint("pickup_minute BETWEEN 0 AND 1439", name="ck_stop_pickup"),
        CheckConstraint("drop_minute BETWEEN 0 AND 1439", name="ck_stop_drop"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    route_id: Mapped[UUID] = mapped_column(ForeignKey("transport_routes.id"))
    name: Mapped[str] = mapped_column(String(160))
    pickup_minute: Mapped[int] = mapped_column()
    drop_minute: Mapped[int] = mapped_column()


class TransportAllocation(Base):
    __tablename__ = "transport_allocations"
    __table_args__ = (CheckConstraint("transport_type IN " + str(TRANSPORT_TYPES), name="ck_transport_type"),)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    transport_type: Mapped[str] = mapped_column(String(16))
    stop_id: Mapped[UUID | None] = mapped_column(ForeignKey("transport_stops.id"))


class LibraryBook(Base):
    __tablename__ = "library_books"
    __table_args__ = (
        CheckConstraint("copies >= 0", name="ck_library_copies"),
        CheckConstraint("available >= 0 AND available <= copies", name="ck_library_available"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    title: Mapped[str] = mapped_column(String(160))
    author: Mapped[str] = mapped_column(String(160))
    isbn: Mapped[str] = mapped_column(String(32), default="")
    category: Mapped[str] = mapped_column(String(80))
    copies: Mapped[int] = mapped_column()
    available: Mapped[int] = mapped_column()
    shelf: Mapped[str] = mapped_column(String(80), default="")


class LibraryLoan(Base):
    __tablename__ = "library_loans"
    __table_args__ = (Index("ix_library_loans_student", "institution_id", "student_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    book_id: Mapped[UUID] = mapped_column(ForeignKey("library_books.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)


class GalleryAlbum(Base):
    __tablename__ = "gallery_albums"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    class_id: Mapped[UUID | None] = mapped_column(ForeignKey("school_classes.id"))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(String(2000), default="")
    requires_consent: Mapped[bool] = mapped_column(Boolean, default=True)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GalleryImage(Base):
    __tablename__ = "gallery_images"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    album_id: Mapped[UUID] = mapped_column(ForeignKey("gallery_albums.id"))
    filename: Mapped[str] = mapped_column(String(160))
    media_type: Mapped[str] = mapped_column(String(32))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class StudentPhoto(Base):
    __tablename__ = "student_photos"
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    media_type: Mapped[str] = mapped_column(String(32))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class PhotoConsent(Base):
    __tablename__ = "photo_consents"
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    granted_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HealthProfile(Base):
    __tablename__ = "health_profiles"
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    blood_group: Mapped[str] = mapped_column(String(8), default="")
    allergies: Mapped[str] = mapped_column(String(2000), default="")
    conditions: Mapped[str] = mapped_column(String(2000), default="")
    emergency_name: Mapped[str] = mapped_column(String(160), default="")
    emergency_phone: Mapped[str] = mapped_column(String(32), default="")


class InfirmaryVisit(Base):
    __tablename__ = "infirmary_visits"
    __table_args__ = (Index("ix_infirmary_student", "institution_id", "student_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    visited_on: Mapped[date] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(String(2000))
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))


class OtherCharge(Base):
    __tablename__ = "other_charges"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_other_charge_amount"),
        CheckConstraint("tax_paise >= 0", name="ck_other_charge_tax"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    title: Mapped[str] = mapped_column(String(160))
    subtype: Mapped[str] = mapped_column(String(80))
    amount_paise: Mapped[int] = mapped_column()
    tax_paise: Mapped[int] = mapped_column()
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class OtherPayment(Base):
    __tablename__ = "other_payments"
    __table_args__ = (
        UniqueConstraint("student_id", "charge_id", name="uq_other_payment_once"),
        CheckConstraint("amount_paise > 0", name="ck_other_payment_amount"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    charge_id: Mapped[UUID] = mapped_column(ForeignKey("other_charges.id"))
    amount_paise: Mapped[int] = mapped_column()
    receipt_number: Mapped[int] = mapped_column()
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppNotification(Base):
    __tablename__ = "app_notifications"
    __table_args__ = (Index("ix_notifications_account", "institution_id", "account_id", "created_at"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WallMessage(Base):
    __tablename__ = "wall_messages"
    __table_args__ = (Index("ix_wall_messages_student", "institution_id", "student_id", "teacher_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    teacher_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmployeeProfile(Base):
    __tablename__ = "employee_profiles"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("status IN " + str(EMPLOYEE_STATUSES), name="ck_employee_status"),
    )
    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    department: Mapped[str] = mapped_column(String(160))
    designation: Mapped[str] = mapped_column(String(160))
    joined_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))


class VisitorEntry(Base):
    __tablename__ = "visitor_entries"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    visitor_name: Mapped[str] = mapped_column(String(160))
    purpose: Mapped[str] = mapped_column(String(500))
    host_name: Mapped[str] = mapped_column(String(160))
    arrived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    departed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CertificateRequest(Base):
    __tablename__ = "certificate_requests"
    __table_args__ = (
        CheckConstraint("kind IN " + str(CERTIFICATE_KINDS), name="ck_certificate_kind"),
        CheckConstraint("status IN " + str(CERTIFICATE_STATUSES), name="ck_certificate_status"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    purpose: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16))
    decision_note: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


FEE_ADJUSTMENT_KINDS = ("discount", "penalty", "refund")
OUTBOUND_CHANNELS = ("email", "sms", "push")


class FeeAdjustment(Base):
    __tablename__ = "fee_adjustments"
    __table_args__ = (
        Index("ix_fee_adjustments_student", "institution_id", "student_id"),
        CheckConstraint("kind IN " + str(FEE_ADJUSTMENT_KINDS), name="ck_fee_adjustment_kind"),
        CheckConstraint("amount_paise > 0", name="ck_fee_adjustment_amount"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    year_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(String(16))
    amount_paise: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(String(500))
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VehiclePing(Base):
    __tablename__ = "vehicle_pings"
    __table_args__ = (
        Index("ix_vehicle_pings_latest", "vehicle_id", "recorded_at"),
        CheckConstraint("latitude_micro BETWEEN -90000000 AND 90000000", name="ck_vehicle_latitude"),
        CheckConstraint("longitude_micro BETWEEN -180000000 AND 180000000", name="ck_vehicle_longitude"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"))
    latitude_micro: Mapped[int] = mapped_column()
    longitude_micro: Mapped[int] = mapped_column()
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EnrollmentHistory(Base):
    __tablename__ = "enrollment_history"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    promoted_on: Mapped[date] = mapped_column(Date)


class CommunicationWindow(Base):
    __tablename__ = "communication_windows"
    __table_args__ = (
        CheckConstraint("start_minute BETWEEN 0 AND 1439", name="ck_communication_start"),
        CheckConstraint("end_minute BETWEEN 0 AND 1439", name="ck_communication_end"),
    )
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), primary_key=True)
    start_minute: Mapped[int] = mapped_column()
    end_minute: Mapped[int] = mapped_column()


class OutboundMessage(Base):
    __tablename__ = "outbound_messages"
    __table_args__ = (CheckConstraint("channel IN " + str(OUTBOUND_CHANNELS), name="ck_outbound_channel"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    channel: Mapped[str] = mapped_column(String(8))
    destination: Mapped[str] = mapped_column(String(254))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PayrollSlip(Base):
    __tablename__ = "payroll_slips"
    __table_args__ = (
        UniqueConstraint("institution_id", "account_id", "period", name="uq_payroll_period"),
        CheckConstraint("basic_paise > 0", name="ck_payroll_basic"),
        CheckConstraint("deduction_paise >= 0", name="ck_payroll_deduction"),
        CheckConstraint("deduction_paise <= basic_paise", name="ck_payroll_net"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    period: Mapped[str] = mapped_column(String(7))
    basic_paise: Mapped[int] = mapped_column()
    deduction_paise: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HostelRoom(Base):
    __tablename__ = "hostel_rooms"
    __table_args__ = (
        UniqueConstraint("institution_id", "name", name="uq_hostel_room"),
        CheckConstraint("capacity > 0", name="ck_hostel_capacity"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    name: Mapped[str] = mapped_column(String(80))
    capacity: Mapped[int] = mapped_column()


class HostelStay(Base):
    __tablename__ = "hostel_stays"
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"), primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    room_id: Mapped[UUID] = mapped_column(ForeignKey("hostel_rooms.id"))


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("institution_id", "sku", name="uq_inventory_sku"),
        CheckConstraint("quantity >= 0", name="ck_inventory_quantity"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    name: Mapped[str] = mapped_column(String(160))
    sku: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(default=0)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (CheckConstraint("delta <> 0", name="ck_inventory_delta"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    item_id: Mapped[UUID] = mapped_column(ForeignKey("inventory_items.id"))
    delta: Mapped[int] = mapped_column()
    note: Mapped[str] = mapped_column(String(500))
    recorded_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FeatureFlag(Base):
    __tablename__ = "feature_flags"
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class StudentLeave(Base):
    __tablename__ = "student_leave"
    __table_args__ = (Index("ix_student_leave_school_student", "institution_id", "student_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(24))
    last_decision: Mapped[str | None] = mapped_column(String(24))
    decision_version: Mapped[int] = mapped_column(server_default="0")
    read_version: Mapped[int] = mapped_column(server_default="0")
    decision_note: Mapped[str] = mapped_column(String(1000))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(100))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConcernTicket(Base):
    __tablename__ = "concern_tickets"
    __table_args__ = (
        UniqueConstraint("institution_id", "ticket_number", name="uq_concern_school_number"),
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    ticket_number: Mapped[int] = mapped_column()
    category: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(String(5000))
    priority: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(24))
    escalation_level: Mapped[int] = mapped_column(server_default="0")
    resolution_rating: Mapped[int | None] = mapped_column()
    department: Mapped[str] = mapped_column(String(160))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(100))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConcernUpdate(Base):
    __tablename__ = "concern_updates"
    __table_args__ = (Index("ix_concern_updates_ticket", "ticket_id", "created_at"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    ticket_id: Mapped[UUID] = mapped_column(ForeignKey("concern_tickets.id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(String(5000))
    escalated: Mapped[bool] = mapped_column(Boolean, server_default=false())
    rating: Mapped[int | None] = mapped_column()
    actor: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(24))
    department: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SchoolEvent(Base):
    __tablename__ = "school_events"
    __table_args__ = (Index("ix_school_events_dates", "institution_id", "start_on", "end_on"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    class_id: Mapped[UUID | None] = mapped_column(ForeignKey("school_classes.id"))
    section_id: Mapped[UUID | None] = mapped_column(ForeignKey("sections.id"))
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(2000))
    location: Mapped[str] = mapped_column(String(160))
    allow_rsvp: Mapped[bool] = mapped_column(Boolean, server_default=false())
    requires_acknowledgement: Mapped[bool] = mapped_column(Boolean, server_default=false())
    revision: Mapped[int] = mapped_column(server_default="1")
    show_reminder: Mapped[bool] = mapped_column(Boolean, server_default=true())
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(100))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    start_on: Mapped[date] = mapped_column(Date)
    end_on: Mapped[date] = mapped_column(Date)
    start_minute: Mapped[int | None] = mapped_column()
    end_minute: Mapped[int | None] = mapped_column()


class SchoolEventResponse(Base):
    __tablename__ = "school_event_responses"
    event_id: Mapped[UUID] = mapped_column(ForeignKey("school_events.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    event_revision: Mapped[int] = mapped_column(primary_key=True)
    guardian_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    attendance: Mapped[str | None] = mapped_column(String(12))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyMaterial(Base):
    __tablename__ = "study_materials"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "class_id"],
            ["school_classes.institution_id", "school_classes.branch_id", "school_classes.year_id", "school_classes.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        Index("ix_study_materials_school", "institution_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    class_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID | None] = mapped_column(Uuid)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    title: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(160))
    chapter: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(2000))
    url: Mapped[str | None] = mapped_column(String(2048))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(100))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    published: Mapped[bool] = mapped_column(Boolean)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudyMaterialRead(Base):
    __tablename__ = "study_material_reads"
    material_id: Mapped[UUID] = mapped_column(ForeignKey("study_materials.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Announcement(Base):
    __tablename__ = "announcements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        CheckConstraint(
            "(section_id IS NULL AND branch_id IS NULL AND year_id IS NULL) OR "
            "(section_id IS NOT NULL AND branch_id IS NOT NULL AND year_id IS NOT NULL)",
            name="ck_announcements_scope",
        ),
        Index("ix_announcements_school_publication", "institution_id", "publish_on"),
        Index("ux_circular_number", "institution_id", "circular_number", unique=True),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(ForeignKey("institutions.id"))
    branch_id: Mapped[UUID | None] = mapped_column(Uuid)
    year_id: Mapped[UUID | None] = mapped_column(Uuid)
    section_id: Mapped[UUID | None] = mapped_column(Uuid)
    target_branch_id: Mapped[UUID | None] = mapped_column(ForeignKey("branches.id"))
    target_student_id: Mapped[UUID | None] = mapped_column(ForeignKey("students.id"))
    target_group: Mapped[str | None] = mapped_column(String(12))
    target_class_id: Mapped[UUID | None] = mapped_column(ForeignKey("school_classes.id"))
    circular_number: Mapped[str | None] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    details: Mapped[str] = mapped_column(String(5000))
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publish_on: Mapped[date | None] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(24), default="General", server_default="General")
    priority: Mapped[str] = mapped_column(String(12), default="Normal", server_default="Normal")
    expires_on: Mapped[date | None] = mapped_column(Date)
    publisher_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    attachment_name: Mapped[str | None] = mapped_column(String(160))
    attachment_type: Mapped[str | None] = mapped_column(String(32))
    attachment_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AnnouncementRead(Base):
    __tablename__ = "announcement_reads"
    announcement_id: Mapped[UUID] = mapped_column(ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DemoStudentLogin(Base):
    __tablename__ = "demo_student_logins"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
    )
    account_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, unique=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)


class Exam(Base):
    __tablename__ = "exams"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        UniqueConstraint("institution_id", "branch_id", "year_id", "id"),
        CheckConstraint("max_marks > 0", name="ck_exam_max_marks"),
        Index("ix_exam_section_day", "section_id", "day"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(160))
    day: Mapped[date] = mapped_column(Date)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    published: Mapped[bool] = mapped_column(Boolean, default=False)


class ExamMark(Base):
    __tablename__ = "exam_marks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "exam_id"],
            ["exams.institution_id", "exams.branch_id", "exams.year_id", "exams.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        ForeignKeyConstraint(["marked_by", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
        CheckConstraint("marks >= 0", name="ck_exam_marks_nonnegative"),
        Index("ix_exam_marks_student", "student_id"),
    )
    exam_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    marked_by: Mapped[UUID] = mapped_column(Uuid)


class ReportCard(Base):
    __tablename__ = "report_cards"
    __table_args__ = (
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "section_id"],
            ["sections.institution_id", "sections.branch_id", "sections.year_id", "sections.id"],
        ),
        ForeignKeyConstraint(
            ["institution_id", "branch_id", "year_id", "student_id"],
            ["students.institution_id", "students.branch_id", "students.year_id", "students.id"],
        ),
        UniqueConstraint("student_id", "term", "starts_on", "ends_on"),
        CheckConstraint("starts_on <= ends_on", name="ck_report_card_dates"),
        CheckConstraint("status IN ('draft', 'verified', 'coordinator_approved', 'principal_approved', 'published')",
                        name="ck_report_card_status"),
        Index("ix_report_card_section", "section_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    section_id: Mapped[UUID] = mapped_column(Uuid)
    student_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    term: Mapped[str] = mapped_column(String(160))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    publish_on: Mapped[date | None] = mapped_column(Date)
    family_access: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(24), default="draft")
    snapshot: Mapped[dict] = mapped_column(JSON)
    approvals: Mapped[list] = mapped_column(JSON, default=list)


class AdmissionApplication(Base):
    __tablename__ = "admission_applications"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "branch_id"], ["branches.institution_id", "branches.id"]),
        ForeignKeyConstraint(["institution_id", "year_id"], ["academic_years.institution_id", "academic_years.id"]),
        ForeignKeyConstraint(["institution_id", "branch_id", "year_id", "student_id"],
                             ["students.institution_id", "students.branch_id", "students.year_id", "students.id"]),
        Index("ix_admission_school_status", "institution_id", "status"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    institution_id: Mapped[UUID] = mapped_column(Uuid)
    branch_id: Mapped[UUID] = mapped_column(Uuid)
    year_id: Mapped[UUID] = mapped_column(Uuid)
    student_id: Mapped[UUID | None] = mapped_column(Uuid, unique=True)
    reference: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    name_key: Mapped[str] = mapped_column(String(480))
    birth_date: Mapped[date | None] = mapped_column(Date)
    guardian_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(32))
    previous_school: Mapped[str] = mapped_column(String(160))
    requested_grade: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24))
    appointment_kind: Mapped[str | None] = mapped_column(String(24))
    appointment_on: Mapped[datetime | None] = mapped_column(DateTime)
    appointment_location: Mapped[str] = mapped_column(String(160), default="")
    review_notes: Mapped[str] = mapped_column(String(2000), default="")
    fee_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    fee_reference: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AdmissionDocument(Base):
    __tablename__ = "admission_documents"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(ForeignKey("admission_applications.id"), index=True)
    filename: Mapped[str] = mapped_column(String(160))
    media_type: Mapped[str] = mapped_column(String(32))
    contents: Mapped[bytes] = mapped_column(LargeBinary)
    size: Mapped[int]
