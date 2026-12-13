"""Double-entry ledger: the only way money moves (implementation plan §7).

Amounts are whole rupees. A posting is a list of (account, amount) lines: positive = debit,
negative = credit; the lines of every posting must sum to zero.

Accounts (natural balance sign in brackets):
  bank:firm, bank:client, bank:trust                  assets (+)
  recv:tenant:T     rent due, unpaid                  asset (+)
  recv:owner:O      costs advanced for owner O        asset (+)
  recv:trust_from_firm  trust money the firm used     asset of the trust (+)
  owed:accrued:O    rent due to O, not yet collected  liability (−)
  pay:owner:O       collected money held for O        liability (−)
  pay:deposit:T     deposit owed back to T            liability (−)
  pay:vendor:V      work done, unpaid                 liability (−)
  liab:trust_shortfall                                liability (−)
  inc:*             firm income                       (−)
  exp:*             firm expense                      (+)
  ext:*             the outside world                 (+)
"""

from __future__ import annotations

from .model import World

CREDIT_NATURAL = ("pay:", "liab:", "inc:", "owed:")


class LedgerError(Exception):
    pass


def init(world: World) -> None:
    world.ledger = {"balances": {}, "journal": []}


def post(world: World, memo: str, lines: list[tuple[str, int]]) -> None:
    total = 0
    clean = []
    for acct, amt in lines:
        if not isinstance(amt, int):
            raise LedgerError(f"non-integer amount {amt!r} on {acct}")
        if amt == 0:
            continue
        total += amt
        clean.append([acct, amt])
    if total != 0:
        raise LedgerError(f"unbalanced posting {memo!r}: {lines}")
    if not clean:
        return
    bal = world.ledger["balances"]
    for acct, amt in clean:
        bal[acct] = bal.get(acct, 0) + amt
    world.ledger["journal"].append([world.day, memo, clean])


def move(world: World, memo: str, debit: str, credit: str, amount: int) -> None:
    post(world, memo, [(debit, int(amount)), (credit, -int(amount))])


def raw(world: World, acct: str) -> int:
    return world.ledger["balances"].get(acct, 0)


def bal(world: World, acct: str) -> int:
    """Balance in the account's natural sign."""
    r = raw(world, acct)
    return -r if acct.startswith(CREDIT_NATURAL) else r


def total_by_prefix(world: World, prefix: str) -> int:
    return sum(bal(world, a) for a in world.ledger["balances"] if a.startswith(prefix))


def firm_cash(world: World) -> int:
    return bal(world, "bank:firm")


def invariant_problems(world: World) -> list[str]:
    """Independent tallies checked against each other every evening."""
    probs = []
    b = world.ledger["balances"]
    if sum(b.values()) != 0:
        probs.append(f"ledger does not balance: {sum(b.values())}")
    deposits = total_by_prefix(world, "pay:deposit:")
    trust_side = bal(world, "bank:trust") + bal(world, "recv:trust_from_firm")
    if trust_side != deposits:
        probs.append(f"trust {trust_side} != deposits owed {deposits}")
    if bal(world, "recv:trust_from_firm") != bal(world, "liab:trust_shortfall"):
        probs.append("trust shortfall and trust receivable differ")
    if bal(world, "bank:trust") < 0:
        probs.append("trust bank negative")
    client = bal(world, "bank:client")
    owed_to_owners = total_by_prefix(world, "pay:owner:")
    if client != owed_to_owners:
        probs.append(f"client bank {client} != owner balances {owed_to_owners}")
    if client < 0:
        probs.append("client bank negative")
    # tenant receivables against the tenants' own due records
    for tid, t in sorted(world.tenants.items()):
        expected = sum(d["amount"] - d["paid"] for d in t.dues)
        got = bal(world, f"recv:tenant:{tid}")
        if expected != got:
            probs.append(f"tenant {tid} receivable {got} != dues outstanding {expected}")
    for oid in world.owners:
        accrued = bal(world, f"owed:accrued:{oid}")
        recv = sum(bal(world, f"recv:tenant:{t.id}") for t in world.tenants.values()
                   if world.flats[t.flat_id].owner_id == oid)
        if accrued != recv:
            probs.append(f"owner {oid} accrued {accrued} != tenant receivables {recv}")
    return probs
