# Deploying Buzz vs. Build

How the public site runs, and the steps to set it up or update it. Chosen
Oct 30, 2026: AWS Lightsail, Ubuntu, Docker, and Caddy for HTTPS. The server,
`buzz-vs-build`, was created Nov 3 in Ohio (us-east-2a). **Live Nov 3 at
https://buzzvsbuild.com** (domain from Porkbun, $11.81/year, auto-renew on).

## How it fits together

```
visitor ──HTTPS──▶ Caddy (ports 80/443) ──▶ Streamlit app (port 8501) ──▶ data/*.parquet
```

- `Dockerfile` packages the app. Data files are not inside it; `docker-compose.yml`
  mounts the server's `data/` folder, where the search log is also written.
- `Caddyfile` makes Caddy get and renew the HTTPS certificate for the domain.
- A `.env` file on the server (never committed) holds `DOMAIN` and
  `ANTHROPIC_API_KEY`. Without the key, the Suggest terms button is hidden and
  typed searches' topic overviews fall back to the "About this search" card
  (category topics read `app/topic_overviews.json`, which ships with the code).

## Server size

Measured Oct 30 on the laptop: a search peaks at about 370 MB of memory and
takes about 2.6 s on 2 CPUs (repeat searches are cached). The app needs about
2.1 GB of data.

**Docker test (Nov 3):** the app in Docker, capped at 2 CPUs and 1.5 GB (what's
left on a 2 GB server after the system and Caddy), ran 4 and then 8 different
searches at once. App memory peaked at 813 MB (1,259 MB with file cache); the
cap was never hit. DuckDB reads the cap and holds itself to 1.1 GB. Time is the
limit, not memory: 4 searches at once took about 13 s each, 8 about 40 s.

**Choice: the $12/month plan** (2 vCPU, 2 GB, 60 GB SSD). The $24 plan adds
memory, not CPUs, so it wouldn't speed up searches that arrive together. If
traffic grows, a plan with more CPUs is the fix. Lightsail can resize a server
from a snapshot.

**On the real server (Nov 3): a new search takes about 14 s**, not 2.6 s. The
laptop test missed this because the laptop's fast disk and spare memory hid it.
Measured with `vmstat`: no CPU throttling by AWS (steal 0), CPUs fully busy,
and a quarter of the time waiting on disk, because 2.1 GB of data can't stay
in 1.9 GB of memory. Per search: HN title match 3.5 s; GitHub name match 4.8 s;
GitHub monthly pushes for the matches about 6–9 s (reads most of the 90M-row
file each time). A quick "contains the word" pre-check before the pattern match
cut the name match to about 2 s with identical results (not built yet).
Decision: launch anyway, with the Try chips warmed at start-up and an honest
"about 15 seconds" message, then speed up the search as the next task.

**Burst test on the live site (Dec 21):** simulated visitors opening pages at the
same moment. Before the changes: Home took 1.6 s for 1 visitor, 8 s for 10 and
18 s for 25; three new searches at once took 29–32 s, with app memory peaking at
911 MB. Nothing failed. Two changes followed:
- The Docker image turns off Streamlit's file watcher, which rescans the code for
  every new visitor. On the laptop, 25 visitors at once went from 5 s to 1 s.
- At most two new searches run at once (`app/slots.py`); the rest wait their turn.

After, on the live site: Home took 0.8 s for 1 visitor, 2 s for 10, 3–4 s for 25
and 9 s for 50. New searches didn't get faster: one alone took 10–12 s, three at
once 28–34 s (57–60 s in one run, while the server was short of memory and disk).
Two together take about 27 s, longer than one after the other, so a limit of one
may be better still (not tried yet).

## First-time setup

### 1. Create the server (Lightsail console)

0. First time only: turn on MFA for the AWS root account, and add a $15/month
   cost budget with an email alert (AWS console → Budgets).
1. **Create instance** → region **Ohio (us-east-2)**; any US East region is fine → Linux/Unix →
   **OS Only** → **Ubuntu 24.04 LTS** → default SSH key → network type
   **Dual-stack** (static IPs need it) → the plan chosen above → name it
   `buzz-vs-build`.
2. Left menu **Networking** → **Create static IP** and attach it (free while
   attached; delete it if the server is deleted). Ours: 52.14.248.165.
3. The server's own **Networking** tab (not the left menu) → **Firewall rules**
   → **Add rule** → Application **HTTPS**; sources: any IPv4 address
   (`0.0.0.0/0`) and any IPv6 address (`::/0`). As of Nov 2026, one rule covers
   both. SSH (22) and HTTP (80) are open by default; Caddy needs 80 to get its
   certificate.
4. Download the default SSH key (**Account** → SSH keys, same region as the server) to
   `~/.ssh/lightsail.pem`, then on the laptop: `chmod 600 ~/.ssh/lightsail.pem`.
   It is a secret: never in the project folder, never pasted anywhere.
5. Test: `ssh -i ~/.ssh/lightsail.pem ubuntu@<static IP>`; type `yes` the first time.

The rest uses `SERVER=ubuntu@<static IP>` and `KEY=~/.ssh/lightsail.pem`.

### 2. Install Docker and add swap (on the server)

