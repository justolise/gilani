import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import { ApiClientError } from "../api/client";
import {
  CreditCard,
  Smartphone,
  CheckCircle2,
  Clock,
  RefreshCw,
  AlertCircle,
  Zap,
} from "lucide-react";
import { Card, Badge, Button, Input, Modal, Loader } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import { trackAnalyticsEvent } from "../lib/analytics";
import type {
  MpesaInitiateResponse,
  PaymentHistoryItem,
  PaymentStatusResponse,
  PlanDetailsResponse,
  RateLimitStatusResponse,
  WalletBalanceResponse,
  AIUsageHistoryItem,
  AIMonthlySpendStatus,
} from "../api/client";

const AI_TASK_LABELS: Record<string, string> = {
  chat: "Chats",
  rag_query_embedding: "Embeddings",
  quiz_rag_embedding: "Embeddings",
  global_resource_embedding: "Embeddings",
  note_embedding: "Notes",
  study_plan_generation: "Planner",
  quiz_generation: "Quizzes",
  thread_title: "Title",
  audio_transcription: "Audio",
};

function formatAITaskLabel(taskType: string): string {
  return AI_TASK_LABELS[taskType] ?? taskType.replaceAll("_", " ");
}

export const BillingPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [wallet, setWallet] = useState<WalletBalanceResponse | null>(null);
  const [aiUsage, setAiUsage] = useState<AIUsageHistoryItem[]>([]);
  const [paymentHistory, setPaymentHistory] = useState<PaymentHistoryItem[]>([]);
  const [monthlySpend, setMonthlySpend] = useState<AIMonthlySpendStatus | null>(null);
  const [plans, setPlans] = useState<PlanDetailsResponse[]>([]);
  const [downloadingInvoiceId, setDownloadingInvoiceId] = useState<string | null>(null);
  const [quota, setQuota] = useState<RateLimitStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Payment initiation state
  const [payModalOpen, setPayModalOpen] = useState(false);
  const [selectedPayType, setSelectedPayType] = useState<"pro" | "topup">("pro");
  const [phone, setPhone] = useState("");
  const [topupAmount, setTopupAmount] = useState("100");
  const [initiating, setInitiating] = useState(false);
  const [payError, setPayError] = useState<string | null>(null);
  const [initiatedPayment, setInitiatedPayment] = useState<MpesaInitiateResponse | null>(null);
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatusResponse | null>(null);
  const [checkingStatus, setCheckingStatus] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState("");

  const loadBillingData = async () => {
    setError(null);
    try {
      const [walletRes, plansRes, quotaRes, usageRes, historyRes, spendRes] =
        await Promise.allSettled([
          api.getWallet(),
          api.listPlans(),
          api.getRateLimitStatus(),
          api.getAIUsageHistory(20),
          api.listMyPayments({ limit: 20, offset: 0 }),
          api.getMyAIMonthlySpend(),
        ]);
      if (walletRes.status === "fulfilled") setWallet(walletRes.value);
      if (plansRes.status === "fulfilled") setPlans(plansRes.value || []);
      if (quotaRes.status === "fulfilled") setQuota(quotaRes.value);
      if (usageRes.status === "fulfilled") setAiUsage(usageRes.value || []);
      if (historyRes.status === "fulfilled") setPaymentHistory(historyRes.value.items || []);
      if (spendRes.status === "fulfilled") setMonthlySpend(spendRes.value);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load subscription details.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    async function init() {
      try {
        const [walletRes, plansRes, quotaRes, usageRes, historyRes, spendRes] =
          await Promise.allSettled([
            api.getWallet(),
            api.listPlans(),
            api.getRateLimitStatus(),
            api.getAIUsageHistory(20),
            api.listMyPayments({ limit: 20, offset: 0 }),
            api.getMyAIMonthlySpend(),
          ]);
        if (ignore) return;
        if (walletRes.status === "fulfilled") setWallet(walletRes.value);
        if (plansRes.status === "fulfilled") setPlans(plansRes.value || []);
        if (quotaRes.status === "fulfilled") setQuota(quotaRes.value);
        if (usageRes.status === "fulfilled") setAiUsage(usageRes.value || []);
        if (historyRes.status === "fulfilled") setPaymentHistory(historyRes.value.items || []);
        if (spendRes.status === "fulfilled") setMonthlySpend(spendRes.value);
      } catch (err: unknown) {
        if (!ignore) {
          setError(getFriendlyErrorMessage(err, "Unable to load billing information."));
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    init();
    return () => {
      ignore = true;
    };
  }, [api]);

  const openPaymentModal = (type: "pro" | "topup") => {
    const hasUnresolvedPayment =
      initiatedPayment &&
      paymentStatus?.status !== "completed" &&
      paymentStatus?.status !== "failed";
    if (initiating || hasUnresolvedPayment) {
      setPayModalOpen(true);
      toast.info(
        initiating
          ? "Your M-Pesa request is still being submitted."
          : "Check your existing M-Pesa payment before starting another one.",
      );
      return;
    }

    const selectedPlan = plans.find(
      (plan) => plan.id.toLowerCase() === type || plan.label.toLowerCase().includes(type),
    );
    const checkoutValue =
      type === "topup" ? Math.max(10, Number(topupAmount) || 100) : selectedPlan?.price_kes;
    trackAnalyticsEvent("begin_checkout", {
      currency: "KES",
      ...(checkoutValue !== undefined ? { value: checkoutValue } : {}),
      items: [
        {
          item_id: type,
          item_name: type === "pro" ? "GilaniAI Pro subscription" : "GilaniAI token top-up",
        },
      ],
    });
    setSelectedPayType(type);
    setIdempotencyKey((current) => current || crypto.randomUUID());
    setPayError(null);
    setInitiatedPayment(null);
    setPaymentStatus(null);
    setPayModalOpen(true);
  };

  const handleInitiatePayment = async (e: React.FormEvent) => {
    e.preventDefault();
    setInitiating(true);
    setPayError(null);

    try {
      const res = await api.initiateMpesaPayment({
        phone: phone.trim(),
        plan: selectedPayType,
        idempotency_key: idempotencyKey,
        amount: selectedPayType === "topup" ? Math.max(10, Number(topupAmount) || 100) : undefined,
      });
      setInitiatedPayment(res);
      toast.info("M-Pesa prompt sent to your phone.");
    } catch (err: unknown) {
      // A definite client error means Daraja did not accept this checkout.
      // Keep the key for ambiguous/server/network failures to prevent duplicates.
      if (
        err instanceof ApiClientError &&
        err.status >= 400 &&
        err.status < 500 &&
        err.status !== 409
      ) {
        setIdempotencyKey(crypto.randomUUID());
      }
      const msg = getFriendlyErrorMessage(err, "Could not start M-Pesa payment right now.");
      setPayError(msg);
      toast.error(msg);
    } finally {
      setInitiating(false);
    }
  };

  const handleDownloadInvoice = async (paymentId: string) => {
    setDownloadingInvoiceId(paymentId);
    try {
      const blob = await api.downloadPaymentInvoice(paymentId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `GilaniAI-Invoice-${paymentId.slice(0, 8).toUpperCase()}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to download invoice."));
    } finally {
      setDownloadingInvoiceId(null);
    }
  };

  const handleCheckPaymentStatus = async () => {
    if (!initiatedPayment) return;
    setCheckingStatus(true);
    setPayError(null);
    try {
      const statusRes = await api.getPaymentStatus(initiatedPayment.payment_id);
      setPaymentStatus(statusRes);
      if (statusRes.status === "completed" || statusRes.status === "paid") {
        const purchaseKey = `gilani_purchase_tracked_${statusRes.id}`;
        let alreadyTracked = false;
        try {
          alreadyTracked = localStorage.getItem(purchaseKey) === "1";
        } catch {
          // Tracking deduplication is best-effort when browser storage is unavailable.
        }
        if (!alreadyTracked) {
          const tracked = trackAnalyticsEvent("purchase", {
            transaction_id: statusRes.id,
            value: statusRes.amount_kes,
            currency: "KES",
            items: [
              {
                item_id: statusRes.plan_key || initiatedPayment.plan,
                item_name: statusRes.plan_key || initiatedPayment.plan,
              },
            ],
          });
          if (tracked) {
            try {
              localStorage.setItem(purchaseKey, "1");
            } catch {
              // Payment confirmation must not depend on analytics storage.
            }
          }
        }
        toast.success("Payment confirmed!");
        await loadBillingData();
      }
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not check payment status right now.");
      setPayError(msg);
      toast.error(msg);
    } finally {
      setCheckingStatus(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
            Subscription &amp; Payments
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            Manage your study plan, daily usage quota, and M-Pesa token top-ups.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadBillingData} disabled={loading}>
          <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading subscription and usage..." />
        </Card>
      ) : (
        <>
          {/* Current Plan & Usage Summary */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <Card className="space-y-4">
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div className="flex items-center gap-2">
                  <CreditCard className="size-4 text-primary" />
                  <h2 className="text-sm font-semibold text-foreground">Current Account Plan</h2>
                </div>
                <Badge
                  variant={wallet?.active_plan === "pro" ? "success" : "neutral"}
                  className="capitalize"
                >
                  {wallet?.active_plan || "free"} Plan
                </Badge>
              </div>

              <dl className="space-y-2.5 text-xs">
                <div className="flex justify-between">
                  <dt className="text-foreground-muted">Purchased credits</dt>
                  <dd className="font-semibold text-foreground">
                    {wallet?.purchased_credits ?? wallet?.balance_tokens ?? 0}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-foreground-muted">Monthly included credits</dt>
                  <dd className="font-semibold text-foreground">
                    {wallet?.included_credits_remaining ?? 0}
                  </dd>
                </div>
                {wallet?.included_period_end && (
                  <div className="flex justify-between">
                    <dt className="text-foreground-muted">Allowance renews</dt>
                    <dd className="font-medium text-foreground">
                      {new Date(wallet.included_period_end).toLocaleDateString()}
                    </dd>
                  </div>
                )}
                {wallet?.plan_expires_at && (
                  <div className="flex justify-between">
                    <dt className="text-foreground-muted">Plan Renews / Expires</dt>
                    <dd className="font-medium text-foreground">
                      {new Date(wallet.plan_expires_at).toLocaleDateString()}
                    </dd>
                  </div>
                )}
              </dl>

              {wallet?.billing_hold && (
                <div
                  role="alert"
                  className="rounded-lg border border-warning/30 bg-warning/10 p-3 text-xs text-warning"
                >
                  AI usage is temporarily paused while an earlier usage charge is reviewed. Contact
                  support if this status persists.
                </div>
              )}

              <div className="pt-2 flex flex-wrap gap-2">
                {wallet?.active_plan !== "pro" && (
                  <Button size="sm" onClick={() => openPaymentModal("pro")}>
                    <Zap className="size-3.5" />
                    <span>
                      Upgrade to Pro (KES{" "}
                      {plans.find((plan) => plan.id === "pro")?.price_kes ?? "—"})
                    </span>
                  </Button>
                )}
                <Button variant="outline" size="sm" onClick={() => openPaymentModal("topup")}>
                  <Smartphone className="size-3.5" />
                  <span>Top Up Tokens via M-Pesa</span>
                </Button>
              </div>
            </Card>

            <Card className="space-y-4">
              <div className="flex items-center justify-between border-b border-border pb-3">
                <h2 className="text-sm font-semibold text-foreground">Daily Usage Quota</h2>
                <span className="text-[11px] text-foreground-muted">Resets daily (EAT)</span>
              </div>

              {quota ? (
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-xl bg-surface-muted/60 border border-border p-3">
                    <span className="text-foreground-muted block">AI Messages</span>
                    <span className="text-base font-bold text-foreground">
                      {quota.daily_messages_remaining} / {quota.daily_messages_limit}
                    </span>
                  </div>
                  <div className="rounded-xl bg-surface-muted/60 border border-border p-3">
                    <span className="text-foreground-muted block">Quizzes</span>
                    <span className="text-base font-bold text-foreground">
                      {quota.daily_quizzes_remaining} / {quota.daily_quizzes_limit}
                    </span>
                  </div>
                  <div className="rounded-xl bg-surface-muted/60 border border-border p-3">
                    <span className="text-foreground-muted block">Study Plans</span>
                    <span className="text-base font-bold text-foreground">
                      {quota.daily_planners_remaining} / {quota.daily_planners_limit}
                    </span>
                  </div>
                  <div className="rounded-xl bg-surface-muted/60 border border-border p-3">
                    <span className="text-foreground-muted block">Note Summaries</span>
                    <span className="text-base font-bold text-foreground">
                      {quota.daily_notes_remaining} / {quota.daily_notes_limit}
                    </span>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-foreground-muted">
                  Usage metrics unavailable right now.
                </p>
              )}
            </Card>
          </div>

          <Card className="space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-foreground">Recent AI usage</h2>
              <p className="text-xs text-foreground-muted">
                Provider calls are grouped by operation for billing; exact quotes are shown before
                final credit rounding.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-170 text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-foreground-muted">
                    <th className="p-2">When</th>
                    <th className="p-2">Task</th>
                    <th className="p-2">Model</th>
                    <th className="p-2">Tokens</th>
                    <th className="p-2">Usage status</th>
                    <th className="p-2">Exact credit quote</th>
                  </tr>
                </thead>
                <tbody>
                  {aiUsage.map((item, index) => (
                    <tr
                      key={`${item.operation_id}:${item.created_at}:${index}`}
                      className="border-b border-border/60"
                    >
                      <td className="p-2 whitespace-nowrap">
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td className="p-2">{formatAITaskLabel(item.task_type)}</td>
                      <td className="p-2">{item.display_name ?? "—"}</td>
                      <td className="p-2">{item.total_tokens.toLocaleString()}</td>
                      <td className="p-2 capitalize">
                        {item.status} · {item.usage_source.replaceAll("_", " ")}
                      </td>
                      <td className="p-2">{item.quoted_customer_charge_exact ?? "Not priced"}</td>
                    </tr>
                  ))}
                  {aiUsage.length === 0 && (
                    <tr>
                      <td colSpan={6} className="p-4 text-center text-foreground-muted">
                        No AI usage events recorded yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Card>

          {monthlySpend && (
            <Card className="p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-foreground">Monthly AI Credit Spend</h2>
                <p className="text-xs text-foreground-muted">
                  Period {monthlySpend.period_start} to {monthlySpend.period_end}
                </p>
              </div>
              <div className="text-right">
                <p className="text-sm font-bold text-foreground">
                  {monthlySpend.spent_credits.toLocaleString()}
                  {monthlySpend.monthly_credit_spend_cap !== null &&
                  monthlySpend.monthly_credit_spend_cap !== undefined
                    ? ` / ${monthlySpend.monthly_credit_spend_cap.toLocaleString()} credits`
                    : " credits used (no cap)"}
                </p>
                {monthlySpend.remaining_credits !== null &&
                  monthlySpend.remaining_credits !== undefined && (
                    <p className="text-xs text-foreground-muted">
                      {monthlySpend.remaining_credits.toLocaleString()} credits remaining this month
                    </p>
                  )}
              </div>
            </Card>
          )}

          <Card className="space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-foreground">Payment History & Receipts</h2>
              <p className="text-xs text-foreground-muted">
                All M-Pesa checkout attempts and confirmed receipts for your account.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-160 text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-foreground-muted">
                    <th className="p-2">Date</th>
                    <th className="p-2">Purpose</th>
                    <th className="p-2">Amount</th>
                    <th className="p-2">Credits</th>
                    <th className="p-2">Status</th>
                    <th className="p-2">Receipt</th>
                    <th className="p-2">Invoice</th>
                  </tr>
                </thead>
                <tbody>
                  {paymentHistory.map((item) => (
                    <tr key={item.id} className="border-b border-border/60">
                      <td className="p-2 whitespace-nowrap">
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td className="p-2 uppercase">{item.plan_key || "topup"}</td>
                      <td className="p-2 font-semibold">
                        {item.currency} {item.amount_kes.toLocaleString()}
                      </td>
                      <td className="p-2">
                        {item.topup_credits > 0 ? `+${item.topup_credits.toLocaleString()}` : "—"}
                      </td>
                      <td className="p-2">
                        <Badge
                          variant={
                            item.status === "completed"
                              ? "success"
                              : item.status === "failed"
                                ? "danger"
                                : "warning"
                          }
                        >
                          {item.status}
                        </Badge>
                      </td>
                      <td className="p-2 font-mono">{item.provider_receipt || "—"}</td>
                      <td className="p-2">
                        {item.status === "completed" ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={downloadingInvoiceId === item.id}
                            onClick={() => void handleDownloadInvoice(item.id)}
                          >
                            {downloadingInvoiceId === item.id ? "Downloading..." : "PDF"}
                          </Button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))}
                  {paymentHistory.length === 0 && (
                    <tr>
                      <td colSpan={7} className="p-4 text-center text-foreground-muted">
                        No payment transactions yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Available Plans */}
          {plans.length > 0 && (
            <div className="space-y-4">
              <h2 className="text-xs font-bold text-foreground-muted uppercase tracking-wider">
                Available Plans
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {plans.map((plan) => {
                  const isCurrent = wallet?.active_plan === plan.id;
                  return (
                    <Card
                      key={plan.id}
                      className={`flex flex-col justify-between p-6 space-y-5 ${
                        plan.id === "pro" ? "border-primary/40" : ""
                      }`}
                    >
                      <div className="space-y-3">
                        <div className="flex items-center justify-between">
                          <h3 className="text-lg font-bold font-serif text-foreground">
                            {plan.label}
                          </h3>
                          {isCurrent && <Badge variant="success">Current Plan</Badge>}
                        </div>
                        <p className="text-2xl font-bold text-foreground">
                          {plan.price_kes === 0 ? "Free" : `KES ${plan.price_kes}/mo`}
                        </p>
                        <p className="text-xs text-foreground-muted">{plan.description}</p>
                        <ul className="space-y-2 pt-2">
                          {(plan.features || []).map((feat) => (
                            <li
                              key={feat}
                              className="flex items-start gap-2 text-xs text-foreground"
                            >
                              <CheckCircle2 className="size-3.5 text-success shrink-0 mt-0.5" />
                              <span>{feat}</span>
                            </li>
                          ))}
                        </ul>
                      </div>

                      {plan.id === "pro" && !isCurrent && (
                        <Button className="w-full" onClick={() => openPaymentModal("pro")}>
                          Pay KES {plan.price_kes} with M-Pesa
                        </Button>
                      )}
                    </Card>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}

      {/* M-Pesa Payment Modal */}
      <Modal
        isOpen={payModalOpen}
        onClose={() => setPayModalOpen(false)}
        title={selectedPayType === "pro" ? "Upgrade to Pro via M-Pesa" : "Top Up Tokens via M-Pesa"}
        description="You will receive an M-Pesa STK push prompt on your phone to authorize payment."
      >
        <div className="space-y-4">
          {payError && (
            <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
              {payError}
            </div>
          )}

          {!initiatedPayment ? (
            <form onSubmit={handleInitiatePayment} className="space-y-4">
              <Input
                label="M-Pesa Phone Number"
                type="tel"
                required
                placeholder="0712 345 678 or +254712345678"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />

              {selectedPayType === "topup" && (
                <div className="space-y-1.5">
                  <Input
                    label={`Amount (KES, minimum ${plans.find((plan) => plan.id === "pro")?.topup_min_kes ?? "unavailable"})`}
                    type="number"
                    min={plans.find((plan) => plan.id === "pro")?.topup_min_kes ?? 1}
                    required
                    value={topupAmount}
                    onChange={(e) => setTopupAmount(e.target.value)}
                  />
                  <p className="text-[11px] text-foreground-muted">
                    Rate:{" "}
                    {plans
                      .find((plan) => plan.id === "pro")
                      ?.topup_tokens_per_kes?.toLocaleString() ?? "—"}{" "}
                    tokens per KES. Unused top-up tokens never expire and are non-refundable.
                  </p>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPayModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" size="sm" disabled={initiating || !phone.trim()}>
                  {initiating ? "Sending STK Push..." : "Send M-Pesa Prompt"}
                </Button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-warning/30 bg-warning/10 p-4 text-xs space-y-1.5">
                <div className="flex items-center gap-2 font-semibold text-foreground">
                  <Clock className="size-4 text-warning" />
                  <span>
                    Status:{" "}
                    <span className="capitalize">
                      {paymentStatus ? paymentStatus.status : "Pending confirmation on phone"}
                    </span>
                  </span>
                </div>
                <p className="text-foreground-muted">{initiatedPayment.customer_message}</p>
                {paymentStatus?.provider_receipt && (
                  <p className="font-mono text-foreground pt-1">
                    Receipt: {paymentStatus.provider_receipt}
                  </p>
                )}
              </div>

              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setPayModalOpen(false)}
                >
                  Close
                </Button>
                <Button
                  type="button"
                  size="sm"
                  onClick={handleCheckPaymentStatus}
                  disabled={checkingStatus}
                >
                  <RefreshCw className={`size-3.5 ${checkingStatus ? "animate-spin" : ""}`} />
                  <span>{checkingStatus ? "Checking..." : "Verify Payment Status"}</span>
                </Button>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
};
