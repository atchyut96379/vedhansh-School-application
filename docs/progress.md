# Implementation progress

## Implemented in source

- Next.js school workspace with responsive layouts, light and dark themes, and original campus artwork.
- Expo staff sign-in and overview for Android and iOS with secure token storage.
- FastAPI sign-in, session revocation, institution switching, school-scoped branches, academic years, counts, and administrator student registration and browsing.
- PostgreSQL schema and Alembic migration, local Compose configuration, test cases and CI workflow.
- School administrators can create classes and sections and place existing students in a section for their branch and academic year. Both web and mobile display class and section totals.
- School administrators can create teacher accounts and grant or revoke section assignments on the web. Staff can mark daily attendance by section and date on the web, Android and iOS.
- Administrators can add, edit and remove weekly lessons by section, assigned teacher, subject, room and time. Teachers can view the weekly timetable for their assigned sections on the web, Android and iOS.
- Administrators can create guardian accounts and link or unlink students by admission number. Guardians have a scoped web, Android and iOS portal for their linked students’ recent attendance and weekly timetable.
- Administrators and assigned teachers can author, edit, and publish class diary and homework posts on the web. Linked guardians can read published posts on the web, Android and iOS.
- Administrators can draft, schedule, edit, and publish announcements for the whole school, branches, classes, sections, individual students and their linked guardians, parents, teachers, or current school employees with category, priority, expiry, publication times in the school time zone, publisher attribution and private attachments. The web feed supports search and filtering by category and academic year. Staff, students and linked guardians can read and acknowledge notices on web, Android, and iOS.
- Fictional students in the local demo can sign in with their admission number and view their own portal. Admission-only sign-in is disabled by default and restricted to explicitly provisioned records on the loopback SQLite setup.
- Administrators can schedule section exams and publish results. Staff can enter marks on the web, and published individual results appear in the student and family portals.
- Term report cards snapshot published subject marks and attendance, support editable grade bands and remarks, and move through marks verification, coordinator approval, principal approval and publication. Families can access released historical cards and download the branded PDF from the web portal.
- Admissions connects school-specific intake and tracking, private supporting documents, enquiry conversion, review, waitlisting, interview or test appointments, fee recording and enrollment. Enrollment creates the student and section placement together and assigns a unique admission number.
- Timetable lessons now supply the period attendance register on the web, Android and iOS. Staff can record daily and period marks independently. Historical marks remain readable after the lesson is removed, and linked families see only their student's period history.
- Teachers can request corrections to saved daily and period marks from the web or mobile roster. Administrators review requests on the web. Approved corrections update the mark and family portal, while stale or rejected requests leave the mark intact.

- Circulars support unique school-issued numbers, scheduling, class and section audiences, private PDF and DOCX attachments, history, search, publication month and year filters, and acknowledgements on web, Android, and iOS. Push delivery remains pending.

- Study materials support subject and chapter filters, class or section publishing, private PDF, DOCX, PPTX and image downloads, and HTTPS learning or video links. Administrators and assigned teachers manage resources on the web. Families and staff browse on web, Android, and iOS. File downloads use signed links that expire after five minutes or when the session ends, whichever comes first. Families receive in-app publication notices with an unread filter and read acknowledgements. Existing published items are not retroactively flagged. Video resources support direct MP4 uploads up to 10 MB, with the same signed access as documents. External push notifications remain pending.

- The school calendar supports school-wide, class and section events with categories, dates, optional times and location. The web has month, week and list views. Android and iOS show a browsable monthly list. Both have separate Events and Holidays views. Administrators can request RSVPs and acknowledgements, and linked guardians can respond per student on web, Android, and iOS. The web admin view shows totals for the current event revision. Event details support private PDF, DOCX and image attachments. Optional in-app reminders appear for events starting in the next three days. External event notifications remain pending.

