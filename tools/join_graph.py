#!/usr/bin/env python3
"""
join_graph.py - Lab B (MSc extension)

Reads a SQL file, finds the relations in its FROM list and the equality predicates that join two of
them, and counts how large the join-order search space is.

    python tools/join_graph.py --job 6a
    python tools/join_graph.py --file my_query.sql
    python tools/join_graph.py --shape chain --n 10        (a synthetic graph, no SQL needed)
    python tools/join_graph.py --job 6a --dot 6a.dot       (graph in Graphviz format)

What is counted
  n               the number of relations
  edges           the number of distinct pairs of relations joined by an equality predicate
  connected sets  the number of subsets of relations that are connected through those edges. A dynamic-
                  programming optimizer must find the best plan for every one of them.
  ccp pairs       the number of ways to split a connected set into two connected parts that are joined by
                  an edge, counted once per unordered pair. This is the number of join operations a
                  dynamic-programming optimizer (DPccp, Moerkotte and Neumann 2006) has to cost.
  left-deep       the number of left-deep join orders that never form a cross product
  all orders      n! , the number of orderings if every order were allowed

Equalities are also closed over equivalence classes. If a.x = b.y and b.y = c.z, then a.x = c.z is
implied, and PostgreSQL's planner adds it as well.
"""
import argparse
import itertools
import os
import re
import sys
from math import factorial

HERE = os.path.dirname(os.path.abspath(__file__))
JOBDIR = os.path.join(HERE, "..", "Join-Order-Benchmark-queries")


# ------------------------------------------------------------------------------------------ parsing
def parse_sql(sql):
    """Return (aliases, edges). Works for the comma-join style used by the Join Order Benchmark."""
    sql = re.sub(r"--[^\n]*", "", sql)
    m = re.search(r"\bFROM\b(.*?)\bWHERE\b(.*?)(?:;|\Z)", sql, re.S | re.I)
    if not m:
        raise ValueError("Expected a query with FROM ... WHERE ...")
    from_part, where_part = m.group(1), m.group(2)
    aliases = []
    for item in from_part.split(","):
        words = item.split()
        if not words:
            continue
        aliases.append(words[-1].lower())
    cols = {}                                    # column "a.x" -> class id (union-find)
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, ca, b, cb in re.findall(r"\b([a-z_0-9]+)\.([a-z_0-9]+)\s*=\s*([a-z_0-9]+)\.([a-z_0-9]+)\b", where_part, re.I):
        a, b = a.lower(), b.lower()
        if a in aliases and b in aliases and a != b:
            ra, rb = find(f"{a}.{ca.lower()}"), find(f"{b}.{cb.lower()}")
            if ra != rb:
                parent[ra] = rb
    classes = {}
    for col in list(parent):
        classes.setdefault(find(col), []).append(col)
    edges = set()
    for members in classes.values():
        rels = sorted({c.split(".")[0] for c in members})
        for x, y in itertools.combinations(rels, 2):
            edges.add((x, y))
    return aliases, edges


def synthetic(shape, n):
    aliases = [f"r{i}" for i in range(n)]
    if shape == "chain":
        edges = {(aliases[i], aliases[i + 1]) for i in range(n - 1)}
    elif shape == "star":
        edges = {(aliases[0], aliases[i]) for i in range(1, n)}
    elif shape == "cycle":
        edges = {(aliases[i], aliases[(i + 1) % n]) for i in range(n)}
        edges = {tuple(sorted(e)) for e in edges}
    elif shape == "clique":
        edges = set(itertools.combinations(aliases, 2))
    else:
        raise ValueError(shape)
    return aliases, edges


# -------------------------------------------------------------------------------------------- counting
def analyse(aliases, edges):
    idx = {a: i for i, a in enumerate(sorted(aliases))}
    n = len(idx)
    adj = [0] * n
    for a, b in edges:
        adj[idx[a]] |= 1 << idx[b]
        adj[idx[b]] |= 1 << idx[a]

    def neighbours(mask):
        out = 0
        m = mask
        while m:
            low = m & -m
            out |= adj[low.bit_length() - 1]
            m ^= low
        return out & ~mask

    def connected(mask):
        if mask == 0:
            return False
        seen = mask & -mask
        frontier = seen
        while frontier:
            nxt = neighbours(seen) & mask & ~seen
            if not nxt:
                break
            seen |= nxt
            frontier = nxt
        return seen == mask

    full = (1 << n) - 1
    conn = [False] * (full + 1)
    for mask in range(1, full + 1):
        conn[mask] = connected(mask)
    n_connected = sum(conn)

    pairs = 0
    for mask in range(1, full + 1):
        if not conn[mask] or mask & (mask - 1) == 0:
            continue
        sub = (mask - 1) & mask
        while sub:
            other = mask ^ sub
            if sub < other and conn[sub] and conn[other] and (neighbours(sub) & other):
                pairs += 1
            sub = (sub - 1) & mask

    # left-deep orders without cross products: count by dynamic programming over connected sets
    ld = {1 << i: 1 for i in range(n)}
    for size in range(2, n + 1):
        for mask in range(1, full + 1):
            if bin(mask).count("1") != size or not conn[mask]:
                continue
            total = 0
            m = mask
            while m:
                low = m & -m
                rest = mask ^ low
                if rest in ld and (adj[low.bit_length() - 1] & rest):
                    total += ld[rest]
                m ^= low
            if total:
                ld[mask] = total
    return {
        "n": n,
        "edges": len(edges),
        "connected_sets": n_connected,
        "ccp_pairs": pairs,
        "left_deep_orders": ld.get(full, 0),
        "all_orders": factorial(n),
    }


def to_dot(aliases, edges):
    lines = ["graph join_graph {", "  node [shape=box, fontname=Arial];"]
    for a in sorted(aliases):
        lines.append(f'  "{a}";')
    for a, b in sorted(edges):
        lines.append(f'  "{a}" -- "{b}";')
    lines.append("}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--job")
    g.add_argument("--file")
    g.add_argument("--shape", choices=["chain", "star", "cycle", "clique"])
    ap.add_argument("--n", type=int, default=8, help="relations in a synthetic graph")
    ap.add_argument("--dot")
    a = ap.parse_args()
    if a.shape:
        if a.n > 16:
            sys.exit("--n above 16 would take very long and use a lot of memory.")
        aliases, edges = synthetic(a.shape, a.n)
        label = f"{a.shape} with {a.n} relations"
    else:
        path = a.file or os.path.join(JOBDIR, f"{a.job}.sql")
        aliases, edges = parse_sql(open(path).read())
        label = os.path.basename(path)
    if len(aliases) > 20:
        sys.exit("More than 20 relations: the counting is exponential and is not attempted.")
    r = analyse(aliases, edges)
    print(f"Join graph of {label}")
    print(f"  relations (n)            {r['n']:>16,}")
    print(f"  join edges               {r['edges']:>16,}")
    print(f"  connected subsets        {r['connected_sets']:>16,}")
    print(f"  ccp pairs (DP work)      {r['ccp_pairs']:>16,}")
    print(f"  left-deep orders, no x   {r['left_deep_orders']:>16,}")
    print(f"  n! (all orders)          {r['all_orders']:>16,}")
    if a.dot:
        open(a.dot, "w").write(to_dot(aliases, edges))
        print(f"Wrote {a.dot}. Render it with:  dot -Tpng {a.dot} -o graph.png")


if __name__ == "__main__":
    main()
