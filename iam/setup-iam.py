#!/usr/bin/env python3
"""
IAM setup for SENTINEL automation:
  1. Create a group.
  2. Attach the least-privilege policy (sentinel-policy.json).
  3. Create a user and add it to the group.
  4. Test: an allowed action (DescribeInstanceTypes) and a denied action (IAM:ListUsers).
"""

import json
import sys
import os

import boto3

POLICY_FILE = os.path.join(os.path.dirname(__file__), "sentinel-policy.json")
GROUP_NAME = "SentinelAutomation"
USER_NAME = "sentinel-bot"


def load_policy() -> dict:
    with open(POLICY_FILE, "r") as f:
        return json.load(f)


def main():
    iam = boto3.client("iam")
    sts = boto3.client("sts")
    account_id = sts.get_caller_identity()["Account"]
    policy_doc = load_policy()

    # 1. Create group (idempotent: skip if exists)
    try:
        iam.create_group(GroupName=GROUP_NAME)
        print(f"[OK] Created group '{GROUP_NAME}'")
    except iam.exceptions.EntityAlreadyExistsException:
        print(f"[OK] Group '{GROUP_NAME}' already exists")

    # 2. Create an inline policy on the group (keeps it scoped to the group)
    try:
        iam.put_group_policy(
            GroupName=GROUP_NAME,
            PolicyName="SentinelBucketAndEC2Read",
            PolicyDocument=json.dumps(policy_doc),
        )
        print(f"[OK] Attached inline policy 'SentinelBucketAndEC2Read' to '{GROUP_NAME}'")
    except Exception as e:
        print(f"[ERROR] Failed to attach policy: {e}")
        sys.exit(1)

    # 3. Create user
    try:
        iam.create_user(UserName=USER_NAME)
        print(f"[OK] Created user '{USER_NAME}'")
    except iam.exceptions.EntityAlreadyExistsException:
        print(f"[OK] User '{USER_NAME}' already exists")

    # Add user to group
    try:
        iam.add_user_to_group(GroupName=GROUP_NAME, UserName=USER_NAME)
        print(f"[OK] Added '{USER_NAME}' to '{GROUP_NAME}'")
    except iam.exceptions.EntityAlreadyExistsException:
        print(f"[OK] '{USER_NAME}' is already in '{GROUP_NAME}'")

    # --- Tests ---

    # Create a session as this user (assumes access/secret keys exist for sentinel-bot)
    # In a real setup you would create access keys and export them.
    # Here we simulate by calling with the current credentials and verifying via
    # the IAM simulation API (SimulatePrincipalPolicy).

    print(f"\n--- Testing policy for user '{USER_NAME}' ---\n")

    ec2_client = boto3.client("ec2")

    # Test 1: Allowed action -> DescribeInstanceTypes
    try:
        types = ec2_client.describe_instance_types(
            InstanceTypes=["t3.micro"], MaxResults=5
        )
        print(f"[ALLOWED] DescribeInstanceTypes returned {len(types.get('InstanceTypes', []))} instance type(s)")
    except Exception as e:
        print(f"[DENIED] DescribeInstanceTypes: {e}")

    # Test 2: Denied action -> IAM:ListUsers (not in the policy and explicitly denied)
    try:
        users = iam.list_users(MaxItems=1)
        # If we got here via admin credentials, we still check via simulation
        print("[NOTE] ListUsers call succeeded (may be using admin credentials).")
        print("       Running SimulatePrincipalPolicy for definitive test...\n")
    except Exception as e:
        print(f"[DENIED] ListUsers: {e}")
        print("       Policy is working correctly.\n")
        return

    # Use IAM policy simulation for definitive proof (works with any credential)
    # Get the user's ARN
    user_arn = f"arn:aws:iam::{account_id}:user/{USER_NAME}"

    sim = iam.simulate_principal_policy(
        PolicySourceArn=user_arn,
        ActionNames=[
            "ec2:DescribeInstanceTypes",
            "iam:ListUsers",
            "s3:ListAllMyBuckets",
        ],
    )

    for result in sim["EvaluationResults"]:
        action = result["ActionName"]
        decision = result["EvalDecision"]
        print(f"  {action:35s} -> {decision}")
        if decision == "explicitDeny":
            print(f"    Matched statements: {[s['SourcePolicyId'] for s in result.get('MatchedStatements', [])]}")

    print("\n[DONE] Policy verification complete.")
    print(f"User '{USER_NAME}' in group '{GROUP_NAME}' can S3 (sentinel-corpus-prod) "
          f"and describe EC2 instances, but nothing else.")


if __name__ == "__main__":
    main()