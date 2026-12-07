import {type PaymentOrder, type createClient} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
type RazorpayResult = {razorpay_payment_id: string; razorpay_order_id: string; razorpay_signature: string};
type RazorpayCheckout = {open: () => void; on: (event: "payment.failed", handler: () => void) => void};

function loadRazorpay(): Promise<new (options: object) => RazorpayCheckout> {
  const existing = (window as Window & {Razorpay?: new (options: object) => RazorpayCheckout}).Razorpay;
  if (existing) return Promise.resolve(existing);
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => {
      const loaded = (window as Window & {Razorpay?: new (options: object) => RazorpayCheckout}).Razorpay;
      if (loaded) resolve(loaded);
      else reject(new Error("Razorpay checkout could not be loaded"));
    };
    script.onerror = () => reject(new Error("Razorpay checkout could not be loaded"));
    document.body.appendChild(script);
  });
}

function openRazorpay(order: PaymentOrder, description: string): Promise<RazorpayResult> {
  if (!order.key_id) return Promise.reject(new Error("Razorpay key is missing"));
  return loadRazorpay().then(Razorpay => new Promise((resolve, reject) => {
    const checkout = new Razorpay({
      key: order.key_id,
      amount: order.amount_paise,
      currency: "INR",
      order_id: order.provider_order_id,
      name: "Vedhansh Schools",
      description,
      handler: (response: RazorpayResult) => resolve(response),
      modal: {ondismiss: () => reject(new Error("The payment window was closed before the bank confirmed it"))},
    });
    checkout.on("payment.failed", () => reject(new Error("The bank did not confirm this payment")));
    checkout.open();
  }));
}

export async function completePayment(api: Client, order: PaymentOrder, description: string): Promise<PaymentOrder> {
  if (order.provider === "sandbox") return api.confirmSandboxPayment(order.id, "paid");
  const result = await openRazorpay(order, description);
  return api.verifyRazorpayPayment({
    order_id: order.id,
    provider_payment_id: result.razorpay_payment_id,
    signature: result.razorpay_signature,
  });
}
