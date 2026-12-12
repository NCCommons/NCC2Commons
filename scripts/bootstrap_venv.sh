#!/bin/bash

# use bash strict mode
set -euo pipefail

mkdir ~/www/python -p

# delete the venv, if it already exists
# rm -rf ~/www/python/venv

# tfw python3.13 shell

# create the venv
/usr/bin/python3 -m venv ~/www/python/venv
