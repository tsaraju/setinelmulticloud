#!/usr/bin/env python3
"""
SENTINEL S3 operations:
  1. Create an S3 bucket.
  2. Upload sample corpus documents (RBI/NPCI guidelines, playbooks, investigator notes).
  3. List objects with sizes.
  4. Generate a presigned download URL (15-minute expiry).
  5. Cleanup: delete objects and the bucket.
"""

import os
import sys
import json
import hashlib
import uuid
from datetime import datetime, timezone, timedelta

import boto3

# -- Sample corpus content ----------------------------------------------------
# These are realistic excerpts that an investigator would search against.

SAMPLE_DOCUMENTS = {
    "guidelines/rbi-payment-agg-2025.md": """# RBI Guidelines for Payment Aggregators (2025)

Effective 1 April 2025, all payment aggregators must:
1. Maintain a minimum net worth of INR 25 crore.
2. Hold customer funds in an escrow account with a scheduled commercial bank.
3. Conduct quarterly third-party security audits.
4. Report all chargeback disputes exceeding 0.5% of transaction volume.
5. Implement tokenisation per RBI/2022-2023/170.
""",

    "guidelines/npci-UPI-circular-42.md": """# NPCI Circular 42 – UPI Transaction Limits

1. UPI Lite: per-transaction limit increased to INR 1,000; daily cumulative INR 4,000.
2. Pre-sanctioned credit lines (UPI-based): disbursal capped at INR 50,000 per borrower.
3. Mandatory two-factor authentication for transactions above INR 5,000.
4. All TPAPs must onboard auto-reconciliation by 30 June 2025.
5. Fallback mechanism: issuer banks must respond within 5 seconds.
""",

    "playbooks/fraud-typology-social-engineering.md": """# Playbook: Social Engineering Fraud Investigation

## Indicators
- Caller claims to be a bank official requesting OTP/UPI PIN.
- Transaction timestamp < 2 minutes from the call.
- Multiple quick debits of even amounts (e.g., INR 4,998).

## Investigation Steps
1. Freeze the beneficiary account immediately via NPCI portal.
2. Pull call data records (CDR) from the telecom provider.
3. Check UPI transaction flow at NPCI (collect Nach/API logs).
4. Coordinate with the issuer and beneficiary banks for reversal.
5. File an FIR and submit to RBI Cyber Cell within 72 hours.
""",

    "playbooks/synthetic-identity-fraud.md": """# Playbook: Synthetic Identity Fraud Detection

## Red Flags
- Credit score jumps > 100 points in under 3 months.
- Multiple loans taken within 7 days of each other.
- Address verification fails (e-NAP returns "not found").

## Steps
1. Run bureau deduplication (Cibil/Experian) with fuzzy matching.
2. Check Aadhaar authentication logs for biometric mismatch.
3. Verify PAN with the income-tax database for name mismatch.
4. Flag all accounts linked to the same device fingerprint.
5. Escalate to FIU-IND if the aggregated exposure exceeds INR 10 lakh.
""",

    "investigator-notes/case-2026-03-15.md": """# Investigation Notes – Case #F24601
Date: 15-Mar-2026
Investigator: Priya Sharma
Status: Open

## Summary
Customer reported INR 1,87,500 debited in 12 transactions over 4 hours.
Merchant IDs point to three different payment aggregators.

## Findings
- Beneficiary account at XYZ Bank: created 36 hours before the fraud.
- Device fingerprint matches 4 other flagged cases (Gujarat cluster).
- VPA transactions routed through a TPAP with modified user-agent string.
- IP geolocation shifted from Mumbai to Delhi mid-stream (VPN detected).

## Actions Taken
- Escalated to NPCI for UPI reversal request.
- Requested freeze on XYZ Bank account #4376001092.
- FIR #234/2026 filed at Cyber Crime PS, Bandra.

## Next Steps
- Await bank MCLR reversal confirmation.
- Coordinate with the TPAP to unlink suspect device.
""",

    "playbooks/corpus-index-manifest.json": json.dumps({
        "corpus_id": "sentinel-corpus-v1",
        "version": "1.0.0",
        "last_updated": "2026-12-31",
        "document_count": 5,
        "categories": {
            "guidelines": 2,
            "playbooks": 2,
            "investigator_notes": 1
        },
        "languages": ["en"],
        "jurisdictions": ["IN"]
    }, indent=2) + "\n",
}


