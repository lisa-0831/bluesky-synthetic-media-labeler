"""Read only the eight public post references. Python 3.9+, no credentials."""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
BASE = 'https://public.api.bsky.app/xrpc/'


def api(method, **params):
    req = Request(BASE + method + '?' + urlencode(params, doseq=True),
                  headers={'Accept': 'application/json', 'User-Agent': 'CS5342-evidence/1.0'})
    with urlopen(req, timeout=12) as response:
        return json.load(response)


def collect_uri(row):
    parts = urlsplit(row['post_url'])
    path = parts.path.strip('/').split('/')
    if parts.scheme != 'https' or parts.netloc != 'bsky.app' or len(path) != 4 or path[0] != 'profile' or path[2] != 'post':
        raise ValueError('Not a supported Bluesky post URL')
    actor = row.get('actor_did') or path[1]
    if not actor.startswith('did:'):
        # getProfile is public and resolves the handle to the current DID.
        actor = api('app.bsky.actor.getProfile', actor=actor)['did']
    return f'at://{actor}/app.bsky.feed.post/{path[3]}'


def embed_details(embed, record_embed):
    """Own direct images only. Quote images and external previews are separate."""
    own = embed or {}
    raw = record_embed or {}
    quote_view = {}
    kind = own.get('$type', '')
    raw_kind = raw.get('$type', '')
    if kind.endswith('recordWithMedia#view'):
        quote_view = own.get('record', {}).get('record', {})
        own = own.get('media', {})
    elif kind.endswith('record#view'):
        quote_view = own.get('record', {})
        own = {}
    if raw_kind.endswith('recordWithMedia'):
        raw_media = raw.get('media', {})
        quote_ref = raw.get('record', {}).get('record', {})
    elif raw_kind.endswith('record'):
        raw_media = {}
        quote_ref = raw.get('record', {})
    else:
        raw_media = raw
        quote_ref = {}
    own_kind = own.get('$type', '')
    raw_media_kind = raw_media.get('$type', '')
    images = own.get('images', []) if own_kind.endswith('images#view') else []
    raw_images = raw_media.get('images', []) if raw_media_kind.endswith('images') else []
    has_image = '1' if images or raw_images else ('0' if not raw_media_kind or raw_media_kind in ('app.bsky.embed.external', 'app.bsky.embed.video') else '')
    alt = [im.get('alt') for im in images] if images else [im.get('alt') for im in raw_images]
    urls = [im['fullsize'] for im in images if im.get('fullsize')]
    quote_uri = quote_ref.get('uri') or quote_view.get('uri', '')
    quote_value = quote_view.get('value', {})
    quote_text = quote_value.get('text', '') if isinstance(quote_value, dict) else ''
    quote_status = 'available' if quote_uri and isinstance(quote_value, dict) and 'text' in quote_value else ('unavailable' if quote_uri else 'none_in_record')
    # Do not count quote or link preview images as directly attached images.
    return dict(embed_type=kind, record_embed_type=raw_kind, has_direct_image=has_image,
                alt_text_json=json.dumps(alt, ensure_ascii=False),
                image_fullsize_urls_json=json.dumps(urls, ensure_ascii=False),
                quote_uri=quote_uri, quote_cid=quote_ref.get('cid', ''), quote_text=quote_text,
                quote_status=quote_status)


FIELDS = ['case_id','post_url','retrieved_at_utc','status','error','at_uri','cid','created_at_utc','text',
          'embed_type','record_embed_type','has_direct_image','alt_text_json','image_fullsize_urls_json',
          'quote_uri','quote_cid','quote_text','quote_status']


def collect(row):
    out = dict(case_id=row['case_id'], post_url=row['post_url'],
               retrieved_at_utc=datetime.now(timezone.utc).isoformat(), status='unavailable')
    try:
        uri = collect_uri(row)
        out['at_uri'] = uri
        posts = api('app.bsky.feed.getPosts', uris=[uri])['posts']
        post = next((p for p in posts if p.get('uri') == uri), None)
        if not post:
            raise ValueError('No matching public post returned')
        rec = post['record']
        if not isinstance(rec.get('text'), str):
            raise ValueError('Post text unavailable')
        details = embed_details(post.get('embed'), rec.get('embed'))
        out.update(cid=post.get('cid',''), created_at_utc=rec.get('createdAt',''), text=rec['text'], **details)
        out['status'] = 'record_retrieved'
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        out['error'] = str(exc)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=HERE/'local_capture'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    parser.add_argument('--candidates', type=Path, nargs='+',
                        default=[HERE/'real_evidence_candidates.csv', HERE/'new_candidates.csv'],
                        help='candidate CSVs with case_id and post_url (missing files are skipped)')
    args = parser.parse_args()
    rows, seen = [], set()
    for path in args.candidates:
        if not path.exists():
            continue
        with path.open(encoding='utf-8', newline='') as f:
            for row in csv.DictReader(f):
                if row['case_id'] in seen:
                    raise SystemExit(f"Duplicate case_id {row['case_id']} in {path}")
                seen.add(row['case_id'])
                rows.append(row)
    args.out.mkdir(parents=True, exist_ok=False)
    results = [collect(r) for r in rows]
    with (args.out/'post_snapshots.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader(); writer.writerows(results)
    for r in results:
        print(r['case_id'], r['status'], r.get('has_direct_image',''), r.get('error',''))
    n = sum(r['status']=='record_retrieved' for r in results)
    print(f'{n}/{len(rows)} records retrieved; no ground truth or detector scores assigned.')
    print(args.out/'post_snapshots.csv')
    return 0 if n else 1


if __name__ == '__main__':
    raise SystemExit(main())
