export type NamedRecord = { id: string; name: string };
export type FamilyStudent = NamedRecord & {
  admission_number: string;
  grade: string | null;
  section_name: string | null;
  has_photo: boolean;
};
export type School = NamedRecord & { role: string };
export type Context = {
  account_id: string;
  name: string;
  institution: School;
  institutions: School[];
  branches: NamedRecord[];
  years: NamedRecord[];
  student_count: number;
  class_count: number;
  section_count: number;
};
export type StudentInput = {
  name: string;
  admission_number: string;
  mobile?: string | null;
  branch_id: string;
  year_id: string;
};
export type Student = StudentInput & {id: string; section_id: string | null};
export type DirectoryStudent = Student & {grade: string | null; section_name: string | null; has_photo: boolean};
export type StudentDirectory = {items: DirectoryStudent[]; total: number};
export type ClassInput = {name: string; branch_id: string; year_id: string};
export type ClassRecord = ClassInput & {id: string};
export type SectionRecord = NamedRecord & {class_id: string};
export type AcademicSetup = {classes: ClassRecord[]; sections: SectionRecord[]};
export type SchoolAccountRecord = NamedRecord & {email: string};
export type TeacherRecord = SchoolAccountRecord & {teaching_subject: string | null};
export type TeacherAssignment = {account_id: string; section_id: string; assigned: boolean};
export type StaffSetup = {teachers: TeacherRecord[]; assignments: TeacherAssignment[]};
export type AttendanceSection = NamedRecord & {class_id: string; class_name: string; branch_name: string; year_name: string};
export const attendanceLabels = {present: "Present", absent: "Absent", late: "Late", half_day: "Half day", leave: "Leave"};
export type AttendanceStatus = keyof typeof attendanceLabels;
export type EmployeeAttendanceRow = NamedRecord & {status: AttendanceStatus | null; approved_leave: boolean};
export type AttendanceRow = NamedRecord & {admission_number: string; status: AttendanceStatus | null; approved_leave: boolean};
export type LessonInput = {
  id?: string; section_id: string; teacher_id: string; subject: string; room: string;
  weekday: number; start_minute: number; end_minute: number;
};
export type Lesson = LessonInput & {id: string; teacher_name: string};
export type AttendancePeriod = Lesson & {archived: boolean};
export type PeriodHistory = {lesson_id: string; day: string; status: AttendanceStatus; subject: string; start_minute: number; end_minute: number};
export type CorrectionState = "pending" | "approved" | "rejected";
export type AttendanceCorrection = {
  id: string; student_name: string; admission_number: string; grade: string; section_name: string;
  branch_name: string; year_name: string; subject: string | null; day: string; previous_status: AttendanceStatus;
  proposed_status: AttendanceStatus; reason: string; state: CorrectionState; requester_name: string;
  requested_at: string; reviewer_name: string | null; reviewed_at: string | null; review_note: string;
};
export type CorrectionInput = {
  section_id: string; student_id: string; lesson_id?: string; day: string;
  expected_status: AttendanceStatus; proposed_status: AttendanceStatus; reason: string;
};
export const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export type GuardianLink = {account_id: string; admission_number: string; linked: boolean};
export type GuardianSetup = {accounts: SchoolAccountRecord[]; links: GuardianLink[]};
export type SubmissionMode = "none" | "online" | "offline";
export type ClassPostInput = {
  submission_mode?: SubmissionMode; maximum_marks?: number | null;
  id?: string; section_id: string; kind: "diary" | "homework"; title: string;
  subject: string; details: string; due_on: string | null; published: boolean;
};
export type ClassPost = ClassPostInput & {
  id: string; created_at: string; can_edit: boolean; attachment_name: string | null; submission_mode: SubmissionMode; maximum_marks: number | null;
};
export type HomeworkRecord = {
  post_id: string; student_id: string; response: string; file_name: string | null;
  submitted_at: string; late: boolean; marks: number | null; grade: string; feedback: string; reviewed_at: string | null;
};
export type HomeworkRosterRow = NamedRecord & {admission_number: string; submission: HomeworkRecord | null};

export function homeworkStatus(submission?: HomeworkRecord | null) {
  if (!submission) return "Pending";
  if (submission.reviewed_at) return submission.late ? "Reviewed (late)" : "Reviewed";
  return submission.late ? "Submitted late" : "Submitted";
}
export const announcementCategories = ["General", "Academic", "Fee Related", "Examination", "Attendance", "Transport",
  "Holiday", "Emergency", "School Events", "Administrative"] as const;
