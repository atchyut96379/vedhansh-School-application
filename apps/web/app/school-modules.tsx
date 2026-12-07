"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AcademicSetup, type ClassRecord, type Student, type createClient, gateTime} from "@vedhansh/api-client";
import {completePayment} from "./checkout";
import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [value, setValue] = useState<T>();
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let mounted = true;
    load().then(next => { if (mounted) setValue(next); }).catch(failure => { if (mounted) setError(message(failure)); });
    return () => { mounted = false; };
  }, [...deps, tick]);
  return {value, error, setError, reload: () => setTick(item => item + 1)};
}

export function PlatformPanel({api}: {api: Client}) {
  const {value, error, setError, reload} = useLoad(() => api.platformInstitutions(), [api]);
  const [notice, setNotice] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setError("");
    try {
      await api.createInstitution({
        name: String(data.get("name")), admin_name: String(data.get("admin_name")),
        admin_email: String(data.get("admin_email")), admin_password: String(data.get("admin_password")),
      });
      event.currentTarget.reset();
      setNotice("School created.");
      reload();
    } catch (failure) { setError(message(failure)); }
  }
  return <section className="card student-directory"><h2>Platform schools</h2>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    <form className="directory-add" onSubmit={event => void submit(event)}>
      <label>School name<input name="name" required maxLength={160}/></label>
      <label>Administrator name<input name="admin_name" required maxLength={160}/></label>
      <label>Administrator email<input name="admin_email" type="email" required/></label>
      <label>Temporary password<input name="admin_password" type="password" required minLength={12}/></label>
      <button className="primary">Create school</button>
    </form>
    <ul className="student-list">{value?.map(school => <li key={school.id}><strong>{school.name}</strong>
      <span>{school.student_count} students · {school.active ? "Active" : "Inactive"}</span>
      <button className="secondary" type="button" onClick={() => void api.setInstitutionActive(school.id, !school.active).then(reload).catch(failure => setError(message(failure)))}>
        {school.active ? "Deactivate" : "Activate"}
      </button></li>)}</ul>
  </section>;
}