- Concerns supports private, school-numbered tickets, categories, priority, department assignment, status changes, replies, resolution, reopening and history. Families and students can use web, Android or iOS. Administrators review the queue on web. The original submitter can rate each resolution from 1 to 5 and leave a comment. Ratings remain in ticket history when a ticket is reopened. A separate Help Us Improve form accepts private feedback and suggestions on web, Android and iOS. The web inbox allows admins to mark submissions reviewed. A new concern can include one private PDF, DOCX, PNG or JPEG attachment up to 2 MB on web, Android or iOS. Admins can escalate active concerns to a department with a note. Escalations raise priority to Urgent and appear in ticket history.

- Linked guardians can file student leave and request cancellation on web, Android and iOS. School admins approve or reject requests and decide approved-leave cancellations on web. Student requests accept one private supporting document on web, Android and iOS. Approved leave fills unmarked daily register entries and contributes to family history and new report cards on days the section recorded attendance. Staff marks are preserved. Submitting guardians receive private in-app decision notices on web, Android and iOS. Staff can submit, track and cancel employee leave on web, Android and iOS. Administrators review employee requests on the web and cannot approve their own requests. Employees can include one private supporting document on web, Android and iOS. Employees receive private in-app leave decision notices. The employee daily register shows approved leave for unmarked employees and preserves administrator-entered marks. Staff can view their attendance on web, Android and iOS. Push delivery remains pending.

- Gate passes let a linked guardian request a pickup or early departure on web, Android, and iOS. Administrators approve or reject on web and mobile. Approval creates a six-digit code that only the requesting guardian can see. The code expires two hours after the requested time, becomes invalid after five wrong attempts, and can be used once when an administrator confirms handover. Cancelling or completing a pass clears the code. A code does not replace an identity check at the gate. Pickup photographs, documents, QR images, a separate security role, and push delivery remain pending.

- School fees store charges and receipts in integer paise. Administrators assign a class fee to currently enrolled students and record cash, bank-transfer, or cheque payments that cannot exceed the outstanding balance. Receipt numbers are unique per school. Guardians see the charged, paid, and outstanding amounts on web, Android, and iOS. Discounts, installments, penalties, refunds, Razorpay, and online payment remain pending. The offline receipt flow is not a payment-gateway integration.

- A platform administrator can create a school, create its first administrator, and activate or deactivate the school. Subscription plans, billing, storage monitoring, and feature flags are not included.
- The student wall lets a linked family and an assigned teacher exchange text about one student. Phone numbers are not shown. Attachments, read receipts, and live delivery are not included.
- Gallery albums accept PNG and JPEG photographs. Albums that require consent stay hidden until an administrator records consent for that student.
- Other payments cover non-tuition items with a separate tax amount and a one-time office receipt. Online checkout is not connected.
- Transport stores vehicles, routes, stops, and a school, own, or private assignment. Families see the bus number and driver contact. Live location is not shown.
- The library catalogue supports issue, return, and renewal. A copy cannot be issued when none are available.
- Employee profiles store department, designation, joining date, and status. Payroll is not calculated.
- Health records store blood group, allergies, conditions, an emergency contact, and infirmary visits for administrators and linked families.
- In-app notifications can be sent to a role and marked read. Push, email, and SMS are not sent.
- Reports show enrollment by section, attendance counts for a day, and school fee totals.
- Visitors can be signed in and marked as departed. Guardians can request a bonafide or transfer certificate, and administrators can approve or reject it. Hostel, inventory, and the other optional enterprise modules are not included.

## Partial

- Foundation covers email/password and two staff roles. Public onboarding, operator UI, branding settings, custom permission management, database row-level security, audit trails, rate limiting, recovery, MFA and device management are pending.
- The student directory covers registration and browsing. Full student profiles, promotion history and production student accounts are pending.
- Admissions supports a public application form and administrator review on the web. Bulk Excel/CSV import, separate appointment history, admission-officer permissions, payment integration, transfer and withdrawal remain pending.
- Expo exposes staff overview, daily attendance and the weekly timetable. Device checks, signing and distribution builds are pending.
- Daily and period attendance support present, absent, late, half day and leave, with correction approvals and views for linked families. Alerts, reports and export are pending.
- Announcements can target one student per notice. Existing notices without a recorded publisher retain blank attribution.
- Timetable supports weekly lessons and overlap checks. Subject and room catalogs, reusable period templates, substitute teachers, publishing, notifications and calendar exceptions are pending.
- Exam scheduling, individual marks and percentages, and term report cards are available. Custom exam types, institution-wide grading templates and aggregate evaluation reports are pending.
- Report cards show recorded approver identities. School-specific logo configuration, consent-controlled student photographs and uploaded or digitally signed signature images remain pending.

