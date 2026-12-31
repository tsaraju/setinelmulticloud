# SENTINEL Multi-Cloud Architecture

SENTINEL is an AI-powered fraud investigation platform. This document maps each component to its equivalent managed service on AWS, Azure, and GCP.

## Cloud Service Comparison

| Component | AWS | Why AWS | Azure | Why Azure | GCP | Why GCP |
|---|---|---|---|---|---|---|---|
| **Compute (API)** | EC2 (m7g/c7g) | Graviton3 delivers up to 25 % better price-performance for web serving than x86 | Virtual Machines (Dv5/Fv5) | Flexible VM sizes with 3-year reserved instance discounts up to 72 % | Compute Engine (C3/N2) | Committed-use discounts and sustained-use auto-discounts lower API hosting costs |
| **GPU (Training)** | EC2 P5 (H100) | Native PyTorch/TensorFlow optimised drivers; largest H100 fleet in the cloud | ND H100 v5 | Tight Azure ML integration for experiment tracking and dataset versioning | Cloud TPU v5e / A3 (H100) | TPU offers superior matrix multiply throughput per dollar for transformer training |
| **Object Storage (Corpus)** | S3 (Standard-IA) | S3 Batch Operations for bulk metadata enrichment and lifecycle rules | Blob Storage (Cool) | Immutable blob versioning for regulatory retention policies | Cloud Storage (Nearline) | Object holds and autoclass tiering reduce corpus storage cost automatically |
| **Relational Database** | RDS (PostgreSQL) | Aurora PostgreSQL offers 5× faster replication for multi-region failover | Azure Database for PostgreSQL (Flexible) | Zone-redundant HA with zero data loss and automatic backup retention up to 35 days | Cloud SQL (PostgreSQL) | Built-in pgvector extension for embeddings; no separate vector DB needed for small workloads |
| **Document Database** | DocumentDB | MongoDB-compatible API with native AWS KMS encryption at rest | Cosmos DB (MongoDB vCore) | Multi-region writes with <10 ms P99 latency at any scale | Firestore | Real-time listener via snapshot watchers for live investigation board updates |
| **Vector Search** | OpenSearch Serverless (k-NN) | Automatic shard scaling and built-in dashboard for visualising search relevance | Azure AI Search (vector) | Integrated semantic ranker re-ranks results by meaning, not just cosine similarity | Vertex AI Vector Search | Single endpoint for embedding generation and ANN search; no separate index management |
| **Cache** | ElastiCache (Redis) | Global datastore for cross-region active-active replication for DR | Redis Cache (Enterprise) | Enterprise-grade active geo-replication with Redis on Flash for large datasets | Memorystore (Redis) | Fully managed with automatic failover and 99.99 % availability SLA |
| **Streaming (Live Transactions)** | Kinesis Data Streams | Shard-level metrics and enhanced fan-out for real-time fraud scoring pipelines | Event Hubs (Standard) | Capture feature captures raw events to Blob Storage for replay/re-audit | Pub/Sub | Exactly-once delivery for critical payment events (pull mode) with <100 ms latency |
| **Managed LLM** | Amazon Bedrock | Single API for Claude, Llama, and Titan; built-in guardrails for PII redaction | Azure OpenAI Service | Enterprise Azure AD auth and private endpoints for compliance-heavy deployments | Vertex AI (Gemini) | Gemini 2.0 Flash offers 1M-token context window for analysing full investigation cases |
| **ML Training Workspace** | SageMaker | Managed Spot Training cuts GPU costs by up to 70 % with checkpoint support | Azure Machine Learning | Responsible AI dashboard for bias detection in fraud models built-in | Vertex AI Workbench | Deep integration with BigQuery for training on TB-scale transaction data |
| **Monitoring** | CloudWatch | Embedded metric format reduces cost for high-cardinality investigation-trace metrics | Azure Monitor | Log Analytics workspaces with KQL for ad-hoc investigation of latency spikes | Cloud Monitoring | Service Level Objectives (SLO) monitoring with automatic burn-rate alerting |
| **Audit Logs** | CloudTrail | Lake mode for SQL queries on years of control-plane activity without exporting | Azure Activity Log | Export to Log Analytics with 2-year retention for regulatory audits | Cloud Audit Logs | Access transparency logs show every read/write by Google personnel for compliance |

## Why Multi-Cloud?

- **Avoid vendor lock-in**: each component can move independently.
- **Best-of-breed**: use the strongest offering per service (e.g., Bedrock for Claude, Vertex AI for Gemini).
- **Resilience**: failover between clouds for critical paths (LLM inference, object storage).
- **Cost optimisation**: spot/preemptible VMs on one cloud for training, reserved on another for steady-state API.

## Repository Structure

```
sentinel-multicloud/
├── README.md                      ← This file
├── iam/                           # IAM policies and setup scripts
│   ├── sentinel-policy.json       # Least-privilege JSON policy
│   └── setup-iam.py               # Create group, user, test
├── s3-operations.py               # Create bucket, upload, list, presign, delete
├── ec2-instances.py               # List EC2 families, vCPU, memory, recommendation
└── requirements.txt               # Python dependencies
```