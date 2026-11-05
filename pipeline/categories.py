"""The browse-by-category list: nine categories of (label, search terms) topics.

Chosen Nov 4, 2026 from local recon (docs/specs/2026-11-04-categories-design.md);
names approved by the user. Nov 5 match check: Llama leaves out llama.cpp
and LlamaIndex (counted elsewhere); Databricks replaces Spark (the bare word
matched Nvidia DGX Spark, OpenAI Codex Spark, and more; Apache Spark alone was
too thin). Terms use the search
box syntax (commas mean OR, a leading minus leaves a word out). Edit freely,
then rebuild:
python -m pipeline.build_categories
"""

from __future__ import annotations

CATEGORIES: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Agentic AI", (
        ("AI agents", "ai agent, ai agents, agentic"), ("MCP", "mcp"), ("Copilot", "copilot"),
        ("Cursor", "cursor"), ("Vibe coding", "vibe coding"), ("RAG", "rag"),
        ("LangChain", "langchain"), ("n8n", "n8n"))),
    ("AI Models", (
        ("ChatGPT", "chatgpt"), ("OpenAI", "openai"), ("Claude", "claude"), ("Gemini", "gemini"),
        ("DeepSeek", "deepseek"), ("Mistral", "mistral"),
        ("Llama", "llama, -llama.cpp, -llamacpp, -llama index, -llamaindex"),
        ("Multimodal", "multimodal"), ("Whisper", "whisper"))),
    ("AI infrastructure", (
        ("GPUs", "gpu, gpus"), ("Nvidia", "nvidia"), ("CUDA", "cuda"), ("Inference", "inference"),
        ("vLLM", "vllm"), ("Ollama", "ollama"), ("llama.cpp", "llama.cpp, llamacpp"),
        ("Fine-tuning", "fine tuning, finetuning"), ("Embeddings", "embedding, embeddings"),
        ("Hugging Face", "hugging face, huggingface"))),
    ("Cloud & DevOps", (
        ("Kubernetes", "kubernetes"), ("Docker", "docker"), ("Terraform", "terraform"),
        ("AWS", "aws"), ("Azure", "azure"), ("Serverless", "serverless"),
        ("Observability", "observability"), ("OpenTelemetry", "opentelemetry"),
        ("GitHub Actions", "github actions"))),
    ("Data & databases", (
        ("Postgres", "postgres, postgresql"), ("SQLite", "sqlite"), ("DuckDB", "duckdb"),
        ("ClickHouse", "clickhouse"), ("Snowflake", "snowflake"), ("Kafka", "kafka"),
        ("Databricks", "databricks"),
        ("Redis", "redis"), ("MongoDB", "mongodb"), ("Iceberg", "iceberg"))),
    ("Cyber Security", (
        ("Supply chain", "supply chain"),
        ("Vulnerabilities", "vulnerability, vulnerabilities"), ("Malware", "malware"),
        ("Phishing", "phishing"), ("Prompt injection", "prompt injection"),
        ("Post-quantum", "post quantum"), ("Zero trust", "zero trust"),
        ("Passkeys", "passkey, passkeys"), ("Ransomware", "ransomware"))),
    ("Crypto & fintech", (
        ("Bitcoin", "bitcoin"), ("Ethereum", "ethereum"),
        ("Stablecoins", "stablecoin, stablecoins"), ("Solana", "solana"),
        ("Zero-knowledge", "zero knowledge, zk"), ("DeFi", "defi"), ("Blockchain", "blockchain"),
        ("Web3", "web3"), ("Payments", "payments"))),
    ("Robotics & hardware", (
        ("Robotics", "robotics, robot, robots"), ("Drones", "drone, drones"),
        ("Humanoid robots", "humanoid"),
        ("Self-driving", "self driving, autonomous vehicle, autonomous vehicles"),
        ("ESP32", "esp32"), ("Raspberry Pi", "raspberry pi"), ("RISC-V", "risc-v, riscv"),
        ("FPGA", "fpga"), ("3D printing", "3d printing"))),
    ("Languages & runtimes", (
        ("Rust", "rust"), ("Python", "python"), ("TypeScript", "typescript"), ("Zig", "zig"),
        ("Bun", "bun"), ("WebAssembly", "webassembly, wasm"), ("Swift", "swift"),
        ("Kotlin", "kotlin"), ("Elixir", "elixir"))),
)
