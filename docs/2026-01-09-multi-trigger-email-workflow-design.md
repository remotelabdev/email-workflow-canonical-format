# Multi-Trigger Email Workflow Design

**Date:** 2026-01-09
**Status:** Design Complete - Ready for Phase 1 Implementation
**Author:** Design session with user
**Related:** Extends [2026-01-07-intelligent-email-triage-design.md](./2026-01-07-intelligent-email-triage-design.md)

## Overview

Refactor the email triage workflow to use a **canonical email format** that's trigger-agnostic, making it easy to support multiple email sources (Gmail, IMAP, Outlook, webhooks) without duplicating processing logic.

**Current limitation:** Workflow is tightly coupled to Gmail's nested data structure, making it difficult to add other email triggers.

**Solution:** Introduce an Email Normalizer layer that transforms all trigger outputs into a clean, consistent format.

## Goals

### Primary Goals
1. **Refactor to canonical format** - Simplify processing pipeline, improve maintainability
2. **Future-proof architecture** - Make adding IMAP/other triggers trivial (5-minute task)
3. **Improve existing workflow** - Remove complex nested field access (`$json.from?.value?.[0]?.address`)
4. **Maintain backward compatibility** - Gmail workflow continues working, zero downtime

### Non-Goals (Explicitly Out of Scope)
- ❌ Implementing IMAP trigger now (design only, implement when needed)
- ❌ Email deduplication (different inboxes, no overlap)
- ❌ Self-hosted email server setup (complex, poor deliverability)
- ❌ Real-time email processing (5-minute polling is sufficient)

## Architecture

### Current Architecture (Gmail-Specific)

```
Gmail Trigger → Route: Use AI Analysis? → AI/Fallback → ...
                (Handles Gmail nested format directly)
```

**Problems:**
- Processing nodes use Gmail-specific field paths: `$json.from?.value?.[0]?.address`
- Multiple fallback chains: `$json.textPlain || $json.text || $json.body`
- Adding IMAP requires updating ~8 nodes with IMAP field mappings
- Brittle: If Gmail changes format, many nodes break

### New Architecture (Trigger-Agnostic)

```
Gmail Trigger → Email Normalizer ⎤
                                  ├→ Route: Use AI Analysis? → ...
IMAP Trigger → Email Normalizer  ⎦   (Uses canonical format only)
(future)
```

**Benefits:**
- Processing pipeline knows ONE format
- Adding triggers = add trigger node + normalizer (5 minutes)
- Simpler expressions: `$json.from_address` instead of `$json.from?.value?.[0]?.address`
- Easy to test: canonical format can be mocked

## Canonical Email Format

All triggers normalize to this standard structure:

```javascript
{
  "email_id": "abc123",              // Universal ID (Gmail ID or IMAP UID)
  "email_source": "gmail",           // Trigger type: "gmail" | "imap" | "outlook"
  "subject": "Email subject",
  "from_address": "user@example.com", // Always a string, never nested
  "from_name": "John Doe",            // Separate field for display name
  "body_text": "Plain text...",       // Consistent naming (not textPlain/text)
  "body_html": "<p>HTML...</p>",      // Consistent naming (not textAsHtml/html)
  "received_date": "2026-01-09T12:00:00Z",  // ISO 8601 timestamp
  "attachments": [],                  // Same structure across triggers
  "raw": {...}                        // Original trigger data (debugging only)
}
```

### Design Decisions

**Why flatten `from` field?**
- Gmail: `$json.from.value[0].address` (nested object)
- IMAP: `"John Doe <john@example.com>"` (simple string)
- Canonical: `from_address` + `from_name` (always strings, easy to access)

**Why `body_text` instead of `textPlain`?**
- Gmail uses: `textPlain`, `textAsHtml`, `text` (inconsistent)
- IMAP uses: `text`, `html`
- Canonical: `body_text`, `body_html` (clear, consistent)

**Why include `raw` field?**
- Debugging: Can inspect original trigger data if normalization fails
- Flexibility: Can add custom logic later without re-triggering emails
- Minimal cost: Slightly larger n8n execution data, but worth it

## Email Normalizer Node

### Implementation

**Node Type:** Code (JavaScript)
**Position:** Immediately after triggers, before "Route: Use AI Analysis?"
**Input:** Gmail or IMAP trigger output
**Output:** Canonical email format

