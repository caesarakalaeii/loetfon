#!/bin/sh
# The Wi-Fi of the lab: a network with DHCP and DNS, the phone on one end and Asterisk on the other.
set -e
# before Asterisk starts, it reads this
printf '[1000]\ntype=auth\nauth_type=userpass\nusername=1000\npassword=simulated\n' >/accounts/1000.conf
ip tuntap add tap0 mode tap
ip addr add 10.77.0.1/24 dev tap0
ip link set tap0 up
exec dnsmasq --keep-in-foreground --log-facility=- --user=root --interface=tap0 --bind-dynamic --no-resolv --no-hosts \
  --dhcp-range=10.77.0.50,10.77.0.99,1h --address=/sip.sim.test/10.77.0.1
