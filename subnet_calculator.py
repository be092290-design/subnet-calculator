"""IPv4 subnet calculator: VLSM planning and single-mask ranges.

Two jobs:
  vlsm  give a network and a list of host counts, get a subnet per count,
        each with network, mask, usable range, broadcast and gateway.
  mask  give a network and a prefix (or a dotted mask), get its range, or
        every subnet of that size inside the network.

Examples:
    python subnet_calculator.py vlsm 10.0.0.0/24 --hosts 100,50,20,10,2
    python subnet_calculator.py mask 192.168.1.0/26
    python subnet_calculator.py split 10.0.0.0/24 --prefix 26
"""

import argparse
import ipaddress
import json
import math
import sys


def prefix_for_hosts(hosts):
    """Smallest prefix that holds this many usable hosts."""
    if hosts < 1:
        raise ValueError("a subnet needs at least one host")
    if hosts == 1:
        return 32
    if hosts == 2:
        return 31
    needed = hosts + 2  # network address and broadcast address
    host_bits = math.ceil(math.log2(needed))
    return 32 - host_bits


def describe(network, name="", requested=None):
    """Everything worth printing about one subnet."""
    prefix = network.prefixlen
    if prefix == 32:
        usable_first = usable_last = network.network_address
        usable_count = 1
        broadcast = network.network_address
        gateway = None
    elif prefix == 31:
        # RFC 3021 point-to-point link: both addresses are usable.
        usable_first = network.network_address
        usable_last = network.broadcast_address
        usable_count = 2
        broadcast = network.broadcast_address
        gateway = None
    else:
        usable_first = network.network_address + 1
        usable_last = network.broadcast_address - 1
        usable_count = network.num_addresses - 2
        broadcast = network.broadcast_address
        gateway = usable_first

    return {
        "name": name,
        "requested_hosts": requested,
        "network": str(network.network_address),
        "prefix": prefix,
        "mask": str(network.netmask),
        "wildcard": str(network.hostmask),
        "size": network.num_addresses,
        "usable_first": str(usable_first),
        "usable_last": str(usable_last),
        "usable_count": usable_count,
        "broadcast": str(broadcast),
        "gateway": str(gateway) if gateway is not None else "-",
        "cidr": str(network),
    }


def plan_vlsm(parent, requests):
    """Allocate one subnet per request, largest first, without overlaps.

    `requests` is a list of (name, host count) pairs. Raises ValueError when
    the requests cannot fit inside the parent network.
    """
    if not requests:
        raise ValueError("no subnets requested")

    ordered = sorted(requests, key=lambda item: (-item[1], item[0]))
    cursor = int(parent.network_address)
    limit = int(parent.broadcast_address)
    plan = []

    for name, hosts in ordered:
        prefix = prefix_for_hosts(hosts)
        if prefix < parent.prefixlen:
            raise ValueError(
                f"{name} needs {hosts} hosts (/ {prefix}) which is larger than "
                f"the parent network {parent}"
            )
        size = 2 ** (32 - prefix)
        # Keep every subnet aligned to its own size.
        cursor = (cursor + size - 1) // size * size
        if cursor + size - 1 > limit:
            raise ValueError(
                f"not enough space left in {parent} for {name} ({hosts} hosts)"
            )
        network = ipaddress.ip_network((cursor, prefix))
        plan.append(describe(network, name=name, requested=hosts))
        cursor += size

    return plan


def single_mask(parent, prefix):
    """Every subnet of one size inside the parent network."""
    if prefix < parent.prefixlen:
        raise ValueError(f"/{prefix} is larger than {parent}")
    return [describe(subnet) for subnet in parent.subnets(new_prefix=prefix)]