```javascript
// Email Normalizer (Code node)
const trigger = $input.item.json;

// Auto-detect trigger type
const triggerType = trigger.labelIds ? 'gmail' :
                    trigger.uid ? 'imap' :
                    'unknown';

let normalized = {
  email_source: triggerType,
  subject: trigger.subject || '(No Subject)',
  received_date: trigger.internalDate || trigger.date || new Date().toISOString(),
  attachments: trigger.attachments || [],
  raw: trigger  // Keep original for debugging
};

if (triggerType === 'gmail') {
  // Gmail normalization
  normalized.email_id = trigger.id;
  normalized.from_address = trigger.from?.value?.[0]?.address || trigger.from || '';
  normalized.from_name = trigger.from?.value?.[0]?.name || '';
  normalized.body_text = trigger.textPlain || trigger.text || '';
  normalized.body_html = trigger.textAsHtml || trigger.html || '';

} else if (triggerType === 'imap') {
  // IMAP normalization (for future use)
  normalized.email_id = String(trigger.uid);

  // Parse "John Doe <john@example.com>" format
  const fromMatch = (trigger.from || '').match(/(.+?)\s*<(.+?)>/) || [null, '', trigger.from];
  normalized.from_name = fromMatch[1]?.trim() || '';
  normalized.from_address = fromMatch[2]?.trim() || trigger.from || '';

  normalized.body_text = trigger.text || '';
  normalized.body_html = trigger.html || '';

} else {
  // Unknown trigger - use safe defaults
  console.warn('Unknown trigger type, using fallback normalization');
  normalized.email_id = trigger.id || trigger.uid || 'unknown-' + Date.now();
  normalized.from_address = String(trigger.from || '');
  normalized.from_name = '';
  normalized.body_text = trigger.text || trigger.textPlain || '';
  normalized.body_html = trigger.html || trigger.textAsHtml || '';
}

return { json: normalized };
```

### Error Handling

**Normalization failures:**
- Falls back to empty strings (workflow continues)
- Logs warning to n8n execution history
- `raw` field preserves original data for manual inspection

**Field missing strategies:**
- Required fields (`subject`, `from_address`): Use safe defaults
- Optional fields (`body_html`, `from_name`): Empty string
- Always return valid structure (never throw error)

## Processing Pipeline Updates

### Nodes Requiring Changes

**1. Route: Extract URL Content? (Switch node)**

```javascript
// BEFORE (Gmail-specific):
{{ $json.ai_metadata?.hasLinks || /https?:\/\//.test($json.text || $json.textPlain || '') }}

// AFTER (canonical):
{{ $json.ai_metadata?.hasLinks || /https?:\/\//.test($json.body_text || '') }}
```

**2. Get data from firecrawl (HTTP Request)**

```javascript
// BEFORE:
"url": "{{ $json.text?.match(/https?:\/\/[^\s]+/)?.[0] || $json.textPlain?.match(/https?:\/\/[^\s]+/)?.[0] || '' }}"

// AFTER:
"url": "{{ $json.body_text?.match(/https?:\/\/[^\s]+/)?.[0] || '' }}"
```

**3. Save to KB (Enriched) - HTTP Request Body**

```javascript
// BEFORE:
{
  "email_id": {{ JSON.stringify($json.id || 'unknown-email-' + Date.now()) }},
  "subject": {{ JSON.stringify($json.subject || '(No Subject)') }},
  "from": {{ JSON.stringify($json.from?.value?.[0]?.text || $json.from?.text || 'No Sender') }},
  "body": {{ JSON.stringify($json.textPlain || $json.text || $json.body || '(Empty)') }},
  "ai_metadata": {{ JSON.stringify($json.ai_metadata || {}) }},
  "firecrawl_content": {{ JSON.stringify($json.markdown || $json.html || null) }},
  "attachments": {{ JSON.stringify($json.attachments || []) }}
}

// AFTER:
{
  "email_id": {{ JSON.stringify($json.email_id) }},
  "email_source": {{ JSON.stringify($json.email_source) }},
  "subject": {{ JSON.stringify($json.subject) }},
  "from_address": {{ JSON.stringify($json.from_address) }},
  "from_name": {{ JSON.stringify($json.from_name) }},
  "body_text": {{ JSON.stringify($json.body_text) }},
  "body_html": {{ JSON.stringify($json.body_html) }},
  "received_date": {{ JSON.stringify($json.received_date) }},
  "ai_metadata": {{ JSON.stringify($json.ai_metadata || {}) }},
  "firecrawl_content": {{ JSON.stringify($json.markdown || $json.html || null) }},
  "attachments": {{ JSON.stringify($json.attachments) }}
}
```

