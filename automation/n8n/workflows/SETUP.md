# KB Automation - Email Ingest Workflow Setup Guide (v2.0)

## What's New in v2.0

**Major Refactoring: Multi-Trigger Email Support with Canonical Format**

Version 2.0 introduces a **trigger-agnostic architecture** that allows the workflow to work with any email source (Gmail, IMAP, webhooks, etc.) through a canonical email format.

### Key Changes

1. **Email Normalizer Node** - New Code node that transforms any email trigger into a standardized format
2. **Canonical Email Format** - All downstream nodes now use simple, flat field access
3. **Simplified Maintenance** - Adding new email triggers takes 5 minutes instead of 2-3 hours
4. **Better Testing** - Pin canonical format data to test without live email triggers

### Before vs. After

**v1.0 (Gmail-only):**
```javascript
// Complex, nested Gmail-specific access
$json.from.value[0].address
$json.textPlain
$json.internalDate
```

**v2.0 (Universal):**
```javascript
// Simple, flat canonical access
$json.from_address
$json.body_text
$json.received_date
```

### Canonical Email Format Specification

All emails are normalized to this flat structure:

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `email_id` | string | Unique identifier | `"18d4b2c8f9a1e5d3"` |
| `email_source` | string | Trigger type | `"gmail"` or `"imap"` |
| `from_address` | string | Sender email | `"sender@example.com"` |
| `from_name` | string | Sender name | `"John Doe"` |
| `subject` | string | Email subject | `"Meeting Notes"` |
| `body_text` | string | Plain text body | `"Let's meet..."` |
| `body_html` | string | HTML body | `"<p>Let's meet...</p>"` |
| `received_date` | string | ISO timestamp | `"2026-01-09T10:30:00Z"` |
| `attachments` | array | Attachment list | `[]` or `[{...}]` |
| `raw` | object | Original trigger data | `{...}` (for debugging) |

---

## Prerequisites

### System Requirements
- n8n installed and running (v1.0.0 or higher recommended)
- Access to FastAPI backend (for KB storage)
- Joplin instance with API access (for note storage)
- Firecrawl API key (for URL content extraction)

### Required Accounts and API Keys
1. **Gmail API** (if using Gmail trigger)
   - Google Cloud Project with Gmail API enabled
   - OAuth 2.0 credentials configured

2. **Firecrawl API**
   - Sign up at https://firecrawl.dev
   - Get API key from dashboard

3. **Joplin**
   - Desktop or server installation
   - Web Clipper service enabled
   - API token generated

4. **FastAPI Backend**
   - Backend service running
   - KB endpoints accessible
   - Database initialized

---

## Installation

### Step 1: Import Workflow into n8n

**Important**: The workflow file contains a unique `id` field that may cause conflicts if you already have an older version imported.

**Option A: First-time import (recommended)**
```bash
# Import from n8n GUI
# File → Import Workflow → Select file
# Location: automation/n8n/workflows/workflow-skeltons/KB Automation - Email Ingest.json
```

**Option B: Replacing existing workflow**

If you get duplicate nodes or the Email Normalizer doesn't appear:

```bash
# Remove workflow ID to force creation of new workflow
cd automation/n8n/workflows/workflow-skeltons
jq 'del(.id)' "KB Automation - Email Ingest.json" > KB-CLEAN-IMPORT.json

# Import KB-CLEAN-IMPORT.json through n8n GUI
```

**Option C: Fresh UUIDs (if node conflicts persist)**
```bash
python3 << 'EOF'
import json, uuid

with open('KB Automation - Email Ingest.json') as f:
    wf = json.load(f)

# Remove workflow ID
if 'id' in wf:
    del wf['id']

# Regenerate all node IDs
for node in wf['nodes']:
    node['id'] = str(uuid.uuid4())

with open('KB-CLEAN-IMPORT.json', 'w') as f:
    json.dump(wf, f, indent=2)
print("✅ Clean workflow created: KB-CLEAN-IMPORT.json")
EOF
```

### Step 2: Verify All Nodes Imported

After importing, you should see **14 nodes** in the workflow canvas:

1. **Gmail Trigger** - Triggers on new Gmail emails
2. **Email Normalizer** - Transforms to canonical format ⭐ NEW in v2.0
3. **Route: Extract URL Content?** - Decides if Firecrawl is needed
4. **Extract URL Content (Firecrawl)** - Fetches URL content
5. **Merge Email + Firecrawl** - Combines email and extracted content
6. **Prepare KB Metadata** - Formats for KB storage
7. **Save to KB (Enriched)** - Stores in FastAPI backend
8. **Save to KB (Simple)** - Stores email without enrichment
9. **Save to Joplin** - Creates Joplin note
10. **Error Handler** - Catches workflow failures
11-14. Various helper nodes

**If you only see 13 nodes**: Email Normalizer may be positioned off-canvas. Try:
```
- Zoom out (Ctrl/Cmd + Mouse Wheel)
- Use "Fit to View" button
- Re-import with Option B or C above
```

### Step 3: Configure Credentials

#### 3.1 Gmail OAuth2
```
Settings → Credentials → Create New
Type: Google OAuth2 API
Name: Gmail OAuth2
Scopes: https://www.googleapis.com/auth/gmail.readonly
```

Apply to: **Gmail Trigger** node

#### 3.2 Firecrawl API
```
Settings → Credentials → Create New
Type: Header Auth
Name: Firecrawl API
Header: Authorization
Value: Bearer YOUR_API_KEY
```

Apply to: **Extract URL Content (Firecrawl)** node

#### 3.3 Joplin API
```
Settings → Credentials → Create New
Type: Joplin API
Name: Joplin Local
API Token: YOUR_JOPLIN_TOKEN
```

Apply to: **Save to Joplin** node

#### 3.4 FastAPI Backend
No credentials needed if backend allows anonymous KB creation. If authentication required:
```
Settings → Credentials → Create New
Type: Header Auth
Name: FastAPI Backend
Header: Authorization
Value: Bearer YOUR_BACKEND_TOKEN
```

Apply to: **Save to KB (Enriched)** and **Save to KB (Simple)** nodes

### Step 4: Configure Node Settings

#### 4.1 Gmail Trigger Node
```
Event: Email Received
Label IDs: INBOX (or custom labels)
Simple Format: ON (important!)
Poll Interval: 60 seconds
```

#### 4.2 Email Normalizer Node (NEW)
This node should already be configured correctly. Verify:
```javascript
// Code should start with:
const trigger = $input.item.json;

// Auto-detect trigger type
const triggerType = trigger.labelIds ? 'gmail' :
                    trigger.uid ? 'imap' :
                    'unknown';
```

No changes needed unless customizing for additional triggers.

#### 4.3 Save to KB Nodes
Update base URL to match your backend:
```
URL: http://localhost:8000/api/kb/items
Method: POST
Body (all fields use canonical format):
{
  "title": "={{ $json.subject }}",
  "source": "email",
  "tags": ["email", "={{ $json.email_source }}"],
  "metadata": {
    "from": "={{ $json.from_address }}",
    "from_name": "={{ $json.from_name }}",
    "received_date": "={{ $json.received_date }}"
  }
}
```

#### 4.4 Save to Joplin Node
Update notebook ID:
```
Notebook: YOUR_NOTEBOOK_ID
Title: "={{ $json.subject }}"
Body: "From: {{ $json.from_name }} <{{ $json.from_address }}>\n\n{{ $json.body_text }}"
```

---

## Testing

### Method 1: Test with Pinned Data (Recommended)

This allows testing the entire workflow without triggering real emails.

**Step 1: Pin canonical format data to Email Normalizer node**

Right-click **Email Normalizer** → Pin Data → Paste this:

```json
{
  "email_id": "test-email-001",
  "email_source": "gmail",
  "from_address": "test@example.com",
  "from_name": "Test Sender",
  "subject": "Test Email with URL",
  "body_text": "Check this out: https://example.com/article\n\nThis is a test email.",
  "body_html": "<p>Check this out: <a href=\"https://example.com/article\">https://example.com/article</a></p><p>This is a test email.</p>",
  "received_date": "2026-01-10T10:30:00Z",
  "attachments": [],
  "raw": {
    "id": "test-email-001",
    "labelIds": ["INBOX"],
    "from": {
      "value": [
        {
          "address": "test@example.com",
          "name": "Test Sender"
        }
      ]
    },
    "subject": "Test Email with URL",
    "textPlain": "Check this out: https://example.com/article\n\nThis is a test email.",
    "textAsHtml": "<p>Check this out: <a href=\"https://example.com/article\">https://example.com/article</a></p><p>This is a test email.</p>",
    "internalDate": "1736506200000",
    "attachments": []
  }
}
```