export const announcementPriorities = ["Normal", "High", "Urgent"] as const;
export const announcementGroups = {parents: "Parents and guardians", teachers: "Teachers", employees: "School employees"} as const;
export type AnnouncementInput = {
  id?: string; section_id: string | null; circular_number?: string | null; title: string; details: string; publish_on: string | null;
  target_branch_id?: string | null; target_class_id?: string | null;
  target_group?: keyof typeof announcementGroups | null; target_admission_number?: string | null;
  publish_time?: string | null; expires_on: string | null; category: typeof announcementCategories[number]; priority: typeof announcementPriorities[number];
};
export type Announcement = AnnouncementInput & {
  id: string; is_read: boolean; publisher_name: string | null; academic_year: string | null;
  academic_year_id: string | null; attachment_name: string | null;
  target_branch_name: string | null; target_class_name: string | null; publication_timezone: string;
};
export type ExamInput = {id?: string; section_id: string; title: string; subject: string; day: string; max_marks: number};
export type Exam = ExamInput & {id: string; published: boolean};
export type ExamResult = {id: string; title: string; subject: string; day: string; max_marks: number; marks: number};
export type MarkRow = NamedRecord & {admission_number: string; marks: number | null};
export type AdmissionStatus = "enquiry" | "submitted" | "waitlisted" | "approved" | "rejected" | "enrolled";
export type AppointmentKind = "interview" | "entrance_test";
export type Intake = {school: NamedRecord; branches: NamedRecord[]; years: NamedRecord[]};
export type ApplicationInput = {
  institution_id: string; branch_id: string; year_id: string; kind: "enquiry" | "application";
  name: string; guardian_name: string; email: string; phone: string; requested_grade: string;
  birth_date: string | null; previous_school: string;
};
export type ApplicationTracking = {
  reference: string; status: AdmissionStatus; appointment_kind: AppointmentKind | null;
  appointment_on: string | null; appointment_location: string;
};
export type ApplicationRecord = Omit<ApplicationInput, "institution_id" | "kind"> & ApplicationTracking & {
  id: string; section_id: string | null; admission_number: string | null; created_at: string;
  review_notes: string; fee_amount: number | null; fee_reference: string;
};
export type ApplicationReview = {
  id: string; expected_status: AdmissionStatus;
  action: "submit" | "waitlist" | "approve" | "reject" | "schedule" | "record_fee";
  notes?: string; birth_date?: string; appointment_kind?: AppointmentKind;
  appointment_on?: string; appointment_location?: string; fee_amount?: number; fee_reference?: string;
};
export type AdmissionDocument = {
  id: string; filename: string; size: number; media_type: string;
};
export type ReportStage = "draft" | "verified" | "coordinator_approved" | "principal_approved" | "published";
export type GradeBand = {label: string; minimum: number};
export type ReportCardInput = {
  id?: string; section_id: string; student_id: string; term: string; starts_on: string; ends_on: string;
  publish_on: string | null; family_access: boolean; roll_number: string; teacher_remarks: string;
  promotion_status: string; grade_bands: GradeBand[];
};
export type ReportCard = Omit<ReportCardInput, "roll_number" | "teacher_remarks" | "promotion_status" | "grade_bands"> & {
  id: string; status: ReportStage;
  snapshot: {
    institution: string; name: string; admission_number: string; academic_year: string; classroom: string; section: string;
    roll_number: string; teacher_remarks: string; promotion_status: string; grade_bands: GradeBand[];
    subjects: {name: string; marks: number; maximum: number; grade: string | null}[];
    exams: string[]; attendance: Record<string, number>; marks: number; maximum: number; percentage: number;
  };
  approvals: {stage: ReportStage; by: string; at: string; remarks: string}[];
};
export type HomeworkReminder = {
  post_id: string; title: string; subject: string; due_on: string; days_remaining: number;
};

export function homeworkReminderLabel(days: number) {
  if (days < 0) return "Overdue";
  if (days === 0) return "Due today";
  if (days === 1) return "Due tomorrow";
  return "Due in " + days + " days";
}

export const materialKinds = {
  document: "Document", presentation: "Presentation", image: "Image", video: "Video",
  link: "Learning link", worksheet: "Worksheet", question_bank: "Question bank",
} as const;
export type MaterialInput = {
  id?: string; title: string; subject: string; chapter: string; kind: keyof typeof materialKinds;
  class_id: string; section_id: string | null; published: boolean; description: string; url: string | null;
};
export type StudyMaterial = MaterialInput & {
  id: string; can_edit: boolean; attachment_name: string | null; published_at: string | null; is_new: boolean;
};

export function newStudyMaterials(items: StudyMaterial[]) {
  return items.filter(item => item.is_new).sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""));
}

export const eventCategories = ["General", "Circular", "School Celebrations", "Holiday", "Public Holiday", "Vacation Holiday"] as const;
export type SchoolEventInput = {
  id?: string; class_id: string | null; section_id: string | null; title: string;
  category: typeof eventCategories[number]; description: string; location: string;
  start_on: string; end_on: string; start_minute: number | null; end_minute: number | null;
  allow_rsvp: boolean; requires_acknowledgement: boolean; show_reminder: boolean;
};
export type EventAttendance = "attending" | "declined";
export type SchoolEvent = SchoolEventInput & {
  id: string; revision: number; attachment_name: string | null; can_respond: boolean; attendance: EventAttendance | null; acknowledged: boolean;
  response_summary: {attending: number; declined: number; acknowledged: number} | null;
};
export type EventReminder = {
  id: string; title: string; start_on: string; start_minute: number | null; location: string; days_remaining: number;
};
export function eventReminderLabel(days: number) {
  return days === 0 ? "Today" : days === 1 ? "Tomorrow" : "In " + days + " days";
}
export type EventResponse = {event_id: string; student_id: string; revision: number; attendance?: EventAttendance; acknowledge?: boolean};

