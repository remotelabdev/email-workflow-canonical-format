#!/usr/bin/env python3
"""Insert Email Normalizer node into n8n workflow."""
import json
import uuid
import sys
import os

# Validate file paths
workflow_path = 'automation/n8n/workflows/workflow-skeltons/KB Automation - Email Ingest.json'
template_path = 'automation/n8n/workflows/workflow-skeltons/email-normalizer-node.json'

if not os.path.exists(workflow_path):
    print(f"❌ Error: Workflow file not found: {workflow_path}")
    sys.exit(1)

if not os.path.exists(template_path):
    print(f"❌ Error: Template file not found: {template_path}")
    sys.exit(1)

try:
    # Load workflow
    with open(workflow_path) as f:
        workflow = json.load(f)

    # Check if Email Normalizer already exists (idempotency)
    existing = [n for n in workflow['nodes'] if n['name'] == 'Email Normalizer']
    if existing:
        print(f"⚠️  Email Normalizer already exists with ID: {existing[0]['id']}")
        print("   Skipping insertion (already present)")
        sys.exit(0)

    # Load normalizer template
    with open(template_path) as f:
        normalizer = json.load(f)

    # Generate unique ID
    normalizer['id'] = str(uuid.uuid4())

    # Find Gmail Trigger position
    gmail_nodes = [n for n in workflow['nodes'] if n['name'] == 'Gmail Trigger']
    if not gmail_nodes:
        print("❌ Error: Gmail Trigger node not found in workflow")
        sys.exit(1)

    gmail_node = gmail_nodes[0]
    gmail_x, gmail_y = gmail_node['position']

    # Position Email Normalizer to the right of Gmail Trigger
    normalizer['position'] = [gmail_x + 288, gmail_y]

    # Insert node
    workflow['nodes'].append(normalizer)

    # Save
    with open(workflow_path, 'w') as f:
        json.dump(workflow, f, indent=2)

    print(f"✓ Email Normalizer added with ID: {normalizer['id']}")
    print(f"  Position: {normalizer['position']}")

except json.JSONDecodeError as e:
    print(f"❌ Error: Invalid JSON in file: {e}")
    sys.exit(1)
except KeyError as e:
    print(f"❌ Error: Missing required field in workflow: {e}")
    sys.exit(1)
except Exception as e:
    print(f"❌ Unexpected error: {e}")
    sys.exit(1)