**Step 2: Execute workflow**
- Click "Execute Workflow" button
- All nodes should process using the pinned canonical format
- Verify each node shows successful execution

**Expected Results:**
- ✅ Email Normalizer: Outputs canonical format (or uses pinned data)
- ✅ Route: Detects URL, routes to Firecrawl
- ✅ Firecrawl: Extracts content (or shows error if invalid URL)
- ✅ Save to KB: Creates KB item with enriched content
- ✅ Save to Joplin: Creates Joplin note

### Method 2: Test with Live Gmail Email

**Step 1: Send test email**
Send an email to your Gmail account with:
- Subject: "Test KB Automation"
- Body: "This is a test email with a URL: https://example.com"

**Step 2: Wait for trigger**
- Workflow should execute within 60 seconds (poll interval)
- Check n8n execution history

**Step 3: Verify Email Normalizer output**
Click on **Email Normalizer** execution → View output data

Should see canonical format:
```json
{
  "email_id": "18d4b2c8f9a1e5d3",
  "email_source": "gmail",
  "from_address": "sender@gmail.com",
  "from_name": "Your Name",
  "subject": "Test KB Automation",
  "body_text": "This is a test email...",
  "body_html": "<div>This is a test email...</div>",
  "received_date": "2026-01-10T10:30:00.000Z",
  "attachments": [],
  "raw": {...}
}
```

**Step 4: Check storage**
- FastAPI: `curl http://localhost:8000/api/kb/items` (should show new item)
- Joplin: Open Joplin, check configured notebook for new note

---

## Troubleshooting

### Issue 1: Email Normalizer Node Missing After Import

**Symptoms:** Only 13 nodes visible instead of 14

**Causes:**
1. Workflow ID collision (n8n updated existing workflow instead of creating new)
2. Node positioned off-canvas (negative coordinates)

**Solutions:**
1. Remove workflow ID before import (see Installation Step 1, Option B)
2. Zoom out and look for nodes at negative coordinates
3. Use Option C to regenerate all UUIDs

### Issue 2: Canonical Format Fields Empty

**Symptoms:** `from_address` is `""`, `body_text` is `""`

**Cause:** Email Normalizer received unexpected trigger format

**Solution:**
Check Email Normalizer output's `raw` field:
```javascript
// Look at raw field to see original structure
console.log($json.raw);

// Update Email Normalizer logic if needed
// Example: Handle new trigger type
if (trigger.customField) {
  normalized.email_id = trigger.customField.id;
  // ...
}
```

### Issue 3: Gmail Trigger Not Firing

**Symptoms:** No executions appear even after sending email

**Checks:**
1. Gmail OAuth2 credentials connected?
2. Workflow activated? (toggle at top right)
3. Gmail API quota exceeded? (check Google Cloud Console)
4. Label filter correct? (check Gmail Trigger settings)

### Issue 4: Firecrawl Returns 403 Forbidden

**Symptoms:** "Forbidden - perhaps check your credentials?"

**Checks:**
1. Firecrawl API key valid? (check dashboard)
2. Header format correct? `Authorization: Bearer YOUR_KEY`
3. URL accessible? (some sites block scrapers)

### Issue 5: Save to KB/Joplin Fails

**Symptoms:** Nodes show error status

**KB Backend Checks:**
```bash
# Test backend is running
curl http://localhost:8000/health

# Test KB endpoint
curl -X POST http://localhost:8000/api/kb/items \
  -H "Content-Type: application/json" \
  -d '{"title":"Test","source":"test"}'
```

**Joplin Checks:**
```bash
# Test Joplin API
curl http://localhost:41184/ping

# Test with API token
curl http://localhost:41184/folders?token=YOUR_TOKEN
```

### Issue 6: Duplicate Nodes After Re-Import

**Symptoms:** 27+ nodes visible, workflow looks merged

**Cause:** n8n merged new workflow with existing one due to node ID conflicts