**4. Save to Joplin - HTTP Request Body**

```javascript
// BEFORE:
{
  "title": {{ JSON.stringify($('Route: Use AI Analysis?').item.json.subject || '(No Subject)') }},
  "body": {{ JSON.stringify($('Route: Use AI Analysis?').item.json.textAsHtml || $('Route: Use AI Analysis?').item.json.textPlain || $('Route: Use AI Analysis?').item.json.text || '(Empty)') }},
  "tags": {{ JSON.stringify($json.ai_metadata?.topic_tags?.join(', ') || '') }},
  "source_url": {{ JSON.stringify('mailto:' + ($('Route: Use AI Analysis?').item.json.from?.value?.[0]?.address || $('Route: Use AI Analysis?').item.json.from || '')) }},
  "is_todo": {{ $json.ai_metadata?.type === 'task' ? 1 : 0 }}
}

// AFTER:
{
  "title": {{ JSON.stringify($('Email Normalizer').item.json.subject) }},
  "body": {{ JSON.stringify($('Email Normalizer').item.json.body_html || $('Email Normalizer').item.json.body_text) }},
  "tags": {{ JSON.stringify($json.ai_metadata?.topic_tags?.join(', ') || '') }},
  "source_url": {{ JSON.stringify('mailto:' + $('Email Normalizer').item.json.from_address) }},
  "is_todo": {{ $json.ai_metadata?.type === 'task' ? 1 : 0 }}
}
```

### Benefits of Refactoring

| Aspect | Before | After |
|--------|--------|-------|
| **Field access** | `$json.from?.value?.[0]?.address` | `$json.from_address` |
| **Fallback chains** | `$json.textPlain \|\| $json.text \|\| $json.body` | `$json.body_text` |
| **Node reference** | `$('Route: Use AI Analysis?').item.json.subject` | `$('Email Normalizer').item.json.subject` |
| **Lines of code** | ~15 lines with fallbacks | ~10 lines, no fallbacks |
| **Maintainability** | High (changes in 8+ nodes) | Low (changes in 1 normalizer) |

## Future IMAP Implementation

### When to Implement

**Implement IMAP when:**
- User gets ProtonMail Plus (with Bridge app)
- User chooses another IMAP provider (FastMail, custom domain, etc.)
- User has a second email account to monitor

**Do NOT implement until:**
- User has actual IMAP credentials
- Normalizer and canonical format are tested with Gmail

### Implementation Steps

**Phase 1: Add IMAP Trigger Node (5 minutes)**

1. Add new node: "Email Read (IMAP)"
2. Configure settings:
   ```
   IMAP Server: 127.0.0.1 (ProtonMail Bridge) or smtp.provider.com
   Port: 1143 (ProtonMail) or 993 (standard IMAP SSL)
   Mailbox: INBOX/ToProcess
   Poll Interval: Every 5 minutes
   Mark as: Read
   Post-processing: Move to folder "Processed"
   ```
3. Connect: IMAP Trigger → Email Normalizer (existing node)
4. Test with test folder before production

**Phase 2: Configure Credentials**

1. Create IMAP credential in n8n credential manager
2. For ProtonMail Bridge:
   - Username: your-email@protonmail.com
   - Password: Bridge-generated password (from Bridge app settings)
   - Server: 127.0.0.1:1143
   - TLS: Disabled (Bridge already encrypts locally)
3. For other providers:
   - Use app-specific password when available
   - Enable SSL/TLS (port 993)

**Phase 3: Test & Activate**

1. Create "test" folder in email account
2. Move test email to folder
3. Run workflow manually
4. Verify email appears in KB and Joplin
5. Check email moved to "Processed" folder
6. Switch to production folder ("ToProcess" or "INBOX")

### IMAP Configuration Details

**Folder Strategy:**
```
INBOX
├── ToProcess        ← IMAP trigger watches this folder
├── Processed        ← Emails moved here after successful processing
└── Failed           ← (Optional) Emails moved here if KB save fails
```

