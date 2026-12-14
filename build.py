"""
Daily Twitter Dashboard Builder for Brick Institute.

Fetches all records from the Airtable Twitter Gündem table and generates
a static index.html using template.html as the base.

Runs in GitHub Actions daily at 06:00 UTC (~09:00 Istanbul).
"""

import os
import json
import sys
from datetime import datetime, timezone
import urllib.request
import urllib.parse
import urllib.error


AIRTABLE_TOKEN = os.environ.get('AIRTABLE_TOKEN')
BASE_ID = 'appCkkzxHJXphOPjH'
TABLE_ID = 'tbleX5AwtDJbuwgoA'
PAGE_SIZE = 100


def fetch_all_records():
    """Paginate through all records in the table."""
    if not AIRTABLE_TOKEN:
        print('ERROR: AIRTABLE_TOKEN env var not set', file=sys.stderr)
        sys.exit(1)

    all_records = []
    offset = None

    while True:
        params = {'pageSize': str(PAGE_SIZE)}
        if offset:
            params['offset'] = offset

        url = f'https://api.airtable.com/v0/{BASE_ID}/{TABLE_ID}?' + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={'Authorization': f'Bearer {AIRTABLE_TOKEN}'}
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            print(f'ERROR: Airtable API returned {e.code}: {e.read().decode()}', file=sys.stderr)
            sys.exit(1)

        all_records.extend(data.get('records', []))
        offset = data.get('offset')
        if not offset:
            break

    return all_records


def transform(rec):
    """Convert an Airtable record into the compact JSON shape the dashboard expects."""
    f = rec.get('fields', {})
    username = f.get('Username', '') or ''
    name = f.get('Name', '') or ''

    # Strip "@username — " prefix from the Name field if present
    title = name
    prefix = f'@{username} — '
    if title.startswith(prefix):
        title = title[len(prefix):]

    # Media: read first attachment URL from "Media Preview" field
    media_preview = f.get('Media Preview', []) or []
    media_url = ''
    if media_preview and isinstance(media_preview, list) and len(media_preview) > 0:
        first = media_preview[0]
        # Airtable attachments include a "url" field
        media_url = first.get('url', '') if isinstance(first, dict) else ''

    # Podcast hakemi puanı: henüz puanlanmamış kayıtlarda None kalır
    puan = f.get('Podcast Puanı')
    puan = int(puan) if isinstance(puan, (int, float)) else None
    gpuan = f.get('Görsel Puanı')
    gpuan = int(gpuan) if isinstance(gpuan, (int, float)) else None

    return {
        'u': username,
        't': title,
        'n': f.get('Notes', '') or '',
        'url': f.get('Tweet URL', '') or '',
        'l': int(f.get('Likes', 0) or 0),
        'v': int(f.get('Views', 0) or 0),
        'b': int(f.get('Bookmarks', 0) or 0),
        'r': int(f.get('Replies', 0) or 0),
        'rt': int(f.get('Retweets', 0) or 0),
        'e': int(f.get('Engagement', 0) or 0),
        'd': f.get('Tarih', '') or '',
        'c': f.get('Kategori', '') or '',
        'ty': f.get('İçerik Türü', []) or [],
        'm': media_url,                                  # Media Preview attachment URL (thumbnail)
        'mt': f.get('Media Tipi', '') or '',             # 'photo' / 'video' / 'gif' / 'none'
        'ps': puan,                                      # AI hakemi Podcast Puanı (1-10) ya da None
        'pg': f.get('Podcast Gerekçesi', '') or '',      # AI hakemi gerekçesi
        'ms': bool(f.get('Mustafa Seçti')),              # X "Brick Podcast" klasöründen elle seçildi
        'gs': gpuan,                                     # Görsel Puanı (soru + cevaplar carousel'i, 1-10) ya da None
        'gn': f.get('Görsel Notu', '') or '',            # Görsel için soru ve seçilmiş cevaplar
    }


def main():
    print('Fetching records from Airtable...')
    records = fetch_all_records()
    print(f'Fetched {len(records)} records')

    tweets = [transform(r) for r in records]

    # Filter out records missing critical fields
    tweets = [t for t in tweets if t['d'] and t['u'] and t['url']]

    # Sort by date desc, then views desc
    tweets.sort(key=lambda x: (x['d'], x['v']), reverse=True)

    tweets_json = json.dumps(tweets, ensure_ascii=False, separators=(',', ':'))

    # Read template
    with open('template.html', 'r', encoding='utf-8') as f:
        template = f.read()

    if '___TWEETS_DATA_PLACEHOLDER___' not in template:
        print('ERROR: template.html missing ___TWEETS_DATA_PLACEHOLDER___ marker', file=sys.stderr)
        sys.exit(1)

    output = template.replace('___TWEETS_DATA_PLACEHOLDER___', tweets_json)

    with open('index.html', 'w', encoding='utf-8') as f:
        f.write(output)

    print(f'OK: Generated index.html with {len(tweets)} tweets')

    write_today(tweets)


def write_today(tweets, limit=20):
    """Small today.json for the iPhone widget: the newest day's tweets only."""
    day = tweets[0]['d'] if tweets else ''
    todays = [t for t in tweets if t['d'] == day]
    todays.sort(key=lambda t: (t['ms'], t['ps'] or 0, t['v']), reverse=True)
    keep = ('u', 't', 'url', 'l', 'v', 'r', 'c', 'ps', 'ms', 'gs')
    out = {
        'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'day': day,
        'count': len(todays),
        'tweets': [{k: t[k] for k in keep} for t in todays[:limit]],
    }
    with open('today.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(f'OK: Generated today.json with {len(out["tweets"])} of {len(todays)} tweets for {day}')


if __name__ == '__main__':
    main()