**Solution:**
1. Delete the corrupted workflow from n8n
2. Use Installation Option C to generate fresh UUIDs
3. Re-import clean version

---

## Advanced: Adding New Email Triggers

The canonical format architecture makes adding new triggers simple.

### Example: Adding IMAP Trigger

**Step 1: Add IMAP trigger node**
```
Add Node → Trigger → Email Trigger (IMAP)
Configure: IMAP server, credentials
```

**Step 2: Update Email Normalizer**

The existing code already handles IMAP auto-detection:

```javascript
// Email Normalizer already handles IMAP
const triggerType = trigger.labelIds ? 'gmail' :
                    trigger.uid ? 'imap' :  // ← IMAP detected by uid field
                    'unknown';

if (triggerType === 'imap') {
  normalized.email_id = String(trigger.uid);
  const fromMatch = (trigger.from || '').match(/(.+?)\s*<(.+?)>/) || [null, '', trigger.from];
  normalized.from_name = fromMatch[1]?.trim() || '';
  normalized.from_address = fromMatch[2]?.trim() || trigger.from || '';
  normalized.body_text = trigger.text || '';
  normalized.body_html = trigger.html || '';
}
```

**Step 3: Connect IMAP trigger to Email Normalizer**
```
IMAP Trigger → Email Normalizer → (rest of workflow unchanged)
```

**Step 4: Test with pinned data**
Pin IMAP-format data to Email Normalizer:
```json
{
  "uid": 12345,
  "from": "John Doe <john@example.com>",
  "subject": "Test IMAP Email",
  "text": "This is the plain text body",
  "html": "<p>This is the HTML body</p>",
  "date": "2026-01-10T10:30:00Z",
  "attachments": []
}
```

Execute and verify canonical format output matches expectations.

**Total time: ~5 minutes** (vs. 2-3 hours to refactor entire workflow)

### Example: Adding Webhook Trigger

**Step 1: Add Webhook node**
```
Add Node → Trigger → Webhook
Path: /email-webhook
Method: POST
```

**Step 2: Extend Email Normalizer**
```javascript
// Add webhook detection
const triggerType = trigger.labelIds ? 'gmail' :
                    trigger.uid ? 'imap' :
                    trigger.webhook_source ? 'webhook' :  // ← NEW
                    'unknown';

// Add webhook normalization
if (triggerType === 'webhook') {
  normalized.email_id = trigger.message_id || 'webhook-' + Date.now();
  normalized.from_address = trigger.sender_email || '';
  normalized.from_name = trigger.sender_name || '';
  normalized.body_text = trigger.text_content || '';
  normalized.body_html = trigger.html_content || '';
}
```

**Step 3: Connect and test**
```
Webhook → Email Normalizer → (rest of workflow)
```

---

## Workflow Architecture (v2.0)

```
┌─────────────────────┐
│  Email Trigger      │  Gmail / IMAP / Webhook
│  (any source)       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  Email Normalizer   │ ⭐ NEW - Transforms to canonical format
│  (Code Node)        │
└──────────┬──────────┘
           │
           │ Canonical Format (10 fields)
           │ • email_id, email_source
           │ • from_address, from_name
           │ • subject, body_text, body_html
           │ • received_date, attachments, raw
           │
           ▼
┌─────────────────────┐
│  Route: Extract     │  Checks for URLs in body_text
│  URL Content?       │
└──────────┬──────────┘
           │
     ┌─────┴──────┐
     │            │
     ▼            ▼
┌─────────┐  ┌──────────────┐
│ Skip    │  │  Firecrawl   │
│         │  │  Extraction  │
└────┬────┘  └───────┬──────┘
     │               │
     └───────┬───────┘
             │
             ▼
     ┌───────────────┐
     │  Save to KB   │
     └───────┬───────┘
             │
             ▼
     ┌───────────────┐
     │ Save to Joplin│
     └───────────────┘
```

**Key Benefit**: All nodes below Email Normalizer are **trigger-agnostic**. They only use canonical format fields, so adding new triggers requires zero changes to processing logic.

---

## Maintenance

### Monitoring
- Check n8n execution history regularly
- Monitor FastAPI backend logs
- Check Joplin notebook for new notes

