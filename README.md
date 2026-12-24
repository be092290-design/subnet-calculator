# subnet-calculator

Plan IPv4 subnets from host counts, or read the range of a single mask.

Two jobs, both from the command line:

- `vlsm`: give a network and a list of host counts, get one subnet per count with its network address, mask, usable range, broadcast and gateway. Subnets are allocated largest first and each one is aligned to its own size, so nothing overlaps and no subnet straddles the boundary of a bigger one.
- `mask`: give a network and a prefix, get its mask, wildcard, range, usable hosts, broadcast and gateway.
- `split`: split a network into equal subnets of one size and list them.

`/31` point-to-point links get both addresses usable and no gateway (RFC 3021); `/32` is a single address.

## How to run

```bash
python subnet_calculator.py vlsm 10.0.0.0/24 --hosts 100,50,20,10,2
python subnet_calculator.py mask 192.168.1.0/26
python subnet_calculator.py split 10.0.0.0/24 --prefix 26
python test_subnet_calculator.py
```

Python 3 standard library only; nothing to install. Add `--json` to any command for machine-readable output, and `--names` to the vlsm command to name the subnets instead of `subnet1`, `subnet2`, ...

## Example output

This is the real output of the first command:

```
Parent network: 10.0.0.0/24
Subnets requested: 5

subnet       requested                cidr              mask                      usable range        broadcast          gateway  hosts
---------------------------------------------------------------------------------------------------------------------------------------
subnet1            100         10.0.0.0/25   255.255.255.128             10.0.0.1 - 10.0.0.126       10.0.0.127         10.0.0.1    126
subnet2             50       10.0.0.128/26   255.255.255.192           10.0.0.129 - 10.0.0.190       10.0.0.191       10.0.0.129     62
subnet3             20       10.0.0.192/27   255.255.255.224           10.0.0.193 - 10.0.0.222       10.0.0.223       10.0.0.193     30
subnet4             10       10.0.0.224/28   255.255.255.240           10.0.0.225 - 10.0.0.238       10.0.0.239       10.0.0.225     14
subnet5              2       10.0.0.240/31   255.255.255.254           10.0.0.240 - 10.0.0.241       10.0.0.241                -      2

Addresses used: 242 of 256 (14 left in 10.0.0.0/24)
Checked: 5 subnets, no overlaps, all inside 10.0.0.0/24.
```

And the single-mask case:

```
$ python subnet_calculator.py mask 192.168.1.0/26
Network:    192.168.1.0/26
Mask:       255.255.255.192  (/26)
Wildcard:   0.0.0.63
Range:      192.168.1.0 - 192.168.1.63
Usable:     192.168.1.1 - 192.168.1.62 (62 hosts)
Broadcast:  192.168.1.63
Gateway:    192.168.1.1
```

When the requests do not fit, it says so instead of producing a bad plan:

```
$ python subnet_calculator.py vlsm 10.0.0.0/24 --hosts 100,100,100
Error: not enough space left in 10.0.0.0/24 for subnet3 (100 hosts)
```

## What the test checks

`test_subnet_calculator.py` runs:

- The prefix for a host count: 1 host to /32, 2 to /31, 14 to /28, 62 to /26, 100 to /25, 127 to /24.
- A full VLSM plan on 10.0.0.0/24: largest first, prefixes 25/26/27/28/31, every subnet big enough for its request, no overlaps, all inside the parent, gateway is the first usable address, and the /31 link has no gateway.
- Alignment on a 172.16.0.0/22 parent: every subnet starts on a multiple of its own size.
- Rejection of impossible plans: too many hosts, a single request larger than the parent, zero hosts.
- Single-mask splitting: four /26 subnets with correct first and last ranges, and a prefix larger than the parent is rejected.
- The edge cases /32, /31 and /30.

## Limits

- IPv4 only.
- VLSM fills from the bottom of the parent network upwards; it does not try to reuse gaps left by earlier plans, because each run plans a whole network at once.
- The gateway is the first usable address. It does not pick or reserve anything else.
