"""
soko_params.py

Single source of truth for the "Soko" lab dataset parameters.

Every number in the Soko dataset is a closed-form function of the student number.
That is what lets tools/check_submission.py recompute, without a database, the
exact values that a student should observe, and so tell a student who ran the lab
from a student who copied a neighbour's output.

The same formulas are written in SQL in lab-a-core/sql/02_generate_data.sql.
If you change one, change the other, then run:  python tools/soko_params.py --selftest
"""
import argparse
import sys
from functools import lru_cache

N_CUSTOMERS = 200_000
N_PRODUCTS = 20_000
N_ORDERS = 1_500_000
SEED_MODULUS = 1_000_003

# town, county, weight (percent of customers). The weights sum to 100.
GEOGRAPHY = [
    ("Westlands", "Nairobi", 9), ("Kilimani", "Nairobi", 8), ("Kasarani", "Nairobi", 7),
    ("Embakasi", "Nairobi", 7), ("Langata", "Nairobi", 5),
    ("Nyali", "Mombasa", 6), ("Likoni", "Mombasa", 3), ("Changamwe", "Mombasa", 3),
    ("Thika", "Kiambu", 6), ("Ruiru", "Kiambu", 4), ("Kikuyu", "Kiambu", 3),
    ("Nakuru Town", "Nakuru", 6), ("Naivasha", "Nakuru", 3), ("Gilgil", "Nakuru", 1),
    ("Milimani", "Kisumu", 4), ("Kondele", "Kisumu", 3),
    ("Eldoret", "Uasin Gishu", 6),
    ("Athi River", "Machakos", 4), ("Machakos Town", "Machakos", 2),
    ("Kitengela", "Kajiado", 5), ("Ngong", "Kajiado", 3),
    ("Kisii Town", "Kisii", 2),
]
assert sum(w for _, _, w in GEOGRAPHY) == 100


def seed_from_student_number(student_number):
    digits = "".join(ch for ch in str(student_number) if ch.isdigit())
    if not digits or digits != str(student_number).strip():
        raise ValueError("The student number must contain digits only, for example 123456.")
    return int(digits) % SEED_MODULUS


def town_for_bucket(bucket):
    """bucket is an integer 0..99"""
    low = 0
    for town, county, weight in GEOGRAPHY:
        if bucket < low + weight:
            return town, county
        low += weight
    raise AssertionError("bucket out of range")


def town_bucket(customer_id, seed):
    return (customer_id * 37 + seed) % 100


def params(seed):
    """Parameters that vary from student to student."""
    return {
        "seed": seed,
        "returned_permille": 2 + seed % 4,                 # 0.2 % to 0.5 % of orders
        "cancelled_permille": 20 + (seed % 7) * 5,         # 2 % to 5 % of orders
        "pending_permille": 10,                            # 1 % of orders
        "hot_customer_id": 1000 + seed % 9000,
        "hot_share_percent": 4,                            # 4 % of all orders
        "window_days": 30 + seed % 30,                     # the "recent orders" window
        "first_date": "2024-01-01",
        "last_date": "2026-11-30",
        "n_days": 1065,
    }


def status_for_order(order_id, seed, p=None):
    p = p or params(seed)
    bucket = (order_id * 7919 + seed) % 1000
    r = p["returned_permille"]
    c = r + p["cancelled_permille"]
    pend = c + p["pending_permille"]
    if bucket < r:
        return "returned"
    if bucket < c:
        return "cancelled"
    if bucket < pend:
        return "pending"
    return "delivered"


def customer_for_order(order_id, seed, p=None):
    p = p or params(seed)
    if (order_id * 31 + seed) % 100 < p["hot_share_percent"]:
        return p["hot_customer_id"]
    return 1 + (order_id * 48271 + seed) % N_CUSTOMERS


def items_for_order(order_id, seed):
    return 1 + (order_id * 13 + seed) % 5


def day_offset(order_id):
    # integer division, as in SQL: (order_id - 1) * 1065 / 1500000 truncated
    return ((order_id - 1) * 1065) // N_ORDERS


def orders_for_customer(seed, customer_id):
    """How many orders does one customer have? (loops over 1.5 million orders, about a second)"""
    p = params(seed)
    return sum(1 for oid in range(1, N_ORDERS + 1) if customer_for_order(oid, seed, p) == customer_id)


def county_of_town(town):
    return next(c for t, c, _ in GEOGRAPHY if t == town)


@lru_cache(maxsize=4)
def expected(seed):
    """Exact facts about the dataset generated for this seed."""
    p = params(seed)
    status = {"delivered": 0, "cancelled": 0, "pending": 0, "returned": 0}
    hot_orders = 0
    n_items = 0
    town_orders = {t: 0 for t, _, _ in GEOGRAPHY}
    recent_orders = 0
    recent_cut = 1065 - p["window_days"]          # day_offset >= recent_cut -> inside the window
    for oid in range(1, N_ORDERS + 1):
        status[status_for_order(oid, seed, p)] += 1
        cid = customer_for_order(oid, seed, p)
        if cid == p["hot_customer_id"]:
            hot_orders += 1
        n_items += items_for_order(oid, seed)
        town_orders[town_for_bucket(town_bucket(cid, seed))[0]] += 1
        if day_offset(oid) >= recent_cut:
            recent_orders += 1
    county_orders = {}
    for t, c, _ in GEOGRAPHY:
        county_orders[c] = county_orders.get(c, 0) + town_orders[t]
    # The hot customer also receives its ordinary share of orders from the uniform formula.
    return {
        "params": p,
        "n_customers": N_CUSTOMERS,
        "n_products": N_PRODUCTS,
        "n_orders": N_ORDERS,
        "n_items": n_items,
        "orders_by_status": status,
        "hot_customer_orders": hot_orders,
        "orders_by_town": town_orders,
        "orders_by_county": county_orders,
        "recent_orders": recent_orders,
    }


def main():
    ap = argparse.ArgumentParser(description="Print the Soko dataset parameters for a student number.")
    ap.add_argument("student_number", nargs="?")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        e = expected(seed_from_student_number("123456"))
        assert e["n_items"] > 3_000_000
        print("selftest ok")
        return
    if not a.student_number:
        ap.error("give a student number, for example: python tools/soko_params.py 123456")
    try:
        seed = seed_from_student_number(a.student_number)
    except ValueError as err:
        sys.exit(str(err))
    p = params(seed)
    print(f"Student number : {a.student_number}")
    print(f"Seed           : {seed}")
    for k in ("returned_permille", "cancelled_permille", "hot_customer_id", "window_days"):
        print(f"{k:<19}: {p[k]}")


if __name__ == "__main__":
    main()
