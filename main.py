"""Container entry point: starts the SuperQA Action from its own folder."""
import sys

from superqa.github_action import main

if __name__ == '__main__':
    sys.exit(main())
