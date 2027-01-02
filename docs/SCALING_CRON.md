# Reliable Hourly Scheduling (Bypassing GitHub Actions Cron Throttling)

GitHub Actions throttles frequent `schedule:` crons heavily under load. On this
repository, `cron: '25 * * * *'` (`vet.yml`) only ran **3 times on 2027-01-01**
(`02:58`, `11:34`, `20:12` UTC) instead of 24 times/day.

Both `discover.yml` and `vet.yml` already support `workflow_dispatch`. To hit
**100+ genuinely new opportunities/day**, trigger them reliably every hour via
an external scheduler (all free options below).

## Option 1 — cron-job.org (zero code, 2 minutes)

1. Create a fine-grained GitHub Personal Access Token (PAT) with **only**
   `Actions: Read and write` permission on `Sandy3435/Eureka`.
2. Create two free jobs on [cron-job.org](https://cron-job.org):
   - **Discover (hourly at :05 UTC):**
     - Method: `POST`
     - URL: `https://api.github.com/repos/Sandy3435/Eureka/actions/workflows/discover.yml/dispatches`
     - Headers:
       - `Authorization: Bearer <YOUR_GITHUB_PAT>`
       - `Accept: application/vnd.github+json`
     - Body: `{"ref":"main"}`
   - **Vet (hourly at :25 UTC):**
     - Method: `POST`
     - URL: `https://api.github.com/repos/Sandy3435/Eureka/actions/workflows/vet.yml/dispatches`
     - Same headers & body `{"ref":"main"}`

## Option 2 — Cloudflare Worker Cron Trigger (free tier)

```js
export default {
  async scheduled(event, env) {
    const wf = event.cron === "5 * * * *" ? "discover.yml" : "vet.yml";
    await fetch(
      `https://api.github.com/repos/Sandy3435/Eureka/actions/workflows/${wf}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_PAT}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "eureka-cron",
        },
        body: JSON.stringify({ ref: "main" }),
      },
    );
  },
};
```

In `wrangler.toml`:

```toml
[triggers]
crons = ["5 * * * *", "25 * * * *"]
```

## Option 3 — Supabase `pg_cron` + `pg_net`

If `pg_cron` and `pg_net` are enabled in Supabase, store your PAT in Supabase
Vault and schedule two `net.http_post(...)` calls to the same two GitHub
endpoints at `5 * * * *` and `25 * * * *`.

## Checking Throughput

In GitHub → **Actions**, verify `Vet Opportunities` runs hourly with
`RUN_STATUS` showing `approved > 0` and no `time_limit` timeouts. `vet.yml`
now opens/updates Issue `#1` on `timeout`, `error`, `approved === 0`, or high
scrape error rates.
