"""Operator-run P4 ingress update plan; preserve current profile, never apply or call the website."""

import argparse
import sys

from plan_p2 import plan, lab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='lab-p4-access')
    args = parser.parse_args()
    try:
        return plan(args.name, 'P4', access_update=True)
    except KeyboardInterrupt:
        print('STOP: plan interrupted; partial private log preserved. No apply.', file=sys.stderr)
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; secret data suppressed. No apply.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
