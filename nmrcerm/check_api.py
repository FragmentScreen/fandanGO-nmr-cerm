"""Check CERM API login and optionally read a visit export."""

import argparse
import sys

from nmrcerm.actions.generate_experiment_metadata import check_connection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visit", help="Also test a read-only export for this CERM visit ID")
    args = parser.parse_args()
    success, message = check_connection(args.visit)
    print(message, file=sys.stdout if success else sys.stderr)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