def pretty_size(size_bytes: int) -> str:
    """Human-readable file size."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def create_bucket(bucket_name: str) -> None:
    """Create an S3 bucket with public access blocked."""
    s3 = boto3.client("s3")
    sts = boto3.client("sts")
    region = boto3.session.Session().region_name or "us-east-1"

    try:
        if region == "us-east-1":
            s3.create_bucket(Bucket=bucket_name)
        else:
            s3.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={"LocationConstraint": region},
            )
        # Block all public access
        s3.put_public_access_block(
            Bucket=bucket_name,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        print(f"[OK] Created bucket '{bucket_name}' in {region}")
    except Exception as e:
        print(f"[ERROR] Failed to create bucket: {e}")
        sys.exit(1)


def upload_documents(bucket_name: str) -> dict[str, int]:
    """Upload sample documents and return {key: size_bytes}."""
    s3 = boto3.client("s3")
    sizes = {}

    for key, content in SAMPLE_DOCUMENTS.items():
        body = content.encode("utf-8")
        s3.put_object(Bucket=bucket_name, Key=key, Body=body)
        sizes[key] = len(body)
        print(f"  [UPLOAD] {key} ({pretty_size(len(body))})")

    return sizes


def list_objects(bucket_name: str) -> list:
    """List all objects in the bucket with metadata."""
    s3 = boto3.client("s3")
    try:
        response = s3.list_objects_v2(Bucket=bucket_name)
        objects = response.get("Contents", [])
        return objects
    except Exception as e:
        print(f"[ERROR] Failed to list objects: {e}")
        return []


def generate_presigned_url(bucket_name: str, key: str, expires_in: int = 900) -> str:
    """Generate a presigned download URL."""
    s3 = boto3.client("s3")
    url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket_name, "Key": key},
        ExpiresIn=expires_in,
    )
    return url


def delete_all_objects(bucket_name: str) -> None:
    """Delete every object in the bucket."""
    s3 = boto3.client("s3")
    try:
        objects = s3.list_objects_v2(Bucket=bucket_name).get("Contents", [])
        if not objects:
            print("  Bucket is already empty.")
            return
        keys = [{"Key": obj["Key"]} for obj in objects]
        s3.delete_objects(Bucket=bucket_name, Delete={"Objects": keys})
        print(f"  [DELETED] {len(keys)} object(s)")
    except Exception as e:
        print(f"[ERROR] Failed to delete objects: {e}")


def delete_bucket(bucket_name: str) -> None:
    """Delete the bucket itself."""
    s3 = boto3.client("s3")
    try:
        s3.delete_bucket(Bucket=bucket_name)
        print(f"[OK] Deleted bucket '{bucket_name}'")
    except Exception as e:
        print(f"[ERROR] Failed to delete bucket: {e}")


def main():
    print("=" * 60)
    print("SENTINEL Corpus — S3 Operations")
    print("=" * 60)

    # Generate a unique bucket name
    suffix = hashlib.sha256(uuid.uuid4().bytes).hexdigest()[:8]
    bucket_name = f"sentinel-corpus-{suffix}"

    # 1. Create bucket
    print(f"\n1. Creating bucket '{bucket_name}' ...")
    create_bucket(bucket_name)

    # 2. Upload sample documents
    print("\n2. Uploading sample corpus documents ...")
    upload_documents(bucket_name)

    # 3. List objects with sizes
    print("\n3. Objects in bucket:")
    objects = list_objects(bucket_name)
    total_size = 0
    for obj in sorted(objects, key=lambda o: o["Key"]):
        total_size += obj["Size"]
        print(f"   {obj['Key']:50s} {pretty_size(obj['Size']):>8s}   "
              f"Last modified: {obj['LastModified'].strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   {'─' * 73}")
    print(f"   {'TOTAL':50s} {pretty_size(total_size):>8s}   ({len(objects)} objects)")

    # 4. Generate a presigned URL (15 min expiry)
    manifest_key = "playbooks/corpus-index-manifest.json"
    url = generate_presigned_url(bucket_name, manifest_key, expires_in=900)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=900)
    print(f"\n4. Presigned download URL (expires {expires_at.strftime('%H:%M:%S UTC')}):")
    print(f"   Manifest: {manifest_key}")
    print(f"   URL: {url}")

    # Optional: to verify it works, you could run:
    #   curl -I "<url>"

    # 5. Cleanup
    print(f"\n5. Cleaning up bucket '{bucket_name}' ...")
    delete_all_objects(bucket_name)
    delete_bucket(bucket_name)

    print("\n[DONE] All operations completed successfully.")
    print(f"(Bucket '{bucket_name}' and all objects have been deleted.)")


if __name__ == "__main__":
    main()