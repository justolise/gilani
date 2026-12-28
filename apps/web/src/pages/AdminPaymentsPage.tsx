import React, { useEffect, useState } from "react";
import { CreditCard, RefreshCw, AlertTriangle, CheckCircle2, AlertCircle } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Badge, Button, EmptyState, Loader, PaginationBar } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type {
  AdminPaymentItem,
  AdminPaymentPriceVersion,
  StuckPaymentsResponse,
} from "../api/client";

const PAGE_SIZE = 20;

const findCurrentPrice = (
  prices: AdminPaymentPriceVersion[],
  planKey: "pro" | "topup",
): AdminPaymentPriceVersion | undefined => {
  const now = Date.now();
  return prices.find(
    (price) =>
      price.plan_key === planKey &&
      new Date(price.effective_from).getTime() <= now &&
      (price.effective_to === null || new Date(price.effective_to).getTime() > now),
  );
};

export const AdminPaymentsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [payments, setPayments] = useState<AdminPaymentItem[]>([]);
  const [page, setPage] = useState(1);
  const [stuckReport, setStuckReport] = useState<StuckPaymentsResponse | null>(null);
  const [paymentPrices, setPaymentPrices] = useState<AdminPaymentPriceVersion[]>([]);
  const [proPriceKes, setProPriceKes] = useState("");
  const [topupTokensPerKes, setTopupTokensPerKes] = useState("");
  const [topupMinimumKes, setTopupMinimumKes] = useState("");
  const [priceChangeReason, setPriceChangeReason] = useState("");
  const [savingPrice, setSavingPrice] = useState(false);
  const [loading, setLoading] = useState(true);
  const [checkingStuck, setCheckingStuck] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPayments = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listAdminPayments({
        limit: PAGE_SIZE,
        offset: (targetPage - 1) * PAGE_SIZE,
      });
      setPayments(Array.isArray(data) ? data : []);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load payment records.");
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
        const [data, priceData] = await Promise.all([
          api.listAdminPayments({
            limit: PAGE_SIZE,
            offset: (page - 1) * PAGE_SIZE,
          }),
          api.listAdminPaymentPriceVersions(),
        ]);
        if (!ignore) {
          setPayments(Array.isArray(data) ? data : []);
          setPaymentPrices(priceData.items);
          const activePro = findCurrentPrice(priceData.items, "pro");
          const activeTopup = findCurrentPrice(priceData.items, "topup");
          setProPriceKes(activePro?.amount_kes === null || activePro?.amount_kes === undefined
            ? ""
            : String(activePro.amount_kes));
          setTopupTokensPerKes(activeTopup?.tokens_per_kes === null || activeTopup?.tokens_per_kes === undefined
            ? ""
            : String(activeTopup.tokens_per_kes));
          setTopupMinimumKes(activeTopup?.minimum_amount_kes === null || activeTopup?.minimum_amount_kes === undefined
            ? ""
            : String(activeTopup.minimum_amount_kes));
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load payment records.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    init();
    return () => {
      ignore = true;
    };
  }, [api, toast, page]);

  const handleCheckStuck = async () => {
    setCheckingStuck(true);
    setError(null);
    try {
      const res = await api.checkStuckPayments(30);
      setStuckReport(res);
      toast.info(`Found ${res.stuck_count} stuck pending payment(s).`);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not run stuck payment check.");
      setError(msg);
      toast.error(msg);
    } finally {
      setCheckingStuck(false);
    }
  };

  const refreshPaymentPrices = async () => {
    const result = await api.listAdminPaymentPriceVersions();
    setPaymentPrices(result.items);
    const activePro = findCurrentPrice(result.items, "pro");
    const activeTopup = findCurrentPrice(result.items, "topup");
    setProPriceKes(activePro?.amount_kes == null ? "" : String(activePro.amount_kes));
    setTopupTokensPerKes(activeTopup?.tokens_per_kes == null ? "" : String(activeTopup.tokens_per_kes));
    setTopupMinimumKes(activeTopup?.minimum_amount_kes == null ? "" : String(activeTopup.minimum_amount_kes));
  };

  const handleSaveProPrice = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!priceChangeReason.trim() || priceChangeReason.trim().length < 10) {
      toast.error("Provide a reason of at least 10 characters for the price change.");
      return;
    }
    setSavingPrice(true);
    try {
      await api.createAdminPaymentPriceVersion({
        plan_key: "pro",
        amount_kes: Number(proPriceKes),
        tokens_per_kes: null,
        minimum_amount_kes: null,
        change_reason: priceChangeReason.trim(),
      });
      await refreshPaymentPrices();
      toast.success("Pro subscription price version published.");
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update the Pro subscription price."));
    } finally {
      setSavingPrice(false);
    }
  };

  const handleSaveTopupPrice = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!priceChangeReason.trim() || priceChangeReason.trim().length < 10) {
      toast.error("Provide a reason of at least 10 characters for the price change.");
      return;
    }
    setSavingPrice(true);
    try {
      await api.createAdminPaymentPriceVersion({
        plan_key: "topup",
        amount_kes: null,
        tokens_per_kes: Number(topupTokensPerKes),
        minimum_amount_kes: Number(topupMinimumKes),
        change_reason: priceChangeReason.trim(),
      });
      await refreshPaymentPrices();
      toast.success("Wallet top-up price version published.");
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update wallet top-up pricing."));
    } finally {
      setSavingPrice(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <CreditCard className="size-5 text-success" />
            <span>M-Pesa Payments &amp; Reconciliation</span>
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            Inspect payment transactions and check for pending checkouts older than 30 minutes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleCheckStuck}
            disabled={checkingStuck}
            className="gap-1.5"
          >
            <AlertTriangle className="size-3.5 text-warning" />
            <span>{checkingStuck ? "Checking…" : "Check Stuck Payments"}</span>
          </Button>
          <Button variant="outline" size="sm" onClick={() => loadPayments(page)} disabled={loading}>
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          </Button>
        </div>
      </div>

      <section className="grid gap-4 md:grid-cols-2">
        <Card className="space-y-3">
          <div>
            <h2 className="font-semibold text-foreground">Pro subscription price</h2>
            <p className="text-xs text-foreground-muted">
              Active version: {findCurrentPrice(paymentPrices, "pro")?.version ?? "Not configured"}
              {" · "}KES {paymentPrices.find((price) => price.plan_key === "pro" && price.effective_to === null)?.amount_kes ?? "—"}
            </p>
          </div>
          <form onSubmit={handleSaveProPrice} className="space-y-3">
            <label className="block text-xs font-medium">
              Monthly price (KES)
              <input
                className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                type="number"
                min="1"
                step="1"
                required
                value={proPriceKes}
                onChange={(event) => setProPriceKes(event.target.value)}
              />
            </label>
            <Button type="submit" size="sm" disabled={savingPrice || !proPriceKes.trim()}>
              Publish new Pro price
            </Button>
          </form>
        </Card>
        <Card className="space-y-3">
          <div>
            <h2 className="font-semibold text-foreground">Wallet top-up conversion</h2>
            <p className="text-xs text-foreground-muted">
              Active version: {findCurrentPrice(paymentPrices, "topup")?.version ?? "Not configured"}
              {" · "}{paymentPrices.find((price) => price.plan_key === "topup" && price.effective_to === null)?.tokens_per_kes?.toLocaleString() ?? "—"} credits/KES
              {" · "}minimum KES {paymentPrices.find((price) => price.plan_key === "topup" && price.effective_to === null)?.minimum_amount_kes ?? "—"}
            </p>
          </div>
          <form onSubmit={handleSaveTopupPrice} className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-xs font-medium">
                Credits per KES
                <input
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  type="number"
                  min="1"
                  step="1"
                  required
                  value={topupTokensPerKes}
                  onChange={(event) => setTopupTokensPerKes(event.target.value)}
                />
              </label>
              <label className="block text-xs font-medium">
                Minimum top-up (KES)
                <input
                  className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  type="number"
                  min="1"
                  step="1"
                  required
                  value={topupMinimumKes}
                  onChange={(event) => setTopupMinimumKes(event.target.value)}
                />
              </label>
            </div>
            <Button type="submit" size="sm" disabled={savingPrice || !topupTokensPerKes.trim() || !topupMinimumKes.trim()}>
              Publish top-up pricing
            </Button>
          </form>
        </Card>
      </section>
      <Card className="space-y-3">
        <div>
          <h2 className="font-semibold text-foreground">Payment price history</h2>
          <p className="text-xs text-foreground-muted">
            Published price versions are immutable. Only the previous version's effective end is closed.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-xs">
            <thead className="border-b border-border text-foreground-muted">
              <tr>
                <th className="px-3 py-2">Plan</th>
                <th className="px-3 py-2">Version</th>
                <th className="px-3 py-2">Price / conversion</th>
                <th className="px-3 py-2">Effective from</th>
                <th className="px-3 py-2">Effective to</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {paymentPrices.map((price) => (
                <tr key={price.id}>
                  <td className="px-3 py-2 capitalize">{price.plan_key}</td>
                  <td className="px-3 py-2">{price.version}</td>
                  <td className="px-3 py-2">
                    {price.plan_key === "pro"
                      ? `KES ${price.amount_kes ?? "—"}`
                      : `${price.tokens_per_kes?.toLocaleString() ?? "—"} credits/KES · min KES ${price.minimum_amount_kes ?? "—"}`}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">{new Date(price.effective_from).toLocaleString()}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{price.effective_to
                      ? new Date(price.effective_to).toLocaleString()
                      : new Date(price.effective_from).getTime() > Date.now()
                        ? "Scheduled"
                        : "Current"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card className="space-y-2">
        <label className="block text-xs font-medium">
          Reason for price change (required for audit)
          <input
            className="mt-1 w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
            minLength={10}
            maxLength={500}
            required
            value={priceChangeReason}
            onChange={(event) => setPriceChangeReason(event.target.value)}
            placeholder="Explain why this price version is changing"
          />
        </label>
        <p className="text-xs text-foreground-muted">
          New prices are effective immediately. Existing payment intents retain the price version and credit amount captured when checkout was created.
        </p>
      </Card>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs font-medium text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {stuckReport && (
        <Card
          className={`space-y-2 ${
            stuckReport.stuck_count > 0
              ? "border-warning/40 bg-warning/5"
              : "border-success/30 bg-success/5"
          }`}
        >
          <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
            {stuckReport.stuck_count > 0 ? (
              <AlertTriangle className="size-4 text-warning" />
            ) : (
              <CheckCircle2 className="size-4 text-success" />
            )}
            <span>
              Stuck Check Result: {stuckReport.stuck_count} pending payment
              {stuckReport.stuck_count === 1 ? "" : "s"} older than 30 minutes
            </span>
          </div>
          {stuckReport.payments.length > 0 && (
            <div className="space-y-1.5 pt-1">
              {stuckReport.payments.map((sp) => (
                <div
                  key={sp.id}
                  className="text-xs text-foreground-muted flex flex-wrap justify-between gap-2 border-t border-border/60 pt-1.5"
                >
                  <span>
                    {sp.user_display_name || sp.user_email || sp.user_id} — KES {sp.amount_kes} (
                    {sp.plan_key || "topup"})
                  </span>
                  <span className="font-mono">{sp.checkout_request_id || sp.id}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading payment records..." />
        </Card>
      ) : payments.length === 0 ? (
        <EmptyState
          icon={<CreditCard className="size-6" />}
          title="No payment transactions yet"
          description="M-Pesa checkout records will appear here once initiated."
        />
      ) : (
        <>
          <Card className="overflow-x-auto p-0">
            <table className="w-full min-w-160 text-left text-xs">
              <thead className="border-b border-border bg-surface-muted/50 text-foreground-muted uppercase">
                <tr>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">User</th>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">Plan</th>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">Amount</th>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">Status</th>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">Receipt</th>
                  <th className="px-4 py-3 font-semibold whitespace-nowrap">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {payments.map((p) => (
                  <tr key={p.id} className="hover:bg-surface-muted/30">
                    <td className="px-4 py-3 font-medium text-foreground max-w-45 truncate">
                      {p.user_display_name || p.user_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3 uppercase text-foreground-muted whitespace-nowrap">
                      {p.plan_key || "—"}
                    </td>
                    <td className="px-4 py-3 font-semibold text-foreground whitespace-nowrap">
                      KES {p.amount_kes}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Badge
                        variant={
                          p.status === "completed" || p.status === "paid"
                            ? "success"
                            : p.status === "failed"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {p.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-mono text-foreground-muted whitespace-nowrap">
                      {p.provider_receipt || "—"}
                    </td>
                    <td className="px-4 py-3 text-foreground-muted whitespace-nowrap">
                      {new Date(p.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <PaginationBar
            page={page}
            pageSize={PAGE_SIZE}
            itemCount={payments.length}
            loading={loading}
            onPageChange={(next) => setPage(next)}
          />
        </>
      )}
    </div>
  );
};
