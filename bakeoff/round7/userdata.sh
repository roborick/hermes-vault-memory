#!/bin/bash
# memory-bakeoff dead-man switch (runs on the EC2 instance at first boot, not on the Mac):
# power off after 24 h; InstanceInitiatedShutdownBehavior=terminate turns that into termination,
# and the root volume has DeleteOnTermination=true.
shutdown -h +1440 "memory-bakeoff dead-man switch"
date -u > /var/log/deadman_set
