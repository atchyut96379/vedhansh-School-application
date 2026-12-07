import { NextRequest, NextResponse } from "next/server";

const cookie = "vedhansh_session";
const allowed = new Set([
  "POST session", "DELETE session", "PUT session/institution", "GET context",
  "POST branches", "POST years", "GET students", "POST students", "PUT student-photo", "PUT student-mobile", "GET student-photo",
  "GET student-directory",
  "GET academic-setup", "POST classes", "POST sections", "PUT enrollment",
  "GET staff-setup", "POST teachers", "PUT teacher-assignment",
  "GET attendance-sections", "GET attendance", "PUT attendance",
  "GET attendance-periods",
  "GET attendance-corrections", "POST attendance-corrections", "PUT attendance-corrections",
  "GET timetable", "PUT timetable", "DELETE timetable",
  "POST guardians", "GET guardian-setup", "PUT guardian-link", "GET family", "GET family/child",
  "GET study-materials", "PUT study-materials", "PUT study-material-read", "GET study-material-download", "GET study-material-file",
  "GET class-posts", "PUT class-posts", "GET class-post-attachment",
  "GET homework-submissions", "PUT homework-submission", "PUT homework-review", "GET homework-file",
  "GET employee-attendance", "PUT employee-attendance",
  "GET employee-leave", "POST employee-leave", "PUT employee-leave", "GET employee-leave-attachment",
  "GET student-leave", "POST student-leave", "PUT student-leave", "GET student-leave-attachment",
  "GET school-feedback", "POST school-feedback", "PUT school-feedback",
  "GET concerns", "POST concerns", "GET concern", "PUT concern", "GET concern-attachment", "PUT concern-rating",
  "GET school-events", "PUT school-events", "GET school-event-reminders", "GET school-event-attachment", "PUT school-event-response",
  "GET announcements", "PUT announcements", "PUT announcement-read", "GET announcement-attachment",
  "GET exams", "PUT exams", "GET exam-marks", "PUT exam-marks", "PUT exam-publication",
  "GET report-sections", "GET report-roster", "GET report-cards", "PUT report-cards",
  "PUT report-review", "POST report-reviewers", "GET report-card-pdf",
  "GET admissions-options", "POST admission-applications", "POST admission-tracking",
  "GET admissions", "GET admission-summary", "PUT admission-review", "POST admission-enrollment",
  "GET admission-documents", "POST admission-documents", "GET admission-document",
  "GET gate-passes", "POST gate-passes", "PUT gate-passes",
  "GET fee-summary", "GET fee-ledger", "POST fee-charges", "POST fee-payments",
  "GET platform/institutions", "POST platform/institutions", "PUT platform/institutions",
  "GET transport", "POST vehicles", "POST transport-routes", "POST transport-stops", "PUT transport-allocation",
  "GET library", "POST library-books", "POST library-loans", "PUT library-loans",
  "GET gallery", "POST gallery-albums", "POST gallery-images", "GET gallery-image", "PUT photo-consent",
  "GET health", "PUT health", "POST infirmary-visits",
  "GET other-payments", "POST other-charges", "POST other-payments",
  "GET notifications", "POST notifications", "PUT notifications",
  "GET wall-contacts", "GET wall-messages", "POST wall-messages",
  "GET employees", "PUT employees", "GET visitors", "POST visitors", "PUT visitors",
  "GET certificates", "POST certificates", "PUT certificates",
  "GET reports/enrollment", "GET reports/attendance", "GET reports/fees",
  "POST payment-orders", "POST payment-orders/sandbox", "POST payment-orders/verify",
  "POST fee-adjustments", "POST vehicle-location", "POST promotions", "PUT communication-hours",
  "POST outbound-messages", "POST payroll", "POST hostel-rooms", "PUT hostel-stays",
  "POST inventory-items", "POST inventory-movements", "PUT feature-flags", "GET office", "GET reports/fees.csv",
]);

async function handle(request: NextRequest, context: {params: Promise<{ path: string[] }>}) {
  const path = (await context.params).path.join("/");
  if (!allowed.has(request.method + " " + path)) return new NextResponse(null, {status: 404});
  if (request.method !== "GET") {
    const origin = request.headers.get("origin");
    const expected = process.env.WEB_ORIGIN ?? request.nextUrl.origin;
    if (origin !== expected) return NextResponse.json({detail: "Invalid request origin"}, {status: 403});
  }
  const token = request.cookies.get(cookie)?.value;
  const isStudyUpload = path === "study-materials" && request.method === "PUT";
  const hasAttachment = isStudyUpload || (request.method !== "GET" &&
    ["admission-documents", "homework-submission", "class-posts", "announcements", "school-events", "concerns", "student-leave", "employee-leave", "gallery-images", "students", "student-photo"].includes(path));
  const requestLimit = (isStudyUpload ? 14 : 3) * 1024 * 1024;
  if (hasAttachment && Number(request.headers.get("content-length")) > requestLimit) {
    return NextResponse.json({detail: isStudyUpload ? "Choose an MP4 video up to 10 MB or a document up to 2 MB"
      : "Choose a file up to 2 MB"}, {status: 413});
  }
  let upstream: Response;
  try {
    upstream = await fetch((process.env.API_ORIGIN ?? "http://127.0.0.1:8000") + "/api/v1/" + path + request.nextUrl.search, {
      method: request.method,
      headers: {
        "Content-Type": "application/json",
        ...(token ? {Authorization: "Bearer " + token} : {}),
      },
      body: request.method === "POST" || request.method === "PUT" ? await request.text() : undefined,
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({detail: "The school service is unavailable. Try again shortly."}, {status: 503});
  }
  if ((path === "report-card-pdf" || path === "reports/fees.csv" || path === "admission-document" || path === "homework-file" || path === "class-post-attachment" || path === "announcement-attachment" || path === "study-material-file" || path === "school-event-attachment" || path === "concern-attachment" || path === "student-leave-attachment" || path === "employee-leave-attachment" || path === "gallery-image" || path === "student-photo") && upstream.ok) {
    return new NextResponse(upstream.body, {headers: {
      "Content-Type": upstream.headers.get("content-type") ?? "application/octet-stream",
      "Content-Disposition": upstream.headers.get("Content-Disposition") ?? "attachment",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "no-store",
    }});
  }
  const payload = upstream.status === 204 ? undefined : await upstream.json().catch(() => ({detail: "School service error"}));
  const login = path === "session" && request.method === "POST" && upstream.ok;
  const response = payload === undefined
    ? new NextResponse(null, {status: upstream.status})
    : NextResponse.json(login ? {} : payload, {status: upstream.status});
  response.headers.set("Cache-Control", "no-store");
  if (login) response.cookies.set(cookie, payload.token, {
    httpOnly: true, sameSite: "lax", secure: (process.env.WEB_ORIGIN ?? request.nextUrl.origin).startsWith("https:"), maxAge: 28800, path: "/",
  });
  if ((path === "session" && request.method === "DELETE" && upstream.ok) || upstream.status === 401) response.cookies.delete(cookie);
  return response;
}

export {handle as GET, handle as POST, handle as DELETE, handle as PUT};