export function calendarMonth(date: Date, offset = 0) {
  return new Date(date.getFullYear(), date.getMonth() + offset, 1);
}

export function eventIsHoliday(event: SchoolEvent) {
  return event.category.endsWith("Holiday");
}

export function eventWhen(event: SchoolEvent) {
  const start = event.start_on + (event.start_minute == null ? "" : " " + lessonTime(event.start_minute));
  const end = event.end_on + (event.end_minute == null ? "" : " " + lessonTime(event.end_minute));
  return start === end ? start : start + " – " + end;
}

export const concernCategories = ["Academics", "School fees", "Transport", "Attendance", "Teachers", "Infrastructure", "Library", "Administration", "Application issues", "General concerns"] as const;
export const concernStatuses = ["Open", "Assigned", "In Progress", "Waiting for Response", "Resolved", "Closed", "Reopened"] as const;
export const concernPriorities = ["Normal", "High", "Urgent"] as const;
export const schoolFeedbackKinds = ["Suggestion", "Feedback"] as const;
export type SchoolFeedbackInput = {kind: typeof schoolFeedbackKinds[number]; subject: string; message: string};
export type SchoolFeedback = SchoolFeedbackInput & {id: string; created_at: string; reviewed_at: string | null};

export type ConcernInput = {
  category: typeof concernCategories[number]; subject: string; description: string; priority: typeof concernPriorities[number];
};
export type Concern = ConcernInput & {
  attachment_name: string | null; id: string; ticket_number: number; status: typeof concernStatuses[number]; department: string; created_at: string; updated_at: string; resolution_rating: number | null; escalation_level: number;
};
export type ConcernDetail = Concern & {history: {
  id: string; message: string; actor: "School" | "Family"; status: Concern["status"]; rating: number | null; escalated: boolean; department: string; created_at: string;
}[]};
export function concernNumber(ticket: Concern) {
  return "CON-" + String(ticket.ticket_number).padStart(5, "0");
}

export const leaveKinds = ["Sick", "Personal", "Family", "Other"] as const;
export type StudentLeaveInput = {student_id: string; kind: typeof leaveKinds[number]; starts_on: string; ends_on: string; reason: string};
export const leaveDecisionLabels = {
  approve: "Leave approved", reject: "Leave rejected",
  approve_cancellation: "Cancellation approved", decline_cancellation: "Cancellation declined",
} as const;
type LeaveDecisionNotice = {
  unread_decision: keyof typeof leaveDecisionLabels | null; unread_decision_version: number | null;
};
export type StudentLeave = StudentLeaveInput & LeaveDecisionNotice & {
  id: string; student_name: string; status: string; decision_note: string; attachment_name: string | null;
};
export type EmployeeLeaveInput = Omit<StudentLeaveInput, "student_id">;
export type EmployeeLeave = EmployeeLeaveInput & LeaveDecisionNotice & {id: string; employee_name: string; own_request: boolean; status: string; decision_note: string; attachment_name: string | null};
export type LeaveAction = keyof typeof leaveDecisionLabels | "cancel";

export const gatePassTypes = ["Pickup", "Early departure"] as const;
export const gatePassStatuses = ["Pending", "Approved", "Rejected", "Cancelled", "Expired", "Completed"] as const;
export type GatePassInput = {
  student_id: string; request_type: typeof gatePassTypes[number]; person_name: string; relationship: string;
  contact: string; pickup_on: string; pickup_minute: number; reason: string;
};
export type GatePass = GatePassInput & {
  id: string; student_name: string; status: typeof gatePassStatuses[number]; decision_note: string;
  otp: string | null; expires_at: string | null; created_at: string;
};
export type GatePassAction = "approve" | "reject" | "cancel" | "complete";
export function gateTime(minutes: number) {
  return String(Math.floor(minutes / 60)).padStart(2, "0") + ":" + String(minutes % 60).padStart(2, "0");
}

