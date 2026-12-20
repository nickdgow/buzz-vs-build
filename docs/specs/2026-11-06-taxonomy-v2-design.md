# Taxonomy v2, data cleansing, and the building-only view

Nov 6, 2026 · Post-launch · Approved in conversation (Nov 5–6); this file is the
record. Replaces the category list in `2026-11-04-categories-design.md`; that
design's mechanics (12-month change, typical baseline, file build, tables) stand.

## Why

The categories must read as sharp to an industry insider: a first-principles,
mutually exclusive set of domains, each listing technologies people actually
build with (architectures, protocols, frameworks, tools). The main use is a tech
leader judging whether a technology is worth betting on, for example whether
the developer ecosystem around one FPGA vendor is healthier than another's.

Research (Nov 5–6, 248 candidates measured) found three problems:

1. **Junk data.** About 630,000 throwaway repos from test systems
   (`redhat-appstudio-qe` 209,792; `pmacik-testing` 188,826; `rhtap-perf-test`
   124,438; ...) and bot accounts whose names don't end in "[bot]"
   (`renovate-bot`, 3.0M pushes) pass our filters. They are 90% of the 3-year
   repos matching "golang", 68% for Node.js, 59% for Spring Boot.
2. **Hacker News barely covers hardware.** Embedded, robotics, and industrial
   tools are busy on GitHub but nearly absent on HN (Zephyr 15 stories a year
   vs 856 repos; FreeRTOS 1 vs 207; Gazebo 0 vs 213).
3. **Name collisions.** DLP (yt-dlp), DMD (the D compiler), CNC (Command &
   Conquer), Starship (a shell prompt), Rocket (Rocket.Chat), Satellite (a Red
   Hat product), FSD (full-stack-developer coursework).

## Goals, non-goals, anti-goals

- **Goals:** 13 domains, about 165 topics, every one passing the data rules on
  cleaned data; junk repos excluded from matches and totals; a building-only view
  for topics with plenty of GitHub activity but little HN talk.
- **Non-goals:** a third level of navigation; charts comparing two topics;
  Space Economy (talk-only in our data; backlog until another source measures
  it); a separate Autonomous Vehicles domain (too few topics; grouped in Robotics
  & Physical Operations).
- **Anti-goals:** a chip whose chart is empty, flat, or drawn from the wrong
  repos; a company or sector as a chip when its HN talk is about something else
  (Palantir: politics); silently dropping a topic that fails after cleansing.

## The data rules (every chip)

- **Talk + building:** at least 50 HN stories and 50 active repos in the past 12
  months, and no single repo with more than half the matched pushes.
- **Building only:** fewer than 50 stories, at least 200 active repos, and no
  single repo with more than half the pushes.
- Otherwise the topic isn't a chip (it stays searchable).
- Principle: a chip names a technology developers build with, not an industry or
  a company whose talk is about something else.

## Cleansing

- **Excluded owners** (`pipeline/excluded_owners.py`): a hand-checked list of test
  systems and bot accounts, plus a rule for future throwaway-repo farms (an owner
  with at least 5,000 repos whose typical repo is active for one month). Real
  products with "bot" in the name stay in (Nautobot, Turbot).
- Excluded repos leave the search files entirely, and their pushes leave the
  monthly GitHub totals (a new `excluded` column in `gh_automated_month.parquet`;
  totals = all pushes − excluded − automated unless the toggle is on).
- After the rebuild: rebuild the reference file and the category file; re-measure
  every topic; topics that fall below the rules go back to the user.

## The 13 domains (names approved)