**Email Filters (Set up in email provider):**
- Rule 1: If from `important-sender@company.com` → Move to "ToProcess"
- Rule 2: If subject contains `[KB]` → Move to "ToProcess"
- Rule 3: If starred/flagged → Move to "ToProcess"

**Why use filters?**
- Prevents processing newsletters, spam, etc.
- User controls what gets processed
- Keeps workflow simple (no complex filtering logic in n8n)

### IMAP Provider Options

| Provider | IMAP Support | Setup Complexity | Privacy | Cost |
|----------|-------------|------------------|---------|------|
| **ProtonMail Bridge** | ✅ Paid only | Medium (Bridge app) | Excellent (E2EE) | $3.99/mo |
| **FastMail** | ✅ Built-in | Easy (app password) | Good | $3/mo |
| **iCloud Mail** | ✅ Built-in | Easy (app password) | Good | Free |
| **Custom Domain** | ✅ Depends on host | Medium (DNS setup) | Varies | $3-12/mo |
| **Self-hosted** | ✅ Full control | Hard (maintenance) | Excellent | Time cost |

**Recommendation for user:** ProtonMail Plus when ready for privacy, or FastMail for ease of use.

## Error Handling

### IMAP Connection Failures

**Common failure scenarios:**
- IMAP server offline/maintenance
- Network issues
- Authentication expired (password changed)
- Folder doesn't exist
- Rate limiting

**Handling strategy:**

```javascript
// In IMAP Trigger node settings:
{
  "continueOnFail": true,          // Don't stop entire workflow
  "onError": "continueErrorOutput"  // Route to error handler
}
```

**Error Handler Node (Code):**

```javascript
// Runs when IMAP fails
const error = {
  timestamp: new Date().toISOString(),
  trigger_type: 'imap',
  error_message: $json.error?.message || 'Unknown error',
  error_code: $json.error?.code || 'N/A',
  severity: 'warning',  // 'warning' | 'critical'
  retry_in: '5 minutes' // Next poll attempt
};

// Log to n8n execution history
console.error('IMAP Trigger Failed:', JSON.stringify(error, null, 2));

// Future: Call error notification workflow
// This is prepared but not implemented until user needs it
// await $http.post('http://localhost:5678/webhook/error-handler', error);

return { json: error };
```

### Graceful Degradation

**If IMAP fails:**
- ✅ Gmail trigger continues processing normally
- ✅ Error logged to n8n execution history
- ✅ IMAP retries automatically on next poll (5 minutes)
- ✅ No manual intervention needed for transient failures
- ⚠️ Persistent failures visible in n8n UI (user can investigate)

**If Gmail fails:**
- ✅ IMAP trigger continues processing normally (when implemented)
- Same error handling as IMAP

**If both fail:**
- Workflow execution shows errors for both
- User can investigate via n8n UI
- No emails lost (they remain in mailboxes)

### Future: Error Notification Workflow

**Design (not implemented yet):**

```
Error Handler Webhook ← Called by any workflow
  ↓
Check Severity (Switch)
  ├─ Critical → Send email + Slack notification
  └─ Warning → Log to database, send daily digest
```

**When to implement:**
- User wants immediate alerts for failures
- User has Slack/Discord/email notification set up
- User is running workflows in production 24/7

**How to add later:**
1. Create new workflow: "Error Handler"
2. Add webhook trigger
3. Add notification nodes (email, Slack, etc.)
4. Update error handler code to call webhook
5. No changes to main workflow structure

## Migration Strategy

### Phase 1: Refactor to Canonical Format (Current Sprint)

**Goal:** Improve existing Gmail workflow, prepare for future triggers

**Tasks:**
1. Add "Email Normalizer" Code node after Gmail Trigger
2. Update "Route: Extract URL Content?" switch logic
3. Update "Get data from firecrawl" HTTP request
4. Update "Save to KB (Enriched)" HTTP request body
5. Update "Save to Joplin" HTTP request body
6. Test with pinned Gmail data
7. Test with live Gmail email (send test email)
8. Commit changes to git

**Success criteria:**
- ✅ Workflow processes Gmail emails successfully
- ✅ KB entries contain all expected fields
- ✅ Joplin notes contain full email content
- ✅ No regressions in existing functionality
- ✅ Code is cleaner (fewer fallback chains)