### Backups
Workflow JSON is in version control:
```bash
# Create backup before changes
cd automation/n8n/workflows/workflow-skeltons
cp "KB Automation - Email Ingest.json" "KB Automation - Email Ingest.backup-$(date +%Y%m%d).json"
```

### Updating Email Normalizer Logic
If you need to add support for new email formats:

1. Update Email Normalizer Code node
2. Test with pinned data first
3. Verify canonical format output has all 10 fields
4. Test with live trigger
5. Export updated workflow JSON
6. Commit to git

### Debugging Tips

**Enable execution logging:**
```
Settings → Executions → Save Execution Data
Set to: Save on error and success
```

**Check Email Normalizer raw output:**
```javascript
// Temporarily add at end of Email Normalizer
console.log('Raw trigger data:', normalized.raw);
return { json: normalized };
```

**Test individual nodes:**
- Pin data to Email Normalizer
- Execute individual downstream nodes
- Verify field access works with canonical format

---

## Migration from v1.0

If you have the old Gmail-specific workflow running:

### Option A: Fresh Install (Recommended)
1. Import v2.0 workflow as new workflow (use Option B/C to avoid conflicts)
2. Configure credentials
3. Test thoroughly with pinned data
4. Deactivate old workflow
5. Activate new workflow
6. Monitor for 24 hours
7. Delete old workflow

### Option B: In-Place Upgrade (Advanced)
1. Export current workflow as backup
2. Add Email Normalizer node manually
3. Update all downstream nodes to use canonical format:
   - Replace `$json.from.value[0].address` → `$json.from_address`
   - Replace `$json.textPlain` → `$json.body_text`
   - Replace `$json.internalDate` → `$json.received_date`
   - etc.
4. Test extensively before activating

**Time estimate:**
- Option A: 15 minutes
- Option B: 1-2 hours

---

## Support

For issues specific to this workflow:
- Check troubleshooting section above
- Review Email Normalizer output for data format issues
- Test with pinned canonical format data first

For n8n issues:
- n8n Documentation: https://docs.n8n.io
- n8n Community: https://community.n8n.io

For backend/Joplin/Firecrawl issues:
- Check respective service documentation
- Verify API endpoints are accessible
- Test with curl/Postman before debugging workflow

---

## Appendix: Canonical Format Examples

### Gmail Source
```json
{
  "email_id": "18d4b2c8f9a1e5d3",
  "email_source": "gmail",
  "from_address": "sender@gmail.com",
  "from_name": "Jane Smith",
  "subject": "Project Update",
  "body_text": "Here's the latest update on the project...",
  "body_html": "<div>Here's the latest update...</div>",
  "received_date": "2026-01-10T14:30:00.000Z",
  "attachments": [
    {
      "filename": "report.pdf",
      "mimeType": "application/pdf",
      "size": 102400
    }
  ],
  "raw": {
    "id": "18d4b2c8f9a1e5d3",
    "labelIds": ["INBOX", "IMPORTANT"],
    "from": {
      "value": [
        {
          "address": "sender@gmail.com",
          "name": "Jane Smith"
        }
      ]
    }
    // ... full Gmail trigger data
  }
}
```

### IMAP Source
```json
{
  "email_id": "98765",
  "email_source": "imap",
  "from_address": "contact@company.com",
  "from_name": "Company Support",
  "subject": "Your ticket #12345",
  "body_text": "Thank you for contacting us...",
  "body_html": "<p>Thank you for contacting us...</p>",
  "received_date": "2026-01-10T09:15:00Z",
  "attachments": [],
  "raw": {
    "uid": 98765,
    "from": "Company Support <contact@company.com>",
    "date": "2026-01-10T09:15:00Z"
    // ... full IMAP trigger data
  }
}
```

---

## Version History

**v2.0.0** (2026-01-10)
- Added Email Normalizer node for canonical format transformation
- Refactored all downstream nodes to use canonical format
- Added support for multiple email trigger types (Gmail, IMAP, webhook-ready)
- Simplified field access across entire workflow
- Added comprehensive testing with pinned data
- Updated documentation with migration guide

**v1.0.0** (Previous)
- Initial Gmail-only implementation
- Direct Gmail API trigger format used throughout workflow
- Complex nested field access required

---

*Last updated: 2026-01-10*
*Workflow version: 2.0.0*
*n8n compatibility: v1.0.0+*
