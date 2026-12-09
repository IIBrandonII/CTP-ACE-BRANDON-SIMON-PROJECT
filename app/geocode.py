"""Explicit opt-in address lookup through NYC Planning, no local persistence."""
import json
import math
import urllib.parse
import urllib.request

ENDPOINT = 'https://geosearch.planninglabs.nyc/v2/search'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def lookup(address):
    url = ENDPOINT + '?' + urllib.parse.urlencode({'text': address, 'size': 5})
    request = urllib.request.Request(
        url, headers={'Accept': 'application/json', 'User-Agent': 'Scholytics-Research/1.0'}
    )
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=8) as response:
        raw = response.read(256001)
    if len(raw) > 256000:
        raise ValueError('Unexpected publisher response size')
    return parse_candidates(json.loads(raw))


def parse_candidates(body):
    if not isinstance(body, dict) or body.get('type') != 'FeatureCollection':
        raise ValueError('Invalid publisher response')
    features = body.get('features')
    if not isinstance(features, list):
        raise ValueError('Invalid publisher features')

    candidates = []
    seen = set()
    for feature in features[:10]:
        if not isinstance(feature, dict) or feature.get('type') != 'Feature':
            continue
        geometry = feature.get('geometry')
        properties = feature.get('properties')
        if not isinstance(geometry, dict) or not isinstance(properties, dict):
            continue
        coordinates = geometry.get('coordinates')
        if not isinstance(coordinates, (list, tuple)) or any(isinstance(value, bool) for value in coordinates):
            continue
        if (geometry.get('type') != 'Point' or len(coordinates) != 2
                or not isinstance(properties.get('label'), str)
                or properties.get('layer') not in ('address', 'venue')):
            continue
        try:
            lon, lat = map(float, coordinates)
        except (ValueError, TypeError, OverflowError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon) and 40.45 <= lat <= 40.95 and -74.3 <= lon <= -73.65):
            continue
        label = properties['label'][:200]
        key = (round(lat, 7), round(lon, 7), label)
        if key in seen:
            continue
        seen.add(key)
        candidates.append({'label': label, 'lat': lat, 'lon': lon})
    return candidates[:5]
