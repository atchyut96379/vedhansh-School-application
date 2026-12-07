import {useEffect, useMemo, useState} from "react";
import {ActivityIndicator, Pressable, StyleSheet, Text, View} from "react-native";
import {type FeeLedger, createClient} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; border: string};

export function MobileFees({base, token, theme, student}: {base: string; token: string; theme: Theme; student: string}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [ledger, setLedger] = useState<FeeLedger>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    api.feeLedger(student).then(value => { if (active) setLedger(value); })
      .catch(failure => { if (active) setError(failure instanceof Error ? failure.message : "Could not load fees."); });
    return () => { active = false; };
  }, [api, student]);
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Fee balance</Text>
    {!ledger && !error && <ActivityIndicator accessibilityLabel="Loading fee balance"/>}
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {ledger && <>
      <Text style={{color: theme.ink}}>Charged ₹{ledger.charged}</Text>
      <Text style={{color: theme.ink}}>Paid ₹{ledger.paid}</Text>
      <Text style={{color: theme.ink, fontWeight: "800"}}>Outstanding ₹{ledger.outstanding}</Text>
      {!!notice && <Text style={{color: theme.ink}}>{notice}</Text>}
      {Number(ledger.outstanding) > 0 && <Pressable accessibilityRole="button" style={styles.button} onPress={() => void api.createPaymentOrder({
        student_id: student, purpose: "fee", amount: ledger.outstanding, idempotency_key: student + "-fee-" + Date.now(),
      }).then(order => order.provider === "sandbox" ? api.confirmSandboxPayment(order.id, "paid") : Promise.reject(new Error("Open the family portal in a browser to finish this Razorpay payment.")))
        .then(async paid => { setNotice("Test checkout recorded receipt " + paid.receipt_number + "."); setLedger(await api.feeLedger(student)); })
        .catch(failure => setError(failure instanceof Error ? failure.message : "Payment could not be completed."))}>
        <Text style={styles.buttonText}>Pay ₹{ledger.outstanding} in test checkout</Text>
      </Pressable>}
      <Text style={{color: theme.muted}}>Test checkout is not a live bank payment. Razorpay starts when its test keys are added.</Text>
      {ledger.charges.map(item => <Text key={item.id} style={{color: theme.ink}}>{item.label} · ₹{item.amount} · due {item.due_on}</Text>)}
      {ledger.payments.map(item => <Text key={item.id} style={{color: theme.muted}}>{item.receipt_number} · ₹{item.amount} · {item.method}</Text>)}
    </>}
  </View>;
}

const styles = StyleSheet.create({
  panel: {gap: 8},
  heading: {fontSize: 16, fontWeight: "800"},
  button: {backgroundColor: "#294fa3", borderRadius: 10, padding: 10, minHeight: 44, justifyContent: "center"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
