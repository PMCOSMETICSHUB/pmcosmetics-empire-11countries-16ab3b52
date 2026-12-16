import asyncio
import airtable_contract as c


def main():
    """Run every check. The async pair runs once the running loop is awaited.

    The app's Python entry point is synchronous and forbids `asyncio.run`
    ("Cannot stack switch..."), so scheduling on the current loop is the only
    option there. Plain `python` has no running loop, so it gets `asyncio.run`.
    """
    for label, fn in SYNC_CHECKS:
        c.check(label, fn)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(amain())
    return loop.create_task(amain())


def main_sync():
    """Sync suites only, for when no async entry point is available."""
    for label, fn in SYNC_CHECKS:
        c.check(label, fn)
    print(f'{c.passed} passed, {c.failed} failed')


SYNC_CHECKS = [
    ('config is null unless token and base are present', c.t_config),
    ('maps name, Arabic name, SKU, price and stock', c.t_map),
    ('coerces "EGP 349.00" and rejects a record with no price', c.t_price),
    ('negative stock floored to zero, images capped at ten', c.t_stock_images),
    ('field names can be remapped without touching code', c.t_remap),
    ('a shared link as Images is dropped', c.t_shared_link),
    ('summary counts importable, skips and duplicates', c.t_summary),
]


async def amain():
    """The async half: Airtable pagination and the 403 path."""
    await c.check_async('fetchCatalog walks offsets and stops at maxRecords', c.t_paging)
    await c.check_async('a 403 is a clear token error', c.t_403)
    print(f'\n{c.passed} passed, {c.failed} failed')


if __name__ == '__main__':
    main()
else:
    # The app executes a Python file with __name__ != '__main__', so run the
    # sync checks on import. The async pair needs a loop this entry point
    # cannot start; `python checks/run_airtable.py` runs all nine.
    main_sync()