**Risk mitigation:**
- Test in isolated git worktree first
- Keep backup of working workflow
- Test with pinned data before live email
- Can rollback to previous workflow if issues

### Phase 2: Add IMAP Support (Future - When User Ready)

**Prerequisites:**
- User has IMAP provider (ProtonMail Plus or alternative)
- User has IMAP credentials
- Phase 1 complete and tested

**Tasks:**
1. Add "Email Read (IMAP)" trigger node
2. Configure IMAP credentials in n8n
3. Connect IMAP Trigger → Email Normalizer
4. Add error handler node for IMAP failures
5. Test with test folder
6. Configure email filters in provider
7. Activate production folder

**Success criteria:**
- ✅ IMAP emails processed and saved to KB/Joplin
- ✅ Emails moved to "Processed" folder after success
- ✅ Gmail continues working independently
- ✅ IMAP failures don't stop Gmail processing

**Estimated time:** 30 minutes setup + 30 minutes testing

### Phase 3: Add Error Notifications (Optional Future)

**When to do this:**
- User wants proactive monitoring
- User runs workflows 24/7 in production
- User has notification channels set up (Slack, email)

**Tasks:**
1. Create "Error Handler" workflow with webhook trigger
2. Add notification nodes (Slack, email, etc.)
3. Update error handler code to call webhook
4. Test with simulated failures
5. Configure notification preferences

## Testing Strategy

### Phase 1 Testing (Canonical Format Refactor)

**Unit Tests (per node):**
1. **Email Normalizer:**
   - Test with real Gmail trigger data (pinned)
   - Verify all fields mapped correctly
   - Test with missing fields (empty subject, no sender)
   - Test with malformed data

2. **Save to KB:**
   - Test with normalized format
   - Verify JSON body is valid
   - Test with special characters in fields
   - Test with very long email body

3. **Save to Joplin:**
   - Test with HTML body
   - Test with plain text only
   - Verify tags and metadata

**Integration Tests (full flow):**
1. Send test email to Gmail with:
   - Subject with quotes: `Testing "quotes" in subject`
   - Body with special chars: `Line 1\nLine 2\t\tTabbed`
   - URL in body: `Check this: https://example.com`
2. Verify in KB: All fields present, properly escaped
3. Verify in Joplin: Note created with full content
4. Check n8n execution: No errors, clean logs

### Phase 2 Testing (IMAP Addition)

**Pre-production tests:**
1. Create "test" folder in IMAP account
2. Move 3 test emails to folder (simple, with URL, with attachment)
3. Run workflow manually
4. Verify all 3 emails processed correctly
5. Verify emails moved to "Processed" folder
6. Check Gmail still works independently

**Production activation:**
1. Move 1 email to "ToProcess" folder
2. Wait for next poll (5 minutes)
3. Verify processing
4. Monitor for 24 hours
5. Check execution history for errors

### Edge Cases to Test

**Email content:**
- Empty subject
- No sender name (email address only)
- Very long subject (>1000 chars)
- Emoji in subject/body
- Multiple URLs in body
- Attachments (currently ignored, but should not break)
- Non-English characters (UTF-8)

**Failure scenarios:**
- KB offline when email arrives
- Joplin offline when email arrives
- Firecrawl timeout
- AI analysis timeout
- IMAP folder doesn't exist
- IMAP authentication fails

**Recovery scenarios:**
- KB comes back online after being down
- Re-process email manually via n8n UI
- Move email back from "Processed" to "ToProcess"

## Technical Dependencies

### Required (Phase 1)

- **n8n:** >= 1.0.0 (for Code nodes and LangChain)
- **Ollama:** Running on http://localhost:11434 (AI analysis)
- **FastAPI:** Running on http://localhost:8000 (KB endpoint)
- **Joplin 2:** Running on http://127.0.0.1:41184 (note storage)

### Required (Phase 2 - IMAP)

- **IMAP Provider:** One of:
  - ProtonMail Plus with Bridge app (for ProtonMail)
  - Any standard IMAP server (port 993 SSL)
  - Custom domain with IMAP support
- **IMAP Credentials:** Username, password (or app password)
- **Email Folders:** Ability to create folders and move emails

### Optional