export function TransportPanel({api, student}: {api: Client; student?: string}) {
  const family = useLoad(() => student ? api.studentTransport(student) : Promise.resolve(null), [api, student]);
  const office = useLoad(() => student ? Promise.resolve(null) : api.transportSetup(), [api, student]);
  const students = useLoad(() => student ? Promise.resolve([] as Student[]) : api.students(), [api, student]);
  const error = family.error || office.error;
  const setError = family.setError;
  const reload = () => { family.reload(); office.reload(); };
  async function submit(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<unknown>) {
    event.preventDefault();
    setError("");
    try { await action(new FormData(event.currentTarget)); event.currentTarget.reset(); reload(); }
    catch (failure) { setError(message(failure)); }
  }
  if (student) return <section className="card"><h2>Transport</h2>
    {error && <p className="error" role="alert">{error}</p>}
    {!family.value?.transport_type && <p className="muted">No transport assignment yet. Live vehicle location is not connected.</p>}
    {family.value?.transport_type && <p>{family.value.transport_type} transport{family.value.stop ? ` · ${family.value.stop.route} · ${family.value.stop.name}` : ""}</p>}
    {family.value?.stop && <p>Pickup {gateTime(family.value.stop.pickup_minute)} · Drop {gateTime(family.value.stop.drop_minute)}</p>}
    {family.value?.vehicle && <p>Bus {family.value.vehicle.number} · {family.value.vehicle.driver_name} · {family.value.vehicle.driver_contact}</p>}
    {family.value?.vehicle?.location && <p>Last reported point {family.value.vehicle.location.latitude}, {family.value.vehicle.location.longitude}. This is the latest saved location, not a live map.</p>}
  </section>;
  const setup = office.value;
  return <section className="card student-directory"><h2>Transport</h2>
    <p className="muted">Driver contact and the latest saved bus location are shown to linked families. A live map provider is not connected.</p>
    {error && <p className="error" role="alert">{error}</p>}
    <form className="directory-add" onSubmit={event => void submit(event, data => api.addVehicle({number: String(data.get("number")), capacity: Number(data.get("capacity")), driver_name: String(data.get("driver_name")), driver_contact: String(data.get("driver_contact"))}))}>
      <label>Vehicle number<input name="number" required/></label>
      <label>Capacity<input name="capacity" type="number" min={1} max={80} required/></label>
      <label>Driver<input name="driver_name" required/></label>
      <label>Driver contact<input name="driver_contact" required pattern="[0-9+ ]{6,32}"/></label>
      <button className="primary">Add vehicle</button>
    </form>
    {!!setup?.vehicles.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.addRoute({vehicle_id: String(data.get("vehicle_id")), name: String(data.get("name"))}))}>
      <label>Route name<input name="name" required/></label>
      <label>Vehicle<select name="vehicle_id">{setup.vehicles.map(item => <option key={item.id} value={item.id}>{item.number}</option>)}</select></label>
      <button className="primary">Add route</button>
    </form>}
    {!!setup?.routes.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.addStop({route_id: String(data.get("route_id")), name: String(data.get("name")), pickup_minute: Number(String(data.get("pickup")).split(":")[0]) * 60 + Number(String(data.get("pickup")).split(":")[1]), drop_minute: Number(String(data.get("drop")).split(":")[0]) * 60 + Number(String(data.get("drop")).split(":")[1])}))}>
      <label>Stop<input name="name" required/></label>
      <label>Route<select name="route_id">{setup.routes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Pickup<input name="pickup" type="time" required/></label>
      <label>Drop<input name="drop" type="time" required/></label>
      <button className="primary">Add stop</button>
    </form>}
    {!!students.value?.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.allocateTransport({student_id: String(data.get("student_id")), transport_type: String(data.get("transport_type")) as "School" | "Own" | "Private", stop_id: String(data.get("stop_id") || "") || undefined}))}>
      <label>Student<select name="student_id">{students.value.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Type<select name="transport_type"><option>School</option><option>Own</option><option>Private</option></select></label>
      <label>Stop<select name="stop_id"><option value="">None</option>{setup?.stops.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <button className="primary">Save assignment</button>
    </form>}
    {!!setup?.vehicles.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.recordVehicleLocation(String(data.get("vehicle_id")), String(data.get("latitude")), String(data.get("longitude"))))}>
      <label>Vehicle<select name="vehicle_id">{setup.vehicles.map(item => <option key={item.id} value={item.id}>{item.number}</option>)}</select></label>
      <label>Latitude<input name="latitude" required inputMode="decimal" placeholder="12.9716"/></label>
      <label>Longitude<input name="longitude" required inputMode="decimal" placeholder="77.5946"/></label>
      <button className="secondary">Save last location</button>
    </form>}
    {setup?.vehicles.some(item => item.location) && <ul className="student-list">{setup.vehicles.filter(item => item.location).map(item => <li key={item.id}><strong>{item.number}</strong><span>{item.location?.latitude}, {item.location?.longitude}</span></li>)}</ul>}
  </section>;
}

export function LibraryPanel({api, student}: {api: Client; student?: string}) {
  const shelf = useLoad(() => api.library(student), [api, student]);
  const students = useLoad(() => student ? Promise.resolve([] as Student[]) : api.students(), [api, student]);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<unknown>) {
    event.preventDefault();
    setError("");
    try { await action(new FormData(event.currentTarget)); event.currentTarget.reset(); shelf.reload(); }
    catch (failure) { setError(message(failure)); }
  }
  return <section className="card student-directory"><h2>Library</h2>
    {(error || shelf.error) && <p className="error" role="alert">{error || shelf.error}</p>}
    {!student && <form className="directory-add" onSubmit={event => void submit(event, data => api.addBook({title: String(data.get("title")), author: String(data.get("author")), category: String(data.get("category")), copies: Number(data.get("copies")), shelf: String(data.get("shelf") || "")}))}>
      <label>Title<input name="title" required/></label><label>Author<input name="author" required/></label>
      <label>Category<input name="category" required/></label><label>Copies<input name="copies" type="number" min={1} required/></label>
      <label>Shelf<input name="shelf"/></label><button className="primary">Add book</button>
    </form>}
    {!student && !!students.value?.length && !!shelf.value?.books.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.issueBook({book_id: String(data.get("book_id")), student_id: String(data.get("student_id")), due_on: String(data.get("due_on"))}))}>
      <label>Book<select name="book_id">{shelf.value.books.map(item => <option key={item.id} value={item.id}>{item.title} · {item.available} available</option>)}</select></label>
      <label>Student<select name="student_id">{students.value.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Due date<input name="due_on" type="date" required/></label><button className="primary">Issue book</button>
    </form>}
    <ul className="student-list">{shelf.value?.books.map(item => <li key={item.id}><strong>{item.title}</strong><span>{item.author} · {item.available} of {item.copies} available</span></li>)}</ul>
    {!!shelf.value?.loans.length && <ul className="student-list">{shelf.value.loans.map(item => <li key={item.id}><strong>{item.title}</strong><span>Due {item.due_on}{item.returned_on ? " · Returned" : ""}</span>
      {!student && !item.returned_on && <button className="secondary" type="button" onClick={() => void api.updateLoan(item.id, "return").then(shelf.reload).catch(failure => setError(message(failure)))}>Return</button>}
    </li>)}</ul>}
  </section>;
}

