# Architecture and implementation sequence

Next.js and Expo share a typed client for the versioned FastAPI API. PostgreSQL stores institutions, accounts, memberships, sessions, branches, academic years and students. Each account authenticates once and selects an institution from its authorized memberships. The API derives tenant scope from the server-side session and checks membership and role on each request. Composite foreign keys prevent student records from referencing a branch or year in a different institution. Alembic owns migrations.

Opaque sessions are stored as hashes. Next.js stores its session token in an HTTP-only same-site cookie and proxies authenticated calls through its server. The Expo client stores its token in the OS credential store. The initial role policy grants school administrators configuration and student write access and grants teachers read access to institution context and the student count. There is no global platform bypass.

Classes belong to a branch and academic year. Sections inherit that scope from their class. An enrollment records the student's current section, and composite foreign keys enforce that the student and section share a school, branch, and year. Existing students can stay unassigned until an administrator places them.

Administrators assign teachers from their school's memberships to sections. Daily attendance uses that assignment for roster access and writes. Attendance records store the section, date, student, status, and last staff member to change the mark. A saved record remains in its original section after a student moves.

Weekly timetable lessons reuse section assignment access. Administrators set the school-local weekday and lesson times. Timetable writes serialize conflict checks by school, then reject overlapping lessons in the same academic year for a section, teacher, or branch room.

Guardian accounts use the school membership role and a separate link to each student. Administrators verify the relationship in their records before linking it. Family endpoints authorize the specific link for every child lookup and return only that child's attendance and the current section timetable.

Implementation sequence

1. Establish authentication, tenant context, institution configuration and both client shells.
2. Extend the student directory with admissions, enrollment, class and section management, attendance and timetable.
3. Build parent and teacher workflows with per-child and per-class authorization.
4. Implement fees and payment reconciliation, then academic performance and operational modules.
5. Verify integrations, operational security, deployment and signed app builds.
