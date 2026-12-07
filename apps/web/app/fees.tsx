"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type ClassRecord, type FeeLedger, type FeeSummary, type Student, type createClient, feeCategories, feeMethods} from "@vedhansh/api-client";
import {completePayment} from "./checkout";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const money = /^\d+(\.\d{1,2})?$/;

export function FeesPanel({api, classes = [], student}: {api: Client; classes?: ClassRecord[]; student?: string}) {
  const [summary, setSummary] = useState<FeeSummary>();
  const [students, setStudents] = useState<Student[]>();
  const [selected, setSelected] = useState(student ?? "");
  const [ledger, setLedger] = useState<FeeLedger>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const admin = !student;

  useEffect(() => {
    let mounted = true;
    const requests: Promise<void>[] = [];
    if (admin) {
      requests.push(api.feeSummary().then(value => { if (mounted) setSummary(value); }));
      requests.push(api.students().then(rows => { if (mounted) setStudents(rows); }));
    }
    Promise.all(requests).catch(failure => { if (mounted) setError(message(failure)); });
    return () => { mounted = false; };
  }, [api, admin]);

  useEffect(() => {
    if (!selected) return;
    let mounted = true;
    api.feeLedger(selected).then(value => { if (mounted) setLedger(value); })
      .catch(failure => { if (mounted) setError(message(failure)); });
    return () => { mounted = false; };
  }, [api, selected]);

  async function run(task: () => Promise<string>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setNotice(await task());
      if (admin) setSummary(await api.feeSummary());
      if (selected) setLedger(await api.feeLedger(selected));
    } catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }

  function assign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      const result = await api.assignFee({
        class_id: String(data.get("class_id")),
        category: String(data.get("category")) as FeeLedger["charges"][number]["category"],
        label: String(data.get("label")),
        amount: String(data.get("amount")),
        due_on: String(data.get("due_on")),
      });
      form.reset();
      return `Fee assigned to ${result.assigned} enrolled ${result.assigned === 1 ? "student" : "students"}.`;
    });
  }

  function pay(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      const receipt = await api.recordFeePayment({
        student_id: selected,
        amount: String(data.get("amount")),
        method: String(data.get("method")) as "Cash" | "Bank transfer" | "Cheque",
        reference: String(data.get("reference") ?? ""),
        note: String(data.get("note") ?? ""),
      });
      form.reset();
      return `Receipt ${receipt.receipt_number} recorded.`;
    });
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{admin ? "School fees" : "Fee balance"}</h2></header>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {admin && summary && <p>Charged ₹{summary.charged} · Paid ₹{summary.paid} · Outstanding ₹{summary.outstanding}</p>}
    {!admin && ledger && <p>Annual charges ₹{ledger.charged} · Paid ₹{ledger.paid} · Outstanding ₹{ledger.outstanding}</p>}
    {admin && <form className="directory-add" onSubmit={assign}>
      <label>Class<select name="class_id" required>{classes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Category<select name="category">{feeCategories.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Description<input name="label" maxLength={160} required/></label>
      <label>Amount (₹)<input name="amount" inputMode="decimal" pattern="\\d+(\\.\\d{1,2})?" required/></label>
      <label>Due date<input name="due_on" type="date" required/></label>
      <button className="primary" disabled={busy || classes.length === 0}>Assign to enrolled students</button>
    </form>}
    {admin && <label>Student<select value={selected} onChange={event => { setSelected(event.target.value); setLedger(undefined); }}>
      <option value="">Select a student</option>
      {students?.map(item => <option key={item.id} value={item.id}>{item.name} · {item.admission_number}</option>)}
    </select></label>}
    {selected && !ledger && !error && <p role="status">Loading fee ledger…</p>}
    {ledger && <>
      <h3>Charges</h3>
      {ledger.charges.length === 0 && <p className="muted">No fee charges for this student.</p>}
      {!!ledger.charges.length && <div className="directory-table-wrap"><table className="directory-table">
        <thead><tr><th scope="col">Description</th><th scope="col">Category</th><th scope="col">Due</th><th scope="col">Amount</th></tr></thead>
        <tbody>{ledger.charges.map(item => <tr key={item.id}><th scope="row">{item.label}</th><td>{item.category}</td>
          <td><time dateTime={item.due_on}>{item.due_on}</time></td><td>₹{item.amount}</td></tr>)}</tbody>
      </table></div>}
      <h3>Receipts</h3>
      {ledger.payments.length === 0 && <p className="muted">No payments recorded.</p>}
      {!!ledger.payments.length && <ul className="student-list">{ledger.payments.map(item => <li key={item.id}>
        <strong>{item.receipt_number}</strong><span>₹{item.amount} · {item.method}{item.reference ? " · " + item.reference : ""}</span>
      </li>)}</ul>}
      {!!ledger.adjustments.length && <ul className="student-list">{ledger.adjustments.map(item => <li key={item.id}>
        <strong>{item.kind}</strong><span>₹{item.amount} · {item.reason}</span>
      </li>)}</ul>}
      {admin && <form className="directory-add" onSubmit={event => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        void run(async () => {
          const result = await api.recordFeeAdjustment({
            student_id: selected, kind: String(data.get("kind")) as "discount" | "penalty" | "refund",
            amount: String(data.get("amount")), reason: String(data.get("reason")),
          });
          form.reset();
          return `Adjustment recorded. Outstanding is now ₹${result.outstanding}.`;
        });
      }}>
        <label>Adjustment<select name="kind"><option value="discount">Discount</option><option value="penalty">Penalty</option><option value="refund">Refund</option></select></label>
        <label>Amount (₹)<input name="amount" inputMode="decimal" required pattern={money.source}/></label>
        <label>Reason<input name="reason" required maxLength={500}/></label>
        <button className="secondary" disabled={busy}>Record adjustment</button>
      </form>}
      {admin && Number(ledger.outstanding) > 0 && <form className="directory-add" onSubmit={pay}>
        <label>Amount (₹)<input name="amount" inputMode="decimal" required pattern={money.source}/></label>
        <label>Method<select name="method">{feeMethods.map(item => <option key={item}>{item}</option>)}</select></label>
        <label>Reference<input name="reference" maxLength={160} placeholder="Required for cheque or transfer"/></label>
        <label>Note<input name="note" maxLength={1000}/></label>
        <button className="primary" disabled={busy}>Record offline payment</button>
      </form>}
      {!admin && Number(ledger.outstanding) > 0 && <button className="primary" type="button" disabled={busy} onClick={() => void run(async () => {
        const order = await api.createPaymentOrder({student_id: selected, purpose: "fee", amount: ledger.outstanding, idempotency_key: selected + "-fee-" + Date.now()});
        const paid = await completePayment(api, order, "School fee");
        return order.provider === "sandbox"
          ? "Test checkout recorded receipt " + paid.receipt_number + ". This is not a live bank payment."
          : "Receipt " + paid.receipt_number + " recorded after Razorpay confirmed the payment.";
      })}>Pay ₹{ledger.outstanding}</button>}
      {!admin && <p className="muted">Card, UPI, and net banking open in Razorpay test mode when the test keys are configured. Otherwise this records a test receipt on this server.</p>}
    </>}
  </section>;
}
