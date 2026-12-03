# FandanGO - nmr-cerm plugin

[![OSV Scanner](https://github.com/FragmentScreen/fandanGO-nmr-cerm/actions/workflows/osv-scanner.yml/badge.svg)](https://github.com/FragmentScreen/fandanGO-nmr-cerm/actions/workflows/osv-scanner.yml)

FandanGO plugin designed for NMR facility at CERM (Florence, Italy).

## Installation

Install FandanGO as explained at
  [https://github.com/FragmentScreen/fandanGO-core](https://github.com/FragmentScreen/fandanGO-core)

Download and install the `fandanGO-nmr-cerm` plugin in FandanGO once:
```
git clone [https://github.com/FragmentScreen/fandanGO-nmr-cerm.git](https://github.com/FragmentScreen/fandanGO-nmr-cerm.git)

fandango install-plugin --plugin fandanGO-nmr-cerm
```

## Usage

Create FandanGO project:
```
fandango create-project --name cerm
```

You can check it was created:
```
fandango list-projects
```

Link this project to the `fandango-cerm-plugin`:
```
fandango link-project --name cerm --plugin fandanGO-nmr-cerm
```

You can check which "actions" can be executed for this project:
```
fandango execute --name cerm --help
```

Generate project metadata (will create `project_cerm_33131.json` file):
```
fandango execute --name cerm --action generate-experiment-metadata --vid 33131
```

Check what we have for the FandanGO project:
```
fandango execute --name cerm --action print-project
```

Send the previous file (`project_cerm_33131.json`) to ARIA (for visit ID 2):
```
fandango execute --name cerm --action send-metadata --visit-id 2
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