export function GalleryPanel({api, student, classes = []}: {api: Client; student?: string; classes?: ClassRecord[]}) {
  const albums = useLoad(() => api.gallery(student), [api, student]);
  const students = useLoad(() => student ? Promise.resolve([] as Student[]) : api.students(), [api, student]);
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Gallery</h2>
    <p className="muted">Photographs stay private. Albums that need consent stay hidden until the school records consent for that student.</p>
    {(error || albums.error) && <p className="error" role="alert">{error || albums.error}</p>}
    {!student && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.addAlbum({title: String(data.get("title")), description: String(data.get("description") || ""), class_id: String(data.get("class_id") || "") || undefined, requires_consent: data.get("requires_consent") === "on", published: true}).then(() => { event.currentTarget.reset(); albums.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Album title<input name="title" required/></label>
      <label>Description<input name="description"/></label>
      <label>Class<select name="class_id"><option value="">Whole school</option>{classes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Requires photo consent<input name="requires_consent" type="checkbox" defaultChecked/></label>
      <button className="primary">Publish album</button>
    </form>}
    {albums.value?.map(album => <article key={album.id}><h3>{album.title}</h3><p>{album.description}</p>
      {!student && <form onSubmit={event => {
        event.preventDefault();
        const file = (event.currentTarget.elements.namedItem("image") as HTMLInputElement).files?.[0];
        if (!file) return;
        void encodeAttachment(file).then(image => api.addGalleryImage(album.id, file.name, image)).then(() => albums.reload()).catch(failure => setError(message(failure)));
      }}><label>Photograph<input name="image" type="file" accept="image/png,image/jpeg" required/></label><button className="secondary">Upload</button></form>}
      {album.images.map(image => <img key={image.id} alt={image.filename} src={"/api/school/gallery-image?" + new URLSearchParams({image_id: image.id, ...(student ? {student_id: student} : {})})} width={160}/>)}
    </article>)}
    {!student && !!students.value?.length && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.setPhotoConsent(String(data.get("student_id")), data.get("granted") === "yes").then(albums.reload).catch(failure => setError(message(failure)));
    }}>
      <label>Student<select name="student_id">{students.value.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Photo consent<select name="granted"><option value="yes">Granted</option><option value="no">Withdrawn</option></select></label>
      <button className="primary">Save consent</button>
    </form>}
  </section>;
}

export function HealthPanel({api, student}: {api: Client; student?: string}) {
  const students = useLoad(() => student ? Promise.resolve([] as Student[]) : api.students(), [api, student]);
  const [selected, setSelected] = useState(student ?? "");
  const record = useLoad(() => selected ? api.health(selected) : Promise.resolve(undefined), [api, selected]);
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Health</h2>
    {(error || record.error) && <p className="error" role="alert">{error || record.error}</p>}
    {!student && <label>Student<select value={selected} onChange={event => setSelected(event.target.value)}><option value="">Select a student</option>{students.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
    {record.value && <>
      <p>Blood group {record.value.blood_group || "Not recorded"} · Allergies {record.value.allergies || "None recorded"}</p>
      <p>Emergency {record.value.emergency_name || "Not recorded"} {record.value.emergency_phone}</p>
      <ul className="student-list">{record.value.visits.map(item => <li key={item.id}><strong>{item.visited_on}</strong><span>{item.notes}</span></li>)}</ul>
    </>}
    {!student && selected && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.saveHealth({student_id: selected, blood_group: String(data.get("blood_group") || ""), allergies: String(data.get("allergies") || ""), conditions: String(data.get("conditions") || ""), emergency_name: String(data.get("emergency_name") || ""), emergency_phone: String(data.get("emergency_phone") || "")}).then(record.reload).catch(failure => setError(message(failure)));
    }}>
      <label>Blood group<input name="blood_group" maxLength={8}/></label>
      <label>Allergies<input name="allergies"/></label>
      <label>Conditions<input name="conditions"/></label>
      <label>Emergency contact<input name="emergency_name"/></label>
      <label>Emergency phone<input name="emergency_phone"/></label>
      <button className="primary">Save health record</button>
    </form>}
    {!student && selected && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.addInfirmaryVisit({student_id: selected, visited_on: String(data.get("visited_on")), notes: String(data.get("notes"))}).then(() => { event.currentTarget.reset(); record.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Visit date<input name="visited_on" type="date" required/></label>
      <label>Notes<input name="notes" required/></label>
      <button className="secondary">Record infirmary visit</button>
    </form>}
  </section>;
}

export function OtherPaymentsPanel({api, student}: {api: Client; student?: string}) {
  const students = useLoad(() => student ? Promise.resolve([] as Student[]) : api.students(), [api, student]);
  const [selected, setSelected] = useState(student ?? "");
  const items = useLoad(() => selected ? api.otherPayments(selected) : Promise.resolve([]), [api, selected]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  return <section className="card student-directory"><h2>Other payments</h2>
    <p className="muted">These are office payments for trips, uniforms, and events. Families can pay by card, UPI, or net banking when Razorpay test keys are configured.</p>
    {(error || items.error) && <p className="error" role="alert">{error || items.error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {!student && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.addOtherCharge({title: String(data.get("title")), subtype: String(data.get("subtype")), amount: String(data.get("amount")), tax: String(data.get("tax") || "0")}).then(() => { event.currentTarget.reset(); items.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Title<input name="title" required/></label><label>Subtype<input name="subtype" required/></label>
      <label>Amount<input name="amount" required pattern="\d+(\.\d{1,2})?"/></label>
      <label>Tax<input name="tax" defaultValue="0" pattern="\d+(\.\d{1,2})?"/></label>
      <button className="primary">Add payable item</button>
    </form>}
    {!student && <label>Student<select value={selected} onChange={event => setSelected(event.target.value)}><option value="">Select a student</option>{students.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
    {!items.value?.length && selected && <p className="muted">No payable items.</p>}
    <ul className="student-list">{items.value?.map(item => <li key={item.id}><strong>{item.title}</strong><span>{item.subtype} · ₹{item.total}{item.receipt_number ? " · " + item.receipt_number : ""}</span>
      {!student && !item.receipt_number && <button className="primary" type="button" onClick={() => void api.recordOtherPayment(selected, item.id).then(receipt => { setNotice("Receipt " + receipt.receipt_number); items.reload(); }).catch(failure => setError(message(failure)))}>Record payment</button>}
      {student && !item.receipt_number && <button className="primary" type="button" onClick={() => void api.createPaymentOrder({student_id: student, purpose: "other", charge_id: item.id, idempotency_key: student + "-other-" + item.id}).then(order => completePayment(api, order, item.title)).then(paid => { setNotice("Receipt " + paid.receipt_number + " recorded."); items.reload(); }).catch(failure => setError(message(failure)))}>Pay now</button>}
    </li>)}</ul>
  </section>;
}

export function NotificationsPanel({api, admin = false}: {api: Client; admin?: boolean}) {
  const notices = useLoad(() => api.notifications(), [api]);
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Notifications</h2>
    <p className="muted">These are in-app notices. Phone push, email, and SMS are not connected.</p>
    {(error || notices.error) && <p className="error" role="alert">{error || notices.error}</p>}
    {admin && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.sendNotification({title: String(data.get("title")), body: String(data.get("body")), role: String(data.get("role")) as "guardian"}).then(() => { event.currentTarget.reset(); notices.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Title<input name="title" required/></label>
      <label>Message<input name="body" required maxLength={500}/></label>
      <label>Audience<select name="role"><option value="all">Everyone</option><option value="guardian">Guardians</option><option value="teacher">Teachers</option><option value="school_admin">Administrators</option></select></label>
      <button className="primary">Send</button>
    </form>}
    <button className="secondary" type="button" onClick={() => void api.readNotifications().then(notices.reload).catch(failure => setError(message(failure)))}>Mark all as read</button>
    <ul className="student-list">{notices.value?.map(item => <li key={item.id}><strong>{item.title}</strong><span>{item.body}{item.read ? " · Read" : ""}</span></li>)}</ul>
  </section>;
}

export function WallPanel({api, student}: {api: Client; student: string}) {
  const contacts = useLoad(() => api.wallContacts(student), [api, student]);
  const [teacher, setTeacher] = useState("");
  const messages = useLoad(() => teacher ? api.wallMessages(student, teacher) : Promise.resolve([]), [api, student, teacher]);
  const [error, setError] = useState("");
  useEffect(() => { if (!teacher && contacts.value?.[0]) setTeacher(contacts.value[0].id); }, [contacts.value, teacher]);
  return <section className="card student-directory"><h2>Student wall</h2>
    <p className="muted">Messages stay inside the school. Teacher phone numbers are not shown.</p>
    {(error || contacts.error || messages.error) && <p className="error" role="alert">{error || contacts.error || messages.error}</p>}
    {!!contacts.value?.length && <label>Teacher<select value={teacher} onChange={event => setTeacher(event.target.value)}>{contacts.value.map(item => <option key={item.id} value={item.id}>{item.name} · {item.subject}</option>)}</select></label>}
    {!contacts.value?.length && <p className="muted">No teacher is assigned to this class yet.</p>}
    <ul className="student-list">{messages.value?.map(item => <li key={item.id}><span>{item.own ? "You" : "School"} · {item.body}</span></li>)}</ul>
    {teacher && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const body = String(new FormData(event.currentTarget).get("body"));
      void api.sendWallMessage({student_id: student, teacher_id: teacher, body}).then(() => { event.currentTarget.reset(); messages.reload(); }).catch(failure => setError(message(failure)));
    }}><label>Message<input name="body" required maxLength={2000}/></label><button className="primary">Send</button></form>}
  </section>;
}

export function EmployeesPanel({api}: {api: Client}) {
  const staff = useLoad(() => api.employees(), [api]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Employees</h2>
    <p className="muted">Payroll calculations are not included. Leave and attendance remain in their own sections.</p>
    {(error || staff.error) && <p className="error" role="alert">{error || staff.error}</p>}
    <label>Employee<select value={selected} onChange={event => setSelected(event.target.value)}><option value="">Select an employee</option>{staff.value?.map(item => <option key={item.id} value={item.id}>{item.name} · {item.role}</option>)}</select></label>
    {selected && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.saveEmployee({account_id: selected, department: String(data.get("department")), designation: String(data.get("designation")), joined_on: String(data.get("joined_on")), status: String(data.get("status")) as "Active"}).then(staff.reload).catch(failure => setError(message(failure)));
    }}>
      <label>Department<input name="department" required/></label>
      <label>Designation<input name="designation" required/></label>
      <label>Joined<input name="joined_on" type="date" required/></label>
      <label>Status<select name="status"><option>Active</option><option>On leave</option><option>Resigned</option></select></label>
      <button className="primary">Save profile</button>
    </form>}
    <ul className="student-list">{staff.value?.filter(item => item.designation).map(item => <li key={item.id}><strong>{item.name}</strong><span>{item.designation} · {item.department} · {item.status}</span></li>)}</ul>
  </section>;
}

export function VisitorsPanel({api}: {api: Client}) {
  const rows = useLoad(() => api.visitors(), [api]);
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Visitors</h2>
    {(error || rows.error) && <p className="error" role="alert">{error || rows.error}</p>}
    <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.addVisitor({visitor_name: String(data.get("visitor_name")), purpose: String(data.get("purpose")), host_name: String(data.get("host_name"))}).then(() => { event.currentTarget.reset(); rows.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Visitor<input name="visitor_name" required/></label>
      <label>Purpose<input name="purpose" required/></label>
      <label>Host<input name="host_name" required/></label>
      <button className="primary">Sign in</button>
    </form>
    <ul className="student-list">{rows.value?.map(item => <li key={item.id}><strong>{item.visitor_name}</strong><span>{item.purpose} · {item.host_name}{item.departed_at ? " · Left" : ""}</span>
      {!item.departed_at && <button className="secondary" type="button" onClick={() => void api.departVisitor(item.id).then(rows.reload).catch(failure => setError(message(failure)))}>Mark departure</button>}
    </li>)}</ul>
  </section>;
}

export function CertificatesPanel({api, student, admin = false}: {api: Client; student?: string; admin?: boolean}) {
  const rows = useLoad(() => api.certificates(admin && !student ? undefined : student), [api, student, admin]);
  const [error, setError] = useState("");
  return <section className="card student-directory"><h2>Certificates</h2>
    {(error || rows.error) && <p className="error" role="alert">{error || rows.error}</p>}
    {!admin && student && <form className="directory-add" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      void api.requestCertificate({student_id: student, kind: String(data.get("kind")) as "Bonafide", purpose: String(data.get("purpose"))}).then(() => { event.currentTarget.reset(); rows.reload(); }).catch(failure => setError(message(failure)));
    }}>
      <label>Type<select name="kind"><option>Bonafide</option><option>Transfer</option></select></label>
      <label>Purpose<input name="purpose" required/></label>
      <button className="primary">Request certificate</button>
    </form>}
    <ul className="student-list">{rows.value?.map(item => <li key={item.id}><strong>{item.kind} · {item.student_name}</strong><span>{item.purpose} · {item.status}</span>
      {admin && item.status === "Pending" && <><button className="primary" type="button" onClick={() => void api.decideCertificate(item.id, "approve", "Issued at the office").then(rows.reload).catch(failure => setError(message(failure)))}>Approve</button>
        <button className="secondary" type="button" onClick={() => void api.decideCertificate(item.id, "reject", "Not issued").then(rows.reload).catch(failure => setError(message(failure)))}>Reject</button></>}
    </li>)}</ul>
  </section>;
}

export function ReportsPanel({api}: {api: Client}) {
  const enrollment = useLoad(() => api.enrollmentReport(), [api]);
  const fees = useLoad(() => api.feesReport(), [api]);
  const [day, setDay] = useState("2026-12-07");
  const attendance = useLoad(() => api.attendanceReport(day), [api, day]);
  return <section className="card student-directory"><h2>Reports</h2>
    {fees.value && <p>Fees charged ₹{fees.value.charged} · paid ₹{fees.value.paid} · outstanding ₹{fees.value.outstanding}</p>}
    <p><a href="/api/school/reports/fees.csv">Download fee balances (CSV)</a></p>
    <label>Attendance date<input type="date" value={day} onChange={event => setDay(event.target.value)}/></label>
    <ul className="student-list">{attendance.value?.map(item => <li key={item.status}><strong>{item.status}</strong><span>{item.count}</span></li>)}</ul>
    <div className="directory-table-wrap"><table className="directory-table"><thead><tr><th scope="col">Class</th><th scope="col">Section</th><th scope="col">Students</th></tr></thead>
      <tbody>{enrollment.value?.map(item => <tr key={item.class_name + item.section_name}><td>{item.class_name}</td><td>{item.section_name}</td><td>{item.students}</td></tr>)}</tbody></table></div>
  </section>;
}

export function OfficePanel({api, academic}: {api: Client; academic?: AcademicSetup}) {
  const office = useLoad(() => api.office(), [api]);
  const students = useLoad(() => api.students(), [api]);
  const employees = useLoad(() => api.employees(), [api]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<unknown>, done: string) {
    event.preventDefault();
    setError("");
    try { await action(new FormData(event.currentTarget)); event.currentTarget.reset(); setNotice(done); office.reload(); }
    catch (failure) { setError(message(failure)); }
  }
  return <section className="card student-directory"><h2>School office</h2>
    <p className="muted">Promotion, hostel, stock, payroll, feature switches, and queued email, SMS, or phone alerts. Queued alerts stay on this server until a delivery provider is connected.</p>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    <form className="directory-add" onSubmit={event => void submit(event, data => api.promoteStudent(String(data.get("student_id")), String(data.get("section_id"))), "Student placed in the selected section.")}>
      <label>Student<select name="student_id">{students.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>New section<select name="section_id">{academic?.sections.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <button className="primary">Promote or move</button>
    </form>
    <form className="directory-add" onSubmit={event => void submit(event, data => api.addHostelRoom(String(data.get("name")), Number(data.get("capacity"))), "Room added.")}>
      <label>Room<input name="name" required maxLength={80}/></label>
      <label>Beds<input name="capacity" type="number" min={1} max={200} required/></label>
      <button className="secondary">Add hostel room</button>
    </form>
    {!!office.value?.rooms.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.assignHostelStay(String(data.get("student_id")), String(data.get("room_id"))), "Hostel bed saved.")}>
      <label>Student<select name="student_id">{students.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Room<select name="room_id">{office.value.rooms.map(item => <option key={item.id} value={item.id}>{item.name} · {item.occupied}/{item.capacity}</option>)}</select></label>
      <button className="secondary">Assign bed</button>
    </form>}
    <form className="directory-add" onSubmit={event => void submit(event, data => api.addInventoryItem(String(data.get("name")), String(data.get("sku"))), "Item added.")}>
      <label>Item<input name="name" required/></label>
      <label>SKU<input name="sku" required maxLength={40}/></label>
      <button className="secondary">Add stock item</button>
    </form>
    {!!office.value?.inventory.length && <form className="directory-add" onSubmit={event => void submit(event, data => api.moveInventory(String(data.get("item_id")), Number(data.get("delta")), String(data.get("note"))), "Stock updated.")}>
      <label>Item<select name="item_id">{office.value.inventory.map(item => <option key={item.id} value={item.id}>{item.name} · {item.quantity}</option>)}</select></label>
      <label>Change<input name="delta" type="number" required/></label>
      <label>Note<input name="note" required/></label>
      <button className="secondary">Update stock</button>
    </form>}
    <form className="directory-add" onSubmit={event => void submit(event, data => api.recordPayroll({account_id: String(data.get("account_id")), period: String(data.get("period")), basic: String(data.get("basic")), deduction: String(data.get("deduction") || "0")}), "Payslip recorded.")}>
      <label>Employee<select name="account_id">{employees.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Month<input name="period" required pattern="\\d{4}-\\d{2}" placeholder="2026-12"/></label>
      <label>Basic pay (₹)<input name="basic" required inputMode="decimal"/></label>
      <label>Deduction (₹)<input name="deduction" inputMode="decimal" placeholder="0"/></label>
      <button className="secondary">Record payslip</button>
    </form>
    <form className="directory-add" onSubmit={event => void submit(event, data => api.setFeatureFlag(String(data.get("key")), data.get("enabled") === "on"), "Feature switch saved.")}>
      <label>Feature key<input name="key" required pattern="[a-z0-9-]{2,40}" placeholder="hostel"/></label>
      <label>Enabled<input name="enabled" type="checkbox"/></label>
      <button className="secondary">Save switch</button>
    </form>
    <form className="directory-add" onSubmit={event => void submit(event, data => api.queueOutbound({channel: String(data.get("channel")) as "email" | "sms" | "push", destination: String(data.get("destination")), title: String(data.get("title")), body: String(data.get("body"))}), "Alert queued. It is not sent to a phone or inbox yet.")}>
      <label>Channel<select name="channel"><option value="email">Email</option><option value="sms">SMS</option><option value="push">Phone alert</option></select></label>
      <label>Destination<input name="destination" required/></label>
      <label>Title<input name="title" required/></label>
      <label>Message<input name="body" required/></label>
      <button className="secondary">Queue alert</button>
    </form>
    <form className="directory-add" onSubmit={event => void submit(event, data => {
      const start = String(data.get("start")).split(":");
      const end = String(data.get("end")).split(":");
      return api.setCommunicationHours(Number(start[0]) * 60 + Number(start[1]), Number(end[0]) * 60 + Number(end[1]));
    }, "Communication hours saved.")}>
      <label>Messages from<input name="start" type="time" required/></label>
      <label>Until<input name="end" type="time" required/></label>
      <button className="secondary">Save communication hours</button>
    </form>
    {!!office.value?.payroll.length && <ul className="student-list">{office.value.payroll.map(item => <li key={item.id}><strong>{item.period}</strong><span>Net ₹{item.net}</span></li>)}</ul>}
    {!!office.value?.outbound.length && <ul className="student-list">{office.value.outbound.map(item => <li key={item.id}><strong>{item.channel}</strong><span>{item.destination} · {item.status}</span></li>)}</ul>}
  </section>;
}

export function FamilyModules({api, student}: {api: Client; student: string}) {
  return <div className="attendance-workspace">
    <TransportPanel api={api} student={student}/>
    <LibraryPanel api={api} student={student}/>
    <GalleryPanel api={api} student={student}/>
    <HealthPanel api={api} student={student}/>
    <OtherPaymentsPanel api={api} student={student}/>
    <NotificationsPanel api={api}/>
    <WallPanel api={api} student={student}/>
    <CertificatesPanel api={api} student={student}/>
  </div>;
}