| Domain | Topics ((B) = building only) |
| --- | --- |
| Chips & Accelerators | RISC-V, Arm 64-bit, x86, FPGAs, Verilog (B), CUDA, ROCm (B), Triton (B), KiCad (B), ESP32, Arduino, Raspberry Pi, STM32 (B), Zephyr (B), FreeRTOS (B), MicroPython (B) |
| Industrial & IoT | Modbus (B), PLCs (B), Digital twins (B), MQTT (B), Zigbee (B), Bluetooth LE (B), Home Assistant, 3D printing |
| Robotics & Autonomy | Robotics, Humanoid robots, ROS 2 (B), LeRobot (B), Gazebo (B), NVIDIA Isaac (B), MuJoCo (B), Drones, PX4 (B), ArduPilot (B), Self-driving, Lidar, SLAM (B), Autoware (B) |
| Cloud & Infrastructure | Kubernetes, Docker, Serverless, MicroVMs, AWS, Azure, Google Cloud, Cloudflare, eBPF, WireGuard, Tailscale, QUIC/HTTP/3, Service mesh (B), Object storage (S3), Ceph (B), ZFS |
| Databases | Postgres, MySQL, SQLite, MongoDB, Redis, Vector databases, Graph databases, Distributed SQL (B), Supabase |
| Data & Analytics | Snowflake, Databricks, BigQuery (B), ClickHouse, DuckDB, Apache Iceberg, Airflow (B), dbt (B), Apache Flink (B), Data modeling, SQL, Power BI (B), Apache Superset (B), Knowledge graphs, Ontologies (B), RDF & SPARQL (B), pandas, Jupyter |
| APIs & Integration | REST/OpenAPI, GraphQL, gRPC, WebSockets, Webhooks, Kafka, RabbitMQ (B), NATS (B), MCP, A2A, n8n |
| AI & Machine Learning | OpenAI GPT, Claude, Gemini, Llama, DeepSeek, PyTorch, JAX, Hugging Face, vLLM, Ollama, llama.cpp, AI agents, LangChain, RAG, Fine-tuning, Reinforcement learning |
| Languages & Runtimes | Python, TypeScript, Rust, Go, Zig, Java, C++, Kotlin, Swift, Elixir, Node.js, Deno, WebAssembly |
| App Frameworks | React, Vue, Svelte, Next.js, Angular (B), htmx, Django, FastAPI, Rails, Laravel, Spring Boot (B), Flutter, React Native, SwiftUI, Tauri, Electron |
| Developer Tools & DevOps | GitHub Copilot, Cursor, Claude Code, Vibe coding, GitHub Actions, Jenkins (B), Argo CD (B), Terraform, Pulumi (B), Ansible (B), Nix, OpenTelemetry, Prometheus, Grafana, Datadog (B) |
| Security & Identity | OAuth, OpenID Connect (B), SAML/SSO (B), Passkeys, Zero trust, Post-quantum cryptography, End-to-end encryption, Fuzzing, Static analysis (B) |
| Blockchain & Digital Assets | Bitcoin, Ethereum, Solana, Solidity (B), Zero-knowledge, Stablecoins, DeFi (B) |

Search terms come from the measured candidates (Nov 5); the (B) labels are
predictions that the re-measure on cleaned data confirms or corrects.

## The building-only view

- **When:** a result whose HN talk is too thin for a verdict (`thin_hn`) but whose
  GitHub building isn't (`thin_repos` absent, both indexes present). The same rule
  for chips and typed searches.
- **Result page:** the buzz-vs-code chart draws only the GitHub line; a line
  above it says HN talk is too quiet to compare (with the story count) and that the
  topic is rated on GitHub building. Tiles: GitHub growth, active repos (start →
  end windows), and HN stories marked "too quiet". The verdict card compares
  building growth with the typical topic's building growth over the same dates
  (no talk-vs-building verdict). The talk-vs-building ratio chart is hidden.
- **Category table:** a quiet topic's Talk cell reads "Quiet", and its signal comes
  from building alone (Building outpacing, Building lagging, or Typical).
  Quiet topics are never story or gap cards.
- **Our data:** a short section saying HN under-covers hardware, so those topics
  are rated on GitHub building activity.

## Decided by Claude (vetoable)

1. Databases split from Cloud & Infrastructure (25 topics together).
2. Software Development split into Languages & Runtimes and App Frameworks.
3. AI coding tools sit in Developer Tools & DevOps.
4. Palantir out (its HN talk is mostly politics); TensorFlow, ONNX, Mistral,
   LangGraph, Vulkan and others cut for length (still searchable).
