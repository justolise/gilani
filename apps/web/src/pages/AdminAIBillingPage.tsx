import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type {
  AIModelItem,
  AIModelPriceItem,
  AIPlanEntitlement,
  AIRoutingPolicyItem,
  AIRoutingPolicyPayload,
  AIRoutingTaskType,
  AIReservationReviewItem,
  AIUsageReportRow,
  AIProviderInvoice,
  AIProviderInvoiceImportPayload,
  AIProviderInvoiceReconciliation,
  AIProviderSpendLimit,
  AIProviderSpendLimitPayload,
} from "../api/client";

const TASK_OPTIONS = [
  "chat",
  "quiz_generation",
  "study_plan_generation",
  "thread_title",
  "rag_query_embedding",
  "quiz_rag_embedding",
  "note_embedding",
  "global_resource_embedding",
  "audio_transcription",
];

const ROUTING_TASK_OPTIONS: AIRoutingTaskType[] = [
  "chat",
  "quiz_generation",
  "study_plan_generation",
  "thread_title",
  "rag_query_embedding",
  "quiz_rag_embedding",
  "note_embedding",
  "audio_transcription",
];

const fieldClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground";
const labelClass = "mb-1 block text-xs font-semibold text-foreground-muted";

export const AdminAIBillingPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [models, setModels] = useState<AIModelItem[]>([]);
  const [prices, setPrices] = useState<AIModelPriceItem[]>([]);
  const [plans, setPlans] = useState<AIPlanEntitlement[]>([]);
  const [routingPolicies, setRoutingPolicies] = useState<AIRoutingPolicyItem[]>([]);
  const [usage, setUsage] = useState<AIUsageReportRow[]>([]);
  const [reservations, setReservations] = useState<AIReservationReviewItem[]>([]);
  const [providerInvoices, setProviderInvoices] = useState<AIProviderInvoice[]>([]);
  const [spendLimits, setSpendLimits] = useState<AIProviderSpendLimit[]>([]);
  const [spendLimitDrafts, setSpendLimitDrafts] = useState<
    Record<string, AIProviderSpendLimitPayload>
  >({});
  const [invoiceReconciliation, setInvoiceReconciliation] =
    useState<AIProviderInvoiceReconciliation | null>(null);
  const [invoiceProviderKey, setInvoiceProviderKey] =
    useState<AIProviderInvoiceImportPayload["provider_key"]>("gemini");
  const [invoiceReference, setInvoiceReference] = useState("");
  const [invoicePeriodStart, setInvoicePeriodStart] = useState("");
  const [invoicePeriodEnd, setInvoicePeriodEnd] = useState("");
  const [invoiceSourceReference, setInvoiceSourceReference] = useState("");
  const [invoiceLinesText, setInvoiceLinesText] = useState("");
  const [selectedModelId, setSelectedModelId] = useState("");
  const [selectedPlanKey, setSelectedPlanKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [providerKey, setProviderKey] = useState("gemini");
  const [modelKey, setModelKey] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [supportedTasks, setSupportedTasks] = useState<string[]>(["chat"]);
  const [modelContextWindowTokens, setModelContextWindowTokens] = useState("");
  const [modelMaxOutputTokens, setModelMaxOutputTokens] = useState("");
  const [editContextWindowTokens, setEditContextWindowTokens] = useState("");
  const [editMaxOutputTokens, setEditMaxOutputTokens] = useState("");
  const [embeddingDimensions, setEmbeddingDimensions] = useState("768");
  const [inputUsd, setInputUsd] = useState("");
  const [outputUsd, setOutputUsd] = useState("");
  const [inputCredits, setInputCredits] = useState("");
  const [outputCredits, setOutputCredits] = useState("");
  const [cachedUsd, setCachedUsd] = useState("");
  const [reasoningUsd, setReasoningUsd] = useState("");
  const [cacheWriteUsd, setCacheWriteUsd] = useState("");
  const [cachedCredits, setCachedCredits] = useState("");
  const [reasoningCredits, setReasoningCredits] = useState("");
  const [cacheWriteCredits, setCacheWriteCredits] = useState("");
  const [audioInputUsd, setAudioInputUsd] = useState("");
  const [audioInputCredits, setAudioInputCredits] = useState("");
  const [audioMinuteUsd, setAudioMinuteUsd] = useState("");
  const [audioMinuteCredits, setAudioMinuteCredits] = useState("");
  const [audioOutputMinuteUsd, setAudioOutputMinuteUsd] = useState("");
  const [audioOutputMinuteCredits, setAudioOutputMinuteCredits] = useState("");
  const [priceSourceReference, setPriceSourceReference] = useState("");
  const [monthlyCredits, setMonthlyCredits] = useState("0");
  const [operationCap, setOperationCap] = useState("0");
  const [monthlySpendCap, setMonthlySpendCap] = useState("");
  const [planEnabled, setPlanEnabled] = useState(true);
  const [billingEnabled, setBillingEnabled] = useState(false);
  const [selectedPolicyKey, setSelectedPolicyKey] = useState("");
  const [policyTaskType, setPolicyTaskType] = useState<AIRoutingTaskType>("chat");
  const [policyPlanKey, setPolicyPlanKey] = useState("*");
  const [policyPrimaryModelId, setPolicyPrimaryModelId] = useState("");
  const [policyFallbackModelIds, setPolicyFallbackModelIds] = useState<string[]>([]);
  const [policyAllowFallback, setPolicyAllowFallback] = useState(true);
  const [policyMaxInputTokens, setPolicyMaxInputTokens] = useState("8192");
  const [policyMaxOutputTokens, setPolicyMaxOutputTokens] = useState("2048");
  const [policyMaxCostUsd, setPolicyMaxCostUsd] = useState("0.05");
  const [policyMaxCredits, setPolicyMaxCredits] = useState("");
  const [policyEnabled, setPolicyEnabled] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [modelRows, planRows, policyRows, usageRows, reviewRows, invoiceRows, spendLimitRows] =
        await Promise.all([
          api.listAIModels(),
          api.listAIPlanEntitlements(),
          api.listAIRoutingPolicies(),
          api.getAIUsageReport(),
          api.listAIReservationsForReview(),
          api.listAIProviderInvoices(),
          api.listAIProviderSpendLimits(),
        ]);
      setModels(modelRows);
      setPlans(planRows);
      setRoutingPolicies(policyRows);
      setUsage(usageRows);
      setReservations(reviewRows);
      setProviderInvoices(invoiceRows);
      setSpendLimits(spendLimitRows);
      setSpendLimitDrafts(
        Object.fromEntries(
          spendLimitRows.map((item) => [
            item.provider_key,
            { monthly_limit_usd: item.monthly_limit_usd, enabled: item.enabled },
          ]),
        ),
      );
      setSelectedModelId((current) =>
        current && modelRows.some((item) => item.id === current)
          ? current
          : (modelRows[0]?.id ?? ""),
      );
      const nextPlanKey =
        selectedPlanKey && planRows.some((item) => item.plan_key === selectedPlanKey)
          ? selectedPlanKey
          : (planRows[0]?.plan_key ?? "");
      setSelectedPlanKey(nextPlanKey);
      const selectedPlan = planRows.find((item) => item.plan_key === nextPlanKey);
      if (selectedPlan) {
        setMonthlyCredits(String(selectedPlan.monthly_included_credits));
        setOperationCap(String(selectedPlan.max_operation_credits));
        setMonthlySpendCap(
          selectedPlan.monthly_credit_spend_cap === null
            ? ""
            : String(selectedPlan.monthly_credit_spend_cap),
        );
        setPlanEnabled(selectedPlan.enabled);
        setBillingEnabled(selectedPlan.billing_enabled);
      }
    } catch (err: unknown) {
      setError(getFriendlyErrorMessage(err, "Unable to load AI billing administration."));
    } finally {
      setLoading(false);
    }
  }, [api, selectedPlanKey]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      api.listAIModels(),
      api.listAIPlanEntitlements(),
      api.listAIRoutingPolicies(),
      api.getAIUsageReport(),
      api.listAIReservationsForReview(),
      api.listAIProviderInvoices(),
      api.listAIProviderSpendLimits(),
    ])
      .then(
        ([modelRows, planRows, policyRows, usageRows, reviewRows, invoiceRows, spendLimitRows]) => {
          if (!active) return;
          setModels(modelRows);
          setPlans(planRows);
          setRoutingPolicies(policyRows);
          setUsage(usageRows);
          setReservations(reviewRows);
          setProviderInvoices(invoiceRows);
          setSpendLimits(spendLimitRows);
          setSpendLimitDrafts(
            Object.fromEntries(
              spendLimitRows.map((item) => [
                item.provider_key,
                { monthly_limit_usd: item.monthly_limit_usd, enabled: item.enabled },
              ]),
            ),
          );
          setSelectedModelId(modelRows[0]?.id ?? "");
          const firstPlan = planRows[0];
          if (firstPlan) {
            setSelectedPlanKey(firstPlan.plan_key);
            setMonthlyCredits(String(firstPlan.monthly_included_credits));
            setOperationCap(String(firstPlan.max_operation_credits));
            setMonthlySpendCap(
              firstPlan.monthly_credit_spend_cap === null
                ? ""
                : String(firstPlan.monthly_credit_spend_cap),
            );
            setPlanEnabled(firstPlan.enabled);
            setBillingEnabled(firstPlan.billing_enabled);
          }
        },
      )
      .catch((err: unknown) => {
        if (active) {
          setError(getFriendlyErrorMessage(err, "Unable to load AI billing administration."));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [api]);

  useEffect(() => {
    if (!selectedModelId) return;
    let active = true;
    api
      .listAIModelPrices(selectedModelId)
      .then((rows) => {
        if (active) setPrices(rows);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(getFriendlyErrorMessage(err, "Unable to load model price versions."));
        }
      });
    return () => {
      active = false;
    };
  }, [api, selectedModelId]);

  const createModel = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const created = await api.createAIModel({
        provider_key: providerKey.trim().toLowerCase(),
        model_key: modelKey.trim(),
        display_name: displayName.trim(),
        supported_tasks: supportedTasks,
        capabilities: supportedTasks.some((task) =>
          ["rag_query_embedding", "quiz_rag_embedding", "note_embedding"].includes(task),
        )
          ? { embedding_dimensions: Number(embeddingDimensions) }
          : {},
        context_window_tokens: modelContextWindowTokens.trim()
          ? Number(modelContextWindowTokens)
          : null,
        max_output_tokens: modelMaxOutputTokens.trim() ? Number(modelMaxOutputTokens) : null,
        enabled: false,
        routing_priority: 100,
        metadata: {},
      });
      setSelectedModelId(created.id);
      setModelKey("");
      setDisplayName("");
      setModelContextWindowTokens("");
      setModelMaxOutputTokens("");
      setEmbeddingDimensions("768");
      toast.success("Model added. Add its current price before enabling it.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to add AI model."));
    } finally {
      setSaving(false);
    }
  };

  const updateSelectedModelLimits = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedModelId) return;
    setSaving(true);
    try {
      await api.updateAIModel(selectedModelId, {
        context_window_tokens: editContextWindowTokens.trim()
          ? Number(editContextWindowTokens)
          : null,
        max_output_tokens: editMaxOutputTokens.trim() ? Number(editMaxOutputTokens) : null,
      });
      toast.success("Model token limits updated.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update model token limits."));
    } finally {
      setSaving(false);
    }
  };

  const createPrice = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedModelId) return;
    if (!priceSourceReference.trim().startsWith("https://")) {
      toast.error("Enter an HTTPS source URL for this provider price schedule.");
      return;
    }
    setSaving(true);
    try {
      await api.createAIModelPrice(selectedModelId, {
        currency: "USD",
        input_usd_per_million: inputUsd,
        output_usd_per_million: outputUsd,
        cached_input_usd_per_million: cachedUsd || null,
        reasoning_usd_per_million: reasoningUsd || null,
        cache_write_usd_per_million: cacheWriteUsd || null,
        audio_input_usd_per_million: audioInputUsd || null,
        audio_input_credits_per_million: audioInputCredits || null,
        audio_usd_per_minute: null,
        audio_credits_per_minute: null,
        audio_input_usd_per_minute: audioMinuteUsd || null,
        audio_input_credits_per_minute: audioMinuteCredits || null,
        audio_output_usd_per_minute: audioOutputMinuteUsd || null,
        audio_output_credits_per_minute: audioOutputMinuteCredits || null,
        input_credits_per_million: inputCredits,
        output_credits_per_million: outputCredits,
        cached_input_credits_per_million: cachedCredits || null,
        reasoning_credits_per_million: reasoningCredits || null,
        cache_write_credits_per_million: cacheWriteCredits || null,
        effective_from: new Date().toISOString(),
        source_reference: priceSourceReference.trim(),
      });
      setInputUsd("");
      setOutputUsd("");
      setInputCredits("");
      setOutputCredits("");
      setCachedUsd("");
      setReasoningUsd("");
      setCacheWriteUsd("");
      setCachedCredits("");
      setReasoningCredits("");
      setCacheWriteCredits("");
      setAudioInputUsd("");
      setAudioInputCredits("");
      setAudioMinuteUsd("");
      setAudioMinuteCredits("");
      setAudioOutputMinuteUsd("");
      setAudioOutputMinuteCredits("");
      setPriceSourceReference("");
      toast.success("A new immutable price version was published.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to publish model price."));
    } finally {
      setSaving(false);
    }
  };

  const toggleModel = async (model: AIModelItem) => {
    setSaving(true);
    try {
      await api.updateAIModel(model.id, { enabled: !model.enabled });
      toast.success(model.enabled ? "Model disabled." : "Model enabled.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update model availability."));
    } finally {
      setSaving(false);
    }
  };

  const savePlan = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedPlanKey) return;
    setSaving(true);
    try {
      await api.updateAIPlanEntitlement(selectedPlanKey, {
        monthly_included_credits: Number(monthlyCredits),
        max_operation_credits: Number(operationCap),
        monthly_credit_spend_cap: monthlySpendCap.trim() === "" ? null : Number(monthlySpendCap),
        enabled: planEnabled,
        billing_enabled: billingEnabled,
      });
      toast.success("Plan credit entitlement saved.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to save plan entitlement."));
    } finally {
      setSaving(false);
    }
  };

  const saveSpendLimit = async (providerKey: AIProviderSpendLimit["provider_key"]) => {
    const draft = spendLimitDrafts[providerKey];
    if (!draft || !/^(?:0|[1-9]\d*)(?:\.\d{1,10})?$/.test(draft.monthly_limit_usd.trim())) {
      toast.error("Enter a valid monthly USD limit with up to 10 decimal places.");
      return;
    }
    setSaving(true);
    try {
      await api.updateAIProviderSpendLimit(providerKey, {
        monthly_limit_usd: draft.monthly_limit_usd.trim(),
        enabled: draft.enabled,
      });
      toast.success(
        draft.enabled
          ? `${providerKey === "*" ? "Global" : providerKey} monthly provider spend ceiling enabled.`
          : `${providerKey === "*" ? "Global" : providerKey} monthly provider spend ceiling saved disabled.`,
      );
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to save provider spend ceiling."));
    } finally {
      setSaving(false);
    }
  };

  const selectRoutingPolicy = (policy: AIRoutingPolicyItem) => {
    setSelectedPolicyKey(policy.task_type + ":" + policy.plan_key);
    setPolicyTaskType(policy.task_type);
    setPolicyPlanKey(policy.plan_key);
    setPolicyPrimaryModelId(policy.primary_model_id);
    setPolicyFallbackModelIds(policy.fallback_model_ids);
    setPolicyAllowFallback(policy.allow_fallback);
    setPolicyMaxInputTokens(
      policy.max_input_tokens === null ? "" : String(policy.max_input_tokens),
    );
    setPolicyMaxOutputTokens(
      policy.max_output_tokens === null ? "" : String(policy.max_output_tokens),
    );
    setPolicyMaxCostUsd(policy.max_operation_cost_usd ?? "");
    setPolicyMaxCredits(
      policy.max_operation_credits === null ? "" : String(policy.max_operation_credits),
    );
    setPolicyEnabled(policy.enabled);
  };

  const saveRoutingPolicy = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!policyPrimaryModelId) {
      toast.error("Choose an enabled, priced primary model for this task.");
      return;
    }
    const payload: AIRoutingPolicyPayload = {
      task_type: policyTaskType,
      plan_key: policyPlanKey.trim() || "*",
      primary_model_id: policyPrimaryModelId,
      fallback_model_ids: policyAllowFallback
        ? policyFallbackModelIds.filter((id) => id !== policyPrimaryModelId)
        : [],
      allow_fallback: policyAllowFallback,
      max_input_tokens: policyMaxInputTokens.trim() ? Number(policyMaxInputTokens) : null,
      max_output_tokens: embeddingRoutingTask
        ? null
        : policyMaxOutputTokens.trim()
          ? Number(policyMaxOutputTokens)
          : null,
      max_operation_cost_usd: policyMaxCostUsd.trim() || null,
      max_operation_credits: policyMaxCredits.trim() ? Number(policyMaxCredits) : null,
      enabled: policyEnabled,
    };
    setSaving(true);
    try {
      const saved = await api.upsertAIRoutingPolicy(payload);
      setSelectedPolicyKey(saved.task_type + ":" + saved.plan_key);
      toast.success("Routing policy saved as version " + saved.version + ".");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to save task routing policy."));
    } finally {
      setSaving(false);
    }
  };

  const writeOff = async (reservation: AIReservationReviewItem) => {
    const reason = window.prompt(
      "Explain why this unpaid AI credit shortfall should be written off (at least 10 characters).",
    );
    if (!reason || reason.trim().length < 10) return;
    setSaving(true);
    try {
      await api.writeOffAIReservation(reservation.id, { reason: reason.trim() });
      toast.success("Shortfall written off and audited.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to write off reservation shortfall."));
    } finally {
      setSaving(false);
    }
  };

  const releaseUnused = async (reservation: AIReservationReviewItem) => {
    const reason = window.prompt(
      "Explain why this reservation is confirmed unused (at least 10 characters).",
    );
    if (!reason || reason.trim().length < 10) return;
    setSaving(true);
    try {
      await api.releaseUnusedAIReservation(reservation.id, { reason: reason.trim() });
      toast.success("Unused reservation released and audited.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to release unused reservation."));
    } finally {
      setSaving(false);
    }
  };

  const resolveReview = async (reservation: AIReservationReviewItem) => {
    const reason = window.prompt(
      "Enter a review resolution note to clear the hold (at least 10 characters).",
    );
    if (!reason || reason.trim().length < 10) return;
    setSaving(true);
    try {
      await api.resolveReviewedAIReservation(reservation.id, { reason: reason.trim() });
      toast.success("Reservation review resolved and billing hold cleared.");
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to resolve reservation review."));
    } finally {
      setSaving(false);
    }
  };

  const importProviderInvoice = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const lines = invoiceLinesText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
    const parsedLines: AIProviderInvoiceImportPayload["lines"] = [];
    for (const [index, line] of lines.entries()) {
      const parts = line.split(",").map((part) => part.trim());
      if (
        parts.length < 2 ||
        parts.length > 3 ||
        !/^[A-Za-z0-9._:/-]+$/.test(parts[0]) ||
        !/^(?:0|[1-9]\d*)(?:\.\d{1,10})?$/.test(parts[1])
      ) {
        toast.error(
          `Invalid invoice line ${index + 1}. Use model_key,reported_cost_usd[,line_reference].`,
        );
        return;
      }
      parsedLines.push({
        model_key: parts[0],
        reported_cost_usd: parts[1],
        line_reference: parts[2] || null,
      });
    }
    if (parsedLines.length === 0) {
      toast.error("Add at least one model cost line.");
      return;
    }
    const payload: AIProviderInvoiceImportPayload = {
      provider_key: invoiceProviderKey,
      invoice_reference: invoiceReference.trim(),
      period_start: invoicePeriodStart,
      period_end: invoicePeriodEnd,
      source_reference: invoiceSourceReference.trim() || null,
      lines: parsedLines,
    };
    setSaving(true);
    try {
      await api.importAIProviderInvoice(payload);
      toast.success("Provider invoice imported and locked for reconciliation.");
      setInvoiceLinesText("");
      setInvoiceReconciliation(null);
      await loadAll();
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to import provider invoice."));
    } finally {
      setSaving(false);
    }
  };

  const reconcileProviderInvoice = async (invoiceId: string) => {
    setSaving(true);
    try {
      const report = await api.reconcileAIProviderInvoice(invoiceId);
      setInvoiceReconciliation(report);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to reconcile provider invoice."));
    } finally {
      setSaving(false);
    }
  };

  const selectedModel = models.find((model) => model.id === selectedModelId);
  const embeddingRoutingTask = ["rag_query_embedding", "note_embedding"].includes(policyTaskType);
  const eligibleRoutingModels = models.filter(
    (model) =>
      model.enabled &&
      model.supported_tasks.includes(policyTaskType) &&
      Boolean(model.active_price_version) &&
      (!embeddingRoutingTask ||
        (model.provider_key === "gemini" && model.capabilities?.embedding_dimensions === 768)),
  );

  if (loading) {
    return (
      <Card className="py-12">
        <Loader text="Loading AI billing controls..." />
      </Card>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-foreground">AI Billing &amp; Model Costs</h1>
          <p className="mt-1 text-sm text-foreground-muted">
            Configure effective model prices, credit limits, and usage oversight.
          </p>
        </div>
        <Button variant="secondary" onClick={() => void loadAll()} disabled={saving}>
          <RefreshCw className="mr-2 size-4" /> Refresh
        </Button>
      </header>

      <div className="flex gap-3 rounded-xl border border-warning/30 bg-warning/10 p-4 text-sm text-foreground">
        <ShieldAlert className="mt-0.5 size-5 shrink-0 text-warning" />
        <div>
          <p className="font-semibold">Customer billing is disabled by default.</p>
          <p className="mt-1 text-foreground-muted">
            Add and verify provider and customer prices first. Reservations require both the global
            AI_BILLING_ENABLED flag and the plan billing toggle. Audio billing also requires
            duration-based audio tariffs.
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg bg-danger/10 p-3 text-sm text-danger"
        >
          <AlertCircle className="size-4" /> {error}
        </div>
      )}

      <section className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Model catalogue</h2>
            <p className="text-xs text-foreground-muted">
              Models are created disabled and require an active price before activation.
            </p>
          </div>
          <div className="space-y-2">
            {models.map((model) => (
              <div
                key={model.id}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 ${selectedModelId === model.id ? "border-primary bg-primary/5" : "border-border"}`}
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  onClick={() => {
                    setSelectedModelId(model.id);
                    setEditContextWindowTokens(
                      model.context_window_tokens ? String(model.context_window_tokens) : "",
                    );
                    setEditMaxOutputTokens(
                      model.max_output_tokens ? String(model.max_output_tokens) : "",
                    );
                  }}
                >
                  <span className="block truncate text-sm font-semibold">{model.display_name}</span>
                  <span className="block truncate text-xs text-foreground-muted">
                    {model.provider_key} / {model.model_key} · {model.supported_tasks.join(", ")}
                  </span>
                </button>
                <div className="flex items-center gap-2">
                  <Badge variant={model.enabled ? "success" : "neutral"}>
                    {model.enabled ? "Enabled" : "Disabled"}
                  </Badge>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saving}
                    onClick={() => void toggleModel(model)}
                  >
                    {model.enabled ? "Disable" : "Enable"}
                  </Button>
                </div>
              </div>
            ))}
            {models.length === 0 && (
              <p className="text-sm text-foreground-muted">No model records yet.</p>
            )}
          </div>
          {selectedModel && (
            <form
              onSubmit={updateSelectedModelLimits}
              className="space-y-3 border-t border-border pt-4"
            >
              <h3 className="text-sm font-semibold">
                Token limits for {selectedModel.display_name} ({selectedModel.model_key})
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                <label>
                  <span className={labelClass}>Context window / max input tokens</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="1"
                    value={editContextWindowTokens}
                    onChange={(e) => setEditContextWindowTokens(e.target.value)}
                    placeholder={
                      selectedModel.context_window_tokens
                        ? String(selectedModel.context_window_tokens)
                        : "Required for routing"
                    }
                  />
                </label>
                <label>
                  <span className={labelClass}>Max output tokens</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="1"
                    value={editMaxOutputTokens}
                    onChange={(e) => setEditMaxOutputTokens(e.target.value)}
                    placeholder={
                      selectedModel.max_output_tokens
                        ? String(selectedModel.max_output_tokens)
                        : "Required for non-embedding routing"
                    }
                  />
                </label>
              </div>
              <Button type="submit" size="sm" variant="secondary" disabled={saving}>
                Update token limits
              </Button>
            </form>
          )}
          <form onSubmit={createModel} className="space-y-3 border-t border-border pt-4">
            <h3 className="font-semibold">Add a model</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              <label>
                <span className={labelClass}>Provider</span>
                <input
                  className={fieldClass}
                  value={providerKey}
                  onChange={(e) => setProviderKey(e.target.value)}
                  required
                />
              </label>
              <label>
                <span className={labelClass}>Model key</span>
                <input
                  className={fieldClass}
                  value={modelKey}
                  onChange={(e) => setModelKey(e.target.value)}
                  required
                />
              </label>
            </div>
            <label>
              <span className={labelClass}>Display name</span>
              <input
                className={fieldClass}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
              />
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label>
                <span className={labelClass}>Context window / max input tokens</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="1"
                  value={modelContextWindowTokens}
                  onChange={(e) => setModelContextWindowTokens(e.target.value)}
                  placeholder="Required for routing"
                />
              </label>
              <label>
                <span className={labelClass}>Max output tokens</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="1"
                  value={modelMaxOutputTokens}
                  onChange={(e) => setModelMaxOutputTokens(e.target.value)}
                  placeholder="Required for chat routing"
                />
              </label>
              <label>
                <span className={labelClass}>Embedding dimensions (embedding models)</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="1"
                  value={embeddingDimensions}
                  onChange={(e) => setEmbeddingDimensions(e.target.value)}
                />
              </label>
            </div>
            <div>
              <span className={labelClass}>Supported tasks</span>
              <div className="flex flex-wrap gap-2">
                {TASK_OPTIONS.map((task) => (
                  <label
                    key={task}
                    className="flex items-center gap-1 text-xs text-foreground-muted"
                  >
                    <input
                      type="checkbox"
                      checked={supportedTasks.includes(task)}
                      onChange={(e) =>
                        setSupportedTasks((current) =>
                          e.target.checked
                            ? [...current, task]
                            : current.filter((item) => item !== task),
                        )
                      }
                    />
                    {task}
                  </label>
                ))}
              </div>
            </div>
            <Button type="submit" disabled={saving || !supportedTasks.length}>
              Add disabled model
            </Button>
          </form>
        </Card>

        <Card className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Effective-dated price version</h2>
            <p className="text-xs text-foreground-muted">
              {selectedModel
                ? `Selected: ${selectedModel.provider_key}/${selectedModel.model_key}`
                : "Select or create a model first."}
            </p>
          </div>
          {prices.length > 0 && (
            <div className="rounded-lg border border-border p-3 text-xs">
              <p className="font-semibold">Latest version: v{prices[0].version}</p>
              <p className="text-foreground-muted">
                Effective {new Date(prices[0].effective_from).toLocaleString()}
              </p>
              <p className="text-foreground-muted">
                Input {prices[0].input_usd_per_million} USD/M · Output{" "}
                {prices[0].output_usd_per_million} USD/M
              </p>
            </div>
          )}
          <form onSubmit={createPrice} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <label>
                <span className={labelClass}>Input USD / 1M tokens</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  step="any"
                  value={inputUsd}
                  onChange={(e) => setInputUsd(e.target.value)}
                  required
                />
              </label>
              <label>
                <span className={labelClass}>Output USD / 1M tokens</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  step="any"
                  value={outputUsd}
                  onChange={(e) => setOutputUsd(e.target.value)}
                  required
                />
              </label>
              <label>
                <span className={labelClass}>Input credits / 1M</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  step="any"
                  value={inputCredits}
                  onChange={(e) => setInputCredits(e.target.value)}
                  required
                />
              </label>
              <label>
                <span className={labelClass}>Output credits / 1M</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  step="any"
                  value={outputCredits}
                  onChange={(e) => setOutputCredits(e.target.value)}
                  required
                />
              </label>
            </div>
            <details className="rounded-lg border border-border p-3">
              <summary className="cursor-pointer text-sm font-medium">
                Specialized rates (optional)
              </summary>
              <p className="my-2 text-xs text-foreground-muted">
                Leave blank to inherit the standard input/output rate. Enter 0 only when the
                provider rate is explicitly free.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <label>
                  <span className={labelClass}>Cached input USD / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={cachedUsd}
                    onChange={(e) => setCachedUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Reasoning USD / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={reasoningUsd}
                    onChange={(e) => setReasoningUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Cache write USD / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={cacheWriteUsd}
                    onChange={(e) => setCacheWriteUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Cached input credits / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={cachedCredits}
                    onChange={(e) => setCachedCredits(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Reasoning credits / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={reasoningCredits}
                    onChange={(e) => setReasoningCredits(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Cache write credits / 1M</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={cacheWriteCredits}
                    onChange={(e) => setCacheWriteCredits(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio input USD / 1M audio tokens</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioInputUsd}
                    onChange={(e) => setAudioInputUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio input credits / 1M audio tokens</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioInputCredits}
                    onChange={(e) => setAudioInputCredits(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio input USD / minute</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioMinuteUsd}
                    onChange={(e) => setAudioMinuteUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio input credits / minute</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioMinuteCredits}
                    onChange={(e) => setAudioMinuteCredits(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio output USD / minute</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioOutputMinuteUsd}
                    onChange={(e) => setAudioOutputMinuteUsd(e.target.value)}
                  />
                </label>
                <label>
                  <span className={labelClass}>Audio output credits / minute</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="0"
                    step="any"
                    value={audioOutputMinuteCredits}
                    onChange={(e) => setAudioOutputMinuteCredits(e.target.value)}
                  />
                </label>
              </div>
            </details>
            <label>
              <span className={labelClass}>HTTPS price source reference</span>
              <input
                className={fieldClass}
                type="url"
                placeholder="https://provider.example/pricing"
                value={priceSourceReference}
                onChange={(e) => setPriceSourceReference(e.target.value)}
                required
              />
            </label>
            <Button
              type="submit"
              disabled={
                saving || !selectedModelId || !priceSourceReference.trim().startsWith("https://")
              }
            >
              Publish new price version
            </Button>
          </form>
        </Card>
      </section>

      <section>
        <Card className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Plan credit entitlements</h2>
            <p className="text-xs text-foreground-muted">
              Monthly included credits and per-operation reserve ceiling.
            </p>
          </div>
          <form
            onSubmit={savePlan}
            className="grid gap-4 md:grid-cols-[1fr_1fr_1fr_1fr_auto_auto_auto] md:items-end"
          >
            <label>
              <span className={labelClass}>Plan</span>
              <select
                className={fieldClass}
                value={selectedPlanKey}
                onChange={(e) => {
                  const nextKey = e.target.value;
                  setSelectedPlanKey(nextKey);
                  const nextPlan = plans.find((plan) => plan.plan_key === nextKey);
                  if (nextPlan) {
                    setMonthlyCredits(String(nextPlan.monthly_included_credits));
                    setOperationCap(String(nextPlan.max_operation_credits));
                    setMonthlySpendCap(
                      nextPlan.monthly_credit_spend_cap === null
                        ? ""
                        : String(nextPlan.monthly_credit_spend_cap),
                    );
                    setPlanEnabled(nextPlan.enabled);
                    setBillingEnabled(nextPlan.billing_enabled);
                  }
                }}
              >
                {plans.map((plan) => (
                  <option key={plan.plan_key} value={plan.plan_key}>
                    {plan.plan_key}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span className={labelClass}>Monthly included credits</span>
              <input
                className={fieldClass}
                type="number"
                min="0"
                value={monthlyCredits}
                onChange={(e) => setMonthlyCredits(e.target.value)}
              />
            </label>
            <label>
              <span className={labelClass}>Max credits per operation</span>
              <input
                className={fieldClass}
                type="number"
                min="0"
                value={operationCap}
                onChange={(e) => setOperationCap(e.target.value)}
              />
            </label>
            <label>
              <span className={labelClass}>Monthly spend cap (blank = unlimited)</span>
              <input
                className={fieldClass}
                type="number"
                min={monthlyCredits}
                value={monthlySpendCap}
                onChange={(e) => setMonthlySpendCap(e.target.value)}
                placeholder="No cap"
              />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={planEnabled}
                onChange={(e) => setPlanEnabled(e.target.checked)}
              />{" "}
              Plan enabled
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={billingEnabled}
                onChange={(e) => setBillingEnabled(e.target.checked)}
              />{" "}
              Billing enabled
            </label>
            <Button type="submit" disabled={saving || !selectedPlanKey}>
              Save plan
            </Button>
          </form>
          <p className="text-xs text-foreground-muted">
            Billing requires active provider and customer prices for every enabled model. The global
            AI_BILLING_ENABLED flag must also be enabled at deployment.
          </p>
        </Card>
      </section>

      <section>
        <Card className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Task routing policies</h2>
              <p className="text-xs text-foreground-muted">
                Configure a primary model, ordered fallbacks and per-operation limits for each
                plan/task.
              </p>
            </div>
            <Badge variant="warning">Runtime flag off by default</Badge>
          </div>
          <div className="grid gap-2 md:grid-cols-2">
            {routingPolicies.map((policy) => {
              const primary = models.find((model) => model.id === policy.primary_model_id);
              const key = policy.task_type + ":" + policy.plan_key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => selectRoutingPolicy(policy)}
                  className={
                    selectedPolicyKey === key
                      ? "rounded-lg border border-primary bg-primary/5 p-3 text-left"
                      : "rounded-lg border border-border p-3 text-left"
                  }
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">
                      {policy.task_type} · {policy.plan_key}
                    </span>
                    <Badge variant={policy.enabled ? "success" : "neutral"}>
                      {policy.enabled ? "Enabled" : "Disabled"}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-foreground-muted">
                    Primary: {primary?.display_name ?? policy.primary_model_id}
                    {" · "}Fallbacks: {policy.allow_fallback ? policy.fallback_model_ids.length : 0}
                    {" · "}v{policy.version}
                  </p>
                  <p className="mt-1 text-xs text-foreground-muted">
                    Max cost: {policy.max_operation_cost_usd ?? "Not set"} USD
                    {" · "}Max credits: {policy.max_operation_credits ?? "Plan cap"}
                  </p>
                </button>
              );
            })}
            {routingPolicies.length === 0 && (
              <p className="text-sm text-foreground-muted">
                No task routing policies configured yet.
              </p>
            )}
          </div>
          <form onSubmit={saveRoutingPolicy} className="space-y-4 border-t border-border pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">
                {selectedPolicyKey ? "Edit routing policy" : "Create routing policy"}
              </h3>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  setSelectedPolicyKey("");
                  setPolicyTaskType("chat");
                  setPolicyPlanKey("*");
                  setPolicyPrimaryModelId("");
                  setPolicyFallbackModelIds([]);
                  setPolicyAllowFallback(true);
                  setPolicyMaxInputTokens("8192");
                  setPolicyMaxOutputTokens("2048");
                  setPolicyMaxCostUsd("0.05");
                  setPolicyMaxCredits("");
                  setPolicyEnabled(false);
                }}
              >
                New policy
              </Button>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <label>
                <span className={labelClass}>Task</span>
                <select
                  className={fieldClass}
                  value={policyTaskType}
                  onChange={(event) => {
                    setPolicyTaskType(event.target.value as AIRoutingTaskType);
                    setPolicyPrimaryModelId("");
                    setPolicyFallbackModelIds([]);
                  }}
                >
                  {ROUTING_TASK_OPTIONS.map((task) => (
                    <option key={task} value={task}>
                      {task}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className={labelClass}>Plan</span>
                <select
                  className={fieldClass}
                  value={policyPlanKey}
                  onChange={(event) => setPolicyPlanKey(event.target.value)}
                >
                  <option value="*">All plans (*)</option>
                  {plans.map((plan) => (
                    <option key={plan.plan_key} value={plan.plan_key}>
                      {plan.plan_key}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span className={labelClass}>Primary model</span>
                <select
                  className={fieldClass}
                  value={policyPrimaryModelId}
                  onChange={(event) => setPolicyPrimaryModelId(event.target.value)}
                  required
                >
                  <option value="">Select eligible model</option>
                  {eligibleRoutingModels.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name} ({model.provider_key})
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div>
              <span className={labelClass}>Fallback models (in order)</span>
              {eligibleRoutingModels.filter((model) => model.id !== policyPrimaryModelId).length ===
              0 ? (
                <p className="text-xs text-foreground-muted">
                  No other enabled, priced models support this task.
                </p>
              ) : (
                <div className="grid gap-2 sm:grid-cols-2">
                  {eligibleRoutingModels
                    .filter((model) => model.id !== policyPrimaryModelId)
                    .map((model) => (
                      <label key={model.id} className="flex items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={policyFallbackModelIds.includes(model.id)}
                          disabled={!policyAllowFallback}
                          onChange={(event) =>
                            setPolicyFallbackModelIds((current) =>
                              event.target.checked
                                ? [...current, model.id]
                                : current.filter((id) => id !== model.id),
                            )
                          }
                        />
                        {model.display_name} ({model.provider_key})
                      </label>
                    ))}
                </div>
              )}
              <label className="mt-2 flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={policyAllowFallback}
                  onChange={(event) => {
                    setPolicyAllowFallback(event.target.checked);
                    if (!event.target.checked) setPolicyFallbackModelIds([]);
                  }}
                />
                Allow fallback models
              </label>
            </div>
            <div className="grid gap-3 md:grid-cols-4">
              <label>
                <span className={labelClass}>Max input tokens</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="1"
                  value={policyMaxInputTokens}
                  onChange={(event) => setPolicyMaxInputTokens(event.target.value)}
                />
              </label>
              {!embeddingRoutingTask && (
                <label>
                  <span className={labelClass}>Max output tokens</span>
                  <input
                    className={fieldClass}
                    type="number"
                    min="1"
                    value={policyMaxOutputTokens}
                    onChange={(event) => setPolicyMaxOutputTokens(event.target.value)}
                  />
                </label>
              )}
              <label>
                <span className={labelClass}>Max provider cost (USD)</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  step="any"
                  value={policyMaxCostUsd}
                  onChange={(event) => setPolicyMaxCostUsd(event.target.value)}
                />
              </label>
              <label>
                <span className={labelClass}>Max customer credits</span>
                <input
                  className={fieldClass}
                  type="number"
                  min="0"
                  value={policyMaxCredits}
                  placeholder="Use plan cap"
                  onChange={(event) => setPolicyMaxCredits(event.target.value)}
                />
              </label>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={policyEnabled}
                  onChange={(event) => setPolicyEnabled(event.target.checked)}
                />
                Enable this policy
              </label>
              <Button
                type="submit"
                disabled={
                  saving || !policyPrimaryModelId || (policyEnabled && !policyMaxCostUsd.trim())
                }
              >
                Save policy
              </Button>
            </div>
            <p className="text-xs text-foreground-muted">
              Runtime routing also requires AI_MODEL_ROUTING_ENABLED=true. Budget violations are
              held for review; input and provider-cost caps are checked against measured usage.
            </p>
          </form>
        </Card>
      </section>

      <section>
        <Card className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Monthly AI provider spend ceilings</h2>
            <p className="text-xs text-foreground-muted">
              Optional USD ceilings for the combined provider budget and each provider. Disabled by
              default; configure approved budget values before enabling.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(
              [
                ["*", "Global provider spend"],
                ["gemini", "Gemini"],
                ["openai", "OpenAI"],
                ["anthropic", "Anthropic"],
                ["groq", "Groq"],
              ] as const
            ).map(([key, label]) => {
              const draft = spendLimitDrafts[key] ?? {
                monthly_limit_usd: "",
                enabled: false,
              };
              const exists = spendLimits.some((item) => item.provider_key === key);
              return (
                <div key={key} className="space-y-3 rounded-lg border border-border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold">{label}</h3>
                    <Badge variant={draft.enabled && exists ? "success" : "neutral"}>
                      {draft.enabled && exists ? "Enabled" : "Disabled"}
                    </Badge>
                  </div>
                  <label className="block">
                    <span className={labelClass}>Monthly limit (USD)</span>
                    <input
                      className={fieldClass}
                      inputMode="decimal"
                      value={draft.monthly_limit_usd}
                      onChange={(event) =>
                        setSpendLimitDrafts((current) => ({
                          ...current,
                          [key]: { ...draft, monthly_limit_usd: event.target.value },
                        }))
                      }
                      placeholder="e.g. 100.00"
                    />
                  </label>
                  <label className="flex items-center gap-2 text-xs text-foreground-muted">
                    <input
                      type="checkbox"
                      checked={draft.enabled}
                      onChange={(event) =>
                        setSpendLimitDrafts((current) => ({
                          ...current,
                          [key]: { ...draft, enabled: event.target.checked },
                        }))
                      }
                    />
                    Enforce this ceiling
                  </label>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saving || !draft.monthly_limit_usd.trim()}
                    onClick={() => void saveSpendLimit(key)}
                  >
                    Save ceiling
                  </Button>
                </div>
              );
            })}
          </div>
          <p className="text-xs text-foreground-muted">
            Reservations are checked before provider calls. Fallback chains reserve the full
            operation cap against each candidate provider to avoid oversubscribing concurrent usage.
          </p>
        </Card>
      </section>

      <section>
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">Provider usage and cost report</h2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-180 text-left text-xs">
              <thead>
                <tr className="border-b border-border text-foreground-muted">
                  <th className="p-2">Provider / model</th>
                  <th className="p-2">Task</th>
                  <th className="p-2">Calls</th>
                  <th className="p-2">Input</th>
                  <th className="p-2">Output</th>
                  <th className="p-2">Total</th>
                  <th className="p-2">Provider USD</th>
                  <th className="p-2">Customer credits</th>
                </tr>
              </thead>
              <tbody>
                {usage.map((row) => (
                  <tr
                    key={`${row.provider_key}:${row.model_key}:${row.task_type}`}
                    className="border-b border-border/60"
                  >
                    <td className="p-2">
                      <span className="font-medium">{row.provider_key}</span>
                      <br />
                      <span className="text-foreground-muted">{row.model_key}</span>
                    </td>
                    <td className="p-2">{row.task_type}</td>
                    <td className="p-2">{row.call_count}</td>
                    <td className="p-2">{row.input_tokens.toLocaleString()}</td>
                    <td className="p-2">{row.output_tokens.toLocaleString()}</td>
                    <td className="p-2">{row.total_tokens.toLocaleString()}</td>
                    <td className="p-2">{row.provider_cost_usd ?? "Unknown"}</td>
                    <td className="p-2">{row.customer_charge_credits ?? "Unknown"}</td>
                  </tr>
                ))}
                {usage.length === 0 && (
                  <tr>
                    <td colSpan={8} className="p-4 text-center text-foreground-muted">
                      No usage events yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </section>

      <section>
        <Card className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold">Provider invoice reconciliation</h2>
            <p className="text-xs text-foreground-muted">
              Import one aggregate cost line per model. Compare provider invoices with measured
              provider usage for the same UTC billing period. Imported records are immutable.
            </p>
          </div>
          <form className="space-y-3" onSubmit={(event) => void importProviderInvoice(event)}>
            <div className="grid gap-3 md:grid-cols-3">
              <label>
                <span className={labelClass}>Provider</span>
                <select
                  className={fieldClass}
                  value={invoiceProviderKey}
                  onChange={(event) =>
                    setInvoiceProviderKey(
                      event.target.value as AIProviderInvoiceImportPayload["provider_key"],
                    )
                  }
                >
                  <option value="gemini">Gemini</option>
                  <option value="openai">OpenAI</option>
                  <option value="anthropic">Anthropic</option>
                  <option value="groq">Groq</option>
                </select>
              </label>
              <label>
                <span className={labelClass}>Invoice reference</span>
                <input
                  className={fieldClass}
                  value={invoiceReference}
                  onChange={(event) => setInvoiceReference(event.target.value)}
                  required
                  maxLength={160}
                />
              </label>
              <label>
                <span className={labelClass}>Source URL (optional)</span>
                <input
                  className={fieldClass}
                  type="url"
                  placeholder="https://"
                  value={invoiceSourceReference}
                  onChange={(event) => setInvoiceSourceReference(event.target.value)}
                />
              </label>
              <label>
                <span className={labelClass}>Period start (UTC)</span>
                <input
                  className={fieldClass}
                  type="date"
                  value={invoicePeriodStart}
                  onChange={(event) => setInvoicePeriodStart(event.target.value)}
                  required
                />
              </label>
              <label>
                <span className={labelClass}>Period end (UTC)</span>
                <input
                  className={fieldClass}
                  type="date"
                  value={invoicePeriodEnd}
                  onChange={(event) => setInvoicePeriodEnd(event.target.value)}
                  required
                />
              </label>
            </div>
            <label className="block">
              <span className={labelClass}>
                Invoice lines (model_key,reported_cost_usd[,line_reference])
              </span>
              <textarea
                className={fieldClass}
                rows={5}
                value={invoiceLinesText}
                onChange={(event) => setInvoiceLinesText(event.target.value)}
                placeholder={
                  "gemini-2.5-flash,12.4500000000,usage-line-1\ngemini-2.5-pro,38.1200000000,usage-line-2"
                }
                required
              />
            </label>
            <div className="flex justify-end">
              <Button
                type="submit"
                disabled={
                  saving ||
                  !invoiceReference.trim() ||
                  !invoicePeriodStart ||
                  !invoicePeriodEnd ||
                  !invoiceLinesText.trim()
                }
              >
                Import immutable invoice
              </Button>
            </div>
          </form>
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Imported invoices</h3>
            {providerInvoices.map((invoice) => (
              <div
                key={invoice.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3"
              >
                <div className="text-xs">
                  <p className="font-semibold">
                    {invoice.provider_key} · {invoice.invoice_reference}
                  </p>
                  <p className="text-foreground-muted">
                    {invoice.period_start} – {invoice.period_end} · {invoice.line_count} model lines
                    · USD {invoice.total_reported_cost_usd}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={saving}
                  onClick={() => void reconcileProviderInvoice(invoice.id)}
                >
                  Reconcile
                </Button>
              </div>
            ))}
            {providerInvoices.length === 0 && (
              <p className="text-xs text-foreground-muted">No provider invoices imported yet.</p>
            )}
          </div>
          {invoiceReconciliation && (
            <div className="space-y-3 rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold">
                    {invoiceReconciliation.invoice.provider_key} ·{" "}
                    {invoiceReconciliation.invoice.invoice_reference}
                  </h3>
                  <p className="text-xs text-foreground-muted">
                    Overall status: {invoiceReconciliation.status}
                  </p>
                </div>
                <div className="text-right text-xs">
                  <p>Reported USD {invoiceReconciliation.invoice.total_reported_cost_usd}</p>
                  <p>Metered USD {invoiceReconciliation.metered_total_usd}</p>
                  <p>Unpriced events {invoiceReconciliation.unpriced_usage_event_count}</p>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-170 text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-foreground-muted">
                      <th className="p-2">Model</th>
                      <th className="p-2">Invoice USD</th>
                      <th className="p-2">Metered USD</th>
                      <th className="p-2">Variance USD</th>
                      <th className="p-2">Events</th>
                      <th className="p-2">Unpriced</th>
                      <th className="p-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoiceReconciliation.lines.map((line) => (
                      <tr key={line.model_key} className="border-b border-border/60">
                        <td className="p-2 font-medium">{line.model_key}</td>
                        <td className="p-2">{line.reported_cost_usd}</td>
                        <td className="p-2">{line.metered_cost_usd}</td>
                        <td className="p-2">{line.variance_usd ?? "Incomplete"}</td>
                        <td className="p-2">{line.usage_event_count}</td>
                        <td className="p-2">{line.unpriced_usage_event_count}</td>
                        <td className="p-2">{line.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Card>
      </section>

      <section>
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-4 text-warning" />
            <h2 className="text-lg font-semibold">Reservations requiring review</h2>
          </div>
          {reservations.map((reservation) => (
            <div
              key={reservation.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3"
            >
              <div className="text-xs">
                <p className="font-semibold">
                  {reservation.plan_key} · {reservation.status}
                </p>
                <p className="text-foreground-muted">
                  User {reservation.user_id} · Reserved {reservation.reserved_credits} · Settled{" "}
                  {reservation.settled_credits} · Unpaid {reservation.unpaid_credits}
                </p>
              </div>
              {reservation.unpaid_credits > 0 && (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={saving}
                  onClick={() => void writeOff(reservation)}
                >
                  Write off shortfall
                </Button>
              )}
              {reservation.unpaid_credits === 0 &&
                reservation.settled_credits === 0 &&
                reservation.usage_event_count === 0 &&
                reservation.status === "needs_review" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saving}
                    onClick={() => void releaseUnused(reservation)}
                  >
                    Release unused credits
                  </Button>
                )}
              {reservation.unpaid_credits === 0 &&
                reservation.usage_event_count > 0 &&
                reservation.status === "needs_review" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saving}
                    onClick={() => void resolveReview(reservation)}
                  >
                    Resolve &amp; clear hold
                  </Button>
                )}
            </div>
          ))}
          {reservations.length === 0 && (
            <div className="flex items-center gap-2 text-sm text-foreground-muted">
              <CheckCircle2 className="size-4 text-success" /> No reservations currently require
              review.
            </div>
          )}
        </Card>
      </section>
    </div>
  );
};
