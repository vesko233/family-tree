#!/bin/zsh -f
set -e
cd -- "${0:A:h}"
source ./python.zsh
exec "$interpreter" -E -s -B main.py