export const feeCategories = ["Admission", "Tuition", "Term", "Examination", "Transport", "Library", "Activity", "Hostel", "Uniform", "Books", "Other"] as const;
export const feeMethods = ["Cash", "Bank transfer", "Cheque"] as const;
export type FeeSummary = {charged: string; paid: string; outstanding: string; student_count: number};
export type FeeCharge = {
  id: string; student_id: string; student_name: string; year_id: string; category: typeof feeCategories[number];
  label: string; amount: string; due_on: string;
};
export type FeePayment = {
  id: string; student_id: string; student_name: string; year_id: string; amount: string;
  method: typeof feeMethods[number]; reference: string; receipt_number: string; note: string; created_at: string;
};
export type FeeLedger = {
  charges: FeeCharge[]; payments: FeePayment[];
  adjustments: {id: string; kind: "discount" | "penalty" | "refund"; amount: string; reason: string; created_at: string}[];
  charged: string; paid: string; outstanding: string;
};
export type PlatformSchool = {id: string; name: string; active: boolean; student_count: number};
export type StudentTransport = {
  transport_type: "School" | "Own" | "Private" | null;
  stop: {name: string; pickup_minute: number; drop_minute: number; route: string} | null;
  vehicle: {number: string; driver_name: string; driver_contact: string; location: {latitude: string; longitude: string; recorded_at: string} | null} | null;
};
export type TransportSetup = {
  vehicles: {id: string; number: string; capacity: number; driver_name: string; driver_contact: string; location: {latitude: string; longitude: string; recorded_at: string} | null}[];
  routes: {id: string; name: string; vehicle_id: string}[];
  stops: {id: string; route_id: string; name: string; pickup_minute: number; drop_minute: number}[];
};
export type LibraryShelf = {
  books: {id: string; title: string; author: string; isbn: string; category: string; copies: number; available: number; shelf: string}[];
  loans: {id: string; book_id: string; title: string; issued_on: string; due_on: string; returned_on: string | null}[];
};
export type GalleryAlbum = {id: string; title: string; description: string; class_id: string | null; requires_consent: boolean; published: boolean; images: {id: string; filename: string}[]};
export type HealthRecord = {blood_group: string; allergies: string; conditions: string; emergency_name: string; emergency_phone: string; visits: {id: string; visited_on: string; notes: string}[]};
export type OtherPayable = {id: string; title: string; subtype: string; amount: string; tax: string; total: string; receipt_number: string | null};
export type AppNotice = {id: string; title: string; body: string; created_at: string; read: boolean};
export type WallContact = {id: string; name: string; subject: string};
export type WallMessage = {id: string; sender_id: string; body: string; created_at: string; own: boolean};
export type EmployeeProfile = {id: string; name: string; email: string; role: string; department: string | null; designation: string | null; joined_on: string | null; status: string | null};
export type VisitorEntry = {id: string; visitor_name: string; purpose: string; host_name: string; arrived_at: string; departed_at: string | null};
export type CertificateRequest = {id: string; student_id: string; student_name: string; kind: "Bonafide" | "Transfer"; purpose: string; status: string; decision_note: string};
export type EnrollmentReportRow = {class_name: string; section_name: string; students: number};
export type OfficeSnapshot = {
  rooms: {id: string; name: string; capacity: number; occupied: number}[];
  stays: {student_id: string; room_id: string}[];
  inventory: {id: string; name: string; sku: string; quantity: number}[];
  payroll: {id: string; account_id: string; period: string; basic: string; deduction: string; net: string}[];
  flags: {key: string; enabled: boolean}[];
  outbound: {id: string; channel: string; destination: string; title: string; status: string}[];
  promotions: {student_id: string; year_id: string; section_id: string; promoted_on: string}[];
  communication: {start_minute: number; end_minute: number} | null;
};
export type PaymentOrder = {
  id: string; provider: "sandbox" | "razorpay"; provider_order_id: string; key_id: string | null;
  amount: string; amount_paise: number; status: "pending" | "paid" | "failed"; receipt_number: string | null;
};

export type ChildOverview = {
  homework_reminders: HomeworkReminder[];
  attendance: {day: string; status: AttendanceStatus}[]; timetable: Lesson[];
  period_attendance: PeriodHistory[];
  class_posts: ClassPost[]; homework_submissions: HomeworkRecord[]; announcements: Announcement[]; circulars: Announcement[]; exam_results: ExamResult[]; report_cards: ReportCard[];
};

export function announcementPublication(item: Announcement) {
  if (!item.publish_on) return "Draft";
  return item.publish_time
    ? item.publish_on + " " + item.publish_time.slice(0, 5) + " (" + item.publication_timezone + ")"
    : item.publish_on;
}

export function lessonTime(minutes: number) {
  return [Math.floor(minutes / 60), minutes % 60].map(value => String(value).padStart(2, "0")).join(":");
}

export function sectionLabel(section: AttendanceSection) {
  return [section.class_name, section.name, section.branch_name, section.year_name].join(" · ");
}

