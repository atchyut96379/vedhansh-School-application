# Vedhansh Educational Institutions

A school ERP foundation by Vedhansh Solutions. The web workspace provides school setup and a student directory. The Android and iOS app provides a staff overview backed by the same API.

## Run locally

Requires Node.js 22 or later and Docker Desktop.

1. Copy the root .env.example to .env. Set a unique administrator password and a long, URL-safe alphanumeric PostgreSQL password.
2. Run `docker compose up --build -d`. Startup migrates the database and creates the first school and administrator. The API documentation opens at http://localhost:8000/docs.
3. Run `npm install` and `npm run web` from the repository root. Open http://localhost:3000 and sign in with the bootstrap credentials.
4. Open **School setup** and add a branch and academic year, then create a class and its sections. Open **Students** to register a student and save their class and section placement. The overview updates from saved records.

The web form assigns admission numbers when a student is saved. They contain the two-digit year, the configured school code, and a sequence padded to at least four digits, as in `26VES0001`. Set `ADMISSION_SCHOOL_CODE` and `SCHOOL_TIMEZONE` in the backend environment to change the defaults.

Provisioned fictional student records in the local SQLite demo can sign in using their admission number in both fields. Use `$env:ENABLE_LOCAL_DEMO_STUDENT_LOGIN = '1'` before starting the loopback-only backend. This option is off by default and does not enable sign-in for newly enrolled students or for PostgreSQL.

### Local development without Docker

If the Docker engine is unavailable, run the backend directly using Python 3.12 and SQLite. From PowerShell at the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location backend
$env:DATABASE_URL = 'sqlite:///./local-school.db'
$env:BOOTSTRAP_EMAIL = Read-Host 'Local administrator email'
$secret = Read-Host 'Local administrator password (at least 12 characters)' -AsSecureString
$env:BOOTSTRAP_PASSWORD = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
$python = '..\.venv\Scripts\python.exe'
& $python -m alembic upgrade head
& $python -m app.seed
Remove-Item Env:BOOTSTRAP_PASSWORD
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window at the repository root, enter these commands:

```powershell
npm.cmd ci
npm.cmd run web
```

If port 8000 is in use, pass `--port 8001` to Uvicorn instead. Before starting the web app, set `$env:API_ORIGIN = 'http://127.0.0.1:8001'` in its PowerShell window.

SQLite uses its own local database file. Use PostgreSQL for shared installations.

With a local PostgreSQL 17 installation, the same backend can run without Docker. Create a dedicated development database and role with schema creation rights on that database. Set `DATABASE_URL` to its SQLAlchemy connection URL (`postgresql+psycopg://…`) in the backend PowerShell window, then run the same migration, bootstrap, and Uvicorn commands. SQLite data stays in its own database and is not transferred by Alembic.

### Teacher access and daily attendance

1. Sign in as a school administrator. In **School setup**, create a branch, academic year, class, and section. In **Students**, register students and place them in the section.
2. In **Teachers**, create a teacher account and assign it to the section. Use a unique initial password and share it securely with the teacher. Remove the section assignment to revoke access to its attendance.
3. The teacher or a school administrator can open **Attendance**, pick a section and date, set attendance statuses, and save. On Android and iOS, use **Open attendance** on the staff dashboard.

For period attendance, schedule a lesson in **Timetable** first. In **Attendance**, select its section and a matching weekday, then choose the lesson in **Attendance register**. Teachers can mark their own lessons and administrators can mark any lesson within the school. Daily marks and period marks are stored separately. Removing a period with saved attendance archives its historical records as read-only. Families can see their linked student's period attendance in the portal.

Teachers use **Correct** on the web or **Request correction** on mobile to propose a change to a saved mark. On the web, **Attendance → Attendance corrections** shows request history. Administrators can approve or reject a request with a review note. Approval updates the saved mark and its family view. If the mark changed while a request was pending, the request cannot overwrite it.

### Admissions

1. A school administrator opens **Admissions → Open application form** to get the school’s intake page. Applicants can submit an enquiry or an application, save the private tracking reference, and upload up to three supporting documents.
2. In **Admissions**, open a row to review the applicant and download their documents. Convert an enquiry into an application, schedule an interview or entrance test, and waitlist, approve, or reject the application. **Status report** shows counts by branch and academic year.
3. After approval, you can record an offline fee and its receipt reference. Select **Enroll student**, choose a section in the requested branch and academic year, and confirm. The app creates the directory record and assigns the next unique admission number. The application and enrollment confirmation can be printed from the office screen.
4. Applicants use **Track application** and their reference to see their status and upcoming appointment. Office notes, contact details and documents are available only to the school administrator.

### Weekly timetable

1. Assign a teacher to the section in **Teachers**.
2. Open **Timetable**, choose the section, and enter the lesson subject, teacher, room, weekday, and start and end times. Administrators can edit or remove a lesson from the weekly schedule.
3. Teachers can view their assigned section timetables on the web or through **Open timetable** on Android and iOS. The schedule checks overlaps within the academic year for the section, teacher, and room. Room names are matched within a branch.