- **Firecrawl API:** For URL content extraction (can be disabled)
- **Todoist API:** For task creation (can be disabled)
- **Error notification service:** Slack, Discord, email SMTP (future)

## Configuration

### Workflow Variables

```bash
# n8n Workflow Settings → Variables

# Feature toggles
FIRECRAWL_ENABLED=true      # Enable/disable URL extraction
AI_ANALYSIS_ENABLED=true    # Enable/disable AI categorization

# Future IMAP settings (not used until Phase 2)
IMAP_ENABLED=false          # Enable/disable IMAP trigger
IMAP_POLL_INTERVAL=5        # Minutes between polls
IMAP_FOLDER_WATCH=ToProcess # Folder to watch
IMAP_FOLDER_DONE=Processed  # Where to move processed emails
```

### Environment Variables (for services)

```bash
# Ollama (AI Analysis)
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b

# FastAPI (KB Backend)
KB_API_URL=http://localhost:8000/kb/process-email
KB_API_KEY=your-api-key-here

# Joplin (Note Storage)
JOPLIN_API_URL=http://127.0.0.1:41184
JOPLIN_TOKEN=your-token-here

# Firecrawl (Optional)
FIRECRAWL_API_KEY=your-firecrawl-key
FIRECRAWL_TIMEOUT=30
```

## Success Metrics

### Phase 1 (Canonical Format)

**Code Quality:**
- ✅ Reduced field access complexity (nested → flat)
- ✅ Reduced lines of code in HTTP request bodies (~30% reduction)
- ✅ No fallback chains in processing nodes

**Functionality:**
- ✅ 100% backward compatibility with Gmail
- ✅ Zero regressions in existing features
- ✅ Easier to debug (canonical format in logs)

### Phase 2 (IMAP Support)

**Reliability:**
- ✅ >99% IMAP email processing success rate
- ✅ <5 minute average processing latency
- ✅ Gmail unaffected by IMAP failures (graceful degradation)

**Maintainability:**
- ✅ Adding IMAP trigger takes <30 minutes
- ✅ No changes to processing pipeline
- ✅ Clear separation of concerns (normalizer vs processor)

## Appendix: Data Format Comparison

### Gmail Trigger Output (Before Normalization)

```json
{
  "id": "19b8d3c56709179c",
  "threadId": "19b8d3c56709179c",
  "labelIds": ["INBOX", "UNREAD"],
  "snippet": "Email preview...",
  "internalDate": "1736467200000",
  "from": {
    "value": [
      {
        "name": "John Doe",
        "address": "john@example.com"
      }
    ],
    "html": "<span class=\"mp_address_name\">John Doe</span> ...",
    "text": "John Doe <john@example.com>"
  },
  "to": {
    "value": [
      {
        "name": "Me",
        "address": "me@gmail.com"
      }
    ]
  },
  "subject": "Test Email",
  "textPlain": "This is plain text body...",
  "textAsHtml": "<p>This is HTML body...</p>",
  "text": "This is fallback text...",
  "html": "<html>...</html>",
  "attachments": []
}
```

### IMAP Trigger Output (Before Normalization)

```json
{
  "uid": 12345,
  "flags": ["\\Seen"],
  "date": "2026-01-09T12:00:00.000Z",
  "from": "John Doe <john@example.com>",
  "to": "me@example.com",
  "subject": "Test Email",
  "text": "This is plain text body...",
  "html": "<p>This is HTML body...</p>",
  "attachments": []
}
```

### Canonical Format (After Normalization)

```json
{
  "email_id": "19b8d3c56709179c",
  "email_source": "gmail",
  "subject": "Test Email",
  "from_address": "john@example.com",
  "from_name": "John Doe",
  "body_text": "This is plain text body...",
  "body_html": "<p>This is HTML body...</p>",
  "received_date": "2026-01-09T12:00:00.000Z",
  "attachments": [],
  "raw": { ... }  // Original trigger data
}
```

---

## Next Steps

1. **Review & Approve:** Validate this design meets requirements
2. **Implementation Plan:** Create detailed step-by-step plan for Phase 1
3. **Set up workspace:** Create isolated git worktree for development
4. **Implement Phase 1:** Refactor to canonical format
5. **Test thoroughly:** Verify no regressions
6. **Document:** Update SETUP.md with new architecture
7. **Phase 2 (Future):** Implement IMAP when user has provider