- Teachers can attach a PDF or image to a diary or homework post. Students and linked guardians can access published attachments on web, Android, and iOS.
- Homework supports online responses and private file uploads on the web, text submissions on Android and iOS, in-class hand-in tracking, late status, marks, grades, and feedback. Students and linked guardians can view results. The portals show due-soon and overdue reminders for pending homework.

## Pending

- Production student accounts and self-service, automated guardian invitations, and additional guardian features.
- External homework push and email delivery, events, calendar, messaging, and media.
- Student promotion with enrollment history.
- Production notification providers for email, SMS, and phone alerts. Queued messages are stored until those providers are connected.
- Live map tracking. The latest bus coordinate can be saved and shown, without a map provider.
- Razorpay card, UPI, and net-banking checkout. Test checkout records receipts until the test key id and key secret are configured.
- Production hosting, operational controls, end-to-end verification, signed mobile releases, and physical-device testing.

## Operational module checklist

The original brief has **32 operational modules** in sections 7–38. One module covers its full functional checklist and 31 have a working partial implementation. None of the 32 headings is still without a working slice. This count uses the brief's section headings and excludes cross-cutting requirements and release deliverables. Several partial modules still omit production integrations.

### One functionally implemented module

1. Raise a concern and feedback (§35). All 14 ticket features and the separate Help Us Improve form are implemented. Physical-device release verification is tracked separately.

### Thirty-one partially implemented modules

1. School administration dashboard (§8)
2. Institution and academic configuration (§9)
3. Student management (§11)
4. Parent and student mobile application (§12)
5. Attendance management (§13)
6. Timetable management (§14)
7. Class diary and homework (§15)
8. Announcements (§18)
9. Examination management (§26)
10. Evaluation reports (§27)
11. Report card management (§28)
12. Admission management (§10)
13. Assignment management (§16)
14. Circular management (§19)
15. Study materials and digital learning (§17)
16. Event calendar and monthly events (§21)
17. Leave management (§32)
18. Gate pass and student pickup (§29)
19. School fee management (§23)
20. Platform super admin portal (§7)
21. Student wall and parent-teacher chat (§20)
22. Gallery and group photos (§22)
23. Online and offline payments (§24)
24. Other payments (§25)
25. Transport management (§30)
26. Library management (§31)
27. HR and employee management (§33)
28. Health and medical records (§34)
29. Notification management (§36)
30. Reports and analytics (§37)
31. Additional enterprise modules (§38)

### Still open inside partial modules