5. Building-only bar stays at 200 repos (AMD Xilinx, 152, misses; "FPGAs" covers it).

Dec 20, 2026: the domain "Robotics & Physical Operations" is renamed "Robotics & Autonomy" (same 14 topics), so every Categories tile name fits two lines. Old `?cat=` links still open it.

## Appendix: exact labels and search terms

Measured Nov 5–6 (before cleansing). Terms use the search box syntax. Task 3 of
`docs/plans/2026-11-06-taxonomy-v2.md` copies this table into `pipeline/categories.py`.

| Domain | Label | Terms |
| --- | --- | --- |
| Chips & Accelerators | RISC-V | `risc-v, riscv` |
| Chips & Accelerators | Arm 64-bit | `aarch64, arm64` |
| Chips & Accelerators | x86 | `x86, x86-64, x86_64` |
| Chips & Accelerators | FPGAs | `fpga, fpgas` |
| Chips & Accelerators | Verilog | `verilog` |
| Chips & Accelerators | CUDA | `cuda` |
| Chips & Accelerators | ROCm | `rocm` |
| Chips & Accelerators | Triton | `triton` |
| Chips & Accelerators | KiCad | `kicad` |
| Chips & Accelerators | ESP32 | `esp32, esp-idf, espidf` |
| Chips & Accelerators | Arduino | `arduino` |
| Chips & Accelerators | Raspberry Pi | `raspberry pi` |
| Chips & Accelerators | STM32 | `stm32` |
| Chips & Accelerators | Zephyr | `zephyr, zephyrproject` |
| Chips & Accelerators | FreeRTOS | `freertos` |
| Chips & Accelerators | MicroPython | `micropython, circuitpython` |
| Industrial & IoT | Modbus | `modbus` |
| Industrial & IoT | PLCs | `plc, plcs` |
| Industrial & IoT | Digital twins | `digital twin, digital twins` |
| Industrial & IoT | MQTT | `mqtt` |
| Industrial & IoT | Zigbee | `zigbee` |
| Industrial & IoT | Bluetooth LE | `ble, bluetooth low energy` |
| Industrial & IoT | Home Assistant | `home assistant, homeassistant` |
| Industrial & IoT | 3D printing | `3d printing, 3d printer` |
| Robotics & Autonomy | Robotics | `robotics, robot, robots` |
| Robotics & Autonomy | Humanoid robots | `humanoid` |
| Robotics & Autonomy | ROS 2 | `ros2, ros 2` |
| Robotics & Autonomy | LeRobot | `lerobot` |
| Robotics & Autonomy | Gazebo | `gazebo` |
| Robotics & Autonomy | NVIDIA Isaac | `isaac sim, isaac lab, isaacsim, isaaclab` |
| Robotics & Autonomy | MuJoCo | `mujoco` |
| Robotics & Autonomy | Drones | `drone, drones` |
| Robotics & Autonomy | PX4 | `px4` |
| Robotics & Autonomy | ArduPilot | `ardupilot` |
| Robotics & Autonomy | Self-driving | `self driving, autonomous driving` |
| Robotics & Autonomy | Lidar | `lidar` |
| Robotics & Autonomy | SLAM | `slam` |
| Robotics & Autonomy | Autoware | `autoware` |
| Cloud & Infrastructure | Kubernetes | `kubernetes, k8s` |
| Cloud & Infrastructure | Docker | `docker` |
| Cloud & Infrastructure | Serverless | `serverless, aws lambda, cloudflare workers` |
| Cloud & Infrastructure | MicroVMs | `firecracker, kvm, qemu` |
| Cloud & Infrastructure | AWS | `aws` |
| Cloud & Infrastructure | Azure | `azure` |
| Cloud & Infrastructure | Google Cloud | `gcp, google cloud` |
| Cloud & Infrastructure | Cloudflare | `cloudflare` |
| Cloud & Infrastructure | eBPF | `ebpf` |
| Cloud & Infrastructure | WireGuard | `wireguard` |
| Cloud & Infrastructure | Tailscale | `tailscale` |
| Cloud & Infrastructure | QUIC/HTTP/3 | `quic, http3` |
| Cloud & Infrastructure | Service mesh | `service mesh, istio, linkerd` |
| Cloud & Infrastructure | Object storage (S3) | `s3, object storage, minio` |
| Cloud & Infrastructure | Ceph | `ceph` |
| Cloud & Infrastructure | ZFS | `zfs` |
| Databases | Postgres | `postgres, postgresql` |
| Databases | MySQL | `mysql, mariadb` |
| Databases | SQLite | `sqlite` |
| Databases | MongoDB | `mongodb` |
| Databases | Redis | `redis, valkey` |
| Databases | Vector databases | `vector database, vector db, pgvector, qdrant, milvus, chromadb, weaviate` |
| Databases | Graph databases | `neo4j, graph database` |
| Databases | Distributed SQL | `cockroachdb, tidb, yugabytedb` |
| Databases | Supabase | `supabase` |
| Data & Analytics | Snowflake | `snowflake` |
| Data & Analytics | Databricks | `databricks` |
| Data & Analytics | BigQuery | `bigquery` |
| Data & Analytics | ClickHouse | `clickhouse` |
| Data & Analytics | DuckDB | `duckdb` |
| Data & Analytics | Apache Iceberg | `iceberg` |
| Data & Analytics | Airflow | `airflow` |
| Data & Analytics | dbt | `dbt` |
| Data & Analytics | Apache Flink | `flink` |
| Data & Analytics | Data modeling | `data modeling, data model, dimensional modeling, star schema` |
| Data & Analytics | SQL | `sql` |
| Data & Analytics | Power BI | `power bi, powerbi` |
| Data & Analytics | Apache Superset | `superset` |
| Data & Analytics | Knowledge graphs | `knowledge graph, knowledge graphs` |
| Data & Analytics | Ontologies | `ontology, ontologies` |
| Data & Analytics | RDF & SPARQL | `rdf, sparql` |
| Data & Analytics | pandas | `pandas` |
| Data & Analytics | Jupyter | `jupyter` |
| APIs & Integration | REST/OpenAPI | `openapi, swagger, rest api, restful` |
| APIs & Integration | GraphQL | `graphql` |
| APIs & Integration | gRPC | `grpc, protobuf` |
| APIs & Integration | WebSockets | `websocket, websockets` |
| APIs & Integration | Webhooks | `webhook, webhooks` |
| APIs & Integration | Kafka | `kafka` |
| APIs & Integration | RabbitMQ | `rabbitmq` |
| APIs & Integration | NATS | `nats.io, nats` |
| APIs & Integration | MCP | `mcp, model context protocol` |
| APIs & Integration | A2A | `a2a, agent2agent` |
| APIs & Integration | n8n | `n8n` |
| AI & Machine Learning | OpenAI GPT | `openai, chatgpt, gpt` |
| AI & Machine Learning | Claude | `claude, anthropic` |
| AI & Machine Learning | Gemini | `gemini` |
| AI & Machine Learning | Llama | `llama, -llama.cpp, -llamacpp, -llama index, -llamaindex` |
| AI & Machine Learning | DeepSeek | `deepseek` |
| AI & Machine Learning | PyTorch | `pytorch` |
| AI & Machine Learning | JAX | `jax` |
| AI & Machine Learning | Hugging Face | `hugging face, huggingface` |
| AI & Machine Learning | vLLM | `vllm` |
| AI & Machine Learning | Ollama | `ollama` |
| AI & Machine Learning | llama.cpp | `llama.cpp, llamacpp` |
| AI & Machine Learning | AI agents | `ai agent, ai agents, agentic` |
| AI & Machine Learning | LangChain | `langchain` |
| AI & Machine Learning | RAG | `rag, retrieval augmented generation` |
| AI & Machine Learning | Fine-tuning | `fine tuning, finetuning` |
| AI & Machine Learning | Reinforcement learning | `reinforcement learning, rlhf` |
| Languages & Runtimes | Python | `python` |
| Languages & Runtimes | TypeScript | `typescript` |
| Languages & Runtimes | Rust | `rust` |
| Languages & Runtimes | Go | `golang` |
| Languages & Runtimes | Zig | `zig` |
| Languages & Runtimes | Java | `java` |
| Languages & Runtimes | C++ | `c++, cpp` |
| Languages & Runtimes | Kotlin | `kotlin` |
| Languages & Runtimes | Swift | `swift` |
| Languages & Runtimes | Elixir | `elixir` |
| Languages & Runtimes | Node.js | `node.js, nodejs` |
| Languages & Runtimes | Deno | `deno` |
| Languages & Runtimes | WebAssembly | `webassembly, wasm` |
| App Frameworks | React | `react, reactjs` |
| App Frameworks | Vue | `vue, vuejs` |
| App Frameworks | Svelte | `svelte, sveltekit` |
| App Frameworks | Next.js | `next.js, nextjs` |
| App Frameworks | Angular | `angular` |
| App Frameworks | htmx | `htmx` |
| App Frameworks | Django | `django` |
| App Frameworks | FastAPI | `fastapi` |
| App Frameworks | Rails | `rails` |
| App Frameworks | Laravel | `laravel` |
| App Frameworks | Spring Boot | `spring boot, springboot` |
| App Frameworks | Flutter | `flutter` |
| App Frameworks | React Native | `react native` |
| App Frameworks | SwiftUI | `swiftui` |
| App Frameworks | Tauri | `tauri` |
| App Frameworks | Electron | `electron` |
| Developer Tools & DevOps | GitHub Copilot | `copilot` |
| Developer Tools & DevOps | Cursor | `cursor` |
| Developer Tools & DevOps | Claude Code | `claude code` |
| Developer Tools & DevOps | Vibe coding | `vibe coding` |
| Developer Tools & DevOps | GitHub Actions | `github actions` |
| Developer Tools & DevOps | Jenkins | `jenkins` |
| Developer Tools & DevOps | Argo CD | `argocd, argo cd` |
| Developer Tools & DevOps | Terraform | `terraform` |
| Developer Tools & DevOps | Pulumi | `pulumi` |
| Developer Tools & DevOps | Ansible | `ansible` |
| Developer Tools & DevOps | Nix | `nix, nixos` |
| Developer Tools & DevOps | OpenTelemetry | `opentelemetry` |
| Developer Tools & DevOps | Prometheus | `prometheus` |
| Developer Tools & DevOps | Grafana | `grafana` |
| Developer Tools & DevOps | Datadog | `datadog` |
| Security & Identity | OAuth | `oauth, oauth2` |
| Security & Identity | OpenID Connect | `oidc, openid connect` |
| Security & Identity | SAML/SSO | `saml, sso` |
| Security & Identity | Passkeys | `passkey, passkeys` |
| Security & Identity | Zero trust | `zero trust` |
| Security & Identity | Post-quantum cryptography | `post quantum, pqc` |
| Security & Identity | End-to-end encryption | `e2ee, end to end encryption` |
| Security & Identity | Fuzzing | `fuzzing, fuzzer` |
| Security & Identity | Static analysis | `semgrep, codeql, sast` |
| Blockchain & Digital Assets | Bitcoin | `bitcoin` |
| Blockchain & Digital Assets | Ethereum | `ethereum` |
| Blockchain & Digital Assets | Solana | `solana` |
| Blockchain & Digital Assets | Solidity | `solidity` |
| Blockchain & Digital Assets | Zero-knowledge | `zero knowledge, zk, zkp` |
| Blockchain & Digital Assets | Stablecoins | `stablecoin, stablecoins` |
| Blockchain & Digital Assets | DeFi | `defi` |