def print_vlsm_table(parent, plan):
    print(f"Parent network: {parent}")
    print(f"Subnets requested: {len(plan)}")
    print()
    header = (f"{'subnet':<12}{'requested':>10}{'cidr':>20}{'mask':>18}"
              f"{'usable range':>34}{'broadcast':>17}{'gateway':>17}{'hosts':>7}")
    print(header)
    print("-" * len(header))
    for row in plan:
        usable = f"{row['usable_first']} - {row['usable_last']}"
        print(f"{row['name']:<12}{row['requested_hosts']:>10}{row['cidr']:>20}"
              f"{row['mask']:>18}{usable:>34}{row['broadcast']:>17}"
              f"{row['gateway']:>17}{row['usable_count']:>7}")

    used = sum(row["size"] for row in plan)
    print()
    print(f"Addresses used: {used} of {parent.num_addresses} "
          f"({parent.num_addresses - used} left in {parent})")

    # Check the plan really holds together.
    allocated = [ipaddress.ip_network(row["cidr"]) for row in plan]
    for index, first in enumerate(allocated):
        for second in allocated[index + 1:]:
            if first.overlaps(second):
                raise RuntimeError(f"overlap between {first} and {second}")
        if not first.subnet_of(parent):
            raise RuntimeError(f"{first} is outside {parent}")
    print(f"Checked: {len(allocated)} subnets, no overlaps, all inside {parent}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="IPv4 subnet calculator.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    vlsm = subparsers.add_parser("vlsm", help="allocate a subnet per host count")
    vlsm.add_argument("network", help="parent network, e.g. 10.0.0.0/24")
    vlsm.add_argument("--hosts", required=True,
                      help="comma separated host counts, e.g. 100,50,20")
    vlsm.add_argument("--names", default="",
                      help="optional comma separated subnet names")
    vlsm.add_argument("--json", action="store_true")

    mask = subparsers.add_parser("mask", help="show the range of one subnet")
    mask.add_argument("network", help="network and prefix, e.g. 192.168.1.0/26")
    mask.add_argument("--json", action="store_true")

    split = subparsers.add_parser("split", help="split a network into equal subnets")
    split.add_argument("network", help="network, e.g. 10.0.0.0/24")
    split.add_argument("--prefix", type=int, required=True, help="new prefix length")
    split.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    try:
        if args.command == "vlsm":
            parent = ipaddress.ip_network(args.network, strict=False)
            counts = [int(part) for part in args.hosts.replace(" ", "").split(",") if part]
            names = [part.strip() for part in args.names.split(",") if part.strip()]
            if names and len(names) != len(counts):
                parser.error("--names needs one name per host count")
            requests = [(names[index] if names else f"subnet{index + 1}", count)
                        for index, count in enumerate(counts)]
            plan = plan_vlsm(parent, requests)
            if args.json:
                print(json.dumps({"parent": str(parent), "subnets": plan}, indent=2))
            else:
                print_vlsm_table(parent, plan)
            return 0

        if args.command == "mask":
            network = ipaddress.ip_network(args.network, strict=False)
            row = describe(network)
            if args.json:
                print(json.dumps(row, indent=2))
            else:
                print(f"Network:    {row['cidr']}")
                print(f"Mask:       {row['mask']}  (/{row['prefix']})")
                print(f"Wildcard:   {row['wildcard']}")
                print(f"Range:      {row['network']} - {row['broadcast']}")
                print(f"Usable:     {row['usable_first']} - {row['usable_last']} "
                      f"({row['usable_count']} hosts)")
                print(f"Broadcast:  {row['broadcast']}")
                print(f"Gateway:    {row['gateway']}")
            return 0

        parent = ipaddress.ip_network(args.network, strict=False)
        rows = single_mask(parent, args.prefix)
        if args.json:
            print(json.dumps({"parent": str(parent), "subnets": rows}, indent=2))
        else:
            print(f"Parent network: {parent}")
            print(f"Splitting into /{args.prefix}: {len(rows)} subnets, "
                  f"{rows[0]['usable_count']} usable hosts each")
            print()
            print(f"{'#':<4}{'cidr':>20}{'mask':>18}{'usable range':>34}{'broadcast':>17}{'gateway':>17}")
            for index, row in enumerate(rows, start=1):
                usable = f"{row['usable_first']} - {row['usable_last']}"
                print(f"{index:<4}{row['cidr']:>20}{row['mask']:>18}{usable:>34}"
                      f"{row['broadcast']:>17}{row['gateway']:>17}")
        return 0
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
