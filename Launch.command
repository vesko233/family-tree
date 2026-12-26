#!/bin/zsh -f
set -e
cd -- "${0:A:h}"
source ./src/python.zsh
exec "$interpreter" -E -s -B -m src.main
