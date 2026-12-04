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
   fandango execute --name <project_name> --action send-metadata --visit-id <visit_id>
   ```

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
