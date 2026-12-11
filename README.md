# FandanGO - NMR@CERM plugin

[![OSV Scanner](https://github.com/FragmentScreen/fandanGO-nmr-cerm/actions/workflows/osv-scanner.yml/badge.svg)](https://github.com/FragmentScreen/fandanGO-nmr-cerm/actions/workflows/osv-scanner.yml)

FandanGO plugin for the NMR facility at CERM-CIRMMP (Florence, Italy).

## Installation

Install FandanGO as explained in the [FandanGO Core documentation](https://github.com/FragmentScreen/fandanGO-core)

Install the `fandanGO-nmr-cerm` plugin into your FandanGO environment once:

```bash
git clone https://github.com/FragmentScreen/fandanGO-nmr-cerm.git

fandango install-plugin --plugin fandanGO-nmr-cerm
```

Set up your `plugin.cfg` and `.env` files based on the provided templates.

## Usage

Once the plugin is installed, you can use it with FandanGO as follows:

1. Create a new FandanGO project:

   ```bash
   fandango create-project --name <project_name>
   ```

2. Check it was created:

   ```bash
   fandango list-projects
   ```

3. Link this project to the `fandanGO-nmr-cerm` plugin:

   ```bash
   fandango link-project --name <project_name> --plugin fandanGO-nmr-cerm
   ```

4. Check which "actions" can be executed for this project:

   ```bash
   fandango execute --name <project_name> --help
   ```

5. Generate project metadata (will create `project_<project_name>_<visit_id>.json` file):

   ```bash
   fandango execute --name <project_name> --action generate-experiment-metadata --vid <visit_id>
   ```

6. Inspect our project outputs:

   ```bash
   fandango execute --name <project_name> --action print-project
   ```

7. Send the previous file (`project_<project_name>_<visit_id>.json`) to ARIA:

   ```bash
   fandango execute --name <project_name> --action send-metadata
   ```

## CERM metadata deposition

```mermaid
flowchart LR
    DB[("CERM MongoDB")]
    API["fandangonmr REST API"]
    Plugin["FandanGO CERM plugin"]
    ARIA["ARIA visit page<br/>Generic_NMR_CERM record"]

    DB -->|"Sample and experiment metadata"| API
    API -->|"Authenticated visit export via the bridge VM"| Plugin
    Plugin -->|"Deposit metadata into the mapped visit"| ARIA
```

### Connect to the CERM REST API

The [fandangonmr service](https://github.com/rosato71/fandangonmr) reads live
CERM MongoDB metadata. FandanGO calls `POST /auth/login` with the CERM API
credentials, then reads `GET /fandango/export/json/PID<visit_id>` with the
returned token. Ask the CERM operator for the API credentials and verify that
the supplied CA certificate matches the service. Store the credentials and
`CERM_API_DECODE` in the environment or a private `.env`.

On the bridge VM, replace the placeholder words with the values supplied by CERM:

```dotenv
CERM_BASE_URL=https://CERTIFICATE_HOSTNAME:CERM_API_PORT
CERM_CONNECT_HOST=CERM_API_ADDRESS
CERM_CA_CERT=PATH_TO_TRUSTED_CERTIFICATE
```

To run the plugin, open a separate terminal for the SSH tunnel and
keep it open:

```sh
ssh -N -o ExitOnForwardFailure=yes -L localhost:LOCAL_FORWARD_PORT:CERM_API_ADDRESS:CERM_API_PORT BRIDGE_USER@BRIDGE_HOST
```

For example, if you choose local port `18443` and the bridge can reach the
example API at `192.0.2.40:8443`, the command looks like this:

```sh
ssh -N -o ExitOnForwardFailure=yes \
  -L localhost:18443:192.0.2.40:8443 example-user@bridge.example.org
```

In your plugin checkout, use these settings in `.env` :

```dotenv
CERM_BASE_URL=https://CERTIFICATE_HOSTNAME:LOCAL_FORWARD_PORT
CERM_CONNECT_HOST=localhost
CERM_CA_CERT=PATH_TO_TRUSTED_CERTIFICATE
```

For the same example, if the API certificate names `cerm-api.example.org`,
use the local forwarded port in `CERM_BASE_URL`:

```dotenv
CERM_BASE_URL=https://cerm-api.example.org:18443
CERM_CONNECT_HOST=localhost
CERM_CA_CERT=/path/to/trusted-cerm-certificate.pem
```

Use the hostname on the CERM TLS certificate for `CERTIFICATE_HOSTNAME` and
the absolute path to the trusted certificate for `PATH_TO_TRUSTED_CERTIFICATE`.
Choose a free port on your device for `LOCAL_FORWARD_PORT` and use it in both the
SSH command and your device’s `.env`. `CERM_API_ADDRESS` and `CERM_API_PORT` are
the API address and port as seen from the bridge.

### Check the connection from a terminal

From the plugin checkout, use the Python in your FandanGO environment.
Replace the Python path and visit ID before running these commands:

```sh
fgo_python='PATH_TO_FANDANGO_PYTHON'
"$fgo_python" -m nmrcerm.check_api
"$fgo_python" -m nmrcerm.check_api --visit CERM_VISIT_ID
```

On the bridge VM, use the Python executable in the deployed release. The first command tests login. The second
also fetches a visit and prints its sample count. Both keep the credentials,
token and response data out of the output, and exit with status 1 on failure.
You can also use `fandanGO execute --name PROJECT_NAME --action check-cerm-login`.

| Result | What to check |
| --- | --- |
| Connection refused | Check the TCP port, whether the SSH tunnel is running, and whether the API is listening on the bridge VM side. |
| Timeout or name resolution error | Check the bridge VM SSH session, `CERM_CONNECT_HOST`, and the CERM service address. |
| TLS verification failed | Check the `CERM_CA_CERT` path, certificate trust, and hostname in `CERM_BASE_URL`. |
| HTTP 401 on login | Check the CERM API username and password. |
| HTTP 403 | Check the account's permission to use the route. |
| Redirect, HTTP 404, or non-JSON | Confirm the REST API base URL and port with the operator. |
| Login succeeded but the token check failed | Check `CERM_API_DECODE` with the service operator. |

### Select the ARIA environment

Set `DEV` and the matching endpoint in the environment or `.env`. Use the
account and keyring configured for that destination. The transfer command
selects the destination from `DEV`.

| Target | GraphQL setting | OAuth login setting |
| --- | --- | --- |
| Local | `DEV=LOCAL`, `ARIA_GQL_LOCAL` set to your local GraphQL URL | `ARIA_CONNECTION_LOGIN_URL_LOCAL` for your local setup |
| Beta | `DEV=BETA`, `ARIA_GQL_BETA` set to the Beta URL from `.env.template` | `ARIA_CONNECTION_LOGIN_URL` for Beta |
| Live | `DEV=LIVE`, `ARIA_GQL_LIVE` set to the operator-confirmed production URL | `ARIA_CONNECTION_LOGIN_URL` for live ARIA |

### Test deposition

Create a CSV with the header `cerm_visit_id,aria_visit_id`. Map the CERM ID
to a confirmed empty test visit in the chosen ARIA environment. For local
tests with a snapshot already on your device, set `DEV=LOCAL` and run:

```sh
"$fgo_python" -m nmrcerm.transfer_visits test-visits.csv --export ./export.json
"$fgo_python" -m nmrcerm.transfer_visits test-visits.csv --export ./export.json --apply --state ./cerm-local-transfers.sqlite
```

The first command previews the mapping and sample count. The second creates a
record. Omit `--export` to fetch directly from the live CERM API through the
bridge VM. For a Beta test, set `DEV=BETA` and use a Beta visit mapping
and a separate Beta ledger. Open the destination visit
in ARIA and check its deposited records for `Generic_NMR_CERM` and the
expected sample, dataset and experiment fields.

### Backfill and schedule live deposition

Set `DEV=LIVE` and the operator-confirmed `ARIA_GQL_LIVE` endpoint on the bridge VM.
Configure the live ARIA login credentials and an unattended keyring backend.
Use `plugin.cfg` for the local database and output settings. Keep the existing
data directory when migrating from `config.yaml`.

Use a live visit manifest reviewed by the CERM and ARIA owners, excluding old
deposits that have already been reconciled. Preview by running the transfer
command with the live manifest.
Then add `--apply --state /path/to/cerm-live-transfers.sqlite` to write.
For a historical backfill using a bulk snapshot supplied by the ORM operator,
add `--export /path/to/datafandango.json`. The job checks that every mapped visit
has samples in the snapshot. Scheduled runs use per-visit live fetches.

The ledger belongs to one destination. Use the same live ledger for backfill
and cron, and keep a separate ledger for local testing. Completed transfers
are skipped. Reconcile a pending transfer with ARIA before retrying because a
partial upload may have already created a bucket or record.

Once the live mapping feed, endpoint and unattended credentials have been
verified, publish the current mapping CSV atomically. Install the cron job
on the FandanGO bridge VM, where the plugin can reach the CERM REST API.
SSH in as the account that runs FandanGO:

```sh
ssh BRIDGE_USER@BRIDGE_HOST
```

Run the transfer command manually on the bridge with the confirmed live
manifest first. Then run `crontab -e` in that same SSH session and add the line
below. It runs once a day at 02:15 in the bridge VM's local timezone. Replace
the path placeholders with the deployed paths on the bridge.

```cron
15 2 * * * cd "PATH_TO_PLUGIN_CHECKOUT" && DEV=LIVE "PATH_TO_FANDANGO_PYTHON" -m nmrcerm.transfer_visits "PATH_TO_LIVE_VISIT_CSV" --apply --state "PATH_TO_LIVE_LEDGER" >> "PATH_TO_TRANSFER_LOG" 2>&1
```

Use `crontab -l` to confirm the schedule and check the transfer log after the
first scheduled run. Cron processes the supplied manifest. The CERM export
route does not publish a list of newly ready visit mappings.

## Security Scanning

This repo uses [OSV Scanner](https://github.com/google/osv-scanner) for vulnerability detection.

**When it runs:**

- Daily at 03:00 UTC (full scan)
- On PRs targeting main (changed deps only)
- On push to main (full scan)

**If vulnerabilities are found:**

1. Check the [Security tab](../../security) for alerts
2. To ignore false positives, add entries to `osv-scanner.toml`:

   ```toml
   [[IgnoredVulns]]
   id = "GHSA-xxxx-xxxx-xxxx"
   reason = "Justification"
   ```

**References:**

- [OSV Scanner docs](https://google.github.io/osv-scanner/)
- [GitHub Action](https://github.com/google/osv-scanner-action)
- [OSV Database](https://osv.dev/)
