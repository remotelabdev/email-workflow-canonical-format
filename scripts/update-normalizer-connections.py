#!/usr/bin/env python3
"""Update n8n workflow connections to route through Email Normalizer."""
import json
import sys
import os

# Validate file path
workflow_path = 'automation/n8n/workflows/workflow-skeltons/KB Automation - Email Ingest.json'

if not os.path.exists(workflow_path):
    print(f"❌ Error: Workflow file not found: {workflow_path}")
    sys.exit(1)

try:
    # Load workflow
    with open(workflow_path) as f:
        workflow = json.load(f)

    # Find node IDs with error handling
    try:
        gmail_id = [n['id'] for n in workflow['nodes'] if n['name'] == 'Gmail Trigger'][0]
    except IndexError:
        print("❌ Error: Gmail Trigger node not found")
        sys.exit(1)

    try:
        normalizer_id = [n['id'] for n in workflow['nodes'] if n['name'] == 'Email Normalizer'][0]
    except IndexError:
        print("❌ Error: Email Normalizer node not found")
        print("   Run insert-normalizer-node.py first")
        sys.exit(1)

    try:
        route_id = [n['id'] for n in workflow['nodes'] if n['name'] == 'Route: Use AI Analysis?'][0]
    except IndexError:
        print("❌ Error: Route: Use AI Analysis? node not found")
        sys.exit(1)

    # Update connections
    # BEFORE: Gmail Trigger → Route: Use AI Analysis?
    # AFTER: Gmail Trigger → Email Normalizer → Route: Use AI Analysis?

    # Gmail Trigger now connects to Email Normalizer
    workflow['connections'][gmail_id] = {
        'main': [[{'node': 'Email Normalizer', 'type': 'main', 'index': 0}]]
    }

    # Email Normalizer connects to Route: Use AI Analysis?
    workflow['connections'][normalizer_id] = {
        'main': [[{'node': 'Route: Use AI Analysis?', 'type': 'main', 'index': 0}]]
    }

    # Clean up orphaned human-readable connection key (if exists)
    if 'Gmail Trigger' in workflow['connections']:
        del workflow['connections']['Gmail Trigger']
        print("  ✓ Cleaned up orphaned 'Gmail Trigger' connection key")

    # Save
    with open(workflow_path, 'w') as f:
        json.dump(workflow, f, indent=2)

    print(f"✓ Connections updated:")
    print(f"  Gmail Trigger ({gmail_id[:8]}...) → Email Normalizer ({normalizer_id[:8]}...)")
    print(f"  Email Normalizer ({normalizer_id[:8]}...) → Route: Use AI Analysis? ({route_id[:8]}...)")

except json.JSONDecodeError as e:
    print(f"❌ Error: Invalid JSON in file: {e}")
    sys.exit(1)
except KeyError as e:
    print(f"❌ Error: Missing required field in workflow: {e}")
    sys.exit(1)
except Exception as e:
    print(f"❌ Unexpected error: {e}")
    sys.exit(1)