export function localDate() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export function createClient(base: string, token?: string) {
  async function request<T>(path: string, method = "GET", body?: object): Promise<T> {
    const response = await fetch(base + path, {
      method,
      headers: {
        ...(body ? {"Content-Type": "application/json"} : {}),
        ...(token ? {Authorization: "Bearer " + token} : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status === 204) return undefined as T;
    const result = await response.json();
    if (!response.ok) {
      throw new ApiError(response.status, typeof result.detail === "string" ? result.detail : "Check your details and try again.");
    }
    return result as T;
  }
  return {
    login: (email: string, password: string) => request<{token?: string}>("/session", "POST", {email, password}),
    logout: () => request<void>("/session", "DELETE"),
    context: () => request<Context>("/context"),
    switchSchool: (institution_id: string) => request<void>("/session/institution", "PUT", {institution_id}),
    addBranch: (name: string) => request<NamedRecord>("/branches", "POST", {name}),
    addYear: (name: string) => request<NamedRecord>("/years", "POST", {name}),
    students: (offset = 0) => request<Student[]>("/students?offset=" + offset),
    studentDirectory: (filters: Record<string, string>) => {
      const query = new URLSearchParams();
      for (const [name, value] of Object.entries(filters)) {
        if (value.trim()) query.set(name, value.trim());
      }
      return request<StudentDirectory>("/student-directory?" + query);
    },
    addStudent: (student: Omit<StudentInput, "admission_number"> & {admission_number?: string; photo_data?: string; mobile?: string}) =>
      request<Student>("/students", "POST", student),
    saveStudentPhoto: (student_id: string, photo_data: string) => request<void>("/student-photo", "PUT", {student_id, photo_data}),
    saveStudentMobile: (student_id: string, mobile: string) => request<void>("/student-mobile", "PUT", {student_id, mobile}),
    academicSetup: () => request<AcademicSetup>("/academic-setup"),
    addClass: (classroom: ClassInput) => request<ClassRecord>("/classes", "POST", classroom),
    addSection: (name: string, class_id: string) => request<SectionRecord>("/sections", "POST", {name, class_id}),
    placeStudent: (student_id: string, section_id: string) => request<void>("/enrollment", "PUT", {student_id, section_id}),
    staffSetup: () => request<StaffSetup>("/staff-setup"),
    addTeacher: (teacher: {name: string; email: string; password: string; teaching_subject?: string}) =>
      request<TeacherRecord>("/teachers", "POST", teacher),
    assignTeacher: (assignment: TeacherAssignment) => request<void>("/teacher-assignment", "PUT", assignment),
    attendanceSections: () => request<AttendanceSection[]>("/attendance-sections"),
    timetable: (section_id: string) => request<Lesson[]>("/timetable?" + new URLSearchParams({section_id})),
    saveLesson: (lesson: LessonInput) => request<void>("/timetable", "PUT", lesson),
    removeLesson: (lesson_id: string) => request<void>("/timetable?" + new URLSearchParams({lesson_id}), "DELETE"),
    addGuardian: (guardian: {name: string; email: string; password: string}) => request<SchoolAccountRecord>("/guardians", "POST", guardian),
    guardianSetup: () => request<GuardianSetup>("/guardian-setup"),
    linkGuardian: (link: GuardianLink) => request<void>("/guardian-link", "PUT", link),
    family: () => request<FamilyStudent[]>("/family"),
    child: (student_id: string) => request<ChildOverview>("/family/child?" + new URLSearchParams({student_id})),
    classPosts: (section_id: string) => request<ClassPost[]>("/class-posts?" + new URLSearchParams({section_id})),
    homeworkRoster: (post_id: string) => request<HomeworkRosterRow[]>("/homework-submissions?" + new URLSearchParams({post_id})),
    submitHomework: (data: {post_id: string; student_id: string; response: string; file_name?: string; base64_data?: string}) =>
      request<void>("/homework-submission", "PUT", data),
    reviewHomework: (data: {post_id: string; student_id: string; marks: number | null; grade: string; feedback: string}) =>
      request<void>("/homework-review", "PUT", data),
    saveClassPost: (post: ClassPostInput & {attachment_name?: string; attachment_data?: string; remove_attachment?: boolean}) => request<void>("/class-posts", "PUT", post),
    schoolFeedback: () => request<SchoolFeedback[]>("/school-feedback"),
    createSchoolFeedback: (input: SchoolFeedbackInput) => request<SchoolFeedback>("/school-feedback", "POST", input),
    reviewSchoolFeedback: (feedback_id: string) => request<void>("/school-feedback", "PUT", {feedback_id}),
    concerns: () => request<Concern[]>("/concerns"),
    createConcern: (input: ConcernInput & {attachment_name?: string; attachment_data?: string}) => request<Concern>("/concerns", "POST", input),
    concern: (ticket_id: string) => request<ConcernDetail>("/concern?" + new URLSearchParams({ticket_id})),
    rateConcern: (ticket_id: string, rating: number, comment: string) =>
      request<void>("/concern-rating", "PUT", {ticket_id, rating, comment}),
    updateConcern: (input: {ticket_id: string; message?: string; status?: Concern["status"]; department?: string; reopen?: boolean; escalate?: boolean}) =>
      request<void>("/concern", "PUT", input),
    employeeAttendance: (day: string) => request<EmployeeAttendanceRow[]>("/employee-attendance?" + new URLSearchParams({day})),
    markEmployeeAttendance: (day: string, marks: Record<string, AttendanceStatus>) =>
      request<void>("/employee-attendance", "PUT", {day, marks}),
    employeeLeave: () => request<EmployeeLeave[]>("/employee-leave"),
    requestEmployeeLeave: (input: EmployeeLeaveInput & {attachment_name?: string; attachment_data?: string}) => request<void>("/employee-leave", "POST", input),
    decideEmployeeLeave: (leave_id: string, action: LeaveAction, note = "") =>
      request<void>("/employee-leave", "PUT", {leave_id, action, note}),
    studentLeave: (student_id?: string) => request<StudentLeave[]>("/student-leave" + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    requestLeave: (input: StudentLeaveInput & {attachment_name?: string; attachment_data?: string}) => request<void>("/student-leave", "POST", input),
    markLeaveDecisionRead: (leave_id: string, decision_version: number, employee = false) =>
      request<void>(employee ? "/employee-leave" : "/student-leave", "PUT", {leave_id, action: "mark_read", decision_version}),
    decideLeave: (leave_id: string, action: LeaveAction, note = "") => request<void>("/student-leave", "PUT", {leave_id, action, note}),
    gatePasses: (student_id?: string) => request<GatePass[]>("/gate-passes" + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    requestGatePass: (input: GatePassInput) => request<GatePass>("/gate-passes", "POST", input),
    updateGatePass: (pass_id: string, action: GatePassAction, note = "", otp?: string) =>
      request<GatePass>("/gate-passes", "PUT", {pass_id, action, note, otp}),
    feeSummary: () => request<FeeSummary>("/fee-summary"),
    feeLedger: (student_id: string) => request<FeeLedger>("/fee-ledger?" + new URLSearchParams({student_id})),
    assignFee: (charge: {class_id: string; category: FeeCharge["category"]; label: string; amount: string; due_on: string}) =>
      request<{assigned: number}>("/fee-charges", "POST", charge),
    recordFeePayment: (payment: {student_id: string; amount: string; method: FeePayment["method"]; reference?: string; note?: string}) =>
      request<FeePayment>("/fee-payments", "POST", payment),
    schoolEvents: (year: number, month: number, student_id?: string) => request<SchoolEvent[]>("/school-events?" +
      new URLSearchParams({year: String(year), month: String(month), ...(student_id ? {student_id} : {})})),
    respondToSchoolEvent: (response: EventResponse) => request<void>("/school-event-response", "PUT", response),
    schoolEventReminders: (student_id?: string) => request<EventReminder[]>("/school-event-reminders"
      + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    saveSchoolEvent: (event: SchoolEventInput & {attachment_name?: string; attachment_data?: string; remove_attachment?: boolean}) => request<void>("/school-events", "PUT", event),
    studyMaterials: (student_id?: string) => request<StudyMaterial[]>("/study-materials"
      + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    markStudyMaterialRead: (material_id: string, student_id?: string) =>
      request<void>("/study-material-read", "PUT", {material_id, student_id}),
    studyMaterialDownload: (material_id: string) => request<{path: string; expires_at: string}>(
      "/study-material-download?" + new URLSearchParams({material_id}),
    ),
    saveStudyMaterial: (item: MaterialInput & {attachment_name?: string; attachment_data?: string; remove_attachment?: boolean}) =>
      request<void>("/study-materials", "PUT", item),
    announcements: (circulars = false) => request<Announcement[]>("/announcements" + (circulars ? "?kind=circular" : "")),
    acknowledgeAnnouncement: (announcement_id: string) => request<void>("/announcement-read", "PUT", {announcement_id}),
    saveAnnouncement: (announcement: AnnouncementInput & {attachment_name?: string; attachment_data?: string; remove_attachment?: boolean}) => request<void>("/announcements", "PUT", announcement),
    exams: (section_id: string) => request<Exam[]>("/exams?" + new URLSearchParams({section_id})),
    saveExam: (exam: ExamInput) => request<void>("/exams", "PUT", exam),
    examMarks: (exam_id: string) => request<MarkRow[]>("/exam-marks?" + new URLSearchParams({exam_id})),
    saveExamMarks: (exam_id: string, marks: Record<string, number | null>) =>
      request<void>("/exam-marks", "PUT", {exam_id, marks}),
    publishExam: (exam_id: string, published: boolean) =>
      request<void>("/exam-publication", "PUT", {exam_id, published}),
    reportSections: () => request<AttendanceSection[]>("/report-sections"),
    reportRoster: (section_id: string) => request<NamedRecord[]>("/report-roster?" + new URLSearchParams({section_id})),
    reportCards: (section_id: string) => request<ReportCard[]>("/report-cards?" + new URLSearchParams({section_id})),
    saveReportCard: (card: ReportCardInput) => request<void>("/report-cards", "PUT", card),
    reviewReportCard: (card_id: string, expected_stage: ReportStage, action: "advance" | "return", remarks: string) =>
      request<void>("/report-review", "PUT", {card_id, expected_stage, action, remarks}),
    addReviewer: (reviewer: {name: string; email: string; password: string; role: "coordinator" | "principal"}) =>
      request<SchoolAccountRecord>("/report-reviewers", "POST", reviewer),
    intake: (institution_id: string) => request<Intake>("/admissions-options?" + new URLSearchParams({institution_id})),
    submitApplication: (application: ApplicationInput) => request<ApplicationTracking>("/admission-applications", "POST", application),
    trackApplication: (institution_id: string, reference: string) =>
      request<ApplicationTracking>("/admission-tracking", "POST", {institution_id, reference}),
    admissions: (offset: number, status: AdmissionStatus | "", search: string) => {
      const query = new URLSearchParams({offset: String(offset), search});
      if (status) query.set("status", status);
      return request<{items: ApplicationRecord[]; total: number}>("/admissions?" + query);
    },
    reviewApplication: (review: ApplicationReview) => request<void>("/admission-review", "PUT", review),
    admissionSummary: (filters: Record<string, string>) =>
      request<{status: AdmissionStatus; count: number}[]>("/admission-summary?" + new URLSearchParams(filters)),
    enrollApplication: (id: string, section_id: string) => request<Student>("/admission-enrollment", "POST", {id, section_id}),
    admissionDocuments: (application_id: string) =>
      request<AdmissionDocument[]>("/admission-documents?" + new URLSearchParams({application_id})),
    uploadAdmissionDocument: (institution_id: string, reference: string, filename: string, base64_data: string) =>
      request<AdmissionDocument>("/admission-documents", "POST", {institution_id, reference, filename, base64_data}),
    attendancePeriods: (section_id: string, day: string) =>
      request<AttendancePeriod[]>("/attendance-periods?" + new URLSearchParams({section_id, day})),
    attendance: (section_id: string, day: string, lesson_id?: string) =>
      request<AttendanceRow[]>("/attendance?" + new URLSearchParams({section_id, day, ...(lesson_id ? {lesson_id} : {})})),
    markAttendance: (section_id: string, day: string, marks: Record<string, AttendanceStatus>, lesson_id?: string) =>
      request<void>("/attendance", "PUT", {section_id, day, marks, lesson_id}),
    attendanceCorrections: (state: CorrectionState, offset: number) =>
      request<{items: AttendanceCorrection[]; total: number}>("/attendance-corrections?" + new URLSearchParams({state, offset: String(offset)})),
    requestAttendanceCorrection: (input: CorrectionInput) => request<void>("/attendance-corrections", "POST", input),
    reviewAttendanceCorrection: (id: string, decision: Exclude<CorrectionState, "pending">, note: string) =>
      request<void>("/attendance-corrections", "PUT", {id, decision, note}),
    platformInstitutions: () => request<PlatformSchool[]>("/platform/institutions"),
    createInstitution: (school: {name: string; admin_name: string; admin_email: string; admin_password: string}) =>
      request<{id: string; name: string}>("/platform/institutions", "POST", school),
    setInstitutionActive: (institution_id: string, active: boolean) =>
      request<void>("/platform/institutions", "PUT", {institution_id, active}),
    studentTransport: (student_id: string) => request<StudentTransport>("/transport?" + new URLSearchParams({student_id})),
    transportSetup: () => request<TransportSetup>("/transport"),
    addVehicle: (vehicle: {number: string; capacity: number; driver_name: string; driver_contact: string}) =>
      request<{id: string}>("/vehicles", "POST", vehicle),
    addRoute: (route: {vehicle_id: string; name: string}) => request<{id: string}>("/transport-routes", "POST", route),
    addStop: (stop: {route_id: string; name: string; pickup_minute: number; drop_minute: number}) =>
      request<{id: string}>("/transport-stops", "POST", stop),
    allocateTransport: (allocation: {student_id: string; transport_type: "School" | "Own" | "Private"; stop_id?: string}) =>
      request<void>("/transport-allocation", "PUT", allocation),
    library: (student_id?: string) => request<LibraryShelf>("/library" + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    addBook: (book: {title: string; author: string; isbn?: string; category: string; copies: number; shelf?: string}) =>
      request<{id: string}>("/library-books", "POST", book),
    issueBook: (loan: {book_id: string; student_id: string; due_on: string}) => request<{id: string}>("/library-loans", "POST", loan),
    updateLoan: (loan_id: string, action: "return" | "renew", due_on?: string) =>
      request<void>("/library-loans", "PUT", {loan_id, action, due_on}),
    gallery: (student_id?: string) => request<GalleryAlbum[]>("/gallery" + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    addAlbum: (album: {title: string; description?: string; class_id?: string; requires_consent: boolean; published: boolean}) =>
      request<{id: string}>("/gallery-albums", "POST", album),
    addGalleryImage: (album_id: string, filename: string, image_data: string) =>
      request<{id: string}>("/gallery-images", "POST", {album_id, filename, image_data}),
    setPhotoConsent: (student_id: string, granted: boolean) => request<void>("/photo-consent", "PUT", {student_id, granted}),
    health: (student_id: string) => request<HealthRecord>("/health?" + new URLSearchParams({student_id})),
    saveHealth: (record: {student_id: string; blood_group?: string; allergies?: string; conditions?: string; emergency_name?: string; emergency_phone?: string}) =>
      request<void>("/health", "PUT", record),
    addInfirmaryVisit: (visit: {student_id: string; visited_on: string; notes: string}) =>
      request<{id: string}>("/infirmary-visits", "POST", visit),
    otherPayments: (student_id: string) => request<OtherPayable[]>("/other-payments?" + new URLSearchParams({student_id})),
    addOtherCharge: (charge: {title: string; subtype: string; amount: string; tax?: string}) =>
      request<{id: string}>("/other-charges", "POST", charge),
    recordOtherPayment: (student_id: string, charge_id: string) =>
      request<{receipt_number: string; total: string}>("/other-payments", "POST", {student_id, charge_id}),
    notifications: () => request<AppNotice[]>("/notifications"),
    sendNotification: (notice: {title: string; body: string; role: "guardian" | "teacher" | "school_admin" | "all"}) =>
      request<{delivered: number}>("/notifications", "POST", notice),
    readNotifications: (notification_id?: string) =>
      request<void>("/notifications" + (notification_id ? "?" + new URLSearchParams({notification_id}) : ""), "PUT"),
    wallContacts: (student_id: string) => request<WallContact[]>("/wall-contacts?" + new URLSearchParams({student_id})),
    wallMessages: (student_id: string, teacher_id: string) =>
      request<WallMessage[]>("/wall-messages?" + new URLSearchParams({student_id, teacher_id})),
    sendWallMessage: (message: {student_id: string; teacher_id: string; body: string}) =>
      request<{id: string}>("/wall-messages", "POST", message),
    employees: () => request<EmployeeProfile[]>("/employees"),
    saveEmployee: (profile: {account_id: string; department: string; designation: string; joined_on: string; status: "Active" | "On leave" | "Resigned"}) =>
      request<void>("/employees", "PUT", profile),
    visitors: () => request<VisitorEntry[]>("/visitors"),
    addVisitor: (visitor: {visitor_name: string; purpose: string; host_name: string}) =>
      request<{id: string}>("/visitors", "POST", visitor),
    departVisitor: (visitor_id: string) => request<void>("/visitors?" + new URLSearchParams({visitor_id}), "PUT"),
    certificates: (student_id?: string) => request<CertificateRequest[]>("/certificates" + (student_id ? "?" + new URLSearchParams({student_id}) : "")),
    requestCertificate: (input: {student_id: string; kind: "Bonafide" | "Transfer"; purpose: string}) =>
      request<{id: string}>("/certificates", "POST", input),
    decideCertificate: (request_id: string, action: "approve" | "reject", note = "") =>
      request<void>("/certificates", "PUT", {request_id, action, note}),
    enrollmentReport: () => request<EnrollmentReportRow[]>("/reports/enrollment"),
    attendanceReport: (day: string) => request<{status: string; count: number}[]>("/reports/attendance?" + new URLSearchParams({day})),
    feesReport: () => request<{charged: string; paid: string; outstanding: string}>("/reports/fees"),
    createPaymentOrder: (order: {student_id: string; purpose: "fee" | "other"; amount?: string; charge_id?: string; idempotency_key: string}) =>
      request<PaymentOrder>("/payment-orders", "POST", order),
    confirmSandboxPayment: (order_id: string, outcome: "paid" | "failed") =>
      request<PaymentOrder>("/payment-orders/sandbox", "POST", {order_id, outcome}),
    verifyRazorpayPayment: (payment: {order_id: string; provider_payment_id: string; signature: string}) =>
      request<PaymentOrder>("/payment-orders/verify", "POST", payment),
    recordFeeAdjustment: (adjustment: {student_id: string; kind: "discount" | "penalty" | "refund"; amount: string; reason: string}) =>
      request<{id: string; outstanding: string}>("/fee-adjustments", "POST", adjustment),
    recordVehicleLocation: (vehicle_id: string, latitude: string, longitude: string) =>
      request<{latitude: string; longitude: string; recorded_at: string}>("/vehicle-location", "POST", {vehicle_id, latitude, longitude}),
    promoteStudent: (student_id: string, section_id: string) =>
      request<{student_id: string; year_id: string; section_id: string}>("/promotions", "POST", {student_id, section_id}),
    setCommunicationHours: (start_minute: number, end_minute: number) =>
      request<void>("/communication-hours", "PUT", {start_minute, end_minute}),
    queueOutbound: (message: {channel: "email" | "sms" | "push"; destination: string; title: string; body: string}) =>
      request<{id: string; status: string}>("/outbound-messages", "POST", message),
    recordPayroll: (slip: {account_id: string; period: string; basic: string; deduction: string}) =>
      request<{id: string; net: string}>("/payroll", "POST", slip),
    addHostelRoom: (name: string, capacity: number) => request<{id: string}>("/hostel-rooms", "POST", {name, capacity}),
    assignHostelStay: (student_id: string, room_id: string) => request<void>("/hostel-stays", "PUT", {student_id, room_id}),
    addInventoryItem: (name: string, sku: string) => request<{id: string}>("/inventory-items", "POST", {name, sku}),
    moveInventory: (item_id: string, delta: number, note: string) =>
      request<{quantity: number}>("/inventory-movements", "POST", {item_id, delta, note}),
    setFeatureFlag: (key: string, enabled: boolean) => request<void>("/feature-flags", "PUT", {key, enabled}),
    office: () => request<OfficeSnapshot>("/office"),
  };
}
