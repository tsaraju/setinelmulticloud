#!/usr/bin/env python3
"""
EC2 instance families:
  - List every instance family (general purpose, compute, memory, storage, accelerated)
    for one region with vCPU and memory.
  - Recommend which to choose for the SENTINEL API and for ML training, with reasons.
"""

import sys
import argparse
from collections import defaultdict

import boto3

# Define instance categories based on the prefix letter
CATEGORY_LETTERS: dict[str, str] = {
    "a": "General Purpose",
    "t": "General Purpose (burstable)",
    "m": "General Purpose",
    "c": "Compute Optimised",
    "r": "Memory Optimised",
    "x": "Memory Optimised",
    "z": "Memory Optimised",
    "h": "Storage Optimised (HDD)",
    "d": "Storage Optimised (NVMe)",
    "i": "Storage Optimised (NVMe)",
    "im": "Storage Optimised",
    "is": "Storage Optimised",
    "p": "Accelerated (GPU)",
    "g": "Accelerated (GPU)",
    "gr": "Accelerated (GPU)",
    "f": "Accelerated (FPGA)",
    "in": "Accelerated (Inferentia)",
    "tr": "Accelerated (Trainium)",
    "dl": "Accelerated (Deep Learning)",
    "vt": "Accelerated (Video Transcode)",
    "u": "High Memory (SAP/HANA)",
    "mac": "Mac (Apple Silicon)",
}

# Families that the SENTINEL use-case cares about
INTERESTING_FAMILIES = {
    # API compute: general purpose + compute optimised
    "t3", "t4g", "m7g", "m7i", "m7i-flex", "m6g", "m6i",
    "c7g", "c7i", "c6g", "c6i",
    # Training: GPU accelerated
    "p5", "p4d", "p3", "g6", "g5", "g4dn",
    # Memory for vector DB / large caches
    "r7g", "r7i", "r6g", "x2iedn", "x2idn",
    # Storage for logs / corpus
    "i4i", "i3", "d3", "d3en",
}


def categorize_family(instance_type: str) -> str:
    """Determine the category from the type prefix (e.g. m7g.16xlarge -> General Purpose)."""
    lower = instance_type.lower()

    # Try two-letter prefix first, then one
    if lower[:2] in CATEGORY_LETTERS:
        return CATEGORY_LETTERS[lower[:2]]
    if lower[:3] in CATEGORY_LETTERS:
        return CATEGORY_LETTERS[lower[:3]]
    first = lower[0]
    return CATEGORY_LETTERS.get(first, "Other")


def get_family_name(instance_type: str) -> str:
    """Extract the family name from an instance type (e.g. m7g.16xlarge -> m7g)."""
    return instance_type.split(".")[0]


def main():
    parser = argparse.ArgumentParser(description="List EC2 instance families with specs")
    parser.add_argument("--region", default="ap-south-1",
                        help="AWS region (default: ap-south-1)")
    parser.add_argument("--show-all", action="store_true",
                        help="Show every family, not just the interesting ones")
    args = parser.parse_args()

    ec2 = boto3.client("ec2", region_name=args.region)

    print(f"Fetching EC2 instance types in {args.region} ...", file=sys.stderr)

    paginator = ec2.get_paginator("describe_instance_types")
    families: dict[str, list[dict]] = defaultdict(list)

    for page in paginator.paginate():
        for it in page.get("InstanceTypes", []):
            family = get_family_name(it["InstanceType"])
            if not args.show_all and family not in INTERESTING_FAMILIES:
                continue
            category = categorize_family(it["InstanceType"])
            vcpu = it.get("VCpuInfo", {}).get("DefaultVCpus", "?")
            memory_mb = it.get("MemoryInfo", {}).get("SizeInMiB", 0)
            memory_gb = round(memory_mb / 1024, 1)
            gpu_info = it.get("GpuInfo", {})
            gpus = gpu_info.get("Gpus", [])
            gpu_str = ""
            if gpus:
                gpu_str = f"{gpus[0].get('Count', '?')}x {gpus[0].get('Manufacturer', '')} {gpus[0].get('Name', 'GPU')}"

            families[family].append({
                "type": it["InstanceType"],
                "family": family,
                "category": category,
                "vcpu": vcpu,
                "memory_gb": memory_gb,
                "gpu": gpu_str,
            })

    if not families:
        print(f"No matching instance types found in {args.region}.")
        print("Try --show-all to list everything.")
        sys.exit(0)

    # Print organised by category
    print("\n" + "=" * 90)
    print(f"EC2 Instance Families in {args.region}")
    print("=" * 90)

    for category in [
        "General Purpose",
        "General Purpose (burstable)",
        "Compute Optimised",
        "Memory Optimised",
        "Storage Optimised (NVMe)",
        "Storage Optimised (HDD)",
        "Accelerated (GPU)",
        "Accelerated (Trainium)",
        "Accelerated (Inferentia)",
    ]:
        cat_families = {}
        for fam, instances in families.items():
            if instances[0]["category"] == category:
                # Show the smallest and largest in the family
                cat_families[fam] = instances

        if not cat_families:
            continue

        print(f"\n{'─' * 90}")
        print(f"  {category}")
        print(f"{'─' * 90}")
        for fam in sorted(cat_families):
            insts = cat_families[fam]
            smallest = insts[0]
            largest = insts[-1]
            gpu_info = f", {largest['gpu']}" if largest['gpu'] else ""
            print(f"  {fam:12s}  vCPU {smallest['vcpu']:>3d}–{largest['vcpu']:>4d}  "
                  f"RAM {smallest['memory_gb']:>6.1f}–{largest['memory_gb']:>7.1f} GB{gpu_info}")

    # Recommendations
    print("\n" + "=" * 90)
    print("SENTINEL Recommendations")
    print("=" * 90)

    print("""
API Compute
───────────
  Recommended:  m7g.medium  (1 vCPU, 4 GB RAM) for the API tier
                c7g.large   (2 vCPU, 4 GB RAM) for compute-heavy endpoints
  Why:          Arm-based Graviton3 (m7g/c7g) delivers up to 25% better
                price-performance than x86 for web serving. 1–2 vCPUs and
                4–8 GB RAM is ample for a Go/Python HTTP API handling
                investigation requests and LLM proxying.

ML Training
───────────
  Recommended:  p5.48xlarge  (192 vCPU, 2,048 GB RAM, 8x H100 GPUs)
  Why:          NVIDIA H100 GPUs provide ~3x training throughput over A100
                for transformer-based fraud detection models (BERT-based
                embeddings, fine-tuned LLMs). 80 GB HBM3 per GPU fits
                large-batch training for the SENTINEL fraud classifier.
                For smaller workloads: g5.2xlarge (1x A10G) as a dev tier.

  Alternative:  trn1.32xlarge (Trainium) for dedicated training jobs at
                up to 50% lower cost, but requires Neuron SDK adaptation.
""")

    print(f"[DONE] Listed {sum(len(v) for v in families.values())} instance types "
          f"across {len(families)} families in {args.region}.")


if __name__ == "__main__":
    main()