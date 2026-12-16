#!/usr/bin/env python3
# Temporary scan job. Stage 1: public search + light inventory. Stage 2: small samples.
# Prints only counts; everything else goes into the encrypted output.
import os, re, sys, json, time, gzip, base64, shutil, tarfile, subprocess
import urllib.request, urllib.parse, urllib.error
import concurrent.futures as cf

TOK = os.environ.get('GH_TOKEN', '')
OUT = 'out'
os.makedirs(OUT, exist_ok=True)
T0 = time.time()
LOG = []
GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_LFS_SKIP_SMUDGE='1', GIT_ASKPASS='true')
GH_H = {'Authorization': 'Bearer ' + TOK, 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'scan-job'}
UA = {'User-Agent': 'scan-job'}


def log(*a):
    LOG.append('%6.0fs ' % (time.time() - T0) + ' '.join(str(x) for x in a))


def load_b64(path):
    return json.loads(gzip.decompress(base64.b64decode(open(path, 'rb').read())).decode('utf-8'))


def http(url, headers=None, timeout=40, raw=False, cap=None):
    req = urllib.request.Request(url, headers=headers or UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if cap:
            b = r.read(cap)
        else:
            b = r.read()
        return (b if raw else json.loads(b.decode('utf-8'))), dict(r.headers)


def gh_search(kind, q, page, per_page=100):
    url = 'https://api.github.com/search/%s?' % kind + urllib.parse.urlencode({'q': q, 'per_page': per_page, 'page': page})
    for _ in range(5):
        try:
            return http(url, GH_H)[0]
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', 'ignore')[:300]
            if e.code in (403, 429):
                ra = e.headers.get('retry-after'); reset = e.headers.get('x-ratelimit-reset')
                wait = int(ra) if ra else (max(5, int(reset) - int(time.time()) + 2) if reset else 60)
                log('wait', kind, e.code, wait, body[:80]); time.sleep(min(wait, 90)); continue
            log('http', e.code, kind, q[:90], body[:120]); return None
        except Exception as ex:
            log('err', kind, repr(ex)[:120]); time.sleep(4)
    return None


C = {}


def slim_repo(m):
    lic = m.get('license') or {}
    return dict(full=m.get('full_name'), url=m.get('html_url'), desc=(m.get('description') or '')[:300],
                fork=m.get('fork'), size_kb=m.get('size'), stars=m.get('stargazers_count'), forks=m.get('forks_count'),
                pushed=m.get('pushed_at'), created=m.get('created_at'), lang=m.get('language'),
                lic=lic.get('spdx_id') if lic else None, lic_name=lic.get('name') if lic else None,
                topics=m.get('topics') or [], branch=m.get('default_branch'), archived=m.get('archived'),
                owner_type=(m.get('owner') or {}).get('type'))


def add(full, cat, how, meta=None, path=None):
    if not full or full.lower().startswith('june1579-cmd/'):
        return
    r = C.setdefault(full, {'full': full, 'cats': [], 'hits': [], 'paths': [], 'meta': None})
    if cat not in r['cats']: r['cats'].append(cat)
    if how not in r['hits']: r['hits'].append(how)
    if path and len(r['paths']) < 25 and path not in r['paths']: r['paths'].append(path)
    if meta and not r['meta']: r['meta'] = slim_repo(meta)


def run_repo_search(Q):
    n = 0
    for i, (cat, q, pages) in enumerate(Q):
        for p in range(1, pages + 1):
            d = gh_search('repositories', q, p); time.sleep(2.3); n += 1
            if not d: break
            items = d.get('items') or []
            for it in items:
                add(it.get('full_name'), cat, 'r%d' % i, meta=it)
            if len(items) < 100 or p * 100 >= min(1000, d.get('total_count', 0)): break
    return n


def run_code_search(Q):
    n = 0
    for i, (cat, q, pages) in enumerate(Q):
        for p in range(1, pages + 1):
            d = gh_search('code', q, p); time.sleep(6.8); n += 1
            if not d: break
            items = d.get('items') or []
            for it in items:
                rp = it.get('repository') or {}
                add(rp.get('full_name'), cat, 'c%d' % i, path=it.get('path'))
            if len(items) < 100 or p * 100 >= min(1000, d.get('total_count', 0)): break
    return n


def fill_meta():
    need = [k for k, v in C.items() if not v['meta']]
    n = 0
    batch = []
    def flush(b):
        nonlocal n
        q = ' '.join('repo:' + x for x in b)
        d = gh_search('repositories', q, 1); time.sleep(2.3); n += 1
        for it in (d or {}).get('items') or []:
            fn = it.get('full_name')
            if fn in C and not C[fn]['meta']: C[fn]['meta'] = slim_repo(it)
    for full in need:
        if sum(len(x) + 6 for x in batch) + len(full) + 6 > 240 and batch:
            flush(batch); batch = []
        batch.append(full)
    if batch: flush(batch)
    return n


KW = {
    'pykrx': r'pykrx', 'fdr': r'FinanceDataReader', 'kiwoom': r'kiwoom|KHOPENAPI|opt10\d{3}|CommRqData|키움',
    'kis': r'koreainvestment|FHKST|H0STASP0|H0STCNT0|H0IFASP0|H0IFCNT0|inquire-time|한국투자', 'ebest': r'xingAPI|ebest|XAQuery|t8412|LS증권|이베스트',
    'creon': r'CpSysDib|CpDib|creon|StockJpbid|대신증권|크레온', 'krx': r'data\.krx\.co\.kr|MDCSTAT|정보데이터시스템', 'krx_market': r'Data ?Marketplace|데이터 ?마켓',
    'koscom': r'koscom|코스콤', 'fnguide': r'fnguide|comp\.fnguide|DataGuide|에프앤가이드', 'wise': r'wisereport|wisefn|와이즈',
    'infomax': r'infomax|인포맥스', 'hankyung': r'consensus\.hankyung|한경 ?컨센서스', 'naver': r'finance\.naver|navercomp|네이버 ?금융',
    'yahoo': r'yfinance|finance\.yahoo', 'cboe': r'cdn\.cboe\.com|cboe', 'occ': r'theocc\.com|marketdata\.theocc',
    'polygon': r'polygon\.io|api\.massive\.com', 'unusualwhales': r'unusualwhales|unusual_whales|unusual whales', 'orats': r'orats',
    'thetadata': r'thetadata|theta data', 'databento': r'databento', 'tradier': r'tradier', 'spotgamma': r'spotgamma',
    'squeezemetrics': r'squeezemetrics', 'ibkr': r'ib_insync|ibapi|interactive ?brokers', 'bloomberg': r'blpapi|bloomberg terminal',
    'refinitiv': r'refinitiv|eikon|lseg', 'optionsdx': r'optionsdx', 'datashop': r'datashop', 'quandl': r'quandl|nasdaq data link',
    'paid_words': r'유료|구매한|구입한|purchased|paid data|paid subscription|do not redistribute|not be redistributed|재배포|무단 ?(사용|배포|복제)|for (personal|research) use only|non-commercial',
}
KWC = {k: re.compile(v, re.I) for k, v in KW.items()}
DATA_EXT = {'.csv', '.tsv', '.parquet', '.pq', '.feather', '.h5', '.hdf5', '.hdf', '.pkl', '.pickle', '.db', '.sqlite', '.sqlite3',
            '.json', '.jsonl', '.ndjson', '.zip', '.gz', '.7z', '.bz2', '.xz', '.zst', '.xlsx', '.xls', '.npy', '.npz', '.arrow', '.dat', '.txt'}
STRONG_EXT = DATA_EXT - {'.json', '.txt'}
DATE_RE = re.compile(r'(?<!\d)((?:19|20)\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)')
CODE_HINT = re.compile(r'(collect|crawl|scrap|download|fetch|gather|record|logger|save|update|get_|main|tick|hoga|orderbook|chain|flow|minute|분봉|수집)', re.I)


def esc(p):
    p = p.replace('\\', '\\\\')
    for ch in '*?[':
        p = p.replace(ch, '\\' + ch)
    return '/' + p


def inventory(full):
    d = '/tmp/r/' + full.replace('/', '__')
    shutil.rmtree(d, ignore_errors=True)
    res = {'full': full}
    try:
        r = subprocess.run(['git', 'clone', '--filter=blob:none', '--no-checkout', '--depth', '1', '--quiet',
                            'https://github.com/%s.git' % full, d], capture_output=True, timeout=150, env=GIT_ENV)
        if r.returncode != 0:
            res['err'] = 'clone:' + r.stderr.decode('utf-8', 'ignore')[:120]; return res
        p = subprocess.run(['git', '-C', d, '-c', 'core.quotePath=false', 'ls-tree', '-r', '-z', '--name-only', 'HEAD'],
                           capture_output=True, timeout=120, env=GIT_ENV)
        paths = [x.decode('utf-8', 'replace') for x in p.stdout.split(b'\0') if x]
        res['n_paths'] = len(paths)
        ext = {}
        data_paths = []
        dirs = {}
        dates = []
        for x in paths:
            low = x.lower()
            e = os.path.splitext(low)[1]
            if low.endswith('.tar.gz'): e = '.gz'
            ext[e] = ext.get(e, 0) + 1
            if e in DATA_EXT and not low.startswith('.github/') and not re.search(r'(^|/)(node_modules|site-packages|\.venv|venv|test|tests|docs?)/', low):
                data_paths.append(x)
                dd = os.path.dirname(x) or '.'
                dirs[dd] = dirs.get(dd, 0) + 1
                for m in DATE_RE.finditer(os.path.basename(x)):
                    y = int(m.group(1))
                    if 1990 <= y <= 2026: dates.append('%s-%s-%s' % m.groups())
        res['ext'] = dict(sorted(ext.items(), key=lambda kv: -kv[1])[:14])
        res['n_data'] = len(data_paths)
        res['n_strong'] = sum(1 for x in data_paths if os.path.splitext(x.lower())[1] in STRONG_EXT or x.lower().endswith('.tar.gz'))
        res['top_dirs'] = sorted(dirs.items(), key=lambda kv: -kv[1])[:12]
        if dates:
            dates.sort(); res['date_min'], res['date_max'], res['n_dated'] = dates[0], dates[-1], len(dates)
        res['sample_data'] = data_paths[:15] + (data_paths[-15:] if len(data_paths) > 30 else [])
        # pick small text files to read
        top = [x for x in paths if '/' not in x]
        picks = []
        for x in top:
            lx = x.lower()
            if lx.startswith('readme') or lx.startswith('license') or lx.startswith('copying') or lx in ('.gitattributes', 'notice', 'data_license', 'license.md'):
                picks.append(x)
        wf = [x for x in paths if x.startswith('.github/workflows/') and x.endswith(('.yml', '.yaml'))][:4]
        code = [x for x in paths if x.lower().endswith(('.py', '.r', '.js', '.ts', '.go', '.sh')) and CODE_HINT.search(x)
                and not re.search(r'(^|/)(node_modules|site-packages|\.venv|venv)/', x)][:8]
        picks = picks[:6] + wf + code
        res['n_picks'] = len(picks)
        if picks:
            pat = '\n'.join(esc(x) for x in picks) + '\n'
            subprocess.run(['git', '-C', d, 'sparse-checkout', 'set', '--no-cone', '--stdin'], input=pat.encode('utf-8'),
                           capture_output=True, timeout=60, env=GIT_ENV)
            subprocess.run(['git', '-C', d, 'checkout', '-q'], capture_output=True, timeout=150, env=GIT_ENV)
        txt_all = ''
        res['readme'] = ''
        res['license_text'] = ''
        res['lfs'] = False
        res['cron'] = False
        for x in picks:
            fp = os.path.join(d, x)
            if not os.path.isfile(fp): continue
            try:
                b = open(fp, 'rb').read(300000).decode('utf-8', 'replace')
            except Exception:
                continue
            lx = x.lower()
            if lx.startswith('readme') and not res['readme']: res['readme'] = b[:5000]
            elif (lx.startswith('license') or lx.startswith('copying') or lx in ('notice', 'data_license')) and not res['license_text']: res['license_text'] = b[:700]
            elif lx == '.gitattributes' and 'filter=lfs' in b: res['lfs'] = True
            if x.startswith('.github/workflows/') and re.search(r'cron\s*:', b): res['cron'] = True
            txt_all += '\n' + b[:120000]
        res['kw'] = sorted(k for k, rx in KWC.items() if rx.search(txt_all))
        return res
    except subprocess.TimeoutExpired:
        res['err'] = 'timeout'; return res
    except Exception as ex:
        res['err'] = repr(ex)[:160]; return res
    finally:
        shutil.rmtree(d, ignore_errors=True)


def score(r):
    m = r['meta'] or {}
    s = 3 * len(r['hits'])
    size = m.get('size_kb') or 0
    s += 8 if size > 500000 else 6 if size > 100000 else 4 if size > 20000 else 2 if size > 5000 else 0
    pushed = m.get('pushed') or ''
    s += 3 if pushed >= '2026-06' else 2 if pushed >= '2025-06' else 1 if pushed >= '2024-01' else 0
    s += min(3, (m.get('stars') or 0) // 20)
    name = (r['full'] + ' ' + (m.get('desc') or '')).lower()
    if re.search(r'data|dataset|tick|minute|분봉|틱|호가|orderbook|order book|chain|flow|gex|gamma|consensus|컨센서스|archive|histor|db', name): s += 3
    if m.get('fork'): s -= 3
    return s


def hf_part(HQ):
    out = {}
    n = 0
    for cat, q in HQ:
        url = 'https://huggingface.co/api/datasets?' + urllib.parse.urlencode({'search': q, 'limit': 100, 'full': 'true'})
        try:
            data = http(url)[0]; n += 1
        except Exception as ex:
            log('hf err', q, repr(ex)[:100]); continue
        for it in data or []:
            i = it.get('id')
            if not i: continue
            rec = out.setdefault(i, {'id': i, 'cats': [], 'hits': []})
            if cat not in rec['cats']: rec['cats'].append(cat)
            rec['hits'].append(q)
            card = it.get('cardData') or {}
            rec.update(author=it.get('author'), modified=it.get('lastModified'), created=it.get('createdAt'),
                       downloads=it.get('downloads'), likes=it.get('likes'), gated=it.get('gated'), private=it.get('private'),
                       tags=[t for t in (it.get('tags') or []) if not t.startswith('region:')][:30],
                       license=card.get('license') if isinstance(card, dict) else None,
                       desc=(it.get('description') or '')[:400])
        time.sleep(0.6)
    # inspect top ones
    def hscore(r):
        return 3 * len(set(r['hits'])) + min(5, (r.get('downloads') or 0) // 200) + (2 if (r.get('modified') or '') >= '2025-06' else 0)
    top = sorted(out.values(), key=hscore, reverse=True)[:70]
    for r in top:
        i = r['id']
        try:
            tree = http('https://huggingface.co/api/datasets/%s/tree/main?recursive=true' % urllib.parse.quote(i, safe='/'), timeout=40)[0]
            files = [(f.get('path'), f.get('size') or (f.get('lfs') or {}).get('size')) for f in tree if f.get('type') == 'file']
            r['n_files'] = len(files)
            r['total_bytes'] = sum((s or 0) for _, s in files)
            r['files_head'] = files[:40]
            dts = []
            for pth, _ in files:
                for m in DATE_RE.finditer(os.path.basename(pth or '')):
                    if 1990 <= int(m.group(1)) <= 2026: dts.append('%s-%s-%s' % m.groups())
            if dts: dts.sort(); r['date_min'], r['date_max'] = dts[0], dts[-1]
        except Exception as ex:
            r['tree_err'] = repr(ex)[:100]
        try:
            rd = http('https://huggingface.co/datasets/%s/raw/main/README.md' % urllib.parse.quote(i, safe='/'), raw=True, cap=60000)[0]
            txt = rd.decode('utf-8', 'replace')
            r['readme'] = txt[:4500]
            r['kw'] = sorted(k for k, rx in KWC.items() if rx.search(txt))
        except Exception as ex:
            r['readme_err'] = repr(ex)[:100]
        time.sleep(0.4)
    return out, n


def stage1():
    Q = load_b64('scan/q.b64')
    meta = {'stage': 1}
    t = time.time(); meta['repo_calls'] = run_repo_search(Q['repo']); meta['t_repo'] = round(time.time() - t)
    print('repo search calls', meta['repo_calls'], 'cands', len(C), flush=True)
    t = time.time(); meta['code_calls'] = run_code_search(Q['code']); meta['t_code'] = round(time.time() - t)
    print('code search calls', meta['code_calls'], 'cands', len(C), flush=True)
    t = time.time(); meta['meta_calls'] = fill_meta(); meta['t_meta'] = round(time.time() - t)
    print('meta calls', meta['meta_calls'], flush=True)
    recs = list(C.values())
    for r in recs: r['score'] = score(r)
    recs.sort(key=lambda r: r['score'], reverse=True)
    chosen, seen = [], set()
    cats = sorted({c for r in recs for c in r['cats']})
    per = max(40, Q.get('inv_per_cat', 70))
    for c in cats:
        k = 0
        for r in recs:
            if c in r['cats'] and r['full'] not in seen and not (r['meta'] or {}).get('fork'):
                chosen.append(r); seen.add(r['full']); k += 1
                if k >= per: break
    for r in recs:
        if len(chosen) >= Q.get('inv_max', 330): break
        if r['full'] not in seen: chosen.append(r); seen.add(r['full'])
    meta['n_cands'] = len(recs); meta['n_inv'] = len(chosen)
    os.makedirs('/tmp/r', exist_ok=True)
    t = time.time()
    inv = {}
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(inventory, r['full']): r['full'] for r in chosen}
        for i, f in enumerate(cf.as_completed(futs)):
            inv[futs[f]] = f.result()
            if (i + 1) % 50 == 0: print('inventory', i + 1, '/', len(chosen), flush=True)
    meta['t_inv'] = round(time.time() - t)
    for r in recs:
        if r['full'] in inv: r['inv'] = inv[r['full']]
    t = time.time()
    hf, meta['hf_calls'] = hf_part(Q['hf'])
    meta['t_hf'] = round(time.time() - t); meta['n_hf'] = len(hf)
    print('hf datasets', len(hf), flush=True)
    meta['t_total'] = round(time.time() - T0)
    json.dump(recs, open(os.path.join(OUT, 'gh.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(hf, open(os.path.join(OUT, 'hf.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)


DENY = re.compile(r'(key|secret|token|passw|credential|\.env|\.pem|id_rsa|cookie|session)', re.I)


def list_paths(full, cap=60000):
    d = '/tmp/r2/' + full.replace('/', '__')
    shutil.rmtree(d, ignore_errors=True)
    try:
        r = subprocess.run(['git', 'clone', '--filter=blob:none', '--no-checkout', '--depth', '1', '--quiet',
                            'https://github.com/%s.git' % full, d], capture_output=True, timeout=300, env=GIT_ENV)
        if r.returncode != 0:
            return None, None
        b = subprocess.run(['git', '-C', d, 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, timeout=30, env=GIT_ENV).stdout.decode().strip()
        p = subprocess.run(['git', '-C', d, '-c', 'core.quotePath=false', 'ls-tree', '-r', '-z', '--name-only', 'HEAD'],
                           capture_output=True, timeout=300, env=GIT_ENV)
        return [x.decode('utf-8', 'replace') for x in p.stdout.split(b'\0') if x][:cap], b
    finally:
        shutil.rmtree(d, ignore_errors=True)


def stage2():
    S = load_b64('scan/stage2.b64')
    meta = {'stage': 2, 'files': [], 'lists': {}}
    os.makedirs(os.path.join(OUT, 'samples'), exist_ok=True)
    os.makedirs('/tmp/r2', exist_ok=True)
    os.makedirs('/tmp/r', exist_ok=True)
    # inventory-only targets (paths + light inventory)
    for full in S.get('inv', []):
        try:
            res = inventory(full)
            pl, br = list_paths(full)
            res['all_paths'] = pl; res['branch'] = br
            meta['lists'][full] = res
        except Exception as ex:
            meta['lists'][full] = {'err': repr(ex)[:150]}
    print('inventory targets', len(meta['lists']), flush=True)
    total = 0
    cap_file = S.get('cap_file', 25 * 1024 * 1024)
    cap_total = S.get('cap_total', 150 * 1024 * 1024)
    for j in S['jobs']:
        if j['src'] == 'gh' and j.get('patterns'):
            pl, br = list_paths(j['full'])
            if not pl:
                meta['files'].append({'src': j['full'], 'ok': False, 'why': 'list failed'}); continue
            j['branch'] = br or j.get('branch') or 'main'
            chosen = []
            for pat, lim in j['patterns']:
                rx = re.compile(pat)
                hit = [x for x in pl if rx.search(x) and not DENY.search(os.path.basename(x))]
                meta['files'].append({'src': j['full'], 'pattern': pat, 'matched': len(hit), 'first': hit[:3], 'last': hit[-3:]})
                chosen += hit[:lim]
            j['paths'] = chosen
        for pth in j.get('paths', []):
            if DENY.search(os.path.basename(pth)):
                continue
            if total >= cap_total: break
            if j['src'] == 'gh':
                urls = ['https://raw.githubusercontent.com/%s/%s/%s' % (j['full'], j['branch'], urllib.parse.quote(pth)),
                        'https://media.githubusercontent.com/media/%s/%s/%s' % (j['full'], j['branch'], urllib.parse.quote(pth))]
            else:
                urls = ['https://huggingface.co/datasets/%s/resolve/main/%s' % (j['id'], urllib.parse.quote(pth))]
            key = (j.get('full') or j.get('id')).replace('/', '__')
            name = key + '__' + re.sub(r'[^0-9A-Za-z._-]+', '_', pth)[-120:]
            got = None
            for u in urls:
                try:
                    b = http(u, raw=True, cap=cap_file, timeout=120)[0]
                    if b[:40].startswith(b'version https://git-lfs.github.com/spec'):
                        continue
                    got = b; break
                except Exception as ex:
                    log('dl err', key, pth[:60], repr(ex)[:80])
            if got is None:
                meta['files'].append({'src': key, 'path': pth, 'ok': False}); continue
            open(os.path.join(OUT, 'samples', name), 'wb').write(got)
            total += len(got)
            meta['files'].append({'src': key, 'path': pth, 'ok': True, 'bytes': len(got), 'truncated': len(got) >= cap_file, 'name': name})
        time.sleep(0.5)
    meta['total_bytes'] = total
    json.dump(meta, open(os.path.join(OUT, 'meta2.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('samples', sum(1 for f in meta['files'] if f.get('ok')), 'bytes', total, flush=True)


if __name__ == '__main__':
    try:
        if os.path.exists('scan/stage2.b64'):
            stage2()
        else:
            stage1()
    except Exception as ex:
        log('fatal', repr(ex)[:300])
        print('fatal error (details in output)', flush=True)
    finally:
        open(os.path.join(OUT, 'log.txt'), 'w', encoding='utf-8').write('\n'.join(LOG))
        with tarfile.open('scan/out.tar.gz', 'w:gz') as tf:
            tf.add(OUT, arcname='out')
        print('done', round(time.time() - T0), 's', flush=True)