### Gate passes

A linked guardian opens the family portal and chooses **Request pickup**. The school administrator reviews the request under **Gate passes**, then approves or rejects it. Approval shows a six-digit code only to the guardian who submitted the request. At handover, the administrator enters that code. The code works once, expires two hours after the requested time, and is cleared after five incorrect attempts. Staff still confirm the adult’s identity before the student leaves.

### School fees

In **Fees**, an administrator selects a class and assigns a fee category, description, amount, and due date. The charge is copied to every student currently placed in that class. Amounts are stored in paise. **Record offline payment** accepts cash, a bank transfer, or a cheque, and refuses an amount above the outstanding balance. Cheque and transfer payments need a reference. Each receipt number is unique inside the school, starting at `RCP-0001`. Linked guardians see charged, paid, and outstanding amounts in the family portal. Pay opens Razorpay test checkout when both test keys are set, and records the receipt after Razorpay confirms the payment. Without those keys, the same button records a test receipt on this server.

### Family portal

In **Guardians**, a school administrator creates a guardian account and links it to each verified student admission number. Guardians sign in with their own accounts to see attendance and the current section timetable for those students on the web, Android, or iOS. **Remove access** revokes a link. The school verifies the guardian relationship before adding it.

### Class diary and homework

On the web, open **Classwork**, choose an assigned section, and add a diary entry or homework. Homework requires a due date. Attach a PDF, PNG, or JPEG up to 2 MB to share it with the section. Edit the post to replace or remove its attachment. Published attachments can be downloaded on the web or opened through the Android and iOS share sheet. Save as a draft or select **Show in family portal** to publish. Guardians see published posts for their linked student’s current section on the web, Android, and iOS.

For homework that students hand in, choose **Online** or **In class** in **Submission method**, then publish the post. Use **Submissions** on the post to open the section roster, record in-class hand-ins, and enter marks, grades, or feedback. Online submissions received after the due date are marked late.

Signed-in students can submit text and a PDF, PNG, or JPEG up to 2 MB in the web portal. Android and iOS support text submissions. Students can revise their answers until reviewed, and linked guardians can view submission status and feedback. The student and family portals show in-app reminders for published online or in-class homework due within three days or overdue. The reminder disappears when the student submits online or a teacher records the in-class hand-in.

### Announcements

Administrators can open **Announcements** and publish to the whole school or one section. Set a publish date for immediate or scheduled visibility, or leave it blank to save a draft. Teachers see published school-wide notices and notices for their assigned sections; guardians see notices for their linked student's school and section.

### Exams and results

On the web, administrators can open **Exams**, select a section, and schedule an exam with a subject, date, and maximum score. In **Marks**, administrators and assigned teachers can enter or correct scores while the exam is a draft. Administrators publish results to make each student’s score visible in the student and family portals. Return the results to draft before editing a published exam. In the web student or family portal, **Print results** prints the selected student's published scores.

### Term report cards

1. Publish the student's exam marks for the term. In **Report cards**, select the section and create a draft for the student and term dates. The card snapshots the eligible marks, attendance and student details. Grade thresholds in the form are editable.
2. A teacher assigned to the section or an administrator verifies the marks. The coordinator reviews next, followed by the principal, then an administrator publishes the card. Use **Add reviewer** to provision separate coordinator and principal accounts if needed.
3. A published card becomes visible to the student and their linked guardians when family access is enabled and the release date is reached. The web portal provides the historical card and its printable PDF. The mobile portal displays the published subject results.

To rotate an existing local account password, open PowerShell at the repository root:

```powershell
Set-Location backend
$env:DATABASE_URL = 'sqlite:///./local-school.db'
& '..\.venv\Scripts\python.exe' -m app.reset_password
```

Enter the existing account email and a new password at the prompts. The password input is hidden, and a successful reset signs out existing sessions.

## Android and iOS

Copy apps/mobile/.env.example to apps/mobile/.env and set EXPO_PUBLIC_API_URL to the full API base URL ending in /api/v1. Use a locally reachable URL for testing or HTTPS for shared builds. For a physical device on your test network, set API_BIND to the host LAN address in the root .env, update the web API_ORIGIN if testing web at the same time, and set the mobile URL to that LAN address. Android emulators can use 10.0.2.2 with the loopback bind. Run `npm run mobile` and open the app with a compatible Expo development client or emulator.

The EAS profiles in apps/mobile/eas.json define internal APK and release AAB builds. Linking to an authorized Expo project and setting up Android and Apple signing are needed for distribution. Configure EXPO_PUBLIC_API_URL in the build environment before building.

## Verify

Run `npm run check`, `npm run build`, and from apps/mobile run `npx expo export --platform ios` and `npx expo export --platform android`. For backend validation, install backend/requirements.txt into Python 3.12 and run `python -m pytest` from backend. See [architecture](docs/architecture.md) and [progress](docs/progress.md) for implementation boundaries.

Keep the service local for development. The bootstrap account and Compose setup are intended for a development installation. Production operation requires HTTPS, externally managed secrets, restricted backend ingress, and the security work tracked in the progress file.