```bash
ssh -i $KEY $SERVER
curl -fsSL https://get.docker.com | sudo sh     # Docker's official install script
sudo usermod -aG docker ubuntu                   # run docker without sudo (log out and back in)
# 2 GB of swap: a safety net if memory runs short, instead of a crash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
mkdir -p ~/buzz-vs-build/data
```

### 3. Copy the code and data (from the laptop)

```bash
# Code: only files Git tracks (as last committed), so .env and secrets can't come along
git archive HEAD | ssh -i $KEY $SERVER 'tar -x -C ~/buzz-vs-build'
# Data: only the files the app reads (about 2.1 GB; not gh_repo_month.parquet)
rsync -avP -e "ssh -i $KEY" data/{hn_stories,hn_totals,gh_repo_names,gh_name_month,gh_automated_month,gh_repo_cohorts,gh_totals,reference_month,reference_cohort,category_topics}.parquet $SERVER:~/buzz-vs-build/data/
```

### 4. Add the secrets file (on the server)

Create `~/buzz-vs-build/.env` with an editor (`nano .env`), never by pasting the
key into a command (commands are saved in shell history):

```
DOMAIN=<your domain>
ANTHROPIC_API_KEY=<key from the Anthropic Console>
```

Then `chmod 600 .env` so only your user can read it.

### 5. Point the domain at the server

At Porkbun: Domain Management → the domain → **DNS**.

1. Delete the two parking records: **ALIAS** (domain → `uixie.porkbun.com`) and
   **CNAME** (`*` → `uixie.porkbun.com`). Keep the MX and TXT records (free
   email forwarding) and any `_acme-challenge` TXT leftovers (harmless).
2. Add an **A** record: Host empty, Answer = the static IP.
3. Add an **A** record: Host `www`, Answer = the static IP.

Check with `dig +short <domain>` until it returns the IP. On Nov 3 this took
under 5 minutes.

### 6. Start it

```bash
cd ~/buzz-vs-build && docker compose up -d --build
docker compose logs -f caddy     # watch for "certificate obtained successfully"
```

Caddy gets one certificate for the domain and one for `www` (about 5 seconds on
Nov 3) and renews them by itself. `http://` and `www.` both forward to
`https://<domain>`.

Open `https://<domain>` on a phone. Done when it loads in under 3 seconds.
That first visit also starts the warm-up (about 1–2 minutes): Home's four
findings on Past year, then the Try chips; after it, those clicks are instant. The
warm-up runs once per app start, so open the site after every deploy or restart; the
log says `Warmed 3 Try chips and 4 Home findings` (`docker compose logs app | grep Warmed`).

## Updating

- **Code:** repeat the `git archive` line in step 3, then
  `docker compose up -d --build` on the server.
- **Data:** rebuild locally in this order, each step after the one before:
  1. `python -m pipeline.build_gh_names` (GitHub search files, with junk owners
     excluded; about 30 seconds),
  2. `python -m pipeline.build_reference` (about 2 minutes),
  3. `python -m pipeline.build_categories` (about 20 minutes). It stops with an
     error, writing nothing, if the reference file from step 2 is missing or stale.

  Then `rsync` the changed files; the app checks build IDs on every search, so a
  half-copied set shows an error instead of wrong numbers, and a stale category
  file empties the Categories tab (it says so; searches from Home still work). Then `docker compose restart app` to clear the cache.
- **Code and data together:** when new code reads a new data column (Nov 6:
  the `excluded` column in `gh_automated_month.parquet`), copy the data first,
  then the code, then rebuild the app. Old code reads new files; new code can't
  read old ones. Dec 11: the same for `gh_repo_cohorts.parquet` and
  `reference_cohort.parquet` (new code refuses to search without the cohort file).
  Dec 17 (report structure): rebuild `data/category_topics.parquet` with
  `python -m pipeline.build_categories` and `rsync` it up with this release. It
  adds Home's findings columns (`year_thin`, `talk_pattern`, `build_pattern`). New
  code still reads an old file (Categories fills, Home just shows no findings), so
  forgetting it hides the findings rather than breaking the site.
- **Owner link** (Nov 11, `app/owner.py`): your own searches are logged with
  `"who": "owner"`, everyone else's with `"who": "visitor"`. One-time setup:
  1. On the server, `nano ~/buzz-vs-build/.env` and add a line
     `OWNER_TOKEN=<code>`, where the code is 16+ letters, digits, `-` or `_`
     (`openssl rand -hex 16` on your laptop makes one). Keep it private like a password.
  2. `cd ~/buzz-vs-build && docker compose up -d app` so the app reads it.
  3. In each browser you use, open `https://buzzvsbuild.com/?owner=<code>` once.
     A note confirms "This browser is now marked as yours". `?owner=off` unmarks a
     browser; clearing cookies also unmarks it.
- **Search log:** `rsync -e "ssh -i $KEY" $SERVER:~/buzz-vs-build/data/search_log.jsonl data/server_search_log.jsonl`

## Useful commands (on the server)

| Command | What it does |
| --- | --- |
| `docker compose ps` | Is everything running and healthy? |
| `docker compose logs --tail 50 app` | Recent app errors |
| `docker stats --no-stream` | Memory and CPU in use right now |
| `docker compose down` | Stop the site |
