// ArcVault triage: deterministic logic.
// Source of truth for every non-LLM decision. The n8n workflow builder inlines
// this file into Code nodes, and tests/triage_logic.test.mjs tests it directly.
// Nothing here reads the customer's raw text to make a decision: it only works
// on the structured fields the LLM returned.

// 'Not a request' covers spam, empty messages and anything else that is not a
// customer asking ArcVault for something. It routes to Noise, not to a team.
const NOT_A_REQUEST = 'Not a request';
const ENUMS = {
  category: ['Bug Report', 'Feature Request', 'Billing Issue', 'Technical Question', 'Incident/Outage', NOT_A_REQUEST],
  priority: ['Low', 'Medium', 'High'],
  reported_scope: ['single_user', 'multiple_users', 'all_users', 'unknown'],
};

const SOURCES = ['email', 'web_form', 'support_portal'];

// ---------- intake ----------

// FNV-1a over the string, twice with different seeds -> 16 hex chars.
function stableId(text) {
  function fnv(seed) {
    let h = seed >>> 0;
    for (let i = 0; i < text.length; i++) {
      h ^= text.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h.toString(16).padStart(8, '0');
  }
  return fnv(0x811c9dc5) + fnv(0x01234567);
}

// One id per received message. Two identical messages sent at different times are
// two tickets, so the receive time is part of the id.
function recordId(source, sender, message, receivedAt, runId) {
  return stableId([source, sender || '', (message || '').trim(), receivedAt || '', runId || ''].join('|'));
}

// Key for skipping a technical redelivery: the same channel message arriving twice
// (Gmail polled twice, a webhook retried). Only a channel-issued id can tell that apart
// from a customer sending the same text again, so there is no key without one.
function dedupeKey(envelope) {
  return envelope.delivery_id ? `${envelope.source}:${envelope.delivery_id}` : null;
}

// Automatic replies (out-of-office, bounces, bulk mail) are recognised from email
// headers, not by the LLM: RFC 3834 Auto-Submitted plus common vendor headers.
function isAutoReply(headers) {
  if (!headers || typeof headers !== 'object') return false;
  const h = {};
  for (const [k, v] of Object.entries(headers)) {
    const key = k.toLowerCase();
    let value = String(v).trim();
    // Gmail gives "Name: value"; plain objects give "value".
    if (value.toLowerCase().startsWith(key + ':')) value = value.slice(key.length + 1).trim();
    h[key] = value.toLowerCase();
  }
  if (h['auto-submitted'] && !h['auto-submitted'].startsWith('no')) return true;
  if ('x-autoreply' in h || 'x-autorespond' in h) return true;
  if (['auto_reply', 'bulk', 'junk'].includes(h['precedence'])) return true;
  return false;
}

// Normalizes the output of any trigger (webhook, form, Gmail) into one envelope.
function normalizeEnvelope(raw, nowIso) {
  const body = raw && raw.body && typeof raw.body === 'object' ? raw.body : raw || {};
  let source;
  let sender = null;
  let message = '';
  let receivedAt = nowIso;
  let deliveryId = null;

  if (body.message !== undefined) {
    // webhook / API / eval runner. A caller that retries can send a delivery_id
    // (idempotency key) so the retry is not processed twice.
    source = SOURCES.includes(body.source) ? body.source : 'support_portal';
    sender = body.sender || null;
    message = String(body.message || '');
    receivedAt = body.received_at || nowIso;
    deliveryId = body.delivery_id || null;
  } else if (body.Message !== undefined) {
    // n8n Form Trigger (field labels are the keys)
    source = 'web_form';
    sender = body.Email || null;
    message = String(body.Message || '');
    receivedAt = body.submittedAt || nowIso;
  } else if (body.from !== undefined || body.snippet !== undefined || body.text !== undefined) {
    // Gmail Trigger
    source = 'email';
    const from = body.from && body.from.value && body.from.value[0];
    sender = from ? from.address : typeof body.from === 'string' ? body.from : null;
    const subject = body.subject ? `Subject: ${body.subject}\n\n` : '';
    message = subject + String(body.text || body.snippet || '');
    receivedAt = body.date || nowIso;
    deliveryId = body.id || null; // Gmail message id
  } else {
    source = 'support_portal';
    message = '';
  }

  // Per-request overrides, used by the eval runner to compare models.
  const options = {
    provider: body.provider || null,
    model: body.model || null,
    temperature: typeof body.temperature === 'number' ? body.temperature : null,
    run_id: body.run_id || null,
    eval: body.eval === true,
  };
  const auto_reply = isAutoReply(body.headers);

  // One time format for every channel: UTC ISO. The form sends local time with an
  // offset, Gmail its own date; anything unparseable falls back to arrival time.
  const parsed = Date.parse(receivedAt);
  receivedAt = Number.isNaN(parsed) ? nowIso : new Date(parsed).toISOString();

  return {
    record_id: recordId(source, sender, message, receivedAt, options.run_id),
    delivery_id: deliveryId,
    source,
    sender,
    received_at: receivedAt,
    raw_message: message,
    auto_reply,
    options,
  };
}

// Cost guard: the model reads at most maxChars of the message. The full text stays
// in the record, and the record says when the model saw only the start.
function modelInput(message, maxChars) {
  const text = message || '';
  return text.length > maxChars
    ? { text: text.slice(0, maxChars), truncated: true }
    : { text, truncated: false };
}

// Untrusted text goes inside <customer_message> tags. Strip any tag the
// customer wrote that could close the fence early or open a fake one.
function fenceMessage(message) {
  const cleaned = String(message || '').replace(/<\/?\s*customer_message\s*>/gi, '[removed tag]');
  return `<customer_message>\n${cleaned}\n</customer_message>`;
}

// Temperature to send, or null to omit it. Some models (OpenAI reasoning
// models) reject anything but their default, so the setting is dropped for them.
function temperatureFor(model, requested, config) {
  if (requested === null || requested === undefined || Number.isNaN(requested)) return null;
  const prefixes = (config.models_without_temperature || {}).prefixes || [];
  if (prefixes.some((p) => String(model || '').startsWith(p))) return null;
  return requested;
}

// ---------- LLM output handling ----------

function parseLLMContent(content) {
  if (content && typeof content === 'object') return content;
  let text = String(content || '').trim();
  const fenced = text.match(/^```(?:json)?\s*([\s\S]*?)\s*```$/);
  if (fenced) text = fenced[1];
  return JSON.parse(text);
}

function validateClassification(c) {
  const errors = [];
  if (!c || typeof c !== 'object') return { ok: false, errors: ['output is not an object'] };

  const check = (field, allowNull) => {
    const v = c[field];
    if (v === null && allowNull) return;
    if (!ENUMS[field].includes(v)) errors.push(`${field}: invalid value ${JSON.stringify(v)}`);
  };
  check('category', false);

  const isRequest = c.category !== NOT_A_REQUEST;
  // Requests must carry every label; 'Not a request' may leave them null.
  ['priority', 'reported_scope'].forEach((f) => check(f, !isRequest));

  ['security_concern', 'needs_info', 'multiple_issues'].forEach((f) => {
    if (typeof c[f] !== 'boolean') errors.push(`${f}: must be boolean`);
  });
  if (typeof c.confidence !== 'number' || c.confidence < 0 || c.confidence > 1) {
    errors.push('confidence: must be a number in [0, 1]');
  }
  if (isRequest && (typeof c.core_issue !== 'string' || !c.core_issue.trim())) errors.push('core_issue: missing');
  if (isRequest && (typeof c.summary !== 'string' || !c.summary.trim())) errors.push('summary: missing');

  const ids = c.identifiers;
  if (!ids || typeof ids !== 'object') errors.push('identifiers: missing');
  else ['account_ids', 'invoice_numbers', 'error_codes', 'other'].forEach((k) => {
    if (!Array.isArray(ids[k])) errors.push(`identifiers.${k}: must be an array`);
  });

  if (c.disputed_amount !== null && typeof c.disputed_amount !== 'number') {
    errors.push('disputed_amount: must be number or null');
  }
  if (!Array.isArray(c.urgency_signals)) errors.push('urgency_signals: must be an array');

  return { ok: errors.length === 0, errors };
}

// ---------- routing & escalation ----------

// The model states the disputed amount (whatever the calculation: fees,
// percentages, differences). Code converts it to USD with the config rate table,
// so the $500 rule is the same for every currency. A missing currency is read as
// USD; null when there is no amount or the currency is not in the rate table.
function billingDiscrepancyUSD(c, config) {
  if (!c || typeof c.disputed_amount !== 'number') return null;
  const currency = (c.currency || 'USD').toUpperCase();
  const rate = config.fx_to_usd[currency];
  if (typeof rate !== 'number') return null;
  return Math.round(Math.abs(c.disputed_amount) * rate * 100) / 100;
}

function route(c, config, opts) {
  const t = config.thresholds;
  if (opts && opts.processingError) {
    return {
      queue: null,
      escalated: true,
      escalation_reasons: [{ code: 'PROCESSING_ERROR', detail: opts.processingError }],
    };
  }

  if (c.category === NOT_A_REQUEST) {
    // Noise. When in doubt, a human looks: missing a real customer costs more.
    if (c.confidence >= t.noise_min_confidence) {
      return { queue: null, escalated: false, escalation_reasons: [] };
    }
    return {
      queue: null,
      escalated: true,
      escalation_reasons: [{
        code: 'LOW_CONFIDENCE',
        detail: `classified as not a request with confidence ${c.confidence} < ${t.noise_min_confidence}`,
      }],
    };
  }

  const queue = c.needs_info ? config.needs_info_queue : config.category_to_queue[c.category];
  const reasons = [];

  // Vague tickets are expected to have low confidence; Support asks for details instead.
  if (c.confidence < t.low_confidence && !c.needs_info) {
    reasons.push({ code: 'LOW_CONFIDENCE', detail: `confidence ${c.confidence} < ${t.low_confidence}` });
  }
  if (c.category === 'Incident/Outage') {
    reasons.push({ code: 'OUTAGE', detail: 'category = Incident/Outage' });
  }
  // Only problems can have a wide impact: many users wanting a feature is not an incident.
  if (config.wide_impact_scopes.includes(c.reported_scope) && config.wide_impact_categories.includes(c.category)) {
    reasons.push({ code: 'WIDE_IMPACT', detail: `reported_scope = ${c.reported_scope}` });
  }
  const disc = billingDiscrepancyUSD(c, config);
  if (disc !== null && disc > t.billing_discrepancy_usd) {
    reasons.push({ code: 'BILLING_DISCREPANCY', detail: `disputed $${disc} > $${t.billing_discrepancy_usd}` });
  }
  if (c.security_concern) {
    reasons.push({ code: 'SECURITY_CONCERN', detail: 'security_concern = true' });
  }

  return { queue, escalated: reasons.length > 0, escalation_reasons: reasons };
}

// Which sheet tab the record lands in. Not stored: derived.
function destinationOf(record) {
  if (record.routing.escalated) return 'Escalation';
  if (record.classification && record.classification.category === NOT_A_REQUEST) return 'Noise';
  return record.routing.queue;
}

// ---------- label-free quality checks (production monitoring) ----------

// Extracted identifiers must be copied from the message. Any identifier that does
// not appear in the raw text was invented by the model. Needs no label,
// so it runs on every ticket.
// Both sides are compared as letters and digits only (any script, lowercase), so
// formatting differences don't count: "9,934" = "9934", "INV 552" = "INV-552", "#8821" = "8821".
// A changed character still counts: a typo the model "corrected" is flagged, because
// the team should know the value differs from what the customer wrote.
function ungroundedValues(rawMessage, c) {
  if (!c) return [];
  const norm = (s) => String(s || '').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  const text = norm(rawMessage);
  const out = [];
  const ids = c.identifiers || {};
  for (const key of Object.keys(ids)) {
    for (const v of ids[key] || []) {
      const needle = norm(v);
      if (needle && !text.includes(needle)) out.push(`${key}:${v}`);
    }
  }
  return out;
}

// Cost of one ticket from token counts and the per-model price table in config.
// Returns null when the model has no price entry.
function ticketCostUSD(model, inputTokens, outputTokens, config) {
  const p = (config.pricing_per_1m_tokens || {})[model];
  if (!p) return null;
  return Math.round(((inputTokens * p.input + outputTokens * p.output) / 1e6) * 1e6) / 1e6;
}

// One flat spreadsheet row per record (Google Sheets cannot hold nested JSON).
// Column order here is the column order of the Records tab. The queue tabs' formulas
// (docs/SETUP.md, "Queue tabs") read destination from column H and priority from column F:
// keep those two in place, or update the formulas.
function toSheetRow(record) {
  const c = record.classification || {};
  const x = record.extraction || {};
  const ids = x.identifiers || {};
  const r = record.routing;
  const join = (v) => (Array.isArray(v) ? v.join(', ') : '');
  const val = (v) => (v === null || v === undefined ? '' : v);
  // Identifiers not found in the message are kept, but labelled where the team reads them.
  const unverified = new Set((record.meta && record.meta.ungrounded_values) || []);
  const ids_ = (key) => (Array.isArray(ids[key])
    ? ids[key].map((v) => (unverified.has(`${key}:${v}`) ? `${v} (unverified)` : v)).join(', ')
    : '');
  return {
    received_at: record.received_at,
    record_id: record.record_id,
    source: record.source,
    sender: val(record.sender),
    category: val(c.category),
    priority: val(c.priority),
    confidence: val(c.confidence),
    destination: destinationOf(record),
    queue: val(r.queue),
    escalated: r.escalated,
    escalation_reasons: r.escalation_reasons.map((e) => e.code).join(', '),
    escalation_details: r.escalation_reasons.map((e) => e.detail).join('; '),
    summary: val(record.summary),
    core_issue: val(x.core_issue),
    reported_scope: val(c.reported_scope),
    security_concern: val(c.security_concern),
    needs_info: val(c.needs_info),
    multiple_issues: val(c.multiple_issues),
    account_ids: ids_('account_ids'),
    invoice_numbers: ids_('invoice_numbers'),
    error_codes: ids_('error_codes'),
    other_identifiers: ids_('other'),
    disputed_amount: val(x.disputed_amount),
    currency: val(x.currency),
    urgency_signals: join(x.urgency_signals),
    raw_message: sheetMessage(record),
    model: record.meta ? record.meta.model : '',
    prompt_version: record.meta ? record.meta.prompt_version : '',
    latency_ms: record.meta ? record.meta.latency_ms : '',
    total_tokens: record.meta ? record.meta.total_tokens : '',
    cost_usd: record.meta ? val(record.meta.cost_usd) : '',
    classify_attempts: record.meta ? val(record.meta.classify_attempts) : '',
    ungrounded_values: record.meta ? join(record.meta.ungrounded_values) : '',
    processed_at: record.meta ? record.meta.processed_at : '',
  };
}

// A Google Sheets cell holds at most 50,000 characters. The sheet copy of the message
// says when the model read only the start, and is cut to fit the cell.
const SHEET_CELL_MAX = 50000;
function sheetMessage(record) {
  const cut = record.meta && record.meta.message_truncated;
  const text = (cut ? '[Too long: the model read only the start of this message] ' : '') + (record.raw_message || '');
  return text.slice(0, SHEET_CELL_MAX);
}

// ---------- record assembly ----------

function buildRecord(envelope, c, routing, summary, meta) {
  return {
    record_id: envelope.record_id,
    source: envelope.source,
    sender: envelope.sender,
    received_at: envelope.received_at,
    raw_message: envelope.raw_message,
    classification: c ? {
      category: c.category,
      priority: c.priority,
      reported_scope: c.reported_scope,
      security_concern: c.security_concern,
      needs_info: c.needs_info,
      multiple_issues: c.multiple_issues,
      confidence: c.confidence,
    } : null,
    extraction: c ? {
      core_issue: c.core_issue,
      identifiers: c.identifiers,
      disputed_amount: c.disputed_amount,
      currency: c.currency,
      urgency_signals: c.urgency_signals,
    } : null,
    routing,
    summary,
    meta,
  };
}

// Classification used when email headers mark the message as an automatic reply:
// the LLM is skipped entirely.
function autoReplyClassification() {
  return {
    category: NOT_A_REQUEST, priority: null, reported_scope: null,
    security_concern: false, needs_info: false, multiple_issues: false, confidence: 1,
    core_issue: null, identifiers: { account_ids: [], invoice_numbers: [], error_codes: [], other: [] },
    disputed_amount: null, currency: null, urgency_signals: [], summary: null,
  };
}

// Plain words for each escalation reason, used at the start of an escalated summary.
const REASON_WORDS = {
  LOW_CONFIDENCE: 'low classification confidence',
  OUTAGE: 'likely outage',
  WIDE_IMPACT: 'sender reports multiple users affected',
  BILLING_DISCREPANCY: 'billing discrepancy over the threshold',
  SECURITY_CONCERN: 'possible security issue',
};

// The team summary comes from the classify call. Escalation is decided later by
// code, so code (not the model) adds the "Escalated:" prefix with the real reasons.
function teamSummary(c, routing) {
  if (!c || c.category === NOT_A_REQUEST || !c.summary) return null;
  if (!routing.escalated) return c.summary;
  const words = routing.escalation_reasons.map((r) => REASON_WORDS[r.code] || r.code.toLowerCase());
  return `Escalated: ${words.join(', ')}. ${c.summary}`;
}

// Summary for records with no model summary: noise and processing errors.
function fallbackSummary(envelope, c, routing) {
  if (envelope && envelope.auto_reply) {
    return 'Automatic reply (detected from email headers, not sent to the LLM); no customer action needed.';
  }
  if (routing.escalation_reasons.some((r) => r.code === 'PROCESSING_ERROR')) {
    return 'Escalated for manual triage: automatic classification failed. Read the raw message and route by hand.';
  }
  if (c && c.category === NOT_A_REQUEST) {
    const base = `Classified as not a customer request (confidence ${c.confidence}); no customer action detected.`;
    return routing.escalated ? `${base} Escalated because the noise classification is not certain; confirm and close or re-route.` : base;
  }
  return null;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    ENUMS, NOT_A_REQUEST, stableId, recordId, dedupeKey, isAutoReply, normalizeEnvelope, modelInput, fenceMessage, temperatureFor, parseLLMContent,
    validateClassification, billingDiscrepancyUSD, route, destinationOf, toSheetRow, buildRecord, fallbackSummary, teamSummary,
    ungroundedValues, ticketCostUSD, autoReplyClassification,
  };
}
