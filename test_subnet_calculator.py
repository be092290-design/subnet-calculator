"""Self-check for subnet_calculator. Run: python test_subnet_calculator.py"""

import ipaddress

import subnet_calculator as calc

failures = []


def check(name, condition, detail=""):
    if condition:
        print(f"ok   {name}")
    else:
        print(f"FAIL {name} {detail}")
        failures.append(name)


def test_prefix_for_hosts():
    cases = {1: 32, 2: 31, 3: 29, 14: 28, 15: 27, 30: 27, 62: 26, 100: 25, 126: 25, 127: 24}
    for hosts, expected in cases.items():
        got = calc.prefix_for_hosts(hosts)
        check(f"{hosts} hosts -> /{expected}", got == expected, f"got /{got}")


def test_vlsm_allocation():
    parent = ipaddress.ip_network("10.0.0.0/24")
    plan = calc.plan_vlsm(parent, [("a", 100), ("b", 50), ("c", 20), ("d", 10), ("e", 2)])
    networks = [ipaddress.ip_network(row["cidr"]) for row in plan]

    check("five subnets", len(plan) == 5)
    check("largest first", [row["requested_hosts"] for row in plan] == [100, 50, 20, 10, 2])
    check("prefixes 25/26/27/28/31",
          [row["prefix"] for row in plan] == [25, 26, 27, 28, 31],
          str([row["prefix"] for row in plan]))
    check("each subnet fits its request",
          all(row["usable_count"] >= row["requested_hosts"] for row in plan))

    overlaps = [(first, second) for index, first in enumerate(networks)
                for second in networks[index + 1:] if first.overlaps(second)]
    check("no overlaps", not overlaps, str(overlaps))
    check("all inside the parent", all(net.subnet_of(parent) for net in networks))
    check("first usable host is the gateway",
          plan[0]["usable_first"] == "10.0.0.1" and plan[0]["gateway"] == "10.0.0.1",
          f"{plan[0]['usable_first']} {plan[0]['gateway']}")
    check("broadcast of the first subnet", plan[0]["broadcast"] == "10.0.0.127",
          plan[0]["broadcast"])
    check("/31 has no gateway", plan[4]["gateway"] == "-" and plan[4]["usable_count"] == 2)


def test_vlsm_alignment():
    parent = ipaddress.ip_network("172.16.0.0/22")
    plan = calc.plan_vlsm(parent, [("x", 3), ("y", 500), ("z", 60)])
    networks = [ipaddress.ip_network(row["cidr"]) for row in plan]
    check("biggest request gets the first subnet", networks[0].prefixlen == 23, str(networks[0]))
    check("all aligned",
          all(int(net.network_address) % net.num_addresses == 0 for net in networks),
          str([str(net) for net in networks]))


def test_vlsm_errors():
    parent = ipaddress.ip_network("10.0.0.0/24")
    for name, requests in [("too many hosts", [("a", 100), ("b", 100), ("c", 100)]),
                           ("host too big for parent", [("a", 300)]),
                           ("zero hosts", [("a", 0)])]:
        try:
            calc.plan_vlsm(parent, requests)
        except ValueError:
            print(f"ok   rejected: {name}")
        else:
            print(f"FAIL should have rejected: {name}")
            failures.append(name)


def test_single_mask():
    parent = ipaddress.ip_network("192.168.1.0/24")
    rows = calc.single_mask(parent, 26)
    check("four /26 subnets", len(rows) == 4)
    check("first range", rows[0]["network"] == "192.168.1.0" and
          rows[0]["broadcast"] == "192.168.1.63" and
          rows[0]["usable_first"] == "192.168.1.1" and
          rows[0]["usable_last"] == "192.168.1.62")
    check("last range", rows[-1]["network"] == "192.168.1.192" and
          rows[-1]["broadcast"] == "192.168.1.255")
    try:
        calc.single_mask(parent, 20)
    except ValueError:
        print("ok   rejected a prefix larger than the parent")
    else:
        print("FAIL should have rejected /20 inside /24")
        failures.append("prefix larger than parent")


def test_describe_edges():
    check("/32 is one address",
          calc.describe(ipaddress.ip_network("10.0.0.5/32"))["usable_count"] == 1)
    check("/31 is two addresses",
          calc.describe(ipaddress.ip_network("10.0.0.4/31"))["usable_count"] == 2)
    check("/30 is two hosts",
          calc.describe(ipaddress.ip_network("10.0.0.4/30"))["usable_count"] == 2)


if __name__ == "__main__":
    test_prefix_for_hosts()
    test_vlsm_allocation()
    test_vlsm_alignment()
    test_vlsm_errors()
    test_single_mask()
    test_describe_edges()
    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        raise SystemExit(1)
    print("all checks passed")
