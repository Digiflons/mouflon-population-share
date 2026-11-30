#!/bin/sh
# Starts the App without admin rights (MOUL-15): prepares the data folder as root,
# then drops to the unprivileged "mouflon" user with no capabilities.
set -eu
install -d -o mouflon -g mouflon -m 0700 /data/mouflon
# Home Assistant's media folder is root-owned: give the App its own sub-folder only
# (reference songs, MOUL-48). Never touches anything else under /media.
if [ -d /media ] && [ ! -L /media/mouflon_population ]; then
  install -d -o mouflon -g mouflon -m 0755 /media/mouflon_population
  chown -R --no-dereference mouflon:mouflon /media/mouflon_population
fi
if [ -f /data/options.json ]; then
  chgrp mouflon /data/options.json
  chmod 0640 /data/options.json
fi
exec setpriv --reuid=mouflon --regid=mouflon --clear-groups \
  --inh-caps=-all --bounding-set=-all --no-new-privs \
  python -m mouflon_population
