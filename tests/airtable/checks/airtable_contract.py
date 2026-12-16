"""Mirror of apps/api/src/integrations/airtable.ts, run here.

node:test cannot be installed on this device and `npm i` in the PM Cosmetics
project fails (lodash.includes is missing), so the real airtable.test.ts cannot
run. This script copies the module below (only the TS type annotations removed).
If the module changes, change this copy with it, or the check is worthless.
"""
import re
import asyncio

API_ROOT = 'https://api.airtable.com/v0'
MAX_PAGE = 100


def airtableConfigFromEnv(env):
    token = (env.get('AIRTABLE_TOKEN') or '').strip()
    baseId = (env.get('AIRTABLE_BASE_ID') or '').strip()
    table = (env.get('AIRTABLE_PRODUCTS_TABLE') or 'Products').strip()
    if not token or not baseId or not table:
        return None
    return {'token': token, 'baseId': baseId, 'table': table}


def toStringList(value):
    lst = value if isinstance(value, list) else ([value] if isinstance(value, str) else [])
    out = [v.strip() for v in lst if isinstance(v, str) and v.strip() != '']
    return [v for v in out if re.match(r'^https?://', v, re.I) and not re.search(r'dl\.airtable\.com|airtableusercontent\.com', v, re.I)]


def toNumber(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value == value and value not in (float('inf'), float('-inf')) else None
    if isinstance(value, str) and value.strip() != '':
        try:
            return float(re.sub(r'[^\d.\-]', '', value))
        except ValueError:
            return None
    return None


def firstString(fields, *names):
    for name in names:
        v = fields.get(name)
        if isinstance(v, str) and v.strip() != '':
            return v.strip()
    return None


def mapAirtableProduct(record, fieldNames=None):
    fieldNames = fieldNames or {}
    f = record.get('fields') or {}
    name = firstString(f, fieldNames.get('name', 'Name'), 'name', 'Product Name', 'Title')
    pkey = fieldNames.get('price', 'Price')
    price = toNumber(f.get(pkey) if pkey in f else f.get('Price', f.get('Retail Price')))
    if not name or price is None or price < 0:
        return None
    mapped = {'name': name, 'price': price}
    nameAr = firstString(f, fieldNames.get('nameAr', 'Name (AR)'), 'nameAr', 'Arabic Name')
    if nameAr:
        mapped['nameAr'] = nameAr
    sku = firstString(f, fieldNames.get('sku', 'SKU'), 'sku')
    if sku:
        mapped['sku'] = sku
    skey = fieldNames.get('stock', 'Stock')
    stock = toNumber(f.get(skey) if skey in f else f.get('Stock', f.get('Quantity')))
    if stock is not None:
        mapped['stock'] = max(0, int(stock // 1))
    ikey = fieldNames.get('images', 'Images')
    images = toStringList(f.get(ikey) if ikey in f else f.get('Images', f.get('Image')))
    if images:
        mapped['images'] = images[:10]
    return mapped


def summarizeMapping(records):
    seen, duplicates, importable, skipped = set(), [], 0, 0
    for record in records:
        mapped = mapAirtableProduct(record)
        if not mapped:
            skipped += 1
            continue
        key = (mapped.get('sku') or mapped['name']).lower()
        if key in seen:
            duplicates.append(key)
            continue
        seen.add(key)
        importable += 1
    return {'total': len(records), 'importable': importable, 'skipped': skipped, 'duplicates': duplicates}


async def fetchCatalogPage(config, options=None, fetch=None):
    options = options or {}
    table = options.get('table') or config['table']
    params = [('pageSize', str(min(MAX_PAGE, options.get('pageSize', MAX_PAGE))))]
    if options.get('offset'):
        params.append(('offset', options['offset']))
    qs = '&'.join(f'{k}={v}' for k, v in params)
    url = f"{API_ROOT}/{config['baseId']}/{table}?{qs}"
    r = await fetch(url, config['token'])
    if r['status'] in (401, 403):
        raise RuntimeError('Airtable rejected the token (read scope or base access missing)')
    if r['status'] == 429:
        raise RuntimeError('Airtable rate limit reached; retry after 30s')
    if not r['ok']:
        raise RuntimeError(f"Airtable read failed: {r['status']}")
    body = await r['json']()
    return {'records': body.get('records') or [], 'offset': body.get('offset')}


async def fetchCatalog(config, options=None, fetch=None):
    options = options or {}
    maxr = max(1, options.get('maxRecords', 1000))
    allr, offset = [], None
    while True:
        page = await fetchCatalogPage(config, {'offset': offset, 'table': options.get('table')}, fetch)
        allr.extend(page['records'])
        offset = page.get('offset')
        if not (offset and len(allr) < maxr):
            break
    return allr[:maxr]


# ---- the assertions of airtable.test.ts, in the same order -----------------
passed = failed = 0


def check(label, fn):
    global passed, failed
    try:
        fn()
        passed += 1
        print(f'PASS  {label}')
    except AssertionError as e:
        failed += 1
        print(f'FAIL  {label} :: {e}')


def run_async(coro):
    return asyncio.run(coro)


def t_config():
    assert airtableConfigFromEnv({}) is None
    assert airtableConfigFromEnv({'AIRTABLE_TOKEN': 't'}) is None
    assert airtableConfigFromEnv({'AIRTABLE_TOKEN': ' t ', 'AIRTABLE_BASE_ID': 'app123'}) == {'token': 't', 'baseId': 'app123', 'table': 'Products'}


def t_map():
    m = mapAirtableProduct({'id': 'rec1', 'fields': {'Name': 'Vitamin C Serum', 'Arabic Name': 'سيروم فيتامين سي', 'SKU': 'VC-30', 'Price': 349.5, 'Stock': 12}})
    assert m == {'name': 'Vitamin C Serum', 'nameAr': 'سيروم فيتامين سي', 'sku': 'VC-30', 'price': 349.5, 'stock': 12}, m


def t_price():
    assert mapAirtableProduct({'id': 'a', 'fields': {'Name': 'Lipstick', 'Price': 'EGP 349.00'}})['price'] == 349
    assert mapAirtableProduct({'id': 'b', 'fields': {'Name': 'Lipstick'}}) is None
    assert mapAirtableProduct({'id': 'c', 'fields': {'Name': '', 'Price': 10}}) is None


def t_stock_images():
    m = mapAirtableProduct({'id': 'rec', 'fields': {'Name': 'Mask', 'Price': 20, 'Stock': -4, 'Images': [f'https://x/{i}.jpg' for i in range(14)]}})
    assert m['stock'] == 0, m
    assert len(m['images']) == 10, m


def t_remap():
    m = mapAirtableProduct({'id': 'rec', 'fields': {'Product Name': 'Toner', 'Retail Price': 120, 'Qty': 5}}, {'name': 'Product Name', 'price': 'Retail Price', 'stock': 'Qty'})
    assert m == {'name': 'Toner', 'price': 120, 'stock': 5}, m


def t_shared_link():
    m = mapAirtableProduct({'id': 'rec', 'fields': {'Name': 'Serum', 'Price': 10, 'Images': 'https://dl.airtable.com/.attachments/x/y/z?ts=1&userId=u&cs=1'}})
    assert 'images' not in m, m


def t_summary():
    s = summarizeMapping([
        {'id': '1', 'fields': {'Name': 'Serum', 'SKU': 'A1', 'Price': 100}},
        {'id': '2', 'fields': {'Name': 'Serum again', 'SKU': 'a1', 'Price': 100}},
        {'id': '3', 'fields': {'Name': 'No price'}},
        {'id': '4', 'fields': {'Name': 'Cream', 'Price': 50}},
    ])
    assert s == {'total': 4, 'importable': 2, 'skipped': 1, 'duplicates': ['a1']}, s


async def t_paging():
    urls = []
    state = {'n': 0}

    async def fetch(u, token):
        state['n'] += 1
        first = state['n'] == 1
        body = {'records': [{'id': '1' if first else '2', 'fields': {'Name': 'X', 'Price': 1}}]}
        if first:
            body['offset'] = 'next'
        urls.append(u)

        async def j():
            return body
        return {'ok': True, 'status': 200, 'json': j}

    recs = await fetchCatalog({'token': 't', 'baseId': 'app', 'table': 'Products'}, {'maxRecords': 5}, fetch)
    assert len(recs) == 2, recs
    assert len(urls) == 2, urls
    assert '/app/Products' in urls[0], urls
    assert 'offset=next' in urls[1], urls


async def t_403():
    async def fetch(u, token):
        async def j():
            return {}
        return {'ok': False, 'status': 403, 'json': j}
    try:
        await fetchCatalog({'token': 't', 'baseId': 'app', 'table': 'Products'}, {}, fetch)
    except RuntimeError as e:
        assert 'Airtable rejected the token' in str(e), e
        return
    raise AssertionError('no error raised')


async def check_async(label, fn):
    global passed, failed
    try:
        await fn()
        passed += 1
        print(f'PASS  {label}')
    except AssertionError as e:
        failed += 1
        print(f'FAIL  {label} :: {e}')