- Razorpay checkout opens in the browser when `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are set. Android and iOS still send the family to the web workspace for the bank page. A separate webhook secret can be set as `RAZORPAY_WEBHOOK_SECRET`.
- A map that moves with the bus. The latest latitude and longitude can be saved and read by the family.
- Actual delivery of email, SMS, and phone alerts. The office can queue them.
- Statutory payroll deductions such as PF and ESI. A monthly basic-pay slip with one deduction is recorded.
- Assets beyond hostel beds and stock quantity.
- Subscription billing and platform analytics. School feature switches are saved.
- Live chat sockets and message attachments. Wall messages follow the school's communication hours.

## Local demo data

- **Demo Campus / Demo 2026–27:** 600 students in 30 sections and 18 teachers.
- **Vedhansh Schools / 2026–27:** 620 students in 31 sections and 18 separate teachers. The existing Grade 3 D section is included. Both branches have 20 students per section.

## Validation

- Both TypeScript checks, the Next.js production build and the Expo Android and iOS bundle exports passed.
- Three API tests passed, covering session revocation, role checks, school switching, student registration and cross-school access restrictions.
- The Alembic upgrade, schema check and downgrade/re-upgrade succeeded on SQLite. PostgreSQL migration SQL also generated successfully.
- The local web and API smoke test used SQLite and covered login, branch and year creation, student registration, live counts and logout. The web sign-in layout was inspected in a browser.
- Compose configuration passed validation. The Docker engine did not become responsive during verification, so a live PostgreSQL run remains pending.
- Academic setup passed four API tests in the full suite, both client type checks, the production web build, and Android and iOS bundle exports. The production web proxy smoke test verified class and section creation, student placement, and live totals against SQLite.
- The academic migration passed upgrade, rollback to the foundation revision, re-upgrade, and schema comparison on SQLite. PostgreSQL SQL generation passed.
- Docker Desktop reported its engine as stopped, the Linux engine returned HTTP 500, and the WSL CLI reported a Windows registration error. The README documents the working Docker-free development path.
- Daily attendance passed the five-test backend suite, both client type checks, the web production build, and both Expo platform exports. The attendance migration passed SQLite upgrade, rollback, re-upgrade, and schema comparison. PostgreSQL migration SQL was generated.
- The existing local SQLite database was migrated to the attendance revision. The running web app was verified to reach the updated API.
- Verified on native PostgreSQL 17.10 in an isolated local cluster. Alembic applied all migrations and found no schema drift. The API smoke test passed login, class and section setup, enrollment, teacher assignment and attendance recording.
- After WSL was set up, Docker Desktop and its WSL 2 distribution were running. A disposable Docker Compose run verified PostgreSQL health, automatic migrations, administrator sign-in, and the attendance endpoint. The existing local web app continues to use its SQLite database.
- Timetable passed six backend tests, the web build, both client type checks and both Expo bundle exports. The SQLite migration passed upgrade, rollback and schema checks. A separate Docker Compose PostgreSQL run verified the migration, timetable persistence, overlap rejection and access for the assigned teacher.
- Guardian access passed seven backend tests, the web build and both Expo exports. A Docker PostgreSQL run verified child access before linking, after linking and after revocation. The local database was migrated and administrator sign-in was verified through the web app.
- Announcements passed seven backend tests, including draft, scheduled and out-of-section visibility checks. PostgreSQL Compose migrations, the web build, and both mobile bundle exports passed. The local database was migrated and the staff and announcements endpoints were checked through the web app.
- Exams passed eight backend tests, including access controls, score limits and publication. Docker PostgreSQL verified scheduling, fractional marks, publication and schema consistency. The web build and both mobile bundle exports passed.
- Admissions passed nine backend tests. Docker PostgreSQL verified public intake, private document storage and download, student enrollment, and section placement. The web build and SQLite migration checks passed. The running app's applicant page, branch options, office queue, and status report were verified after migration.
- Period attendance passed ten backend tests, including teacher scope, date checks, daily/period isolation, family history, and timetable archival. The Docker PostgreSQL migration, SQLite migration checks, web build, and both mobile exports passed. The local database and live attendance routes were also verified.
- Attendance corrections passed ten backend tests, including separate teacher and administrator permissions, duplicate requests, approval, rejection, and stale-mark protection. The PostgreSQL and SQLite migrations, web build, and both mobile exports passed. The web review queue was verified after updating the local database.
- Gate passes passed one API test covering guardian scope, hidden codes for staff, single-use completion, cancellation, rejection, expiry, and lockout after five wrong codes.
- School fees passed one API test covering class assignment, tenant isolation, exact rupee totals for 10.10 and 0.20, receipt numbering, and refusal of overpayment or a cheque without a reference.
- The operations modules passed one API test covering platform school creation and deactivation, transport assignment, library issue and return, gallery consent, health access, other-payment tax and duplicate payment, in-app notifications, student-wall messages, employee profiles, visitors, certificates, and report scope. The web and mobile TypeScript checks passed after these screens were added.
- Online checkout passed one API test for idempotent test checkout, a failed attempt, a signed webhook, and a duplicate webhook. Office records passed one API test for discounts, penalties, refunds, saved bus coordinates, promotion, hostel capacity, stock, payroll, queued alerts, feature switches, the fee CSV, and communication hours. The full API suite is 15 tests.
